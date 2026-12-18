// Capture real and generated presents for motion_scan.py. DM_FRAME_REC=first:seconds:prefix[:x,y,w,h].
// Only the present thread accepts frames. GPU feedback can arrive on any thread in any order.
// The serial writer owns pending, sealed, failed and the files after initialization.
enum { FR_POOL = 16 };
static struct {
    int on, over, has_rect;
    double first, secs, t0;
    char prefix[1024], index[1100], part[1100];
    NSUInteger x, y, w, h, row;
    MTLPixelFormat format;
    __strong id<MTLBuffer> buf[FR_POOL];
    _Atomic int busy[FR_POOL];
    off_t offset[FR_POOL];
    uint64_t n, dropped;
    __strong dispatch_queue_t q;
    int raw, pending, sealed, failed;
    FILE *idx;
} g_fr;

static void fr_parse(void) {
    static int done;
    if (done) return;
    done = 1;
    const char *e = getenv("DM_FRAME_REC");
    if (!e) return;
    char *q;
    g_fr.first = strtod(e, &q);
    if (*q != ':' || !isfinite(g_fr.first) || g_fr.first < 0) return;
    g_fr.secs = strtod(q + 1, &q);
    if (*q != ':' || !isfinite(g_fr.secs) || g_fr.secs <= 0) return;
    if (strlcpy(g_fr.prefix, q + 1, sizeof g_fr.prefix) >= sizeof g_fr.prefix) return;
    char *c = strrchr(g_fr.prefix, ':');
    if (c) {
        int x, y, w, h;
        char extra;
        if (sscanf(c + 1, "%d,%d,%d,%d%c", &x, &y, &w, &h, &extra) != 4 ||
            x < 0 || y < 0 || w <= 0 || h <= 0) return;
        *c = 0;
        g_fr.x = x; g_fr.y = y; g_fr.w = w; g_fr.h = h; g_fr.has_rect = 1;
    }
    g_fr.on = g_fr.prefix[0] != 0;
}

static int fr_open(void) {
    char raw[1100];
    snprintf(raw, sizeof raw, "%s.raw", g_fr.prefix);
    snprintf(g_fr.index, sizeof g_fr.index, "%s.tsv", g_fr.prefix);
    snprintf(g_fr.part, sizeof g_fr.part, "%s.tsv.XXXXXX", g_fr.prefix);
    int fd = mkstemp(g_fr.part);
    if (fd < 0) return 0;
    g_fr.idx = fdopen(fd, "w");
    if (!g_fr.idx) { close(fd); unlink(g_fr.part); return 0; }
    // Invalidate an old index before replacing the payload. A partial raw file cannot be judged.
    if (unlink(g_fr.index) && errno != ENOENT) goto fail;
    g_fr.raw = open(raw, O_CREAT | O_WRONLY | O_TRUNC | O_NOFOLLOW, 0600);
    if (g_fr.raw < 0) goto fail;
    fcntl(g_fr.raw, F_NOCACHE, 1);
    if (fprintf(g_fr.idx, "# w %lu h %lu format %lu\nindex\tticket\tframe\tkind\ttarget_s\n",
                (unsigned long)g_fr.w, (unsigned long)g_fr.h, (unsigned long)g_fr.format) < 0) {
        close(g_fr.raw);
        goto fail;
    }
    g_fr.q = dispatch_queue_create("dm.framerec", DISPATCH_QUEUE_SERIAL);
    return 1;
fail:
    fclose(g_fr.idx);
    unlink(g_fr.part);
    return 0;
}

