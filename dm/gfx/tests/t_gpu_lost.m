// GPU watchdog (nvn_mtl.m gpu_watch, g_gpu_lost): with work waiting and none finished for DM_GPU_LOST_S seconds, the GPU is taken as lost, every wait
// on it returns and nothing more is sent to it. The stall is the control port's (mtl_test_gpu_stall): submissions vanish, as they did in the driver
// that stopped taking a Mac's submissions on 2026-11-08. Checks: an idle GPU is never taken as lost, a waiting submission is, after the limit and not
// long before; the fence wait returns; the front end is called once; later submissions finish without the GPU; drain and finish return at once
#define NVN_OWN_FRONT_GPU_LOST   // front_gpu_lost below counts the calls
#include "../nvn/nvn_mtl.m"
void *front_metal_layer(void) { return NULL; }
module_t *module_of(const void *p) { (void)p; return NULL; }
module_t g_mod[MAX_MOD]; int g_nmod;
void svc_thread_dump(void) {}
uint64_t now_ns(void) { return bp_now(); }
static _Atomic int g_front_calls;
static _Atomic uint64_t last_sent, last_feedback, first_lost;
static void trace_event(const char *event, const char *sig, ...) {
    va_list args;
    va_start(args, sig);
    if (!strcmp(event, "gpu_submit")) atomic_store(&last_sent, va_arg(args, unsigned long long));
    if (!strcmp(event, "gpu_feedback")) atomic_store(&last_feedback, va_arg(args, unsigned long long));
    if (!strcmp(event, "gpu_lost")) {
        (void)va_arg(args, double);
        (void)va_arg(args, unsigned long long);
        (void)va_arg(args, unsigned long long);
        atomic_store(&first_lost, va_arg(args, unsigned long long));
    }
    va_end(args);
}
void front_gpu_lost(void) { atomic_fetch_add(&g_front_calls, 1); }
static int fail, count;
#define EXPECT(name, want, got) do { long long w_ = (long long)(want), g_ = (long long)(got); count++; printf("%s: want %lld, got %lld %s\n", name, w_, g_, w_ == g_ ? "✓" : "✗"); fail += w_ != g_; } while (0)
static uint64_t submit_empty(void) {   // an empty submission, the way nvn_replay.m runs one; not waited for
    static const op_hdr end = {OP_END, 8}; uint64_t eh = (uint64_t)(uintptr_t)&end;
    mtl_sub_begin(); mtl_sub_index(&eh, 1); mtl_exec_rest(NULL, 0); mtl_exec((const uint8_t *)&end); mtl_exec_rest(NULL, 0);
    return mtl_sub_commit();
}
static double secs(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1e9; }

// Simulate a driver which waits for a retirement callback before returning.
// Taking the residency mutex across commit would deadlock this test.
@interface TestSubmitQueue : NSObject
@property(nonatomic, strong) id<MTLBuffer> retiring, arriving;
@end
@implementation TestSubmitQueue
- (void)commit:(const id<MTL4CommandBuffer> *)buffers count:(NSUInteger)bufferCount options:(MTL4CommitOptions *)options {
    (void)buffers; (void)bufferCount; (void)options;
    dispatch_sync(g_feedback_q, ^{
        res_remove(self.retiring);
        res_add(self.arriving);
        res_commit();
    });
    EXPECT("old allocation stays visible while the validator reads", 1, [g_res containsAllocation:self.retiring]);
    EXPECT("new allocation is staged until the validator returns", 0, [g_res containsAllocation:self.arriving]);
}
@end

static void test_validation_commit(void) {
    TestSubmitQueue *test = [TestSubmitQueue new];
    test.retiring = [g_dev newBufferWithLength:4096 options:MTLResourceStorageModeShared];
    test.arriving = [g_dev newBufferWithLength:4096 options:MTLResourceStorageModeShared];
    res_add(test.retiring);
    res_commit();
    int saved = g_validate_residency;
    g_validate_residency = 1;
    queue_submit((id<MTL4CommandQueue>)test, nil, nil);
    g_validate_residency = saved;
    EXPECT("old allocation removed after commit", 0, [g_res containsAllocation:test.retiring]);
    EXPECT("new allocation present after commit", 1, [g_res containsAllocation:test.arriving]);
    EXPECT("no queued edits after commit", 1, g_res_edits == nil && !g_res_dirty);
    res_remove(test.arriving);
    res_commit();
}
int main(void) {
    @autoreleasepool {
        setenv("DM_GPU_LOST_S", "1", 1);
        setenv("DM_SCENE_TRACE", "1", 1);
        g_dm_event_fn = trace_event;
        mtl_init();
        test_validation_commit();
        uint64_t f = submit_empty();
        EXPECT("a normal submission finishes", 1, mtl_wait(f, 5000000000ull));
        EXPECT("real feedback identifies the completed fence", f, atomic_load(&last_feedback));
        usleep(1600 * 1000);   // idle past the limit: nothing waits, so nothing is lost
        EXPECT("an idle GPU is not taken as lost", 0, mtl_gpu_lost());
        mtl_test_gpu_stall();
        double t0 = secs(); uint64_t s = submit_empty();
        EXPECT("the vanished submission has not finished", 0, mtl_wait(s, 0));
        EXPECT("the fence wait returns once the GPU is lost", 1, mtl_wait(s, 10000000000ull));
        double dt = secs() - t0;
        printf("taken as lost after %.2f s (limit 1 s, polled every 0.25 s)\n", dt);
        EXPECT("not before the limit", 1, dt >= 0.95);
        EXPECT("not long after it", 1, dt < 2.0);
        EXPECT("the GPU counts as lost", 1, mtl_gpu_lost());
        usleep(100 * 1000);
        EXPECT("the front end was told once", 1, atomic_load(&g_front_calls));
        EXPECT("the watchdog identifies the first missing fence", s, atomic_load(&first_lost));
        uint64_t s2 = submit_empty();
        EXPECT("a later submission finishes without the GPU", 1, mtl_wait(s2, 2000000000ull));
        for (int i = 0; i < 200; i++) { pthread_mutex_lock(&g_mu); uint64_t d = g_done; pthread_mutex_unlock(&g_mu); if (d >= s2) break; usleep(10 * 1000); }
        pthread_mutex_lock(&g_mu); uint64_t d = g_done; pthread_mutex_unlock(&g_mu);
        EXPECT("its feedback ran (the fence counts as done)", 1, d >= s2);
        EXPECT("teardown does not issue a traced submission", s, atomic_load(&last_sent));
        EXPECT("teardown never reports GPU success for skipped work", f, atomic_load(&last_feedback));
        t0 = secs(); mtl_drain(); mtl_finish();
        EXPECT("drain and finish return at once", 1, secs() - t0 < 0.5);
        usleep(600 * 1000);
        EXPECT("the front end is told only once", 1, atomic_load(&g_front_calls));
    }
    printf("%s %d/%d\n", fail ? "FAIL" : "OK", count - fail, count);
    return fail != 0;
}
