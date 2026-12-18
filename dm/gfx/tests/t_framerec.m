// Exercise the production capture path with deliberately reordered synthetic GPU feedback.
#include <assert.h>
#include <errno.h>
#include <unistd.h>

// Deliver an interrupt and then several short writes, or stop making progress.
static int inject, calls;
static ssize_t scripted_write(int fd, const void *p, size_t bytes, off_t offset) {
    if (!inject) return pwrite(fd, p, bytes, offset);
    if (++calls == 1) { errno = EINTR; return -1; }
    if (inject == 2) return 0;
    return pwrite(fd, p, bytes > 3 ? 3 : bytes, offset);
}
#define pwrite scripted_write
#include "../nvn/nvn_mtl.m"
#undef pwrite

static void short_writes(void) {
    FILE *file = tmpfile();
    assert(file);
    int fd = fileno(file);
    inject = 1;
    assert(fr_write(fd, "abcdefgh", 8, 7) && calls == 4);
    char back[8];
    assert(pread(fd, back, sizeof back, 7) == 8 && !memcmp(back, "abcdefgh", 8));
    inject = 2;
    assert(!fr_write(fd, "x", 1, 0) && calls == 5);
    inject = 0;
    fclose(file);
}

void *front_metal_layer(void) { return NULL; }
module_t *module_of(const void *p) { (void)p; return NULL; }
module_t g_mod[MAX_MOD];
int g_nmod;
void svc_thread_dump(void) {}
uint64_t now_ns(void) { return bp_now(); }

int main(int argc, char **argv) {
    @autoreleasepool {
        const char *mode = argc == 2 ? argv[1] : "late";
        int gpu_error = !strcmp(mode, "gpu");
        int io_error = !strcmp(mode, "io");
        int drop = !strcmp(mode, "drop");
        int first = !strcmp(mode, "early");
        short_writes();
        char tmp[] = "/tmp/dm-fr-XXXXXX";
        assert(mkdtemp(tmp));
        char spec[256], raw[256], index[256];
        snprintf(spec, sizeof spec, "0:60:%s/rec", tmp);
        snprintf(raw, sizeof raw, "%s/rec.raw", tmp);
        snprintf(index, sizeof index, "%s/rec.tsv", tmp);
        setenv("DM_FRAME_REC", spec, 1);
        mtl_init();
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:64 height:2 mipmapped:NO];
        id<MTLTexture> tex = [g_dev newTextureWithDescriptor:td];
        CBUF cb = [g_dev newCommandBuffer];
        [cb beginCommandBufferWithAllocator:g_present_alloc4[0]];
        int a = fr_encode(cb, tex, 10, 1, 0, 0.1);
        int b = fr_encode(cb, tex, 11, 2, 1, 0.2);
        assert(a >= 0 && b >= 0 && a != b);
        [cb endCommandBuffer];
        // No submission. Supply the bytes and feedback ourselves.
        cb = nil;
        memset(g_fr.buf[a].contents, 11, 512);
        memset(g_fr.buf[b].contents, 22, 512);
        if (io_error) {
            int ro = open(raw, O_RDONLY);
            assert(ro >= 0 && dup2(ro, g_fr.raw) == g_fr.raw);
            close(ro);
        }
        if (drop) g_fr.dropped++;
        fr_done(b, !gpu_error);
        if (first) fr_done(a, 1);
        dispatch_sync(g_fr.q, ^{});
        int premature = access(index, F_OK) == 0;
        g_fr.t0 -= 61;
        assert(fr_encode(nil, tex, 12, 2, 0, 0.3) == -1);
        dispatch_sync(g_fr.q, ^{});
        if (!first) {
            premature |= access(index, F_OK) == 0;
            fr_done(a, 1);
        }
        dispatch_sync(g_fr.q, ^{});
        NSData *data = [NSData dataWithContentsOfFile:@(raw)];
        const unsigned char *bytes = data.bytes;
        int ok = !premature && !g_fr.pending && !g_fr.buf[a] && !g_fr.buf[b] && access(g_fr.part, F_OK);
        if (gpu_error || io_error || drop) {
            ok = ok && access(index, F_OK) && (drop || g_fr.failed);
        } else {
            NSString *tsv = [NSString stringWithContentsOfFile:@(index) encoding:NSUTF8StringEncoding error:nil];
            ok = ok && [tsv hasSuffix:@"0\t10\t1\treal\t0.100000\n1\t11\t2\tgen\t0.200000\n"] &&
                 data.length == 1024 && bytes[0] == 11 && bytes[511] == 11 && bytes[512] == 22 && bytes[1023] == 22;
        }
        printf("frame recorder %s: premature %d, bytes %zu, %s\n", mode, premature, (size_t)data.length, ok ? "OK" : "FAILED");
        unlink(raw); unlink(index); rmdir(tmp);
        return !ok;
    }
}