static int fr_write(int fd, const void *data, size_t bytes, off_t offset) {
    const uint8_t *p = data;
    while (bytes) {
        ssize_t n = pwrite(fd, p, bytes, offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return 0;
        offset += n;
        p += n;
        bytes -= (size_t)n;
    }
    return 1;
}

// Called only on the writer. The index is the completion marker, including for out-of-order sparse writes.
static void fr_finish(void) {
    if (!g_fr.sealed || g_fr.pending) return;
    int ok = !g_fr.failed && g_fr.n && !g_fr.dropped && !ferror(g_fr.idx);
    if (close(g_fr.raw)) ok = 0;
    if (fclose(g_fr.idx)) ok = 0;
    if (ok && rename(g_fr.part, g_fr.index)) ok = 0;
    if (!ok) {
        unlink(g_fr.part);
        MLOG("【红】frame recorder: incomplete capture, index withheld");
    }
    for (int i = 0; i < FR_POOL; i++) {
        res_remove(g_fr.buf[i]);
        g_fr.buf[i] = nil;
    }
    res_commit();
    MLOG("frame recorder: %llu frames, %llu dropped", (unsigned long long)g_fr.n, (unsigned long long)g_fr.dropped);
    DM_EV("frame_rec", "frames:u dropped:u complete:d", (unsigned long long)g_fr.n,
          (unsigned long long)g_fr.dropped, ok);
}

static int fr_stop(void) {
    g_fr.over = 1;
    if (g_fr.q) dispatch_async(g_fr.q, ^{ g_fr.sealed = 1; fr_finish(); });
    else MLOG("【红】frame recorder: no frames recorded");
    return -1;
}

static int fr_encode(CBUF cb, id<MTLTexture> src, uint64_t ticket, uint64_t frame, int gen, double target_ts) {
    fr_parse();
    if (!g_fr.on || g_fr.over) return -1;
    double now = CACurrentMediaTime();
    if (!g_fr.t0) g_fr.t0 = now;
    double at = now - g_fr.t0;
    if (at < g_fr.first) return -1;
    if (at >= g_fr.first + g_fr.secs) return fr_stop();
    if (!g_fr.q) {
        if (!g_fr.has_rect) { g_fr.w = src.width; g_fr.h = src.height; }
        g_fr.row = g_fr.w * 4;
        g_fr.format = src.pixelFormat;
    }
    if (!src || src.textureType != MTLTextureType2D || src.pixelFormat != g_fr.format ||
        (g_fr.format != MTLPixelFormatRGBA8Unorm && g_fr.format != MTLPixelFormatRGBA8Unorm_sRGB &&
         g_fr.format != MTLPixelFormatBGRA8Unorm && g_fr.format != MTLPixelFormatBGRA8Unorm_sRGB) ||
        !g_fr.w || !g_fr.h || g_fr.x + g_fr.w > src.width || g_fr.y + g_fr.h > src.height) {
        g_fr.dropped++;
        return fr_stop();
    }
    size_t bytes = g_fr.row * g_fr.h;
    if (!g_fr.q) {
        if (!fr_open()) return fr_stop();
        for (int i = 0; i < FR_POOL; i++) {
            g_fr.buf[i] = [g_dev newBufferWithLength:bytes options:MTLResourceStorageModeShared];
            if (!g_fr.buf[i]) return fr_stop();
            res_add(g_fr.buf[i]);
        }
        res_commit();
        DM_EV("frame_rec_start", "media_s:f", CACurrentMediaTime());
    }
    if (g_fr.n >= (uint64_t)INT64_MAX / bytes) { g_fr.dropped++; return fr_stop(); }
    int i = -1;
    for (int k = 0; k < FR_POOL; k++) {
        int z = 0;
        if (atomic_compare_exchange_strong(&g_fr.busy[k], &z, 1)) { i = k; break; }
    }
    if (i < 0) { g_fr.dropped++; return -1; }
    CENC e = [cb computeCommandEncoder];
    if (!e) { atomic_store(&g_fr.busy[i], 0); g_fr.dropped++; return fr_stop(); }
    [e barrierAfterQueueStages:MTLStageAll beforeStages:MTLStageAll visibilityOptions:MTL4VisibilityOptionDevice];
    enc_b_copy_texture_buffer(e, src, 0, 0, MTLOriginMake(g_fr.x, g_fr.y, 0), MTLSizeMake(g_fr.w, g_fr.h, 1), g_fr.buf[i], 0, g_fr.row, bytes);
    m4_end(e);
    uint64_t n = g_fr.n++;
    g_fr.offset[i] = (off_t)(n * bytes);
    // Enqueued before commit, hence before this slot's feedback and before the seal.
    dispatch_async(g_fr.q, ^{
        g_fr.pending++;
        if (fprintf(g_fr.idx, "%llu\t%llu\t%llu\t%s\t%.6f\n", (unsigned long long)n,
                    (unsigned long long)ticket, (unsigned long long)frame, gen ? "gen" : "real", target_ts) < 0)
            g_fr.failed = 1;
    });
    return i;
}

static void fr_done(int i, int gpu_ok) {
    if (i < 0) return;
    dispatch_async(g_fr.q, ^{
        if (!gpu_ok || !fr_write(g_fr.raw, g_fr.buf[i].contents, g_fr.row * g_fr.h, g_fr.offset[i]))
            g_fr.failed = 1;
        atomic_store(&g_fr.busy[i], 0);
        g_fr.pending--;
        fr_finish();
    });
}
