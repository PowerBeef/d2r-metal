// 宿主生命周期：优雅退出（SIGTERM；iOS 由 App 终止回调调 dm_host_shutdown）。
// 停后台线程（启动块预取）、暂停音频、图形挂起（等在途 NVN 调用结束并清空 GPU 工作），再 _exit(0)；1.5 秒兜底直接 _exit(0)。
// 缺省动作同样约 0.08 秒退出（退出码 143）；本函数的价值是有序停后台线程、退出码 0、给 iOS 生命周期回调一个入口。
// Host lifecycle: graceful exit (SIGTERM; on iOS the App termination callback calls dm_host_shutdown).
// Stop background threads (boot block prefetch), pause audio, suspend graphics (wait for in-flight NVN calls to end and drain GPU work), then _exit(0); a 1.5 s fallback goes straight to _exit(0).
// The default action also exits in about 0.08 s (exit code 143); the value of this function is stopping background threads in order, exit code 0, and giving the iOS lifecycle callback an entry.
// Also the note a quit after a lost GPU leaves for the next launch (dm_gpulost_note_write / _take).
#include "hle.h"
#include <dispatch/dispatch.h>
#include <stdatomic.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
void tact_prefetch_stop(void);
void granny_prof_dump(void);
void hlecount_flush(void);
void dm_host_shutdown(const char *why) {
    static _Atomic int once; if (atomic_exchange(&once, 1)) return;
    uint64_t t0 = now_ns(); LOG("收到 %s：优雅退出", why);
    DM_EV("shutdown", "why:s", why);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 1500 * NSEC_PER_MSEC), dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^{
        LOG("【红】优雅退出 1.5 秒未完成，直接退出");
        { void dm_probe_summary(const char *why); dm_probe_summary("shutdown_timeout"); }   // a stuck shutdown still reports its probes
        _exit(0); });
    tact_prefetch_stop();
    granny_prof_dump();
    hlecount_flush();                               // DM_HLECOUNT：_exit 不走 atexit，这里写一份 | DM_HLECOUNT: _exit does not run atexit, write a copy here
    dm_audio_suspend(1);
    dm_audio_capture_finish();  // _exit skips buffered I/O cleanup.
    dm_gfx_suspend(1);
    LOG("优雅退出完成（%.3f 秒）", (now_ns() - t0) / 1e9);
    { void dm_probe_summary(const char *why); dm_probe_summary("shutdown"); }
    DM_EV("exit", "why:s code:d", "shutdown", 0);
    _exit(0);
}
// The note a quit after the GPU was taken as lost leaves for the next launch (front.h front_gpu_lost): gpu_lost.txt beside the settings files
// (dm_custom_path), one line "saved <n>": 1 = the game saved first, 0 = it could not, 2 = no game was running. Taking it removes it
int dm_custom_path(const char *name, char *p, size_t n);
int dm_gpulost_note_write(int saved) {
    char p[1100]; if (!dm_custom_path("gpu_lost.txt", p, sizeof p)) return 0;
    FILE *f = fopen(p, "w"); if (!f) return 0;
    fprintf(f, "saved %d\n", saved); fclose(f); return 1;
}
int dm_gpulost_note_take(int *saved) {
    char p[1100]; if (!dm_custom_path("gpu_lost.txt", p, sizeof p)) return 0;
    FILE *f = fopen(p, "r"); if (!f) return 0;
    int s = 0; if (fscanf(f, "saved %d", &s) != 1) s = 0;
    fclose(f); unlink(p); if (saved) *saved = s; return 1;
}
void dm_term_install(void) {
    signal(SIGTERM, SIG_IGN);                       // 不走缺省动作：交给 GCD 信号源在普通线程上收尾 | do not take the default action: hand over to the GCD signal source to wrap up on an ordinary thread
    static dispatch_source_t src;
    src = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, SIGTERM, 0, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0));
    dispatch_source_set_event_handler(src, ^{ dm_host_shutdown("SIGTERM"); });
    dispatch_resume(src);
}
