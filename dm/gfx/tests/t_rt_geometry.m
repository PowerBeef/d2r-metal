// Exercise the real prepass recorder on separate synthetic index and vertex ranges, with no game data.
#include "../nvn/nvn_mtl.m"

void *front_metal_layer(void) { return NULL; }
module_t *module_of(const void *p) { (void)p; return NULL; }
module_t g_mod[MAX_MOD];
int g_nmod;
void svc_thread_dump(void) {}
uint64_t now_ns(void) { return bp_now(); }

static int checks, failed;
static void expect_geometry(int ok, const char *why) {
    checks++;
    if (!ok) {
        fprintf(stderr, "【红】geometry input failed at %s\n", why);
        failed++;
    }
}

// Mark both pipelines as pending. We test the captured draw, without ever encoding the synthetic geometry.
static void pending_pipelines(NvShader *vs) {
    g_mv_marker = [NSObject new];
    for (int capture = 0; capture < 2; capture++) {
        uint32_t fmt[8] = {0};
        if (!capture) { fmt[0] = MTLPixelFormatRG16Float; fmt[1] = MTLPixelFormatR8Unorm; }
        pso_key k;
        pso_key_fill(&k, vs, nil, nil, fmt, capture ? MTLPixelFormatInvalid : MTLPixelFormatDepth32Float_Stencil8,
                     MTLPixelFormatInvalid, 1, NULL);
        k.blend_en = 0;
        k.chmask = capture ? 0xfffffffeu : 0xffffffffu;
        k.a2c = 0;
        memset(k.blend, 0, sizeof k.blend);
        hm_put_id(&g_mv_pso, &k, g_mv_marker);
    }
}

static mv_draw *record_geometry(NvProg *pr, p_draw_idx di) {
    uint64_t frame = atomic_fetch_add(&g_cur_frame, 1) + 1;
    mv_frame_begin(frame);
    int c = g_mv.cur;
    // The first draw has already supplied a depth texture. Record only a subsequent draw.
    g_mv.n[c] = 1;
    // Bytes after a short block must never be interpreted as clip-plane distances.
    const float old[2] = { 64, 8 };
    memcpy((uint8_t *)g_mv.snap[g_mv.ri].contents + 0x250, old, sizeof old);
    mv_record_draw(pr, &di);
    return g_mv.n[c] == 2 ? &g_mv.d[c][1] : NULL;
}

