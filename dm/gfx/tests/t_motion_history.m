// Exercise the actual instance matcher and background reconstruction shader on synthetic scenery.
#include "../nvn/nvn_mtl.m"

void *front_metal_layer(void) { return NULL; }
module_t *module_of(const void *p) { (void)p; return NULL; }
module_t g_mod[MAX_MOD];
int g_nmod;
void svc_thread_dump(void) {}
uint64_t now_ns(void) { return bp_now(); }

static int failures, checks;
static void check_history(int ok, const char *name) {
    checks++;
    if (!ok) { fprintf(stderr, "【红】motion history failed at %s\n", name); failures++; }
}

// Synthetic snapshots follow the production layout. Give the draws the same mesh and distinct positions.
static mv_draw samples[2][4];
static mv_slot history[MV_TAB];
static const float view_projection[16] = { [0] = .01f, [5] = .01f, [10] = .01f, [15] = 1 };
static void fixture(int n, int n_prev) {
    memset(samples, 0, sizeof samples);
    memset(history, 0, sizeof history);
    g_mv.cur = g_mv.ri = 1;
    g_mv.n[0] = n_prev; g_mv.n[1] = n;
    g_mv.tab[0] = history;
    for (int j = 0; j < 2; j++) {
        g_mv.d[j] = samples[j];
        memset(g_mv.snap[j].contents, 0, 1024);
        for (int i = 0; i < g_mv.n[j]; i++) {
            mv_draw *d = &samples[j][i];
            d->base = 1141; d->occ = i; d->count = 300; d->instances = 1; d->ncb = 1;
            d->cb[0] = (mv_cb){ .off = (uint32_t)(256 * i), .size = 64, .reg = 0 };
            d->cb[1] = (mv_cb){ .off = (uint32_t)(256 * i + 64), .size = 48, .reg = 2 };
            if (j == 0) {
                uint64_t h = d->base, v = i;
                for (int k = 0; k < 8; k++) { h = (h ^ (v & 255)) * 1099511628211ull; v >>= 8; }
                unsigned slot = (unsigned)(h >> 20) % MV_TAB;
                while (history[slot].key) slot = (slot + 1) % MV_TAB;
                history[slot] = (mv_slot){ .key = h, .idx = i };
            }
        }
    }
}

static void place(int frame, int index, float x) {
    memcpy((uint8_t *)g_mv.snap[frame].contents + samples[frame][index].cb[0].off + 48, &x, sizeof x);
}

static void match_cases(void) {
    fixture(3, 2);
    place(0, 0, 10); place(0, 1, 20);
    place(1, 0, 11); place(1, 1, 10); place(1, 2, 20);
    check_history(mv_prev_of(&samples[1][0], view_projection, 0) == NULL, "new copy uses camera motion");
    check_history(!samples[0][0].used && !samples[0][1].used, "no stolen previous draw");
    check_history(mv_prev_of(&samples[1][1], view_projection, 0) == &samples[0][0], "first stationary copy");
    check_history(mv_prev_of(&samples[1][2], view_projection, 0) == &samples[0][1], "second stationary copy");
    check_history(mv_prev_of(&samples[1][2], view_projection, 0) == NULL, "consume once");
    fixture(2, 1);
    place(0, 0, 10); place(1, 0, 11); place(1, 1, 10);
    samples[1][1].base++;
    check_history(mv_prev_of(&samples[1][0], view_projection, 0) == &samples[0][0], "moving rigid object, unrelated mesh");
    fixture(2, 1);
    place(0, 0, 10); place(1, 0, 11); place(1, 1, 10);
    samples[0][0].ncb = samples[1][0].ncb = samples[1][1].ncb = 2;
    check_history(mv_prev_of(&samples[1][0], view_projection, 0) == &samples[0][0], "skinned motion is preserved");
    fixture(1, 1);
    place(0, 0, 10); place(1, 0, 90);
    check_history(mv_prev_of(&samples[1][0], view_projection, 0) == NULL, "camera cut rejects distant match");
}