static int geometry_cases(void) {
    mtl_init();
    if (!mv_init()) return 1;
    dispatch_sync(mv_queue(), ^{});
    if (atomic_load(&g_mv_lib_ok) != 1) return 1;
    g_mv_want = 1;
    g_rtx_on = 1;
    static tex_t depth;
    R.rt.depth = &depth;
    R.rt.n = 0;
    S.ds.dw = 1;
    g_pass.dfmt = MTLPixelFormatDepth32Float_Stencil8;
    NvProg *pr = [NvProg new];
    NvShader *vs = [NvShader new];
    vs->vel_fn = [g_mv.lib newFunctionWithName:@"mv_fs_vs"];
    if (!vs->vel_fn) return 1;
    vs->cap_fn = vs->vel_fn;
    pr->sh[0] = vs;
    pr->sh[1] = [NvShader new];
    strlcpy(pr->sh[1]->key, "949495670492f2e4", sizeof pr->sh[1]->key);
    pending_pipelines(vs);

    size_t page = (size_t)getpagesize();
    void *pool = NULL;
    if (page < 4096 || posix_memalign(&pool, page, page)) return 1;
    memset(pool, 0, page);
    uint8_t *bytes = pool;
    uint64_t addr = (uint64_t)(uintptr_t)pool;
    // Both streams are valid but contain different sentinel data.
    memset(bytes + 512, 0x7f, 64);
    memset(bytes + 1024, 0x4d, 64);
    S.vbuf[0].address = addr + 512;
    S.vbuf[7].address = addr + 1024;
    const uint16_t i16[] = { 0, 8, 3, 8, 0, 9 };
    const uint32_t i32[] = { 2, 70000, 4 };
    memcpy(bytes + 128, i16, sizeof i16);
    memcpy(bytes + 256, i32, sizeof i32);
    memcpy(bytes + page - sizeof i16, i16, sizeof i16);
    mtl_pool_add(pool, page);
    p_draw_idx di = { .itype = NVN_INDEX_TYPE_UNSIGNED_SHORT, .count = 6, .instances = 1, .ibuf = addr + 128 };
    mv_draw *d = record_geometry(pr, di);
    expect_geometry(d && d->rt_opaque && d->ib_cpu == bytes + 128, "16-bit CPU range");
    expect_geometry(d && d->ib_cpu && rtx_vmax(d) == 9, "16-bit maximum");
    expect_geometry(d && d->ib_gpu + 384 == d->vb[0] && d->ib_gpu + 896 == d->vb[7], "independent GPU ranges");
    di.itype = NVN_INDEX_TYPE_UNSIGNED_INT;
    di.count = 3;
    di.ibuf = addr + 256;
    d = record_geometry(pr, di);
    expect_geometry(d && d->ib_cpu == bytes + 256, "32-bit CPU range");
    expect_geometry(d && d->ib_cpu && rtx_vmax(d) == 70000, "32-bit maximum");

    g_npend = 1;
    g_pend_lo[0] = di.ibuf + sizeof i32 - 1;
    g_pend_hi[0] = g_pend_lo[0] + 1;
    d = record_geometry(pr, di);
    expect_geometry(d && !d->ib_cpu, "pending last byte disables CPU read only");
    g_pend_lo[0]++;
    g_pend_hi[0]++;
    d = record_geometry(pr, di);
    expect_geometry(d && d->ib_cpu == bytes + 256, "adjacent pending byte is disjoint");
    g_npend = 0;
    di.itype = NVN_INDEX_TYPE_UNSIGNED_SHORT;
    di.count = 6;
    di.ibuf = addr + page - sizeof i16;
    d = record_geometry(pr, di);
    expect_geometry(d && d->ib_cpu && rtx_vmax(d) == 9, "last complete index range");
    di.ibuf += 2;
    expect_geometry(!record_geometry(pr, di), "truncated index range rejected before CPU access");
    di.ibuf = UINT64_MAX - 1;
    expect_geometry(!record_geometry(pr, di), "address overflow rejected");
    di.ibuf = addr + 128;
    di.count = -1;
    expect_geometry(!record_geometry(pr, di), "negative count rejected");
    di.count = 6;
    di.itype = 255;
    expect_geometry(!record_geometry(pr, di), "unknown index type rejected");

    di.itype = NVN_INDEX_TYPE_UNSIGNED_SHORT;
    vs->rf.nb = 1;
    vs->rf.b[0].kind = NVN_RB_CBUF;
    vs->rf.b[0].reg = MV_VIEW_REG;
    S.ubo[0][MV_VIEW_REG] = (p_bind_buf){ .addr = addr + 2048, .size = MV_VP_OFF + 64 };
    const float clips[2] = { 10000, 10 };
    memcpy(bytes + 2048 + 0x250, clips, sizeof clips);
    d = record_geometry(pr, di);
    int c = g_mv.cur;
    expect_geometry(d && g_mv.has_vp[c] && !g_mv.nearf[c] && !g_mv.farf[c], "short camera block keeps velocity only");
    S.ubo[0][MV_VIEW_REG].size = 0x258;
    d = record_geometry(pr, di);
    c = g_mv.cur;
    expect_geometry(d && g_mv.nearf[c] == 10 && g_mv.farf[c] == 10000, "complete camera block reads both planes");
    mtl_pool_del(pool);
    free(pool);
    printf("Ray geometry, %d checks, %d failed\n", checks, failed);
    return failed != 0;
}

int main(void) {
    @autoreleasepool {
        if (!MTLCreateSystemDefaultDevice()) return 77;
        return geometry_cases();
    }
}