static void plate_cases(id<MTLDevice> dev) {
    enum { W = 32, H = 16 };
    NSError *error = nil;
    NSString *source = [NSString stringWithFormat:@"#define FG_SHARP 0.2\n#define FG_SHARP_FULL_PX 8.0\n#define FG_FORE 1\n#define FG_FORE_REACH 8.0\n%s", g_fg_msl];
    id<MTLLibrary> lib = [dev newLibraryWithSource:source options:nil error:&error];
    if (!lib) { NSLog(@"【红】%@", error); failures++; return; }
    MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
    pd.vertexFunction = [lib newFunctionWithName:@"vs"];
    pd.fragmentFunction = [lib newFunctionWithName:@"fg_plate"];
    pd.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
    id<MTLRenderPipelineState> pso = [dev newRenderPipelineStateWithDescriptor:pd error:&error];
    if (!pso) { NSLog(@"【红】%@", error); failures++; return; }
    id<MTLCommandQueue> queue = [dev newCommandQueue];
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:W height:H mipmapped:NO];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> current = [dev newTextureWithDescriptor:td], previous = [dev newTextureWithDescriptor:td];
    td.usage = MTLTextureUsageRenderTarget;
    id<MTLTexture> out = [dev newTextureWithDescriptor:td];
    td.pixelFormat = MTLPixelFormatR8Unorm;
    td.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> moving = [dev newTextureWithDescriptor:td];
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    sd.minFilter = sd.magFilter = MTLSamplerMinMagFilterLinear;
    sd.sAddressMode = sd.tAddressMode = MTLSamplerAddressModeClampToEdge;
    id<MTLSamplerState> sampler = [dev newSamplerStateWithDescriptor:sd];
    if (!queue || !current || !previous || !out || !moving || !sampler) {
        check_history(0, "allocate fixture"); return;
    }
    MTLRegion rect = MTLRegionMake2D(0, 0, W, H);
    uint8_t pixels[H][W][4];
    memset(pixels, 15, sizeof pixels); [current replaceRegion:rect mipmapLevel:0 withBytes:pixels bytesPerRow:4 * W];
    memset(pixels, 195, sizeof pixels); [previous replaceRegion:rect mipmapLevel:0 withBytes:pixels bytesPerRow:4 * W];
    const struct { int dx, dy, history, masked; } cases[] = {
        {4, 0, 1, 1}, {-4, 0, 1, 1}, {0, 3, 1, 1}, {0, -3, 1, 1},
        {3, -2, 1, 1}, {0, 0, 1, 1}, {4, 0, 0, 1}, {4, 0, 1, 0}
    };
    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; i++) {
        int dx = cases[i].dx, dy = cases[i].dy;
        float u[6] = { (float)dx / W, (float)dy / H, W, H, (float)cases[i].history, 0 };
        memset(pixels, cases[i].masked ? 255 : 0, sizeof pixels);
        [moving replaceRegion:rect mipmapLevel:0 withBytes:pixels bytesPerRow:W];
        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
        rp.colorAttachments[0].texture = out;
        rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
        rp.colorAttachments[0].storeAction = MTLStoreActionStore;
        id<MTLCommandBuffer> cb = [queue commandBuffer];
        id<MTLRenderCommandEncoder> en = [cb renderCommandEncoderWithDescriptor:rp];
        [en setRenderPipelineState:pso];
        [en setFragmentTexture:current atIndex:0]; [en setFragmentTexture:previous atIndex:1];
        [en setFragmentTexture:moving atIndex:2]; [en setFragmentSamplerState:sampler atIndex:0];
        [en setFragmentBytes:u length:sizeof u atIndex:0];
        [en drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [en endEncoding]; [cb commit]; [cb waitUntilCompleted];
        if (cb.status != MTLCommandBufferStatusCompleted) { check_history(0, "GPU completion"); return; }
        [out getBytes:pixels bytesPerRow:W * 4 fromRegion:rect mipmapLevel:0];
        int wrong = 0;
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
            int inside = x >= abs(dx) && x < W - abs(dx) && y >= abs(dy) && y < H - abs(dy);
            int want = (inside && cases[i].masked && cases[i].history) ? 195 : 15;
            wrong += pixels[y][x][0] != want;
        }
        if (wrong) fprintf(stderr, "【红】plate case %zu changed %d unexpected pixels\n", i, wrong);
        check_history(!wrong, "background plate");
    }
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "No Metal device available\n"); return 77; }
        for (int i = 0; i < 2; i++) {
            g_mv.snap[i] = [dev newBufferWithLength:1024 options:MTLResourceStorageModeShared];
            if (!g_mv.snap[i]) return 1;
        }
        match_cases();
        plate_cases(dev);
        printf("Motion history, %d checks, %d failed\n", checks, failures);
        return failures != 0;
    }
}
