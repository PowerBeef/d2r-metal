// Mac 前端：DM_WINDOW=1 时开窗口（CAMetalLayer，供图形后端出图）+ 键盘 → dm_input；客体改在大栈线程上跑，主线程归 AppKit。
// 不开 DM_WINDOW：客体直接在当前线程跑，行为与无前端时相同（无窗口测试用这个）。
// 键位（任天堂布局）：WASD 左摇杆、方向键十字键、J=A K=B U=X I=Y、Q=L E=R、Z=ZL C=ZR、F=按左摇杆 G=按右摇杆、回车=+ Tab=−。
// Mac front end: with DM_WINDOW=1 open a window (CAMetalLayer, for the graphics backend to present frames) + keyboard → dm_input; the guest runs on a large-stack thread instead and the main thread belongs to AppKit.
// Without DM_WINDOW: the guest runs directly on the current thread, behaving the same as with no front end (windowless tests use this).
// Key map (Nintendo layout): WASD left stick, arrow keys D-pad, J=A K=B U=X I=Y, Q=L E=R, Z=ZL C=ZR, F=press left stick G=press right stick, Return=+ Tab=−.
#import <Cocoa/Cocoa.h>
#include <sys/sysctl.h>
#import <QuartzCore/QuartzCore.h>
#import <Metal/Metal.h>
#import <MetalFX/MetalFX.h>
#import <ImageIO/ImageIO.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/graphics/IOGraphicsTypes.h>
#include "dm.h"
#include "dm_input.h"
#include "dm_uiscreen.h"
#include "dm_scrub.h"
#include <pwd.h>
#ifndef APP_NAME
#define APP_NAME "D2R Mobile"   // as app_mac.m: name of the log directory
#endif
void mtl_set_ui_rect_fn(void (*fn)(double *y, double *h));
static void ui_rect_frac(double *fy, double *fh) { int x, y, w, h, rw = 0, rh = 0; dm_ui_rect(&x, &y, &w, &h); if (dm_screen_real(&rw, &rh) && rh > 0) { *fy = (double)y / rh; *fh = (double)h / rh; } }   // 同 front_ios.m：界面矩形的纵向位置与高（占画面高的比例） | Same as front_ios.m: vertical position and height of the UI rectangle (as fractions of the frame height)
__attribute__((constructor)) static void ui_shift_reg(void) { mtl_set_ui_rect_fn(ui_rect_frac); }   // 不开窗口的跑法（截图 / 闸门）也要生效，所以不放在建图层那里 | Must also take effect when running without a window (screenshots / gate checks), so it is not placed where the layer is created
#include "front.h"
#include "hle.h"
#include "dm_ctl.h"
#include "dm_kbm.h"
#include "dm_picrec.h"
#include "dm_screen_mac.h"
#include "dm_geom.h"
#include "../ios/Sources/dm_vkbd_ui.h"
#include "../ios/Sources/dm_vkbd.h"
#include <signal.h>
#include <stdatomic.h>

void dm_touch_host_live_enable(void); void dm_touch_host_live(int op, float nx, float ny);   // touch_mac.c
static int g_live;   // App 形态（或 DM_TOUCH_LIVE=1）：鼠标进我们的触屏状态机；否则照旧当原版触摸屏的一个触点 | App form (or DM_TOUCH_LIVE=1): the mouse goes into our touch state machine; otherwise it stays a single touch point of the original touch screen as before
static CAMetalLayer *g_layer;
static NSWindow *g_win;
static NSView *g_view;
// Background test runs (DM_TEST_BGRUN=1 with a window; the test harness sets it for windowed cli / mac-app runs): the window can never become key and never
// asks for activation; it sits outside every screen at the size it would have on screen, and full screen, minimize, sheets and the test cover are emulated
// through the same handler bodies AppKit would trigger. The game sees the same geometry, focus sequence and presents as in front, while the run takes
// no focus and switches no Space. Unset = the product; 0 = a front test run (the product's behaviour)
static int g_bg = -1;
static int bgrun(void) {
    if (g_bg < 0) { if (!getenv("DM_WINDOW")) return 0; const char *e = getenv("DM_TEST_BGRUN"); g_bg = e && !strcmp(e, "1"); }
    return g_bg;
}
static int g_emul_full, g_mini_emul;   // background runs: emulated full screen / minimize
static int win_full(void) { return (g_win.styleMask & NSWindowStyleMaskFullScreen) || g_emul_full; }
static int win_mini(void) { return g_win.miniaturized || g_mini_emul; }
// Size and place the game on the same display. Only the player app remembers a move to another screen.
// Treat a display ID as a local hint. A disconnected monitor falls back to the current main screen.
static int use_display_hint(void) {
    return getenv("DM_APP") && !getenv("DM_APP_SUPPORT") && !getenv("DM_TEST_BGRUN") && !getenv("DM_GAME_RES");
}
static NSScreen *preferred_screen(void) {
    if (use_display_hint()) {
        CGDirectDisplayID wanted = (CGDirectDisplayID)[NSUserDefaults.standardUserDefaults integerForKey:@"DMGameDisplay"];
        if (wanted) for (NSScreen *s in NSScreen.screens) if (s.CGDirectDisplayID == wanted) return s;
    }
    return nil;
}
static NSScreen *dm_screen(void) {
    if (bgrun()) return NSScreen.screens.firstObject;
    return g_win.screen ?: preferred_screen() ?: NSScreen.mainScreen ?: NSScreen.screens.firstObject;
}
// DM_TEST_SCREEN_PX=<w>x<h>[+<notch>] (tests): the main screen's backing store counts as w x h pixels, so another Mac's screen (a 13-inch Air's 2940x1912,
// a 4K display) can be tried on this one; <notch> = the pixel rows the camera housing takes at the top, which full-screen content leaves out. Read once;
// returns 0 when unset, and logs a red line and returns 0 when malformed. It stands in for the launch screen (scr_launch): the picture's shape, Native
// and Recommended follow it, while the window, real or emulated full screen, keeps the real screen (dm_screen), so the present fits that picture into
// this screen's drawable
static int test_screen_px(unsigned *w, unsigned *h, unsigned *notch) {
    static unsigned tw, th, tn; static int ok; static dispatch_once_t once;
    dispatch_once(&once, ^{
        const char *e = getenv("DM_TEST_SCREEN_PX"); if (!e || !*e) return;
        unsigned a = 0, b = 0, c = 0; int n = sscanf(e, "%ux%u+%u", &a, &b, &c);
        if (n >= 2 && a && b > (n == 3 ? c : 0)) { tw = a; th = b; tn = n == 3 ? c : 0; ok = 1; LOG("DM_TEST_SCREEN_PX: the main screen counts as %ux%u px, %u px tall below the notch", tw, th, th - tn); }
        else LOG("【红】DM_TEST_SCREEN_PX=%s is not <w>x<h>[+<notch>] in pixels: ignored", e);
    });
    if (ok) { if (w) *w = tw; if (h) *h = th; if (notch) *notch = tn; }
    return ok;
}
// A screen in pixels: the width, the full-screen content height below the notch (the safe area's top inset left out) and the whole height
typedef struct { double w, hc, h; } scr_px;
static scr_px scr_real(NSScreen *sc) {
    if (!sc) return (scr_px){ 1600, 900, 900 };
    CGFloat k = sc.backingScaleFactor > 0 ? sc.backingScaleFactor : 2;
    return (scr_px){ sc.frame.size.width * k, (sc.frame.size.height - sc.safeAreaInsets.top) * k, sc.frame.size.height * k };
}
// The launch screen (dm_screen: the main screen, or the pinned first screen in a background run), read at the first call and kept for the whole launch:
// the picture's shape (full_setup), Native (native_w) and Recommended (mac_rec) all come from it, since the game resolution is set once. NSScreen.mainScreen
// follows the key window, so reading it again later could drift. front_run makes the first call before it builds the window (mac_rec may come earlier, on
// the same main thread, at launch). Test switches: DM_TEST_SCREEN_PX gives its pixels; DM_TEST_SCREEN_ASPECT=<w>x<h> keeps the real width and gives
// the screen that shape (scenario.py --aspect 16x10)
static int g_scr_test;   // 1 = a test switch stands in for the launch screen
static scr_px scr_launch(void) {
    static scr_px s; static dispatch_once_t once;
    dispatch_once(&once, ^{
        unsigned w, h, n, tw, th; const char *e = getenv("DM_TEST_SCREEN_ASPECT");
        if (test_screen_px(&w, &h, &n)) { s = (scr_px){ w, h - n, h }; g_scr_test = 1; return; }
        s = scr_real(dm_screen());
        if (e && sscanf(e, "%ux%u", &tw, &th) == 2 && tw && th) { s.hc = s.h = s.w * th / tw; g_scr_test = 1; }
    });
    return s;
}
// The launch screen's backing-store width and whole height in pixels (Recommended's inputs, mac_rec)
static double main_px(void) { return scr_launch().w; }
static double main_px_h(void) { return scr_launch().h; }
// True full screen (the Mac App on a main screen narrower than 16:9: a 16:10 MacBook, which would otherwise show bars above and below in full screen):
// the iPad's approach (front_ios.m, dm_uiscreen.c). At launch the game resolution takes the launch screen's shape (scr_launch: its full-screen content
// area, below the notch); in a run the 3D fills the screen and the interface is a 16:9 band along the bottom, while the front-end pages and the
// loading screen are drawn by the game at 16:9 with bars. The window keeps that shape too, so windowed and full screen are both filled. A screen
// narrower than 4:3 gets a 4:3 picture with bars (dm_scr_picture: no taller shape has run, and a tall picture at high resolution overflows GPU heap 0).
// A wider screen (21:9) gets true full screen too: the game fills it and lays its interface out across it, while the front-end pages and the
// loading screen are drawn at most 2.17:1 with side bars (dm_front_res: the main menu's backdrop is painted no wider); wider than 2.4:1 (32:9)
// the picture stays 2.4:1 with bars. A 16:9 screen: 16:9 throughout. The shape is set once (the game resolution is only set at launch):
// moving the window to another screen does not change it before the next launch. Test switches: DM_TEST_SCREEN_PX and DM_TEST_SCREEN_ASPECT stand
// in for the launch screen (scr_launch)
static double g_aspect = 16.0 / 9;   // 游戏画面比例（宽 ÷ 高） | aspect ratio of the game picture (width / height)
static int g_full;                    // 1 = 真全屏已开 | 1 = true full screen is on
static void full_setup(void) {
    if (!getenv("DM_APP") || getenv("DM_GAME_RES")) return;
    scr_px sp = scr_launch(); double w = sp.w, h = sp.hc;
    dm_scr_pic p = dm_scr_picture(w, h);
    if (!p.full) { LOG("picture: main screen %.0fx%.0f px is 16:9 -> 16:9 throughout", w, h); return; }
    g_aspect = p.aspect; g_full = 1; dm_uiscreen_enable(DM_UISCREEN_BOTTOM);
    int wide = g_aspect > 16.0 / 9;
    LOG("picture: main screen content %.0fx%.0f px (aspect %.3f)%s -> true full screen at %.3f, %s", w, h, w / h,
        !p.clamped ? "" : wide ? ", wider than 2.4:1: the picture stays 2.4:1 with side bars" : ", narrower than 4:3: the picture stays 4:3 (the GPU heap 0 range)", g_aspect,
        wide ? "the interface across the screen, front-end pages at most 2.17:1 with side bars" : "interface along the bottom, front-end pages 16:9 with bars");
}
// 出图分辨率（主机模式的游戏出图宽，高按画面比例）：原版 1600。App 里按选项页「显示 → 分辨率」那一档（dm_video.c 的 res：1600 / 1920 / 2560），
// 只在启动时定（游戏分辨率启动后不变）；换屏、拉窗口后由出图（MetalFX / 双线性）跟着视口缩放。DM_GAME_RES（直接给分辨率，对拍用）在时不理它
// Output resolution (the docked game output width; height from the picture's aspect ratio): 1600 originally. In the App it follows the options page "Display → Resolution" tier (res in dm_video.c: 1600 / 1920 / 2560),
// set only at launch (the game resolution does not change after launch); after a screen change or window resize the present (MetalFX / bilinear) scales to the viewport. Ignored with DM_GAME_RES (which gives the resolution directly, for comparisons)
// The fourth tier "Native" (res=3) = the width of the picture on the main screen in pixels, even, 1600-3840 (dm_scr_native_w: a 21:9 screen's own
// width; within DM_SCR_MAX_PX, the GPU heap's room): the interface and text are drawn at the screen's own resolution, and
// "3D Resolution" lowers the 3D on its own (s3d in dm_video.c)
static const int k_render_w[3] = { 1600, 1920, 2560 };
static int g_render_w = 1600, g_render_tier = -1;   // 这次启动用的那一档（-1 = 没按设置定） | the tier used for this launch (-1 = not set from the settings)
int dm_video_get(const char *key);
void dm_video_fullscreen_note(int on);
static void panel_px(int *w, int *h);
static int native_w(void) { scr_px sp = scr_launch(); return dm_scr_native_w(sp.w, sp.hc, dm_scr_picture(sp.w, sp.hc).aspect); }   // from the launch screen, whether or not true full screen is on
// The in-game picture at Native (Recommended's input, mac_rec): its width, height and aspect, from the launch screen as full_setup and native_w see it
// (below the notch, in the picture's shape: 3024 x 1890 on a 14-inch MacBook Pro, not the whole 3024 x 1964 backing store), whether or not true full
// screen is on yet, so it is right whenever dm_video.c loads
static void native_picture(scr_px sp, int *w, int *h, double *aspect) {
    dm_scr_pic p = dm_scr_picture(sp.w, sp.hc);
    *w = dm_scr_native_w(sp.w, sp.hc, p.aspect); *h = (int)(dm_scr_game_res(*w, p.aspect, p.full, 1) >> 32); *aspect = p.aspect;
}
static void render_setup(void) {
    if (!getenv("DM_APP") || getenv("DM_GAME_RES")) return;
    int t = dm_video_get("res"); if (t < 0 || t > 3) t = 0;
    g_render_tier = t; g_render_w = t == 3 ? native_w() : k_render_w[t];
    // The backing store is what Native renders; in a scaled display mode (a MacBook Air at its default "looks like") macOS resamples it to an output
    // with fewer pixels. Backing store, output and panel are logged so a shared log shows which mode the player runs (COL-3: whether Native should
    // follow the output waits for a display in a scaled mode)
    // The output mode is what macOS sends to the display; a display can scale that to a panel of another size on its own (a 4K monitor fed 2560x1440)
    scr_px sp = scr_launch(); int pw, ph, ow = 0, oh = 0; panel_px(&pw, &ph);
    { NSScreen *sc = dm_screen(); CGDisplayModeRef m = sc ? CGDisplayCopyDisplayMode([sc.deviceDescription[@"NSScreenNumber"] unsignedIntValue]) : NULL;
      if (m) { ow = (int)CGDisplayModeGetPixelWidth(m); oh = (int)CGDisplayModeGetPixelHeight(m); CGDisplayModeRelease(m); } }
    LOG("picture: main screen %.0fx%.0f px (backing store; %.0f below the notch)%s, output %dx%d px%s, panel %dx%d px%s; render width %d (Resolution tier %d)", sp.w, sp.h, sp.hc,
        g_scr_test ? " (test screen)" : "", ow, oh, !g_scr_test && ow > 0 && fabs(ow - sp.w) > 1 ? " (scaled display mode: macOS resamples the backing store to the output)" : "",
        pw, ph, pw > 0 && ow > 0 && fabs(pw - ow) > 1 ? " (the display scales the output to its panel)" : "", g_render_w, t);
}
int front_video_running_res(void) { return g_render_tier; }
int mtl_mfx_supported(void);   // nvn_mtl.m: the Metal 4 spatial scaler both renderer paths build
int front_video_mfx_ok(void) { return mtl_mfx_supported(); }
// The GPU's name, which the recommendations below go by ("Apple M6", "Apple M4 Pro", "Apple A18 Pro GPU"); DM_TEST_GPU_NAME stands in for it (tests)
static NSString *gpu_name(void) {
    const char *t = getenv("DM_TEST_GPU_NAME");
    return t && *t ? @(t) : MTLCreateSystemDefaultDevice().name ?: @"";
}
// GPU cores, from the IORegistry (the AGXAccelerator's gpu-core-count; 0 when it is not there); DM_TEST_GPU_CORES stands in for it (tests)
static int gpu_cores(void) {
    const char *t = getenv("DM_TEST_GPU_CORES"); if (t && *t) return atoi(t);
    int n = 0; io_service_t sv = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AGXAccelerator"));
    if (sv) {
        CFTypeRef v = IORegistryEntryCreateCFProperty(sv, CFSTR("gpu-core-count"), kCFAllocatorDefault, 0);
        if (v && CFGetTypeID(v) == CFNumberGetTypeID()) CFNumberGetValue((CFNumberRef)v, kCFNumberIntType, &n);
        if (v) CFRelease(v);
        IOObjectRelease(sv);
    }
    return n;
}
// The main screen's panel in pixels, for the log only: its native mode, else the largest 1x mode (a mode whose pixels equal its points, so HiDPI
// duplicates larger than the panel are skipped); 0 x 0 when unknown. In a scaled mode ("looks like" on a MacBook Air) Native renders the backing
// store, which is larger than the panel
static void panel_px(int *w, int *h) {
    *w = *h = 0; NSScreen *sc = dm_screen(); if (!sc) return;
    CGDirectDisplayID id = [sc.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
    CFArrayRef ms = CGDisplayCopyAllDisplayModes(id, (__bridge CFDictionaryRef)@{ (__bridge NSString *)kCGDisplayShowDuplicateLowResolutionModes: @YES });
    if (!ms) return;
    for (CFIndex i = 0; i < CFArrayGetCount(ms); i++) {
        CGDisplayModeRef m = (CGDisplayModeRef)CFArrayGetValueAtIndex(ms, i);
        int pw = (int)CGDisplayModeGetPixelWidth(m), ph = (int)CGDisplayModeGetPixelHeight(m);
        if (CGDisplayModeGetIOFlags(m) & kDisplayModeNativeFlag) { *w = pw; *h = ph; break; }
        if (pw == (int)CGDisplayModeGetWidth(m) && (long)pw * ph > (long)*w * *h) { *w = pw; *h = ph; }
    }
    CFRelease(ms);
}
// DM_TEST_SCREEN_HZ=<hz> (tests): the screen's refresh rate as Recommended (mac_rec, through launch_hz) counts it; the present still paces by the real display. Read once; 0 = unset (a value that is not a rate logs a red line)
static double test_screen_hz(void) {
    static double hz; static dispatch_once_t once;
    dispatch_once(&once, ^{
        const char *e = getenv("DM_TEST_SCREEN_HZ"); if (!e || !*e) return;
        char *end; double v = strtod(e, &end);
        if (end != e && !*end && v > 0 && v <= 1000) { hz = v; LOG("DM_TEST_SCREEN_HZ: the screen counts as %.2f Hz for Recommended", v); }
        else LOG("【红】DM_TEST_SCREEN_HZ=%s is not a refresh rate in Hz: ignored", e);
    });
    return hz;
}
double mtl_display_refresh(void);   // nvn_mtl.m: the window's screen (screen_note's copy)
double dm_pace_hz(double screen_hz, double floor_hz);   // nvn_mtl.m: the frame rate on a screen of that refresh (nvn_pace.h)
// The launch screen's refresh rate (Hz; 0 = unknown), for Recommended: its display mode's, else the screen's maximum frame rate, as screen_note
// reads the window's screen; DM_TEST_SCREEN_HZ stands in for it
static double launch_hz(void) {
    double t = test_screen_hz(); if (t > 0) return t;
    NSScreen *sc = dm_screen(); if (!sc) return 0;
    CGDisplayModeRef m = CGDisplayCopyDisplayMode([sc.deviceDescription[@"NSScreenNumber"] unsignedIntValue]);
    double hz = m ? CGDisplayModeGetRefreshRate(m) : 0; if (m) CGDisplayModeRelease(m);
    return hz > 0 ? hz : (double)sc.maximumFramesPerSecond;
}
static int test_drawable_px(CGSize *sz);
static int g_mac_rec_id = -1;   // dm_picrec_id of the spec mac_rec worked from (set once, inside its dispatch_once)
// The Recommended picture for this Mac (dm_picrec.c), from its chip (name, generation, GPU cores), the in-game picture at Native (native_picture), where
// the present draws it in full screen (its viewport on the launch screen's full-screen drawable, below the notch: larger than the picture past the Native
// cap, as on a 5K display; DM_TEST_DRAWABLE_PX's canvas stands in for the drawable) and the frame rate on the launch screen (launch_hz, dm_pace_hz: 72 fps
// on a 144 Hz screen); memory, the Mac's model, the panel size, the thermal state and Low Power Mode are only logged. Worked out once per launch: first in main.c cloud_boot_start
// (dm_custom's Frame Drops default, on the main thread, after NSApplication exists), then reused by dm_video.c's load
static int rec_fg(void);
int mtl_mfx_temporal_supported(void);
static dm_mac_spec g_launch_spec;
static void display_spec(dm_mac_spec *s, scr_px sp, double hz) {
    native_picture(sp, &s->out_w, &s->out_h, &s->aspect);
    CGSize ds = CGSizeMake(sp.w, sp.hc); test_drawable_px(&ds);
    double vp[4]; dm_geom_fit(ds.width, ds.height, s->out_w, s->out_h, vp);
    s->drw_w = (int)lround(vp[2]); s->drw_h = (int)lround(vp[3]);
    s->pace_hz = dm_pace_hz(hz, 60);
}
// A MacBook Air or Neo, from the machine's product name ("MacBook Air (13-inch, M2, 2022)"); DM_TEST_PRODUCT stands in for it (tests)
static int mac_fanless(void) {
    char name[128] = ""; const char *t = getenv("DM_TEST_PRODUCT");
    if (t && *t) snprintf(name, sizeof name, "%s", t);
    else { io_registry_entry_t e = IORegistryEntryFromPath(kIOMainPortDefault, "IODeviceTree:/product");
        if (e) { CFTypeRef v = IORegistryEntryCreateCFProperty(e, CFSTR("product-name"), kCFAllocatorDefault, 0);
            if (v && CFGetTypeID(v) == CFDataGetTypeID()) { CFIndex n = CFDataGetLength(v); if (n > 127) n = 127; CFDataGetBytes(v, CFRangeMake(0, n), (UInt8 *)name); name[n] = 0; }
            if (v) CFRelease(v); IOObjectRelease(e); } }
    return strstr(name, "MacBook Air") || strstr(name, "MacBook Neo");
}
static dm_mac_rec mac_rec(void) {
    static dm_mac_rec r; static dispatch_once_t once;
    dispatch_once(&once, ^{
        uint64_t mem = 0; size_t n = sizeof mem; sysctlbyname("hw.memsize", &mem, &n, NULL, 0);
        char model[64] = ""; n = sizeof model; sysctlbyname("hw.model", model, &n, NULL, 0);
        double px = main_px(), ph = main_px_h(), hz = launch_hz();
        NSString *g = gpu_name(); static char gpu[128]; strlcpy(gpu, g.UTF8String ?: "", sizeof gpu);
        dm_mac_spec spec = { .gpu = gpu, .cores = gpu_cores(), .mfx = front_video_mfx_ok(),
                             .fg = rec_fg(), .temporal = mtl_mfx_temporal_supported() };
        display_spec(&spec, scr_launch(), hz);
        int w = spec.out_w, h = spec.out_h;
        { int mtl_rt_supported(void); const char *e = getenv("DM_TEST_RAM_GB"); spec.hw_rt = mtl_rt_supported(); spec.ram_gb = e && *e ? atoi(e) : (int)(mem / 1073741824ull); spec.fanless = mac_fanless(); }
        dm_mac_recommend(&spec, &r); g_mac_rec_id = dm_picrec_id(&spec); g_launch_spec = spec;
        int pw, pnh; panel_px(&pw, &pnh); NSProcessInfo *pi = NSProcessInfo.processInfo;
        static const char *const tiers[] = { "iPhone chip", "base", "Pro", "Max", "Ultra" };
        static const int pct[5] = { 100, 85, 75, 67, 50 };
        static const int fixed_w[3] = { 1600, 1920, 2560 };
        LOG("picture: %s (%s, generation %d), %d GPU cores, %.0f GB, %s, screen %dx%d (backing %.0fx%.0f%s, panel %dx%d), drawn into %dx%d%s, %.2f Hz%s → %.4g fps, "
            "thermal state %ld, Low Power Mode %s; about %.2fx the M6's GPU → Recommended %s %d, 3D %d%%, environment shadows %s, shadows %s, Frame Drops %s, Frame Generation %s, Ray Tracing %s "
            "(%.0f%% of the estimated capacity%s); rec_id %d",
            g.UTF8String, tiers[r.tier + 1], r.gen, spec.cores, mem / 1073741824.0, model, w, h, px, ph, test_screen_px(NULL, NULL, NULL) ? " from DM_TEST_SCREEN_PX" : "",
            pw, pnh, spec.drw_w, spec.drw_h, dm_picrec_enlarges(&spec) ? " (the present enlarges it)" : "", hz, test_screen_hz() > 0 ? " from DM_TEST_SCREEN_HZ" : "", spec.pace_hz,
            (long)pi.thermalState, pi.lowPowerModeEnabled ? "on" : "off", r.speed, r.native ? "Native" : "fixed", r.native ? w : fixed_w[r.tier_res], pct[r.s3d],
            r.envsh ? "on" : "off", r.shq == 2 ? "Ultra" : r.shq ? "High" : "Standard", r.q3d ? "keep" : "lower", r.fg ? "on" : "off", (const char *[]){ "off", "Light", "Standard", "Full" }[r.rt], r.load * 100,
            r.pres > 0 ? ", the present's enlargement included" : "", g_mac_rec_id);
    });
    return r;
}
// Recommended native output and 3D resolution (dm_picrec.c); *res = -1 when a fixed resolution is recommended (mac_rec().tier_res)
static void rec_native(int *res, int *s3d) {
    dm_mac_rec r = mac_rec(); *res = r.native ? 3 : -1; *s3d = r.s3d;
}
// Who gets the real recommendation (dm_picrec_real): the Mac App, and a test copy only with DM_TEST_VIDEO_FIRSTBOOT=1. The CLI host (no DM_APP) and
// test copies keep the original look for every picture key, so automated runs, golden baselines and benchmarks stay as they were
static int real_recommendation(void) { return dm_picrec_real(getenv("DM_APP") != NULL, getenv("DM_APP_SUPPORT") != NULL, getenv("DM_TEST_VIDEO_FIRSTBOOT") != NULL); }
// Recommended values for the first three keys (asked by dm_video.c on first boot, for a key missing from sw_video.txt, an older rec_v or another
// main screen / GPU (rec_id); on the main thread at launch): full screen; Native with the 3D Resolution from dm_picrec.c, or its fixed width when Native is too heavy; MetalFX when it is supported:
// with Native for the 3D upscale pass, with a fixed width when it is smaller than the screen. The older StartFullScreen / RenderScale /
// MetalFXUpscale preferences carry over once as the current values. The CLI host and test copies (unless DM_TEST_VIDEO_FIRSTBOOT=1) get the
// original look: windowed, 1600, Standard
int mtl_mfx_fg_supported(void);
// The system offers MetalFX Temporal and the frame interpolator: always on, with no row, the game drawing half the frames and the screen showing them all, 30 / 60 on a 60 Hz screen; dm_picrec.c fits the picture to them.
// A Mac the system offers neither to keeps the conventional picture and the real rate
static int rec_fg(void) { return mtl_mfx_temporal_supported() && mtl_mfx_fg_supported(); }
int front_video_firstboot(int rec[3], int cur[3]) {
    if (!real_recommendation()) {
        for (int i = 0; i < 3; i++) rec[i] = cur[i] = 0;
        LOG("picture settings: %s, the original look (windowed / 1600 / Standard)", getenv("DM_APP") ? "test copy" : "CLI host");
        return 1;
    }
    double px = main_px(); NSString *gpu = gpu_name();
    int t = mac_rec().tier_res, nres, ns3d; rec_native(&nres, &ns3d);
    rec[0] = 1; rec[1] = nres >= 0 ? nres : t; rec[2] = mac_rec().fg || (ns3d > 0 && g_launch_spec.temporal) ? 2 : front_video_mfx_ok() && (nres >= 0 || k_render_w[t] < px) ? 1 : 0;   // 原生时 MetalFX 管 3D 放大趟 | with Native, MetalFX does the 3D upscale pass
    for (int i = 0; i < 3; i++) cur[i] = rec[i];
    NSUserDefaults *ud = NSUserDefaults.standardUserDefaults; int legacy = 0;
    if ([ud objectForKey:@"StartFullScreen"]) { cur[0] = [ud boolForKey:@"StartFullScreen"]; legacy = 1; }
    id rs = [ud objectForKey:@"RenderScale"]; double k = [rs respondsToSelector:@selector(doubleValue)] ? [rs doubleValue] : 0;   // 手写的设置可能是任何类型 | a hand-written default can be any type
    if (k > 0 && isfinite(k)) { double w = fmin(fmax(px * fmin(k, 1.0), 1600), 2560); cur[1] = 0; for (int i = 0; i < 3; i++) if (k_render_w[i] <= w) cur[1] = i; legacy = 1; }
    if ([ud objectForKey:@"MetalFXUpscale"]) { cur[2] = [ud boolForKey:@"MetalFXUpscale"] && front_video_mfx_ok(); legacy = 1; }
    LOG("picture settings: Recommended for this Mac: main screen %.0f px wide, GPU %s → full screen / %d%s / %s%s", px, gpu.UTF8String, nres >= 0 ? native_w() : k_render_w[t],
        nres >= 0 ? " (Native)" : "", rec[2] == 2 ? (mac_rec().fg ? "MetalFX Temporal, Frame Generation" : "MetalFX Temporal") : rec[2] ? "MetalFX" : "Standard", legacy ? "; values from the older preferences fill missing keys" : "");
    return 1;
}
// Recommendations for the picture keys after the first three (asked by dm_video.c together with front_video_firstboot): SMAA, 16x and Accurate colour,
// and from dm_picrec.c environment shadows, the shadow map and the 3D Resolution (an iPhone chip keeps the phone's shadows: none, the Standard map);
// cost: docs/MAC.md. 0 on the CLI host and test copies without DM_TEST_VIDEO_FIRSTBOOT=1 (dm_picrec_real), so automated runs, golden baselines and
// benchmarks stay as they were
int front_video_rec(const char *key) {
    if (!real_recommendation()) return 0;
    if (!strcmp(key, "aa")) return 1;
    if (!strcmp(key, "aniso")) return 3;
    if (!strcmp(key, "color")) return 1;
    if (!strcmp(key, "envsh")) return mac_rec().envsh;
    if (!strcmp(key, "envd")) return mac_rec().envsh;   // goes with the full picture, as environment shadows do; no GPU cost measured on an M6 (dm_video.c dm_video_env_detail)
    if (!strcmp(key, "shq")) return mac_rec().shq;   // 2 = Ultra (a 4096-texel map) with the full picture, 0 = Standard (the Switch's 2100) with the light one
    if (!strcmp(key, "s3d")) { int r, s3; rec_native(&r, &s3); return s3; }
    if (!strcmp(key, "fg")) return mac_rec().fg;
    if (!strcmp(key, "rt")) return mac_rec().rt;
    return -1;
}
// Frame Drops' default (dm_custom.c q3d): the recommendation's choice (lower when the light picture is needed or the choice uses more than 85% of the
// estimated capacity); -1 on the CLI host and test copies without DM_TEST_VIDEO_FIRSTBOOT=1 (k_def, keep)
int front_q3d_default(void) { return real_recommendation() ? mac_rec().q3d : -1; }
// Which machine Recommended was worked out for (dm_video.c rec_id: works it out again at launch when the main screen or the GPU changed); -1 on the CLI
// host and test copies without DM_TEST_VIDEO_FIRSTBOOT=1, whose original look does not depend on the machine
int front_video_rec_id(void) { if (!real_recommendation()) return -1; (void)mac_rec(); return g_mac_rec_id; }
// 「色彩」：准确 = 层标 sRGB（游戏写的就是 sRGB 编码的字节），系统把它配到屏幕的色域；鲜艳 = 不标（原先的样子：宽色域屏把 sRGB 原色当屏幕原色，偏艳）。
// 画面字节不变（截图、比对照旧），只改合成器怎么解释。DM_COLORSPACE=srgb|none 定死（测试、对照）
// "Colour": Accurate = the layer is tagged sRGB (the game writes sRGB-encoded bytes) and the system maps it to the panel's gamut; Vivid = untagged (the old look: wide-gamut panels take the sRGB primaries as their own,
// more saturated). The picture bytes are unchanged (captures and comparisons as before); only how the compositor reads them changes. DM_COLORSPACE=srgb|none fixes it (tests, comparisons)
static void layer_color(int accurate) {   // 主线程 | main thread
    const char *e = getenv("DM_COLORSPACE"); if (e && *e) accurate = !strcmp(e, "srgb");
    if (!g_layer) return;
    CGColorSpaceRef cs = accurate ? CGColorSpaceCreateWithName(kCGColorSpaceSRGB) : NULL;
    g_layer.colorspace = cs; if (cs) CGColorSpaceRelease(cs);
    LOG("画面：色彩%s（层的色彩空间 %s） | picture: colour %s (layer colour space %s)", accurate ? "准确" : "鲜艳", accurate ? "sRGB" : "不标", accurate ? "Accurate" : "Vivid", accurate ? "sRGB" : "untagged");
}
void front_video_color(int accurate) { dispatch_async(dispatch_get_main_queue(), ^{ layer_color(accurate); }); }   // 选项页点了应用（游戏线程） | Apply on the options page (game thread)
void front_video_fullscreen(int on) {   // 选项页「显示模式」点了应用：当场切（游戏线程调，切到主线程做） | "Display Mode" applied on the options page: switch at once (called on the game thread, done on the main thread)
    dispatch_async(dispatch_get_main_queue(), ^{ NSWindow *w = g_win; if (w && win_full() != (on != 0)) [w toggleFullScreen:nil]; });
}
// 游戏画面在视图里的位置：按游戏画面比例放进视图（比例对得上就是整个视图；对不上的四周留黑边）
// Where the game picture sits in the view: fitted into the view by the picture's aspect ratio (if the ratios match, the whole view; otherwise black bars around)
// 真全屏下画面归一化坐标 → 界面矩形归一化坐标（鼠标点击与滚轮共用，两步见鼠标那段的说明） | true full screen: picture-normalised → interface-rectangle-normalised coordinates (shared by mouse clicks and the wheel; the two steps are described at the mouse handler)
static void full_ui_point(NSRect gr, float nx, float ny, float *vx, float *uy) {
    int rw = 0, rh = 0; double cx = 0, cy = 0, cw = 1, ch = 1;
    if (dm_screen_real(&rw, &rh) && rw > 0 && rh > 0) { double ca = (double)rw / rh, ga = gr.size.width / gr.size.height;
        if (fabs(ga / ca - 1) >= 0.01) { if (ga > ca) { cw = ca / ga; cx = (1 - cw) / 2; } else { ch = ga / ca; cy = (1 - ch) / 2; } } }
    *vx = (float)((nx - cx) / cw); float vy = (float)((ny - cy) / ch);
    double fy = 0, fh = 1; ui_rect_frac(&fy, &fh); *uy = fh > 0 ? (float)((vy - fy) / fh) : vy;
}
static NSRect game_rect(void) {
    NSSize b = g_view.bounds.size; CGFloat w = b.width, h = b.height;
    if (fabs(w / h / g_aspect - 1) < 0.003) { }   // 比例差 0.3% 以内（窗口高取整的零头、全屏内容区比按刘海安全区算的少 1 点）当对得上，铺满 | within 0.3% (the remainder from rounding the window height, and the full-screen content area being 1 point less than computed from the notch safe area) counts as matching, and it fills
    else if (w > h * g_aspect) w = round(h * g_aspect); else h = round(w / g_aspect);
    return NSMakeRect(floor((b.width - w) / 2), floor((b.height - h) / 2), w, h);
}
// Tests only (the control port's fe scale): a backing scale that stands in for the window's, as a move to a display of that scale would give; 0 = the real one
static CGFloat g_test_scale;
// The backing scale the picture is drawn at: the window's (2 when it has none yet), or the test stand-in (fe scale)
static CGFloat backing_scale(void) { CGFloat k = g_view.window.backingScaleFactor; return g_test_scale > 0 ? g_test_scale : k > 0 ? k : 2; }
static void vkbd_where(dm_vkbd_host *h) {   // the on-screen controller keyboard is drawn on the view layer, inside the game picture (view layer coordinates grow upward)
    h->layer = (__bridge void *)g_view.layer; h->pic = NSRectToCGRect(game_rect()); h->y_up = 1; h->scale = backing_scale();
}
// DM_TEST_DRAWABLE_PX=<w>x<h> (tests): the canvas gets this many pixels whatever the view's size, and the compositor scales it to the window, so a larger
// screen's drawable (a 5K display's 5120x2880) can be measured on this one. Read once; returns 0 when unset (a malformed value logs a red line)
static int test_drawable_px(CGSize *sz) {
    static unsigned tw, th; static int ok; static dispatch_once_t once;
    dispatch_once(&once, ^{
        const char *e = getenv("DM_TEST_DRAWABLE_PX"); if (!e || !*e) return;
        if (sscanf(e, "%ux%u", &tw, &th) == 2 && tw && th && tw <= 16384 && th <= 16384) { ok = 1; LOG("DM_TEST_DRAWABLE_PX: the canvas is %ux%u px whatever the window's size", tw, th); }
        else LOG("【红】DM_TEST_DRAWABLE_PX=%s is not <w>x<h> in pixels (up to 16384): ignored", e);
    });
    if (ok) *sz = CGSizeMake(tw, th);
    return ok;
}
// The window's geometry as an event (event_stream.md `window`), beside the 窗口：内容区 line that scripts read: content size (pt), picture rect (pt), drawable (px),
// backing scale, full screen, emulated, fit (the content equals the screen's full-screen content area) and AppKit's real active / key state
static void window_event(NSRect r, CGFloat sc) {
    NSScreen *s = dm_screen(); NSSize b = g_view.bounds.size; CGSize d = g_layer.drawableSize;
    int full = win_full();
    int fit = s && fabs(b.width - s.frame.size.width) < 1.5 && fabs(b.height - (s.frame.size.height - s.safeAreaInsets.top)) < 1.5;
    DM_EV("window", "cw:d ch:d px:d py:d pw:d ph:d dw:d dh:d scale:f full:b emu:b fit:b active:b key:b", (int)lround(b.width), (int)lround(b.height),
          (int)lround(r.origin.x), (int)lround(r.origin.y), (int)lround(r.size.width), (int)lround(r.size.height), (int)lround(d.width), (int)lround(d.height),
          (double)sc, full, bgrun(), fit, (int)NSApp.isActive, (int)g_win.isKeyWindow);
}
// The window's layout as a test event (event_stream.md `layout`): the view (pt), the picture's rect in it (the layer's frame, pt), the drawable (px), the
// backing scale the layer uses, full screen (real or emulated), and the last live present's geometry (nvn_mtl.m mtl_present_geom: viewport, drawable
// and sampled crop, px; right after a change it can still describe the previous size, until the next present). why: change (layout_game) or ask (the
// control port's fe layout, which a scenario sends to read the state at that moment)
static void layout_event(const char *why) {
    void mtl_present_geom(int out[8]); int pg[8]; mtl_present_geom(pg);
    NSSize b = g_view.bounds.size; NSRect r = g_layer.frame; CGSize d = g_layer.drawableSize;
    DM_EV("layout", "why:s vw:d vh:d x:d y:d w:d h:d dw:d dh:d scale:d fs:b pvx:d pvy:d pvw:d pvh:d pdw:d pdh:d pcw:d pch:d", why, (int)lround(b.width), (int)lround(b.height),
          (int)lround(r.origin.x), (int)lround(r.origin.y), (int)lround(r.size.width), (int)lround(r.size.height), (int)lround(d.width), (int)lround(d.height),
          (int)lround(g_layer.contentsScale), win_full(), pg[0], pg[1], pg[2], pg[3], pg[4], pg[5], pg[6], pg[7]);
}
// The layer follows the picture's rect, the backing scale and the drawable together. A CAMetalLayer used as a sublayer changes neither its scale nor its
// drawableSize when its frame changes (after going full screen it used to keep the windowed canvas, scaled up: blurry); and a move between a 1x and a 2x
// display, or a HiDPI mode switch with the same point size, changes the scale with the same frame (COL-1, LIF-3), so all three are compared
static void layout_game(void) {
    NSRect r = game_rect(); CGFloat sc = backing_scale();
    CGSize ds = CGSizeMake(round(r.size.width * sc), round(r.size.height * sc)); test_drawable_px(&ds);
    if (NSEqualRects(r, g_layer.frame) && g_layer.contentsScale == sc && CGSizeEqualToSize(g_layer.drawableSize, ds)) return;
    [CATransaction begin]; [CATransaction setDisableActions:YES]; g_layer.frame = r; g_layer.contentsScale = sc; g_layer.drawableSize = ds; [CATransaction commit];
    dm_vkbd_ui_relayout();   // the on-screen keyboard follows the picture
    LOG("window: content %.0fx%.0f pt, picture %.0fx%.0f pt at (%.0f,%.0f), drawable %.0fx%.0f px (scale %.0f)", g_view.bounds.size.width, g_view.bounds.size.height,
        r.size.width, r.size.height, r.origin.x, r.origin.y, ds.width, ds.height, sc);
    window_event(r, sc); layout_event("change");
}
// 退出（关窗口 / ⌘Q / 菜单）：有局在就先请游戏走一次它自己的存盘并等存档提交（做法同 iOS 壳进后台），最多 3 秒，再有序收尾。
// 暂停菜单这类开着时游戏停拍：冻住世界、临时放开暂停存这一次（diag.c dm_save_wait，与 iOS 进后台同一个函数）；读取画面里等它进到局内再请。3 秒到了还没有提交就照实记「未存盘退出」
// Quit (close window / Cmd-Q / menu): if a game is running, first ask the game to do one of its own saves and wait for the save commit (same as the iOS shell going to the background), at most 3 s, then shut down in order.
// When the pause menu or the like is open the game does not tick: freeze the world and temporarily release the pause for this one save (diag.c dm_save_wait, the same function as iOS going to the background); on the loading screen wait until in game before asking. If there is still no commit after 3 s, log "quit without saving" as is
// 等的那几步（iCloud 启动同步最多 20 秒、存盘最多 3.5 秒、iCloud 上传最多 10 秒、收尾最多 1.5 秒）不在主线程上：原先整段堵着主线程，
// 慢的时候窗口卡住、出彩球，系统也当它没响应。现在主线程只做非它不可的几步（关输入框、读窗口状态、最小化着就先恢复），其余交给后台线程，结束时 _exit。
// 存盘的保证不变：游戏自己的存盘本来就在游戏线程上做、出图走显示节拍线程，都不靠主线程；退出一开始就记下 g_quitting，之后失焦不再告诉游戏（原先主线程堵着，失焦也到不了游戏），
// 系统来的退出答「稍后」（applicationShouldTerminate），注销 / 关机等这个进程自己结束，不会被取消
// The waiting steps (the iCloud boot sync up to 20 s, the save up to 3.5 s, the iCloud upload up to 10 s, the wrap-up up to 1.5 s) are off the main thread: they used to block it throughout,
// so a slow quit froze the window with a spinning cursor and the system took the app as not responding. Now the main thread does only what needs it (close an input box, read the window state, resume first when minimized), the rest goes to a background thread that ends with _exit.
// The save guarantee is unchanged: the game's own save runs on the game thread and frames go through the display-link thread, neither needs the main thread; g_quitting is set when the quit starts, after which a focus loss is no longer passed to the game (with the main thread blocked it never reached the game either),
// and a quit from the system is answered "later" (applicationShouldTerminate), so log out / shut down wait for this process to end by itself instead of being cancelled
static _Atomic int g_quitting;
static _Atomic int g_gpu_lost_quit;   // this quit is front_gpu_lost's: its save result is noted for the next launch
static void app_quit_finish(const char *why, int ingame) {   // 后台线程 | background thread
    // iCloud 启动同步还在做（窗口先出来了，游戏还在等它，见 main.c cloud_boot_start）：它在改存档目录，做完再退，最多 20 秒
    // The iCloud boot sync is still running (the window came up first and the game is waiting for it, see main.c cloud_boot_start): it is changing the save directory, so let it finish before quitting, at most 20 s
    { int dm_cloud_boot_wait(double max_s); dm_cloud_boot_wait(20); }
    int dm_save_wait(double max_s, uint64_t *commits, int *froze, double *ms), dm_cloud_flush_wait(double sec);
    if (!ingame) { LOG("窗口：退出（不在局内，没有待存的进度）"); if (atomic_load(&g_gpu_lost_quit)) dm_gpulost_note_write(2); dm_cloud_flush_wait(10); dm_host_shutdown(why); return; }   // 刚「保存并退出」就退：那一局的 iCloud 上传可能还在排队，等它传完 | Quitting right after "Save and Exit": that run's iCloud upload may still be queued, wait for it
    uint64_t n = 0; int froze = 0; double ms = 0; int asked = dm_save_wait(3, &n, &froze, &ms);
    if (n && asked) LOG("窗口：退出前等游戏存盘 %.0f ms，期间存档提交 %llu 次%s", ms, (unsigned long long)n, froze ? "（原先暂停着：冻结世界存盘、已恢复暂停）" : "");
    else LOG("【红】窗口：未存盘退出——3 秒内没等到存档提交（%s%s）", asked ? "已请游戏存盘" : "一直没到能请存盘的状态（读取画面？）", froze ? "，原先暂停着、冻结放开过" : "");
    DM_EV("quit_save", "saved:b commits:u ms:f paused:b", n && asked, (unsigned long long)n, ms, froze);
    if (atomic_load(&g_gpu_lost_quit)) LOG("window: a note for the next launch says the GPU stopped responding (%s)", dm_gpulost_note_write(n && asked) ? "written" : "【红】not written");
    dm_cloud_flush_wait(10);   // 存盘之后把这一局传上 iCloud 再退（没开同步时立即返回） | after saving, upload this session to iCloud before quitting (returns immediately when sync is off)
    dm_host_shutdown(why);
}
static int text_input_cancel(void), text_input_up(void);
// 控制口 fe 命令（dm_ctl_cmds.c）：把一行测试输入交给上面 DM_TEST_NSMOUSE 的行解释（窗口建好后才有）；任意线程调 | the control port's fe command (dm_ctl_cmds.c): hands one test-input line to the DM_TEST_NSMOUSE line interpreter (exists once the window is built); callable from any thread
static int (^g_fe_line)(NSString *);
static int fe_line_c(const char *line) { int (^f)(NSString *) = g_fe_line; return f ? f(@(line)) : -1; }
static void text_input_handoff_pad(void), text_input_test(NSString *text, int ok);
static void app_quit(const char *why) {   // 主线程 | main thread
    static int once; if (once++) return;
    atomic_store(&g_quitting, 1);
    { void mtl_present_idle_set(int on); mtl_present_idle_set(0); }   // a quit while covered saves at full speed: the loop leaves DM_HIDDEN_HZ
    { uint64_t dm_audio_render_calls(void); LOG("窗口：退出（%s）；声卡回调累计 %llu（0 = 这次没出声）", why, (unsigned long long)dm_audio_render_calls()); }
    DM_EV("quit", "why:s", why);
    // 数量 / 起名输入框（或手柄屏幕键盘）开着：先按「取消」关掉，放走等它的键盘线程、解冻客体时钟，下面才存得了盘（见 front_text_input）
    // A quantity / name input box (or the on-screen controller keyboard) is open: answer "Cancel" first to release the keyboard thread waiting on it and unfreeze the guest clock, so the save below can happen (see front_text_input)
    if (text_input_cancel() || dm_vkbd_ui_cancel()) LOG("窗口：退出时输入框开着 → 先按取消关掉，再存盘");
    int dm_ingame_now(void), ingame = dm_ingame_now() || dm_uiscreen_ingame();
    // 最小化着退出：游戏线程挡在图形挂起处（dm_gfx_suspend）、客体时钟冻着，拍不走就存不了盘。先恢复（出图照丢，不画到看不见的窗口），再请存盘
    // Quitting while minimized: the game thread is blocked at the graphics suspend (dm_gfx_suspend) and the guest clock is frozen, so no tick runs and nothing can be saved. Resume first (frames are still dropped, nothing is drawn to the hidden window), then ask for the save
    if (ingame && win_mini()) { void mtl_present_discard(int on); void guest_clock_freeze_for(int reason, int on); mtl_present_discard(1); dm_gfx_suspend(0); guest_clock_freeze_for(1, 0); LOG("窗口：最小化着退出，先恢复图形与客体时钟再存盘"); }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ app_quit_finish(why, ingame); });
}
// The GPU was taken as lost (front.h; nvn_mtl.m's watchdog thread): quit as the menu does, which saves first. Without a window (a headless CLI run)
// the main thread is the game's own, so the same finish runs on a thread of its own
// At launch, after the game window is up: the last session ended with a lost GPU (front_gpu_lost's note), so tell the player once, as a sheet on the
// game window (no modal loop); a run without a window takes the note and logs it. DM_TEST_GPU_LOST_NOTE=<saved> (tests) writes such a note first, as
// if the last session had ended so
static void gpulost_notice(void) {
    const char *t = getenv("DM_TEST_GPU_LOST_NOTE"); if (t && *t) dm_gpulost_note_write(atoi(t));
    int saved = 0; if (!dm_gpulost_note_take(&saved)) return;
    const char *dm_ui(const char *key);
    NSString *text = [NSString stringWithFormat:@"%s%s%s\n\n%s", dm_ui("dmGpuLostText"), saved == 2 ? "" : " ", saved == 1 ? dm_ui("dmGpuLostSaved") : saved == 0 ? dm_ui("dmGpuLostUnsaved") : "", dm_ui("dmGpuLostLogs")];
    LOG("window: the last session ended when the GPU stopped responding (saved %d): %s", saved, g_win ? "telling the player" : "no window to tell the player on");
    if (!g_win) return;
    dispatch_async(dispatch_get_main_queue(), ^{
        NSAlert *a = [NSAlert new]; a.messageText = @(dm_ui("dmGpuLostTitle")); a.informativeText = text; [a addButtonWithTitle:@(dm_ui("dmAppOK"))];
        [a beginSheetModalForWindow:g_win completionHandler:^(NSModalResponse r) { (void)r; LOG("window: the note about the lost GPU was closed"); }];
        DM_EV("gpu_lost_note", "saved:d", saved);
    });
}
void front_gpu_lost(void) {
    atomic_store(&g_gpu_lost_quit, 1);
    LOG("【红】window: the GPU stopped responding: the game saves and quits");
    if (g_win) { dispatch_async(dispatch_get_main_queue(), ^{ app_quit("GPU lost"); }); return; }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ int dm_ingame_now(void); app_quit_finish("GPU lost", dm_ingame_now() || dm_uiscreen_ingame()); });
}
// The control port's app command (dm_ctl_cmds.c), done on the main thread:
// - minimize / restore (background / foreground on the Mac) and terminate: the same actions as DM_TEST_MINI_AT / DM_TEST_TERMINATE_AT. Minimizing
//   first adds Miniaturizable to the window's style, which does nothing once the window is created minimizable (as a Window menu's Minimize needs);
//   A background test run emulates minimize / restore (emu_minimize);
// - cover / uncover (tests): the game window wholly covered and uncovered again, as DM_TEST_COVER does (test_cover), so the occlusion handling runs;
// - link_inactive / link_active (tests): what iOS does on resign / become active, on the Mac: the present link paused (mtl_present_inactive) and focus 2,
//   then resumed with the focus the window really has (1 when it is key, real or emulated; 2 when not; 3 minimized), for the Frame Drops checks;
//   link_inactive fails (【红】 log) when no present link drives presents;
// - resign / active are not supported (on the Mac, focus is lost by another window taking it).
// 测试用：给自己发一次系统的「退出」Apple 事件（同程序坞「退出」走的那条，见 quitEvent:reply:） | for tests: send ourselves the system "quit" Apple event (the same path as Quit in the Dock, see quitEvent:reply:)
static void send_quit_event(void) {
    NSAppleEventDescriptor *ev = [NSAppleEventDescriptor appleEventWithEventClass:kCoreEventClass eventID:kAEQuitApplication targetDescriptor:[NSAppleEventDescriptor currentProcessDescriptor]
                                                                         returnID:kAutoGenerateReturnID transactionID:kAnyTransactionID];
    NSError *err = nil; if (![ev sendEventWithOptions:NSAppleEventSendNoReply timeout:5 error:&err]) LOG("【红】测试退出：退出 Apple 事件发不出去：%s", err.localizedDescription.UTF8String);
}
static void key_lost(const char *cause, int emu), key_gained(int emu), mini_enter(int emu), mini_leave(int emu), occl_apply(int hidden, int emu);
static int win_key_now(void);
// A background test run emulates minimize / restore (no Dock animation, no deminiaturize that could activate the app or swap the user's stage), in the
// order AppKit gives them: minimize = key lost (focus stays) then minimized (focus 3); restore = restored (focus 2) then key regained (focus 1)
static void emu_minimize(int on) {
    if (on == g_mini_emul) return;
    if (on) { g_mini_emul = 1; key_lost("minimize", 1); mini_enter(1); }
    else { mini_leave(1); key_gained(1); }
}
// The test cover (DM_TEST_COVER, the control port's app cover / uncover); main thread. A front run puts an opaque window over the whole game window,
// ordered just above it (never above another app's window), and the system's occlusion notification runs the handling. It may join the game's
// full-screen Space (a test copy at Recommended starts in real full screen), where a plain window could not be shown. A background run's window is
// off every screen, so its cover is virtual: the same handling (occl_apply) with no window
static NSWindow *g_cover; static int g_cover_emu;
static void test_cover(int on) {
    if (bgrun()) { if (on != g_cover_emu) { g_cover_emu = on; occl_apply(on, 1); } return; }
    if (on && !g_cover && g_win) {
        NSWindow *c = [[NSWindow alloc] initWithContentRect:NSInsetRect(g_win.frame, -40, -40) styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
        c.opaque = YES; c.backgroundColor = NSColor.grayColor; c.releasedWhenClosed = NO;
        c.collectionBehavior = NSWindowCollectionBehaviorFullScreenAuxiliary | NSWindowCollectionBehaviorMoveToActiveSpace;
        [c orderWindow:NSWindowAbove relativeTo:g_win.windowNumber]; g_cover = c;
    } else if (!on && g_cover) { [g_cover orderOut:nil]; g_cover = nil; }
}
static int ctl_app(const char *w) {
    if (!g_win) return -1;
    int mini = !strcmp(w, "minimize") || !strcmp(w, "background"), rest = !strcmp(w, "restore") || !strcmp(w, "foreground");
    if (!strcmp(w, "cover") || !strcmp(w, "uncover")) { int on = !strcmp(w, "cover");
        dispatch_sync(dispatch_get_main_queue(), ^{ test_cover(on); LOG("control port: test cover %s (the game window %s the key window)", on ? "on" : "off", g_win.isKeyWindow ? "is" : "is not"); });
        return 0; }
    if (!strcmp(w, "link_inactive") || !strcmp(w, "link_active")) { int on = !strcmp(w, "link_inactive"); void mtl_present_inactive(int on); int mtl_link_active(void), mtl_fg_active(void);
        __block int ok = 1;
        dispatch_sync(dispatch_get_main_queue(), ^{
            // With no present link driving presents (DM_PRESENT_LINK=0, no window, a stall rescue) there is nothing to pause: presents would go on,
            // and a test that expects nothing on screen would pass for the wrong reason, so the verb fails. Frame generation's own present thread
            // has no link either, and there the flag stops presents at the door (mtl_present)
            if (on && !mtl_link_active() && !mtl_fg_active()) { ok = 0; LOG("【红】control port: link_inactive: no present link drives presents (DM_PRESENT_LINK=0, no window, or a stall rescue), nothing paused"); return; }
            // Active again restores the focus the window has, real or emulated (a background run's window is never key in AppKit's eyes; a front run
            // may have lost the key window to another app meanwhile), never a forced 1
            int fo = on ? 2 : win_mini() ? 3 : win_key_now() ? 1 : 2;
            mtl_present_inactive(on); dm_focus_set(fo);
            LOG("control port: %s (present link %s, focus %d)", on ? "inactive as on iOS resign" : "active again", on ? "paused" : "running", fo); });
        return ok ? 0 : -1; }
    if (!strcmp(w, "terminate")) { dispatch_async(dispatch_get_main_queue(), ^{ send_quit_event(); }); return 0; }   // 同程序坞「退出」：退出 Apple 事件 → app_quit（存盘再退），不返回 | as Quit in the Dock: the quit Apple event -> app_quit (save, then quit), does not return
    if (!mini && !rest) return -1;
    dispatch_sync(dispatch_get_main_queue(), ^{
        if (bgrun()) emu_minimize(mini);
        else if (mini) { g_win.styleMask |= NSWindowStyleMaskMiniaturizable; [g_win miniaturize:nil]; } else [g_win deminiaturize:nil]; });
    return 0;
}
static const char *ui(const char *k) { const char *dm_ui(const char *key); return dm_ui(k); }
static void show_keys(void) { NSAlert *a = [NSAlert new]; a.messageText = @(ui("dmAppKeysTitle")); a.informativeText = @(ui("dmAppKeysText")); [a addButtonWithTitle:@(ui("dmAppOK"))]; [a runModal]; }
// 分享日志的脱敏规则（dm_scrub.c，同 iOS 的 dm_sharelog.m）：家目录 → ~、显示器型号 → <display>、挂着的盘名、登录名 / 全名 / 主机名、
// 不是本项目自己的包名（org.d2rmobile.*）时的包名，以及存档里的角色名 → <char1> …；路径里的 UUID、/var/folders 与 .d2s 文件名按形状换（见 dm_scrub.c）
// Scrubbing rules of the shared log (dm_scrub.c, as iOS's dm_sharelog.m): home directory -> ~, display models -> <display>, mounted disk names, login / full / host name,
// the bundle ID when it is not the project's own (org.d2rmobile.*), and the character names in the save -> <char1> ...; UUIDs in paths, /var/folders and .d2s file names go by shape (see dm_scrub.c)
static dm_scrub *share_scrubber(NSString *home) {
    dm_scrub *s = dm_scrub_new(); if (!s) return NULL;
    struct passwd *pw = getpwuid(getuid());
    dm_scrub_add(s, home.fileSystemRepresentation, "~", 1); if (pw && pw->pw_dir) dm_scrub_add(s, pw->pw_dir, "~", 1);
    { const char *sv = getenv("DM_SAVE"); if (sv) dm_scrub_add_chars(s, sv); }
    for (NSScreen *sc in NSScreen.screens) { CGDirectDisplayID id_ = [sc.deviceDescription[@"NSScreenNumber"] unsignedIntValue]; NSString *nm = sc.localizedName;
        if (nm.length >= 2) dm_scrub_add(s, nm.UTF8String, CGDisplayIsBuiltin(id_) ? "<built-in display>" : "<display>", 0); }
    for (NSURL *u in [NSFileManager.defaultManager mountedVolumeURLsIncludingResourceValuesForKeys:nil options:0] ?: @[]) if ([u.path hasPrefix:@"/Volumes/"]) dm_scrub_add(s, u.path.fileSystemRepresentation, "/Volumes/<volume>", 0);
    NSString *bid = NSBundle.mainBundle.bundleIdentifier;
    if (bid.length && ![bid hasPrefix:@"org.d2rmobile."]) { dm_scrub_add(s, bid.UTF8String, "<bundle-id>", 1); dm_scrub_add(s, [bid stringByReplacingOccurrencesOfString:@"." withString:@"~"].UTF8String, "<bundle-id>", 1); }
    if (pw && pw->pw_name && strlen(pw->pw_name) >= 3) dm_scrub_add(s, pw->pw_name, "<user>", 1);
    NSString *full = NSFullUserName(); if (full.length >= 3) dm_scrub_add(s, full.UTF8String, "<user>", 1);
    char hn[256] = ""; if (!gethostname(hn, sizeof hn - 1) && strlen(hn) >= 3) {   // 主机名（Mac-mini-de-Patrice.local）与它去掉 .local、连字符换空格的样子（多半就是电脑名） | host name (Mac-mini-de-Patrice.local) and its form without .local and with spaces for hyphens (usually the computer name)
        dm_scrub_add(s, hn, "<computer>", 1); char *dot = strstr(hn, ".local"); if (dot) *dot = 0; dm_scrub_add(s, hn, "<computer>", 1);
        for (char *p = hn; *p; p++) if (*p == '-') *p = ' '; dm_scrub_add(s, hn, "<computer>", 1); }
    return s;
}
// 帮助 → 分享日志…：把本次与上一次的日志（~/Library/Logs/D2R Mobile/host.log、host.prev.log）和一份版本信息打成一个压缩包，弹系统的存储面板让玩家选位置（缺省桌面），存好后在访达里选中它。
// 不上传、不发邮件；包里只有这三份文件——不放存档、不放 iCloud 目录里的任何东西。三份都先脱敏（share_scrubber：家目录、角色名、显示器、盘名……），洗不了的那份不放。
// to 非空 = 测试（DM_TEST_SHARELOG）：不弹面板，直接写到这个路径。返回 nil 成功，否则是失败原因
// Help -> Share Log...: pack the logs of this run and the previous one (~/Library/Logs/D2R Mobile/host.log, host.prev.log) and a version-information file into one archive, show the system save panel for the player to choose a location (Desktop by default), and select it in Finder once saved.
// Nothing is uploaded or mailed; the archive contains only these three files - no saves, nothing from the iCloud directory. All three are scrubbed first (share_scrubber: home directory, character names, displays, disk names...); a file that cannot be scrubbed is left out.
// to non-empty = test (DM_TEST_SHARELOG): no panel, write directly to this path. Returns nil on success, otherwise the reason for failure
static NSString *share_logs(NSString *to) {
    // The log directory is where app_mac.m writes: <support>/Logs for a test copy (DM_APP_SUPPORT), Logs/APP_NAME otherwise. It used to be hard-coded to Logs/D2R Mobile, so a test copy packed the player's logs
    NSFileManager *fm = NSFileManager.defaultManager; NSString *home = NSHomeDirectory(), *logd = getenv("DM_APP_SUPPORT") ? [@(getenv("DM_APP_SUPPORT")) stringByAppendingPathComponent:@"Logs"] : [home stringByAppendingPathComponent:@"Library/Logs/" APP_NAME];
    NSDictionary *inf = NSBundle.mainBundle.infoDictionary; NSString *build = [inf[@"CFBundleVersion"] description] ?: @"0", *ver = [inf[@"CFBundleShortVersionString"] description] ?: @"?";
    NSDateFormatter *df = [NSDateFormatter new]; df.dateFormat = @"yyyyMMdd-HHmm"; NSString *name = [NSString stringWithFormat:@"D2RMobile-logs-%@-%@", build, [df stringFromDate:NSDate.date]];
    NSString *tmp = [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"dm_share_%d", getpid()]], *dir = [tmp stringByAppendingPathComponent:name];
    [fm removeItemAtPath:tmp error:nil]; if (![fm createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:nil]) return @"mkdir";
    fflush(stderr);
    dm_scrub *sc = share_scrubber(home); if (!sc) { [fm removeItemAtPath:tmp error:nil]; return @"scrub"; }
    NSData *(^scrub)(NSData *) = ^NSData *(NSData *d) { size_t on = 0; char *o = d ? dm_scrub_run(sc, d.bytes, d.length, &on) : NULL; return o ? [NSData dataWithBytesNoCopy:o length:on freeWhenDone:YES] : nil; };   // 洗不了（内存不够）= nil：那份不放 | cannot scrub (out of memory) = nil: that file is left out
    int n = 0; for (NSString *f in @[@"host.log", @"host.prev.log"]) { NSData *d = [NSData dataWithContentsOfFile:[logd stringByAppendingPathComponent:f] options:NSDataReadingMappedIfSafe error:nil]; if (d && [scrub(d) writeToFile:[dir stringByAppendingPathComponent:f] atomically:YES]) n++; }
    NSString *bt = [NSString stringWithContentsOfFile:[NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"build.txt"] encoding:NSUTF8StringEncoding error:nil] ?: @"";
    char hw[64] = "?"; size_t hn = sizeof hw; sysctlbyname("hw.model", hw, &hn, NULL, 0); NSProcessInfo *pi = NSProcessInfo.processInfo;
    char ts[PATH_MAX + 96]; { int dm_tables_status(char *, size_t); dm_tables_status(ts, sizeof ts); }   // the game-derived table (dm_tables.c), as in the log's Tables: line
    NSString *info = [NSString stringWithFormat:@"%@\nD2R Metal (macOS) %@ (%@)\n%@\n%@\nmacOS %@\n%@  %.0f GB\n%@\nTables: %@\n", @(ui("dmAppShareInfo")), ver, build, inf[@"CFBundleIdentifier"] ?: @"", [bt stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet],
        pi.operatingSystemVersionString, @(hw), pi.physicalMemory / 1073741824.0, [NSLocale.preferredLanguages componentsJoinedByString:@","], @(ts) ?: @"?"];   // %@ keeps a non-ASCII path in UTF-8, so the scrubber still finds the home folder in it
    [scrub([info dataUsingEncoding:NSUTF8StringEncoding]) writeToFile:[dir stringByAppendingPathComponent:@"info.txt"] atomically:YES]; dm_scrub_free(sc);
    NSString *zip = [tmp stringByAppendingPathComponent:[name stringByAppendingString:@".zip"]];
    NSTask *t = [NSTask new]; t.executableURL = [NSURL fileURLWithPath:@"/usr/bin/ditto"]; t.arguments = @[@"-c", @"-k", @"--keepParent", dir, zip]; NSError *err = nil;
    if (![t launchAndReturnError:&err]) { [fm removeItemAtPath:tmp error:nil]; return err.localizedDescription ?: @"ditto"; } [t waitUntilExit];
    if (t.terminationStatus != 0 || ![fm fileExistsAtPath:zip]) { [fm removeItemAtPath:tmp error:nil]; return [NSString stringWithFormat:@"ditto %d", t.terminationStatus]; }
    NSURL *dst = to ? [NSURL fileURLWithPath:to] : nil;
    if (!dst) { NSSavePanel *sp = [NSSavePanel savePanel]; sp.nameFieldStringValue = zip.lastPathComponent; sp.directoryURL = [fm URLsForDirectory:NSDesktopDirectory inDomains:NSUserDomainMask].firstObject; sp.canCreateDirectories = YES;
        if ([sp runModal] != NSModalResponseOK) { [fm removeItemAtPath:tmp error:nil]; LOG("分享日志：玩家取消"); return nil; } dst = sp.URL; }
    [fm removeItemAtURL:dst error:nil]; BOOL ok = [fm moveItemAtPath:zip toPath:dst.path error:&err]; [fm removeItemAtPath:tmp error:nil];
    if (!ok) return err.localizedDescription ?: @"move";
    LOG("分享日志：已存（日志 %d 份 + 版本信息，%llu 字节）", n, [[fm attributesOfItemAtPath:dst.path error:nil] fileSize]);
    if (!to) [NSWorkspace.sharedWorkspace activateFileViewerSelectingURLs:@[dst]];
    return nil;
}
static void share_logs_ui(void) { NSString *e = share_logs(nil); if (e) { LOG("【红】分享日志：打包失败 %s", e.UTF8String); NSAlert *a = [NSAlert new]; a.messageText = @(ui("dmAppShareFail")); a.informativeText = e; [a addButtonWithTitle:@(ui("dmAppOK"))]; [a runModal]; } }
@interface DmWinCtl : NSObject <NSWindowDelegate, NSApplicationDelegate> @end
// 窗口所在那块屏的名字与刷新率（主线程读 AppKit，存一份给出图线程）：出图节拍按它选整除的帧率（nvn_mtl.m mtl_pace_hz）。
// 窗口换屏、屏幕参数变（改刷新率、接拔显示器）时重读。刷新率取显示模式的值，内建屏读不到（0）时取屏幕的最高帧率
// Name and refresh rate of the screen the window is on (read from AppKit on the main thread, a copy kept for the present thread): present pacing picks an evenly dividing frame rate from it (nvn_mtl.m mtl_pace_hz).
// Re-read when the window moves to another screen or screen parameters change (refresh rate change, display plugged / unplugged). The refresh rate comes from the display mode; when the built-in screen gives none (0), the screen's maximum frame rate is used
static pthread_mutex_t g_scr_mu = PTHREAD_MUTEX_INITIALIZER; static double g_scr_hz; static char g_scr_name[128];
static void screen_note(void) {
    NSScreen *sc = g_win.screen ?: dm_screen(); if (!sc) return;
    CGDirectDisplayID id_ = [sc.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
    CGDisplayModeRef m = CGDisplayCopyDisplayMode(id_); double hz = m ? CGDisplayModeGetRefreshRate(m) : 0; if (m) CGDisplayModeRelease(m);
    if (hz <= 0) hz = (double)sc.maximumFramesPerSecond;
    pthread_mutex_lock(&g_scr_mu); int same = hz == g_scr_hz && !strcmp(g_scr_name, sc.localizedName.UTF8String ?: "");
    g_scr_hz = hz; snprintf(g_scr_name, sizeof g_scr_name, "%s", sc.localizedName.UTF8String ?: "?"); pthread_mutex_unlock(&g_scr_mu);
    if (!same) LOG("屏幕：%s，刷新率 %.2f Hz（最高 %ld 帧）", g_scr_name, hz, (long)sc.maximumFramesPerSecond);
}
// The drawable and display link follow a move immediately. Recompute the profile for the restart hint,
// including refresh-only changes and larger Retina viewports above the Native cap. Rebuilding the game's
// world and interface geometry remains a launch operation. Preserve a manually chosen picture.
int dm_video_on_recommended(void);
static int g_test_win_on; static scr_px g_test_win;   // tests (fe screen): the window's screen counts as this
static scr_px scr_window(void) {
    if (g_test_win_on) return g_test_win;
    if (g_scr_test) return scr_launch();   // an emulated launch screen stands in for the window's too, so emulated runs match
    return scr_real(g_win.screen ?: dm_screen());
}
static _Atomic int g_screen_stale;
int front_video_screen_stale(void) { return atomic_load(&g_screen_stale); }   // dm_video.c: the Resolution row's restart hint
static void picture_screen_check(void) {   // main thread
    if (!getenv("DM_APP") || getenv("DM_GAME_RES") || g_render_tier < 0 || !g_win) return;
    scr_px s = scr_window(); dm_scr_pic p = dm_scr_picture(s.w, s.hc); int nw = dm_scr_native_w(s.w, s.hc, p.aspect);
    int ok = dm_scr_matches(g_render_tier, g_render_w, g_full, g_aspect, s.w, s.hc);
    NSScreen *screen = g_win.screen ?: dm_screen();
    int fixes = g_test_win_on || g_scr_test || bgrun() || screen == NSScreen.screens.firstObject || screen == preferred_screen();
    int changed = 0;
    if (real_recommendation() && dm_video_on_recommended()) {
        dm_mac_rec before = mac_rec(), after;
        dm_mac_spec spec = g_launch_spec;
        double hz = test_screen_hz();
        display_spec(&spec, s, hz > 0 ? hz : g_scr_hz);
        dm_mac_recommend(&spec, &after);
        changed = dm_picrec_changes_picture(&before, &after);
        if (changed) ok = 0;
    }
    atomic_store(&g_screen_stale, !ok && fixes);
    static double last[4] = { -1 }; const double now[4] = { s.w, s.hc, ok, fixes };
    if (memcmp(last, now, sizeof now)) { memcpy(last, now, sizeof now);
        LOG("picture: this window's screen is %.0fx%.0f px (%s, Native %d); the game started at %d wide (%s): %s", s.w, s.hc, p.full ? "true full screen" : "16:9", nw,
            g_render_w, g_full ? "true full screen" : "16:9", ok ? "still suits it" : fixes ? "restart the game to fit it" : "a restart opens on the main display, not this one: no hint"); }
    DM_EV("screen", "w:u h:u native_w:d render_w:d full:b match:b restart_fixes:b profile_changed:b", (unsigned long long)lround(s.w), (unsigned long long)lround(s.hc), nw, g_render_w, p.full, ok, fixes, changed);
}
double front_display_refresh(char *name, size_t n) {
    pthread_mutex_lock(&g_scr_mu); double hz = g_scr_hz; if (name && n) snprintf(name, n, "%s", g_scr_name); pthread_mutex_unlock(&g_scr_mu); return hz;
}
@implementation DmWinCtl
- (BOOL)windowShouldClose:(NSWindow *)w { (void)w; app_quit("关窗口"); return NO; }
- (void)windowDidResize:(NSNotification *)n { (void)n; layout_game(); }
- (void)windowDidEnterFullScreen:(NSNotification *)n { (void)n; if (getenv("DM_APP")) dm_video_fullscreen_note(1); }   // 设置跟着窗口走（菜单 / ⌃⌘F 切的也算） | the setting follows the window (switching from the menu / ⌃⌘F counts too)
- (void)windowDidExitFullScreen:(NSNotification *)n { (void)n; if (getenv("DM_APP")) dm_video_fullscreen_note(0); }
- (void)windowDidChangeBackingProperties:(NSNotification *)n { (void)n; layout_game(); screen_note(); picture_screen_check(); }
- (void)windowDidChangeScreen:(NSNotification *)n {
    (void)n;
    NSScreen *screen = g_win.screen;
    if (use_display_hint() && g_win.visible && screen.CGDirectDisplayID != kCGNullDirectDisplay) {
        NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
        if (screen == NSScreen.screens.firstObject) [defaults removeObjectForKey:@"DMGameDisplay"];
        else [defaults setInteger:screen.CGDirectDisplayID forKey:@"DMGameDisplay"];
    }
    layout_game(); screen_note(); picture_screen_check();
}
- (void)quit:(id)s { (void)s; app_quit("菜单退出"); }
// 系统来的退出（程序坞「退出」、⌘-Tab 时按 Q、注销 / 重启 / 关机、AppleScript quit）都走 terminate:。没有这个委托方法时 AppKit 直接结束进程，不存盘。
// app_quit 在后台线程上存完盘自己结束进程（dm_host_shutdown 里 _exit），这里一律答「稍后」：注销 / 关机等着这个进程结束，不会像答「取消」那样把注销取消掉；
// 已有一次退出在进行时也一样，等那次结束进程
// Quits coming from the system (Quit in the Dock, Q while Cmd-Tabbing, log out / restart / shut down, AppleScript quit) all go through terminate:. Without this delegate method AppKit ends the process directly, without saving.
// app_quit saves on a background thread and ends the process itself (_exit in dm_host_shutdown), so the answer here is always "later": log out / shut down wait for this process to end, instead of being cancelled as answering "cancel" would;
// the same when a quit is already under way, which will end the process
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)a { (void)a; app_quit("系统退出"); return NSTerminateLater; }
// 系统的「退出」Apple 事件（程序坞「退出」、⌘-Tab 时按 Q、AppleScript quit、注销 / 关机）自己接：窗口上挂着表单（起名 / 数量输入框）时，AppKit 自带的处理把它丢掉，
// applicationShouldTerminate 也不来，输入框开着就退不掉。接过来直接走 app_quit（先按「取消」关掉表单、存盘、自己结束进程）。
// 要在 finishLaunching 之后装（[NSApp run] 里的 finishLaunching 会装上 AppKit 自己的处理）
// The system's "quit" Apple event (Quit in the Dock, Q while Cmd-Tabbing, AppleScript quit, log out / shut down) is handled here: while a sheet (the name / quantity input box) is attached to the window,
// AppKit's own handler drops it and applicationShouldTerminate never comes, so the App could not be quit with the box open. It now goes straight to app_quit (answer "Cancel" to the sheet, save, end the process itself).
// Installed after finishLaunching (the finishLaunching inside [NSApp run] installs AppKit's own handler)
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    (void)n; [[NSAppleEventManager sharedAppleEventManager] setEventHandler:self andSelector:@selector(quitEvent:reply:) forEventClass:kCoreEventClass andEventID:kAEQuitApplication];
}
- (void)quitEvent:(NSAppleEventDescriptor *)e reply:(NSAppleEventDescriptor *)r { (void)e; (void)r; app_quit("系统退出"); }
- (void)keys:(id)s { (void)s; show_keys(); }
// Window > Minimize (Cmd-M): a background test run emulates it, as the control port's app minimize does
- (void)minimize:(id)s { if (bgrun()) emu_minimize(1); else [g_win miniaturize:s]; }
// Minimize is off in full screen (as in other Mac apps) and while minimized; every other item stays on
- (BOOL)validateMenuItem:(NSMenuItem *)it { return it.action != @selector(minimize:) || (g_win && !win_full() && !win_mini()); }
- (void)share:(id)s { (void)s; share_logs_ui(); }
@end
static uint64_t g_btn;
static int g_w, g_a, g_s, g_d;

void *front_metal_layer(void) { return (__bridge void *)g_layer; }
// 原版 16:9 常数，行为不变；DM_GAME_RES=宽x高（主机模式，掌机按 720/900 同比）只供与 iOS 宽屏对拍
// The original game's 16:9 constants, behavior unchanged; DM_GAME_RES=<width>x<height> (docked mode; handheld scaled by 720/900) is only for side-by-side comparison with iOS widescreen
uint64_t front_game_res(int docked) {
    unsigned w, h; const char *e = getenv("DM_GAME_RES");
    if (e && sscanf(e, "%ux%u", &w, &h) == 2) return docked ? (uint64_t)h << 32 | w : (uint64_t)(h * 4 / 5) << 32 | (w * 4 / 5 + 3) / 4 * 4;
    return dm_scr_game_res(g_render_w, g_aspect, g_full, docked);   // dm_screen_mac.c: true full screen at the screen's aspect, else 16:9 (1600x900 by default)
}

static int g_mouse_down;      // 这一笔左键的按下收了（落在画面里）：随后的拖动 / 抬起才交下去 | the press of this left-button gesture was taken (inside the picture): only then are its drags / release passed on
static NSPoint g_test_last;
// PC control mode (dm_kbm.c): in game with the PC interface set, keys run the game's own PC key bindings and the mouse clicks the world as on PC;
// the front end keeps the keyboard-as-controller mapping. Any keyboard or mouse input asks for the PC set, a controller press for the console one (dm_padmode.c)
// The modifiers of the event itself, not the global keyboard state: a synthesized test event must not pick up a Shift the user holds in another app
// (for real events the two are the same)
static int kbm_mods_of(NSEventModifierFlags f) { return (f & NSEventModifierFlagShift ? 1 : 0) | (f & NSEventModifierFlagControl ? 2 : 0) | (f & NSEventModifierFlagOption ? 4 : 0); }
void dm_padmode_request_pc(int pc);
static void kbm_wants_pc(void) { static int ok = -1; if (ok < 0) ok = !getenv("DM_APP_SUPPORT") || (getenv("DM_PC_MODE") && atoi(getenv("DM_PC_MODE")) == 1); if (g_live && ok) dm_padmode_request_pc(1); }   // test copies switch only with DM_PC_MODE=1
static void live_mouse(int op, float x, float y, int mods) {   // the Mac pointer path, or the PC input layer in PC mode (op 0 down 1 drag 2 up 3 hover; mods = the event's kbm_mods_of)
    kbm_wants_pc();
    if (dm_kbm_live()) { dm_kbm_mouse(op == 0 ? 1 : op == 2 ? 2 : 0, x, y, op == 1, mods); return; }
    dm_touch_host_live(op, x, y);
}   // 合成鼠标脚本：上一条带坐标的指令落在视图里的点（dragto 从这里起拖） | synthetic mouse script: the point in the view where the last instruction with coordinates landed (dragto starts dragging from here)
static int g_wheel;   // 滚轮：+1 / −1 = 右摇杆向上 / 向下推一小会儿（原版手柄版用右摇杆滚列表） | Wheel: +1 / -1 = push the right stick up / down for a short while (the original gamepad UI scrolls lists with the right stick)
static float g_kbm_x = .5f, g_kbm_y = .5f;   // the last pointer point (interface-normalized): where right / other buttons and the wheel act in PC mode
static void kbm_event_point(NSEvent *e) {   // PC mode: a right / other button event's own point, converted as the left button's (picture, then the interface band in true full screen)
    NSView *v = g_view; NSRect gr = game_rect(); if (!v || gr.size.width <= 0 || gr.size.height <= 0) return;
    NSPoint p = [v convertPoint:e.locationInWindow fromView:nil];
    float nx = (float)((p.x - gr.origin.x) / gr.size.width), ny = (float)(1.0 - (p.y - gr.origin.y) / gr.size.height);
    if (g_full) { float vx, uy; full_ui_point(gr, nx, ny, &vx, &uy); g_kbm_x = vx; g_kbm_y = uy; }
    else { g_kbm_x = nx < 0 ? 0 : nx > 1 ? 1 : nx; g_kbm_y = ny < 0 ? 0 : ny > 1 ? 1 : ny; }
}
// PC mode pointer: macOS draws the game's own PC cursor, the gauntlet (frame 0 of cursor/ohand.sprite, which gen_romfs_overlay.py writes beside the
// overlay as pc_cursor.png), over the game window while the PC interface set is on screen; the arrow otherwise, and when the overlay has no picture.
// Its size is a share of the interface band's height on screen (dm_scr_cursor_pt: the gauntlet about one inventory cell tall; on a 16:10 screen the 16:9
// band, not the whole picture), so it keeps its place in the interface at any render resolution, window size or display scaling; it is redrawn at
// the screen's pixel density, so it stays smooth on a Retina screen
static NSCursor *pc_hand(void) {
    static NSBitmapImageRep *rep; static NSPoint tip; static int tried; static NSCursor *cur; static CGFloat cur_h, cur_sc;
    if (!tried) { tried = 1; const char *ov = getenv("DM_ROMFS_OVERLAY");
        NSData *d = ov ? [NSData dataWithContentsOfFile:[@(ov) stringByAppendingPathComponent:@"pc_cursor.png"]] : nil;
        rep = d ? (NSBitmapImageRep *)[NSBitmapImageRep imageRepWithData:d] : nil;
        if (rep) { NSInteger best = NSIntegerMax;   // the hot spot is the fingertip: the opaque pixel nearest the top left corner
            for (NSInteger y = 0; y < rep.pixelsHigh; y++) for (NSInteger x = 0; x < rep.pixelsWide; x++) if (x + y < best && [rep colorAtX:x y:y].alphaComponent > .5) { best = x + y; tip = NSMakePoint(x, y); }
            LOG("PC cursor: the game's gauntlet, %ldx%ld px, tip %.0f,%.0f", (long)rep.pixelsWide, (long)rep.pixelsHigh, tip.x, tip.y); } }
    if (!rep) return nil;
    NSRect gr = game_rect(); CGFloat h = dm_scr_cursor_pt(gr.size.width, gr.size.height), sc = backing_scale();   // points
    if (!cur || h != cur_h || sc != cur_sc) {
        CGFloat s = h / rep.pixelsHigh; NSSize pt = NSMakeSize(round(rep.pixelsWide * s), h);
        NSBitmapImageRep *r = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:(NSInteger)(pt.width * sc) pixelsHigh:(NSInteger)(pt.height * sc) bitsPerSample:8
                                                                 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
        NSImage *src = [[NSImage alloc] initWithSize:NSMakeSize(rep.pixelsWide, rep.pixelsHigh)]; [src addRepresentation:rep];
        [NSGraphicsContext saveGraphicsState]; NSGraphicsContext *g = [NSGraphicsContext graphicsContextWithBitmapImageRep:r]; NSGraphicsContext.currentContext = g; g.imageInterpolation = NSImageInterpolationHigh;
        [src drawInRect:NSMakeRect(0, 0, r.pixelsWide, r.pixelsHigh) fromRect:NSZeroRect operation:NSCompositingOperationCopy fraction:1];
        [NSGraphicsContext restoreGraphicsState];
        r.size = pt; NSImage *im = [[NSImage alloc] initWithSize:pt]; [im addRepresentation:r];
        cur = [[NSCursor alloc] initWithImage:im hotSpot:NSMakePoint(tip.x * s, tip.y * s)]; cur_h = h; cur_sc = sc;
        LOG("PC cursor: %.0f pt tall at %.0fx (picture %.0f pt)", h, sc, game_rect().size.height); }
    return cur;
}
static void pc_cursor_sync(void) {   // main thread, from the pointer monitor and a quarter-second timer (mode changes, window size)
    static BOOL on; NSWindow *w = g_view.window; NSCursor *hand = nil;
    BOOL want = dm_padmode_pc() && NSApp.isActive && w.isKeyWindow && !text_input_up() && NSPointInRect([g_view convertPoint:w.mouseLocationOutsideOfEventStream fromView:nil], g_view.bounds) && (hand = pc_hand());
    if (want) { if (NSCursor.currentCursor != hand) [hand set]; if (!on) LOG("PC cursor: on"); on = YES; }
    else if (on) { on = NO; if (NSApp.isActive) [NSCursor.arrowCursor set]; }
}
static void push(void) {
    int32_t lx = (g_d - g_a) * 32767, ly = (g_w - g_s) * 32767;
    dm_input_set(g_btn, lx, ly, 0, g_wheel * 32767);
}
static int key_bit(unsigned short code) {
    switch (code) {
        case 38: return 0;  case 40: return 1;  case 32: return 2;  case 34: return 3;    // J K U I → A B X Y
        case 3: return 4;   case 5: return 5;                                            // F G → 按摇杆 | F G → press stick
        case 12: return 6;  case 14: return 7;  case 6: return 8;   case 8: return 9;    // Q E Z C → L R ZL ZR
        case 36: return g_live ? 40 : 10; case 48: return 11;                            // 回车 Tab → + −（App 形态：回车交给 touch_mac.c 按当前页决定是 ＋ 还是确认，见那里） | Return Tab -> + - (App form: Return is handed to touch_mac.c, which decides by the current page whether it is + or confirm, see there)
        case 24: case 69: return 10;                                                     // = 键（＋ 那个键）、小键盘 + → ＋ | the = key (the one with +) and keypad + -> +
        case 49: return 0;                                                               // 空格 → A（确认） | Space -> A (confirm)
        case 53: return g_live ? 41 : -1;                                                // Esc → 返回（App 形态；局内没有面板时是开功能页，touch_mac.c） | Esc -> back (App form; with no panel open in game it opens the function page, touch_mac.c)
        case 123: return 12; case 126: return 13; case 124: return 14; case 125: return 15; // ← ↑ → ↓
    }
    return -1;
}
static void on_key(NSEvent *e, int down) {
    unsigned short c = e.keyCode;
    if (g_live) { kbm_wants_pc(); if (dm_kbm_live()) {
        if (g_w | g_a | g_s | g_d | (int)(g_btn != 0)) { g_w = g_a = g_s = g_d = 0; g_btn = 0; push(); }   // nothing stays held on the virtual controller
        if (!e.isARepeat || !down) dm_kbm_key(dm_kbm_vk_from_mac(c), down, kbm_mods_of(e.modifierFlags)); return; } }
    switch (c) { case 13: g_w = down; break; case 0: g_a = down; break; case 1: g_s = down; break; case 2: g_d = down; break; }
    int b = key_bit(c);
    if (down && (b >= 0 || c == 13 || c <= 2)) dm_padmode_request_glyph(DM_GLYPH_KBD);   // 按了游戏用的键：键位图标换成键盘键帽（鼠标移动 / 点击不算） | a key used by the game was pressed: switch the key icons to keyboard key caps (mouse moves / clicks do not count)
    if (b >= 0) g_btn = down ? (g_btn | 1ull << b) : (g_btn & ~(1ull << b));
    push();
}

// Why the game window lost key status (the `cause` of `app state=resign`): its own sheet, another app taking the front, minimize, or another window of ours
static const char *resign_cause(void) {
    return g_win.attachedSheet ? "sheet" : !NSApp.isActive ? "app" : g_win.miniaturized ? "minimize" : "window";
}
// Desk changes as `desk` events (event_stream.md), so a test harness can tell whether a run kept the front and saw the screen as a player would:
// this app coming to the front or leaving it, another app activating, a Space switch, display sleep and the login session going inactive (fast user switching, lock).
// Notifications only: no window-list polling and no screen reads. The log line is written for test runs only (DM_TEST_BGRUN set): a player's log never
// lists the other apps they use
static void desk_ev(const char *what, const char *by) {
    if (getenv("DM_TEST_BGRUN")) LOG("desk: %s%s%s", what, by ? " by " : "", by ?: "");
    DM_EV("desk", "what:s by:s", what, by);
}
static double g_launch_t, g_sheet_t;   // CACurrentMediaTime of the window's creation and of the last sheet beginning (background-run guard)
static void desk_watch(void) {
    NSNotificationCenter *nc = NSNotificationCenter.defaultCenter, *wc = NSWorkspace.sharedWorkspace.notificationCenter;
    [nc addObserverForName:NSApplicationDidBecomeActiveNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; desk_ev("front", "self");
        // A background run that comes to the front by itself (within 3 s of launch, or 1 s of a sheet beginning) is a bug of this mode: say so in red and give
        // the front back at once. A later activation is the user's own (Dock icon, Cmd-Tab): only logged, never fought
        double now = CACurrentMediaTime();
        if (bgrun() && (now - g_launch_t < 3 || now - g_sheet_t < 1)) { LOG("【红】background run came to the front by itself (%.2f s after launch) | handing the front back", now - g_launch_t); [NSApp deactivate]; } }];
    [nc addObserverForName:NSApplicationDidResignActiveNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; desk_ev("back", "self"); }];
    [wc addObserverForName:NSWorkspaceDidActivateApplicationNotification object:nil queue:nil usingBlock:^(NSNotification *n) {
        NSRunningApplication *a = n.userInfo[NSWorkspaceApplicationKey]; if (!a || a.processIdentifier == getpid()) return;
        desk_ev("other_app", (a.bundleIdentifier ?: a.localizedName ?: @"?").UTF8String); }];
    [wc addObserverForName:NSWorkspaceActiveSpaceDidChangeNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; desk_ev("space", NULL); }];
    [wc addObserverForName:NSWorkspaceScreensDidSleepNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; desk_ev("screens_sleep", NULL); }];
    [wc addObserverForName:NSWorkspaceScreensDidWakeNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; desk_ev("screens_wake", NULL); }];
    [wc addObserverForName:NSWorkspaceSessionDidResignActiveNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; desk_ev("session_off", NULL); }];
    [wc addObserverForName:NSWorkspaceSessionDidBecomeActiveNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n; desk_ev("session_on", NULL); }];
}

// Lifecycle handler bodies (hle.h / dm.h): focus lost -> 2, focus regained -> 1; minimized -> 3 + audio paused + GPU suspended, restored -> resume.
// AppKit's notifications call them with emu = 0; a background run calls them with emu = 1 at the moments AppKit would (launch, sheets, minimize)
static int g_key_emu;   // a background run's emulated key state (its window never becomes key in AppKit)
static int win_key_now(void) { return bgrun() ? g_key_emu : g_win.isKeyWindow; }   // whether the game window is key now, real or emulated
static void key_lost(const char *cause, int emu) {   // focus lost: clear the keys held on keyboard and controller (their releases will not arrive)
    DM_EV("app", "state:s cause:s emu:b", "resign", cause, emu); if (emu) g_key_emu = 0;
    if (!win_mini() && !atomic_load(&g_quitting)) dm_focus_set(2);
    g_btn = 0; g_w = g_a = g_s = g_d = 0; push(); { void dm_gamepad_reset(void); dm_gamepad_reset(); }
}
static void key_gained(int emu) { DM_EV("app", "state:s emu:b", "active", emu); if (emu) g_key_emu = 1; dm_focus_set(1); }
// Minimize: the guest clock freezes too (as when iOS goes to the background). Otherwise the game thread is blocked at the graphics suspend while the wall clock keeps running,
// and on restore the main loop catches up on every tick of the minimized period in one burst -- the character stands still while monsters keep attacking (a death in Hardcore is permanent)
static void mini_enter(int emu) {
    void guest_clock_freeze_for(int reason, int on); uint64_t guest_ns(void); void dm_game_state_background(int);
    dm_focus_set(3); dm_audio_suspend(1); guest_clock_freeze_for(1, 1); dm_gfx_suspend(1); LOG("窗口：最小化（客体时钟 %.3f s，冻结）%s", guest_ns() / 1e9, emu ? " (emulated)" : "");
    DM_EV("app", "state:s emu:b", "minimized", emu); dm_game_state_background(1);
}
static void mini_leave(int emu) {
    void guest_clock_freeze_for(int reason, int on); uint64_t guest_ns(void); void dm_game_state_background(int);
    if (emu) g_mini_emul = 0;
    dm_gfx_suspend(0); guest_clock_freeze_for(1, 0); dm_audio_suspend(0); dm_focus_set(2); LOG("窗口：恢复（客体时钟 %.3f s）%s", guest_ns() / 1e9, emu ? " (emulated)" : "");
    DM_EV("app", "state:s emu:b", "restored", emu); dm_game_state_background(0);
}
// Occlusion (the window wholly covered, its occlusion state without Visible): the system gives a hidden window no display-link callbacks, so frames are
// discarded (mtl_present_discard, as the iOS background save wait does) and the game loop slows to DM_HIDDEN_HZ (mtl_present_idle_set, hle_nvn.c),
// unless a quit is saving; game logic, audio and focus go on. DM_OCCL=0 turns the handling off (comparisons). A background run calls it only for the
// virtual test cover (emu = 1): its off-screen window's real occlusion never starts the slow loop
static int g_occl_on = 1;
static void occl_apply(int hidden, int emu) {
    void mtl_present_discard(int on), mtl_present_idle_set(int on);
    LOG("前端：窗口%s（遮挡处理%s）%s", hidden ? "整个被盖住 / 不可见" : "露出来了", g_occl_on ? "开" : "关 DM_OCCL=0", emu ? " (virtual cover)" : "");
    DM_EV("app", "state:s emu:b", hidden ? "occluded" : "visible", emu);
    if (g_occl_on) { mtl_present_discard(hidden); mtl_present_idle_set(hidden && !atomic_load(&g_quitting)); }
}

// Background runs: the window class, its off-screen placement and emulated full screen
static NSSize g_emu_win;   // the windowed content size AppKit would give the titled window on the pinned screen
@interface DmWindow : NSWindow @end
static void emu_full_toggle(void);
// Off every screen: left of the union of all screens, at the given content size (a borderless window's frame is its content)
static NSPoint bg_origin(NSSize sz) {
    CGFloat minx = INFINITY; for (NSScreen *s in NSScreen.screens) minx = fmin(minx, s.frame.origin.x); if (!isfinite(minx)) minx = 0;
    return NSMakePoint(minx - sz.width - 4000, dm_screen().frame.origin.y);
}
@implementation DmWindow
- (BOOL)canBecomeKeyWindow { return bgrun() ? NO : [super canBecomeKeyWindow]; }
- (BOOL)canBecomeMainWindow { return bgrun() ? NO : [super canBecomeMainWindow]; }
- (NSRect)constrainFrameRect:(NSRect)r toScreen:(NSScreen *)s { return bgrun() ? r : [super constrainFrameRect:r toScreen:s]; }   // the off-screen origin sticks
// Pinned off screen whatever moves it: AppKit moves a sheet's parent window onto the screen so the sheet can be seen (measured: the name sheet brought the
// game window and the sheet partly onto the screen for its whole life); every move keeps the requested size at the off-screen origin
- (void)setFrame:(NSRect)f display:(BOOL)d { if (bgrun()) f.origin = bg_origin(f.size); [super setFrame:f display:d]; }
- (void)setFrame:(NSRect)f display:(BOOL)d animate:(BOOL)a { if (bgrun()) f.origin = bg_origin(f.size); [super setFrame:f display:d animate:a]; }
- (void)setFrameOrigin:(NSPoint)p { [super setFrameOrigin:bgrun() ? bg_origin(self.frame.size) : p]; }
- (void)setFrameTopLeftPoint:(NSPoint)p { if (bgrun()) [super setFrameOrigin:bg_origin(self.frame.size)]; else [super setFrameTopLeftPoint:p]; }
// One override catches every route into full screen: Display Mode at launch, DM_TEST_FULLSCREEN_AT, the options page (front_video_fullscreen) and the menu
- (void)toggleFullScreen:(id)sender { if (bgrun()) emu_full_toggle(); else [super toggleFullScreen:sender]; }
@end
// The windowed content size: a titled window (never ordered in) of the product's size, centred on the pinned screen and constrained to it as AppKit does when
// it orders the window in, so the windowed picture is the same as in front
static NSSize emu_window_size(NSRect content, NSWindowStyleMask sm) {
    NSScreen *sc = dm_screen();
    NSWindow *t = [[NSWindow alloc] initWithContentRect:content styleMask:sm backing:NSBackingStoreBuffered defer:YES screen:sc]; t.releasedWhenClosed = NO;
    t.contentMinSize = NSMakeSize(640, floor(640 / g_aspect)); t.contentAspectRatio = NSMakeSize(1280, 1280 / g_aspect);
    [t center];
    NSRect f = [t constrainFrameRect:t.frame toScreen:sc];
    return [t contentRectForFrameRect:f].size;
}
static NSSize full_size(void) { NSScreen *sc = dm_screen(); return NSMakeSize(sc.frame.size.width, sc.frame.size.height - sc.safeAreaInsets.top); }   // what real full screen gives
static void bg_place(NSSize sz) {
    NSPoint o = bg_origin(sz); NSRect f = NSMakeRect(o.x, o.y, sz.width, sz.height);
    if (!NSEqualRects(f, g_win.frame)) [g_win setFrame:f display:NO];
}
// Emulated full screen: the screen's full-screen content area (the band below the notch on a notched MacBook), off screen, through the same layout path and
// delegate callbacks as real full screen; no Space switch and no animation
static void emu_full_toggle(void) {
    int on = !g_emul_full; g_emul_full = on;   // first, so layout_game's window event says full
    bg_place(on ? full_size() : g_emu_win);
    LOG("window: %s emulated full screen (background run), content %.0fx%.0f", on ? "entered" : "left", g_win.frame.size.width, g_win.frame.size.height);
    NSNotification *n = [NSNotification notificationWithName:on ? NSWindowDidEnterFullScreenNotification : NSWindowDidExitFullScreenNotification object:g_win];
    id<NSWindowDelegate> d = g_win.delegate;
    if (on && [d respondsToSelector:@selector(windowDidEnterFullScreen:)]) [d windowDidEnterFullScreen:n];
    if (!on && [d respondsToSelector:@selector(windowDidExitFullScreen:)]) [d windowDidExitFullScreen:n];
}

// One grab of the next live present (nvn_mtl.m mtl_grab_next_present: the same encoding as the present) written as a PNG: what the player sees, bars
// and the picture's placement in the window included, not the game's output texture. The on-screen keyboard is a layer above the picture, not in the
// presented image, so it is composited on top. Main thread; used by DM_TEST_PRESENT_SHOT and the control port's fe pshot
static void present_shot(NSString *path) {
    void mtl_grab_next_present(void (^cb)(CGImageRef img));
    NSSize vb = g_view.bounds.size; NSRect gr = game_rect(); double fy = 0, fh = 1; ui_rect_frac(&fy, &fh);
    CGRect kr; CGImageRef kimg = dm_vkbd_ui_snapshot(&kr);
    mtl_grab_next_present(^(CGImageRef img0) { if (!img0) { LOG("【红】present shot: %s was not taken", path.UTF8String); if (kimg) CGImageRelease(kimg); return; }
        CGImageRef img = CGImageRetain(img0);
        if (kimg) { size_t W = CGImageGetWidth(img0), H = CGImageGetHeight(img0); double sc = W / gr.size.width;
            CGColorSpaceRef cs = CGColorSpaceCreateWithName(kCGColorSpaceSRGB); CGContextRef c = CGBitmapContextCreate(NULL, W, H, 8, 0, cs, (CGBitmapInfo)kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little); CGColorSpaceRelease(cs);
            if (c) { CGContextDrawImage(c, CGRectMake(0, 0, W, H), img0); CGContextDrawImage(c, CGRectMake(kr.origin.x * sc, H - (kr.origin.y + kr.size.height) * sc, kr.size.width * sc, kr.size.height * sc), kimg);
                CGImageRelease(img); img = CGBitmapContextCreateImage(c); CGContextRelease(c); }
            CGImageRelease(kimg); }
        CGImageDestinationRef d = CGImageDestinationCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:path], (__bridge CFStringRef)@"public.png", 1, NULL);
        if (d) { CGImageDestinationAddImage(d, img, NULL); CGImageDestinationFinalize(d); CFRelease(d); }
        LOG("present shot: %s %zux%zu (content %.0fx%.0f pt, picture %.0fx%.0f pt at (%.0f,%.0f), interface band y %.3f height %.3f, %s%s)", path.UTF8String, CGImageGetWidth(img), CGImageGetHeight(img),
            vb.width, vb.height, gr.size.width, gr.size.height, gr.origin.x, gr.origin.y, fy, fh, dm_uiscreen_ingame() ? "in a run" : "out of a run", kimg ? ", on-screen keyboard composited" : "");
        CGImageRelease(img); });
}
typedef struct { void (*fn)(void); } guest_arg;
// 游戏自己退出（nnMain 返回）：走与关窗口相同的收尾——等这一局还排着的 iCloud 上传，再 dm_host_shutdown（停预取、暂停声音、挂起图形，_exit）。
// 原先在客体线程上直接 exit(0)：跳过 dm_host_shutdown，排着的上传被掐掉，atexit / C++ 析构跑的时候主线程与出图线程还在动。
// 这时游戏已经不拍了，没有能存的盘（不调 dm_save_wait）。dm_host_shutdown 返回 = 已有一次退出在进行（关窗口等），由那次结束进程
// The game exiting by itself (nnMain returned): the same wrap-up as closing the window -- wait for this run's still-queued iCloud upload, then dm_host_shutdown (stop prefetch, pause audio, suspend graphics, _exit).
// It used to call exit(0) right on the guest thread: dm_host_shutdown was skipped, the queued upload was cut off, and atexit / C++ destructors ran while the main and present threads were still busy.
// The game no longer ticks at this point, so there is nothing to save (no dm_save_wait). dm_host_shutdown returning = a quit is already under way (window closed etc.), and that one ends the process
static void *guest_tramp(void *p) {
    static char alt[65536];                       // 信号备用栈是每线程的；崩溃打印要在客体线程上也生效 | The signal alternate stack is per thread; crash printing must also work on the guest thread
    stack_t ss = {.ss_sp = alt, .ss_size = sizeof alt}; sigaltstack(&ss, 0);
    ((guest_arg *)p)->fn(); LOG("客体线程结束：游戏自己退出 → 有序收尾");
    { int dm_cloud_flush_wait(double sec); dm_cloud_flush_wait(10); }
    dm_host_shutdown("客体线程结束");
    return NULL;
}

void front_run(void (*guest)(void)) {
    if (!getenv("DM_WINDOW")) { gpulost_notice(); guest(); return; }
    @autoreleasepool {
        int bg = bgrun(); g_launch_t = CACurrentMediaTime();
        // A background run kills AppKit's own launch activation request at its source: argv words (dmhost's product path, main, sdk) are not opened as
        // documents. Merged into the argument domain (the Mac App has already set ApplePersistenceIgnoreState there)
        if (bg) { NSUserDefaults *ud = NSUserDefaults.standardUserDefaults; NSMutableDictionary *ad = [[ud volatileDomainForName:NSArgumentDomain] mutableCopy] ?: [NSMutableDictionary dictionary];
            ad[@"NSTreatUnknownArgumentsAsOpen"] = @"NO"; [ud setVolatileDomain:ad forName:NSArgumentDomain]; }
        [NSApplication sharedApplication];
        // A background run stays Regular too: accessory / prohibited apps with nothing visible get the Background role (timers ~100 ms late). Only for its first second is it
        // prohibited: launched from the frontmost app (the terminal or desktop app running the tests), the system gives it the front about 0.2 s in, whatever the arguments,
        // and an accessory app is no exception (tried: 1 launch of 3 with the test app in front, none of 3 with this)
        [NSApp setActivationPolicy:bg ? NSApplicationActivationPolicyProhibited : NSApplicationActivationPolicyRegular];
        if (bg) dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 1 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{ [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular]; });
        (void)scr_launch(); full_setup(); render_setup();   // the launch screen is read before the window exists (scr_launch)
        // The first window: 1280 points wide in the picture's shape, fitted inside the screen's visible area below its title bar (dm_scr_fit_window),
        // so it opens whole, with no bars; AppKit used to clamp a 1280 x 720 window on a 1280 x 720 pt screen to 1280 x 658 and the picture sat
        // in a 1170-wide pillarbox (COL-7)
        NSWindowStyleMask sm = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable;   // minimizable: Window > Minimize
        NSScreen *home = dm_screen(); double cw = 1280, ch = floor(1280 / g_aspect);
        CGFloat tb = [NSWindow frameRectForContentRect:NSMakeRect(0, 0, 100, 100) styleMask:sm].size.height - 100;
        if (home) dm_scr_fit_window(g_aspect, home.visibleFrame.size.width, home.visibleFrame.size.height - tb, &cw, &ch);
        NSRect r = NSMakeRect(0, 0, cw, ch);
        LOG("window: first content %.0fx%.0f pt (the screen's visible area %.0fx%.0f pt below a %.0f pt title bar)", cw, ch, home.visibleFrame.size.width, home.visibleFrame.size.height, tb);
        if (bg) { g_emu_win = r.size = emu_window_size(r, sm); sm = NSWindowStyleMaskBorderless; }   // background: borderless (never key), at the size AppKit gives the titled window
        NSWindow *win = [[DmWindow alloc] initWithContentRect:r styleMask:sm backing:NSBackingStoreBuffered defer:NO screen:home];
        win.title = @"D2R Metal"; win.restorable = NO; g_win = win; g_dm_ctl_app_fn = ctl_app;
        NSView *v = win.contentView; g_view = v;
        v.wantsLayer = YES; v.layer.backgroundColor = CGColorGetConstantColor(kCGColorBlack);
        win.collectionBehavior = NSWindowCollectionBehaviorFullScreenPrimary; win.contentMinSize = NSMakeSize(640, floor(640 / g_aspect)); win.contentAspectRatio = NSMakeSize(1280, 1280 / g_aspect);   // resizing keeps the picture filling the window
        // Background: on every Space (its display link keeps ticking when the user switches Spaces or opens a full-screen app), out of Mission Control,
        // Cmd-` cycling and the Stage Manager layout
        if (bg) { win.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary | NSWindowCollectionBehaviorIgnoresCycle |
                                           NSWindowCollectionBehaviorFullScreenNone | NSWindowCollectionBehaviorCanJoinAllApplications;
                  win.hasShadow = NO; win.excludedFromWindowsMenu = YES; bg_place(r.size); }
        static DmWinCtl *ctl; ctl = [DmWinCtl new]; win.delegate = ctl; NSApp.delegate = ctl;
        g_layer = [CAMetalLayer layer];
        g_layer.device = MTLCreateSystemDefaultDevice();
        g_layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
        g_layer.contentsScale = win.backingScaleFactor;
        layer_color(dm_video_get("color") == 1);
        [v.layer addSublayer:g_layer]; layout_game();
        dm_vkbd_ui_set_host(vkbd_where);
        if (!bg) [win center];
        else if (fabs(win.backingScaleFactor - dm_screen().backingScaleFactor) > 0.01)   // a window on no screen takes its scale from elsewhere: never run with a picture unlike the screen's
            LOG("【红】background run: the off-screen window's backing scale %.1f differs from the screen's %.1f", win.backingScaleFactor, dm_screen().backingScaleFactor);
        g_live = getenv("DM_APP") || getenv("DM_TOUCH_LIVE"); if (g_live) dm_touch_host_live_enable();
        if (g_live) {
            win.acceptsMouseMovedEvents = YES;
            [v addTrackingArea:[[NSTrackingArea alloc] initWithRect:NSZeroRect options:NSTrackingMouseEnteredAndExited | NSTrackingActiveInKeyWindow | NSTrackingInVisibleRect owner:v userInfo:nil]];
            [NSTimer scheduledTimerWithTimeInterval:0.25 repeats:YES block:^(NSTimer *t) { (void)t; pc_cursor_sync(); }];   // the PC cursor follows mode changes and the window size without pointer motion
        }
        { // Menu bar: application (Quit Cmd-Q) / View (Full Screen Ctrl-Cmd-F) / Window (Minimize Cmd-M) / Help (key mapping, Share Log)
          NSMenu *bar = [NSMenu new];
          NSMenu *(^add)(const char *) = ^NSMenu *(const char *t) { NSMenuItem *it = [NSMenuItem new]; [bar addItem:it]; NSMenu *m = [[NSMenu alloc] initWithTitle:@(t)]; it.submenu = m; return m; };
          [[add("") addItemWithTitle:@(ui("dmAppQuit")) action:@selector(quit:) keyEquivalent:@"q"] setTarget:ctl];
          NSMenuItem *fs = [add(ui("dmAppMenuView")) addItemWithTitle:@(ui("dmAppFullscreen")) action:@selector(toggleFullScreen:) keyEquivalent:@"f"]; fs.keyEquivalentModifierMask = NSEventModifierFlagControl | NSEventModifierFlagCommand;
          // Window: Minimize only, targeted at the window controller like the other items, so it works (and can be tested) without the App in front;
          // DmWinCtl validateMenuItem: disables it in full screen and while minimized. NSApp.windowsMenu is not set, so AppKit adds no window list
          { NSMenu *wm = add(ui("dmAppMenuWindow")); [[wm addItemWithTitle:@(ui("dmAppMinimize")) action:@selector(minimize:) keyEquivalent:@"m"] setTarget:ctl]; }
          { NSMenu *hm = add(ui("dmAppMenuHelp")); [[hm addItemWithTitle:@(ui("dmAppKeysTitle")) action:@selector(keys:) keyEquivalent:@""] setTarget:ctl]; [[hm addItemWithTitle:@(ui("dmAppShareLog")) action:@selector(share:) keyEquivalent:@""] setTarget:ctl]; }
          NSApp.mainMenu = bar; }
        { void dm_gamepad_start(void (*on_mode)(int pad)), dm_gamepad_on_press(void (*fn)(void)); dm_gamepad_start(NULL); dm_gamepad_on_press(text_input_handoff_pad); }   // 手柄（与 iOS 壳共用 ios/Sources/dm_gamepad.m）：连上即用，与键盘并存 | Gamepad (ios/Sources/dm_gamepad.m, shared with the iOS shell): works as soon as it is connected, alongside the keyboard
        // Background: ordered in behind everything, never made key, no activation; the launch's key gain is emulated, so the stream has the same shape
        // as the foreground's `app active` at about 0.2 s (focus is already 1)
        if (bg) { [win orderBack:nil]; dispatch_async(dispatch_get_main_queue(), ^{ key_gained(1); }); }
        // Background: the system reports no presented time for an off-screen window; the link's target timestamps stand in (nvn_mtl.m, nvn_presproj.h)
        if (bg) { void mtl_present_project(int on); mtl_present_project(1); }
        // Background: no App Nap. An app whose only window is off screen gets napped: its timers are coalesced (measured: the test input's 50 ms waits ran
        // about twice as long, so fe lines queued behind a `unit` wait went out late, together). The activity lasts for the run; idle system sleep is allowed
        if (bg) { static id act; act = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep | NSActivityLatencyCritical reason:@"background test run"]; (void)act; }
        else [win makeKeyAndOrderFront:nil];
        screen_note(); picture_screen_check(); gpulost_notice();
        [NSNotificationCenter.defaultCenter addObserverForName:NSApplicationDidChangeScreenParametersNotification object:nil queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *n) { (void)n; screen_note(); picture_screen_check();
            if (bgrun()) bg_place(g_emul_full ? full_size() : g_emu_win); }];   // a display change may move a window that sits off every screen: put it back
        if (!bg) [NSApp activateIgnoringOtherApps:YES];
        // 启动即全屏：选项页「显示模式」是全屏（dm_video.c 的 mode；旧版偏好 StartFullScreen 首次启动时接过来）。全屏测试开关（DM_TEST_FULLSCREEN_AT）在时不理它，
        // 来回切的时刻表才不被打乱。等运行循环转起来再切，窗口那时已上屏
        // Start in full screen: the options page "Display Mode" is Fullscreen (mode in dm_video.c; the older StartFullScreen preference is taken over on first boot). Ignored with the full-screen test switch
        // (DM_TEST_FULLSCREEN_AT) so its toggle schedule stays intact. The switch waits for the run loop, when the window is on screen.
        if (getenv("DM_APP") && !getenv("DM_TEST_FULLSCREEN_AT") && dm_video_get("mode") == 1) {
            LOG("窗口：启动即全屏（显示模式 = 全屏） | window: starts in full screen (Display Mode = Fullscreen)");
            dispatch_async(dispatch_get_main_queue(), ^{ if (!win_full()) [win toggleFullScreen:nil]; });
        }
        [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskKeyDown | NSEventMaskKeyUp handler:^NSEvent *(NSEvent *e) {
            if (e.window != win) return e;   // 只吃游戏窗口的键；软键盘输入框等其他窗口照常收字 | Only swallow keys for the game window; other windows such as the software keyboard input box receive typing as usual
            if (dm_vkbd_ui_active() && !(e.modifierFlags & NSEventModifierFlagCommand)) {   // 手柄屏幕键盘开着时键盘有输入：回车 = 确定、Esc = 取消，别的键把这一下记进去（打的字、退格）再收起屏幕键盘、换成表单；松开照交给游戏，之前按着的键不会卡住 | keyboard input while the on-screen keyboard is open: Return = OK, Esc = cancel, any other key is applied (typed character, backspace), then the on-screen keyboard closes and the sheet takes over; releases still go to the game so keys held before are not left stuck
                if (e.type == NSEventTypeKeyUp) { on_key(e, 0); return nil; }
                unsigned short kc = e.keyCode;
                if (kc == 36 || kc == 76 || kc == 53) { dm_vkbd_ui_key(kc == 53 ? DM_VKBD_KEY_CANCEL : DM_VKBD_KEY_OK, NULL); return nil; }
                if (kc == 51) dm_vkbd_ui_key(DM_VKBD_KEY_BACK, NULL); else if (kc < 123 || kc > 126) dm_vkbd_ui_key(DM_VKBD_KEY_TEXT, e.characters.UTF8String);
                dm_padmode_request_glyph(DM_GLYPH_KBD); dm_vkbd_ui_handoff();
                return nil;
            }
            if (e.modifierFlags & NSEventModifierFlagCommand) { if (e.type == NSEventTypeKeyUp) on_key(e, 0); return e; }   // 带 ⌘ 的按下留给菜单（⌘Q、⌃⌘F）；松开照样记上（按着 W 时按住 ⌘ 再松开 W，原先松开收不到、角色一直走） | Key presses with ⌘ are left to the menu (⌘Q, ⌃⌘F); releases are still recorded (releasing W while ⌘ was held used to be missed, and the character kept walking)
            if (!e.isARepeat) on_key(e, e.type == NSEventTypeKeyDown);
            return nil;   // 吃掉，免得系统提示音 | Swallow it to avoid the system beep
        }];
        // 左键沿用单点触屏；Mac App 的无按键悬停只交坐标，复用同一套窗口 / 全屏换算，不合成点击。
        // Left clicks reuse single-point touch; Mac App button-free hover only submits coordinates using the same window / full-screen conversion, without synthesizing clicks.
        [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskLeftMouseDown | NSEventMaskLeftMouseDragged | NSEventMaskLeftMouseUp | NSEventMaskMouseMoved | NSEventMaskMouseExited | NSEventMaskRightMouseDragged | NSEventMaskOtherMouseDragged handler:^NSEvent *(NSEvent *e) {
            if (e.window != win) return e;
            pc_cursor_sync();
            if (dm_vkbd_ui_active() && e.type != NSEventTypeLeftMouseUp) {   // 手柄屏幕键盘开着时鼠标点了：收起屏幕键盘、换成表单；悬停 / 拖动不交给游戏 | a mouse click while the on-screen keyboard is open: it closes and the sheet takes over; hover / drags do not go to the game
                if (e.type == NSEventTypeLeftMouseDown) dm_vkbd_ui_handoff();
                return e.type == NSEventTypeLeftMouseDown || e.type == NSEventTypeLeftMouseDragged ? nil : e; }
            if (text_input_up() && e.type != NSEventTypeLeftMouseUp) return e;   // 输入框表单开着：按下 / 拖动 / 悬停交还系统（点不进游戏窗口），抬起照收，免得之前按下的那一下收不回 | input box sheet open: presses / drags / hover go back to the system (the game window takes no clicks); a release is still taken so an earlier press is not left held
            BOOL hover = e.type == NSEventTypeMouseMoved || e.type == NSEventTypeMouseExited || e.type == NSEventTypeRightMouseDragged || e.type == NSEventTypeOtherMouseDragged;   // a move with the right / middle button held moves the pointer too (PC mode: a held right skill follows it)
            if (hover && getenv("DM_TEST_HOVER_LOG")) LOG("鼠标悬停输入：类型 %ld", (long)e.type);
            if (hover && !g_live) return e;
            if (e.type == NSEventTypeMouseExited) { dm_touch_host_live(3, -1, -1); return e; }
            if (e.type == NSEventTypeLeftMouseUp) { if (!g_mouse_down) return nil; g_mouse_down = 0; if (g_live) live_mouse(2, 0, 0, kbm_mods_of(e.modifierFlags)); else dm_touch_set(NULL, 0); return nil; }
            if (e.type == NSEventTypeLeftMouseDragged && !g_mouse_down) return nil;   // 按在黑边上没收的那一笔：拖动夹到画面边上会被当成按下，抬起就成了一下点击 | a gesture whose press on the black bars was not taken: a drag clamped to the picture edge would count as a press and its release as a click
            NSPoint p = [v convertPoint:e.locationInWindow fromView:nil]; NSRect gr = game_rect();
            if (hover && getenv("DM_TEST_HOVER_LOG")) LOG("鼠标悬停坐标：窗口 %.1f,%.1f 视图 %.1f,%.1f 画面 %.1f,%.1f %.1fx%.1f", e.locationInWindow.x, e.locationInWindow.y, p.x, p.y, gr.origin.x, gr.origin.y, gr.size.width, gr.size.height);
            if (gr.size.width <= 0 || gr.size.height <= 0) return e;
            float nx = (float)((p.x - gr.origin.x) / gr.size.width), ny = (float)(1.0 - (p.y - gr.origin.y) / gr.size.height);   // AppKit 视图原点在左下，触屏原点在左上 | The AppKit view origin is at bottom left, the touchscreen origin is at top left
            if (e.type == NSEventTypeLeftMouseDown) { g_mouse_down = nx >= 0 && nx <= 1 && ny >= 0 && ny <= 1; if (!g_mouse_down) return nil; }   // 按在黑边上：不算点 | Pressed on the black bars: not a click
            if (g_full && g_live) {   // 真全屏：状态机吃界面矩形里的归一化坐标（同 iOS 的游戏视图）。两步： | true full screen: the state machine takes normalised coordinates inside the interface rectangle (like the iOS game view). Two steps:
                // ① 先换到「实际显示的那块」：游戏当前分辨率（前端 16:9、局内整屏）按比例居中放进游戏画面，与上屏同一口径（nvn_mtl.m present_encode：比例差 1% 内铺满）；
                // ② 再换到界面矩形（局内贴底）。局内界面矩形外是 3D 世界，带符号交下去（点世界换回整屏，touch_mac.c）；不在局内时显示块外是黑边，不算点
                // (1) First map to "the block actually shown": the game's current resolution (16:9 in the front end, the whole screen in game) placed centred in the game picture by aspect ratio, the same measure as presentation (nvn_mtl.m present_encode: fill when the aspect ratios differ by less than 1%);
                // (2) then map to the interface rectangle (along the bottom in game). In game, outside the interface rectangle is the 3D world, passed down with a sign (tapping the world maps back to the whole screen, touch_mac.c); outside the game the area beyond the shown block is the black bars, not counted as a tap
                float vx, uy; full_ui_point(gr, nx, ny, &vx, &uy);
                if (e.type == NSEventTypeLeftMouseDown && !dm_uiscreen_ingame() && (vx < 0 || vx > 1 || uy < 0 || uy > 1)) { g_mouse_down = 0; return nil; }
                live_mouse(hover ? 3 : e.type == NSEventTypeLeftMouseDown ? 0 : 1, vx, uy, kbm_mods_of(e.modifierFlags)); g_kbm_x = vx; g_kbm_y = uy; return hover ? e : nil; }
            if (hover) { live_mouse(3, nx, ny, kbm_mods_of(e.modifierFlags)); g_kbm_x = nx; g_kbm_y = ny; return e; }
            dm_touch t = {0, nx < 0 ? 0 : nx > 1 ? 1 : nx, ny < 0 ? 0 : ny > 1 ? 1 : ny};
            if (g_live) { live_mouse(e.type == NSEventTypeLeftMouseDown ? 0 : 1, t.x, t.y, kbm_mods_of(e.modifierFlags)); g_kbm_x = t.x; g_kbm_y = t.y; return nil; }
            dm_touch_set(&t, 1); return nil;
        }];
        // 右键 = 手柄 B（返回 / 关面板）；滚轮 = 界面上在指针处发原版滚轮（touch_mac.c dm_wheel_ui），局内没开面板时右摇杆上下推 0.12 秒。只在 App 形态接（命令行宿主的测试不受影响）
        // Right click = gamepad B (back / close panel); wheel = over the UI, the original wheel at the pointer (touch_mac.c dm_wheel_ui); in game with no panel open, push the right stick up or down for 0.12 s. Only wired in App form (tests of the command-line host are unaffected)
        if (g_live) {
            [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskOtherMouseDown | NSEventMaskOtherMouseUp handler:^NSEvent *(NSEvent *e) {   // PC mode: mouse buttons 3-5 run their key bindings
                if (e.window != win || e.buttonNumber < 2 || e.buttonNumber > 4) return e;
                kbm_wants_pc(); if (dm_kbm_live()) { kbm_event_point(e); dm_kbm_mouse(e.type == NSEventTypeOtherMouseDown ? 1 : 2, g_kbm_x, g_kbm_y, (int)e.buttonNumber, kbm_mods_of(e.modifierFlags)); return nil; }
                return e;
            }];
            [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskFlagsChanged handler:^NSEvent *(NSEvent *e) {   // PC mode: Shift (stand still), Ctrl and Option (Alt: show items) as keys
                static int was; int now = kbm_mods_of(e.modifierFlags);
                if (e.window == win && dm_kbm_live()) { static const int vk[3] = { 0x10, 0x11, 0x12 }; for (int i = 0; i < 3; i++) if ((was ^ now) >> i & 1) dm_kbm_key(vk[i], now >> i & 1, now); }
                was = now; return e;
            }];
            [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskRightMouseDown | NSEventMaskRightMouseUp handler:^NSEvent *(NSEvent *e) {
                if (e.type == NSEventTypeRightMouseDown && e.window == win && dm_vkbd_ui_active()) { dm_vkbd_ui_handoff(); return nil; }   // 同左键：换成表单 | as the left button: hand over to the sheet
                if (e.window != win || (text_input_up() && e.type == NSEventTypeRightMouseDown)) return e;   // 输入框开着不按 B，松开照收 | no B press while the input box is open; the release is still taken
                kbm_wants_pc(); if (dm_kbm_live()) { kbm_event_point(e); dm_kbm_mouse(e.type == NSEventTypeRightMouseDown ? 1 : 2, g_kbm_x, g_kbm_y, 1, kbm_mods_of(e.modifierFlags)); return nil; }   // PC mode: the right skill / use an item
                if (e.type == NSEventTypeRightMouseDown) g_btn |= DM_BTN_B; else g_btn &= ~(uint64_t)DM_BTN_B;
                push(); return nil;
            }];
            [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskScrollWheel handler:^NSEvent *(NSEvent *e) {
                if (e.window != win || e.scrollingDeltaY == 0 || text_input_up() || dm_vkbd_ui_active()) return e;
                NSPoint p = [v convertPoint:e.locationInWindow fromView:nil]; NSRect gr = game_rect();
                if (gr.size.width > 0 && gr.size.height > 0) {
                    float nx = (float)((p.x - gr.origin.x) / gr.size.width), ny = (float)(1.0 - (p.y - gr.origin.y) / gr.size.height), ux = nx, uy = ny;
                    if (g_full) full_ui_point(gr, nx, ny, &ux, &uy);
                    int dm_wheel_ui(float, float, double, int, double);
                    if (dm_wheel_ui(ux, uy, e.scrollingDeltaY, e.hasPreciseScrollingDeltas, gr.size.height)) return nil;
                    if (dm_kbm_live()) { static double acc; acc += e.scrollingDeltaY; int n = e.hasPreciseScrollingDeltas ? (int)(acc / 12) : (int)acc; if (n) { acc = 0; dm_kbm_wheel(ux, uy, n > 0 ? 1 : -1); } return nil; }   // PC mode, over the world: previous / next skill
                }
                static int gen; int my = ++gen; g_wheel = e.scrollingDeltaY > 0 ? 1 : -1; push();
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.12 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ if (my == gen) { g_wheel = 0; push(); } });
                return nil;
            }];
            // 指针自动隐藏：鼠标指针停在游戏窗口里不动一段时间就藏起来（用键盘 / 手柄玩时不挡画面）。用 setHiddenUntilMouseMoves，鼠标一动系统自己显示回来，没有隐藏 / 显示的计数要配对。
            // 计时器只挂在缺省运行循环模式上：菜单、拖动改窗口大小、模态对话框（键位对照）期间都不触发。只在 App 在前台、游戏窗口是键窗口（输入框表单开着时键窗口是表单）、指针在窗口内容区里、没按着鼠标键时隐藏。
            // 时长：defaults write org.d2rmobile.mac CursorHideSeconds -float <秒>（0 = 关），缺省 3 秒
            // Pointer auto-hide: the mouse pointer hides after it rests over the game window for a while (so it doesn't cover the picture while you play with keyboard / controller). It uses setHiddenUntilMouseMoves: the system shows it again on the next mouse movement, so there is no hide / unhide count to balance.
            // The timer is scheduled only in the default run loop mode: it does not fire during menus, window resizing or modal dialogs (key map). It hides only while the App is frontmost, the game window is key (while the input box sheet is up the sheet is key), the pointer is inside the window's content area and no mouse button is held.
            // Duration: defaults write org.d2rmobile.mac CursorHideSeconds -float <seconds> (0 = off), default 3 seconds
            { id pref = [NSUserDefaults.standardUserDefaults objectForKey:@"CursorHideSeconds"];   // 手写的设置可能是任何类型：只认数字或数字字符串，数组、日期等当没设 | a hand-written default can be any type: only a number or numeric string counts, an array, date etc. is treated as unset
              double idle = [pref respondsToSelector:@selector(doubleValue)] ? [pref doubleValue] : 3.0;
              if (idle > 0 && isfinite(idle)) { __block NSPoint last = NSMakePoint(NAN, NAN); __block double since = 0; __block BOOL hid = NO;
                  LOG("鼠标指针：静止 %.1f 秒自动隐藏 | pointer auto-hides after %.1f s at rest", idle, idle);
                  [NSTimer scheduledTimerWithTimeInterval:0.25 repeats:YES block:^(NSTimer *t) { (void)t;
                      NSPoint m = NSEvent.mouseLocation; double now = NSProcessInfo.processInfo.systemUptime;
                      if (!NSEqualPoints(m, last) || NSEvent.pressedMouseButtons || !NSApp.isActive || !win.isKeyWindow || dm_padmode_pc()) { last = m; since = now; hid = NO; return; }   // moved, a button held, not frontmost, or PC mode (the cursor aims the skills, as on PC): restart the clock
                      if (hid || now - since < idle || !NSPointInRect(m, [win convertRectToScreen:v.frame])) return;   // 已藏过、没到时长、指针不在内容区：不动 | already hidden, not long enough, or pointer outside the content area: leave it
                      [NSCursor setHiddenUntilMouseMoves:YES]; hid = YES; }]; } }
        }
        if (getenv("DM_APP") && !getenv("DM_APP_ROMFS") && ![NSUserDefaults.standardUserDefaults boolForKey:@"KeysShown"]) { show_keys(); [NSUserDefaults.standardUserDefaults setBool:YES forKey:@"KeysShown"]; }   // 第一次启动给一次键位对照（界面上的按键提示是手柄字母）；以后在「帮助」菜单里 | Show the key mapping once on first launch (button prompts on screen are gamepad letters); afterwards it is in the Help menu
        { const char *e;   // 测试（没人点窗口时用）：DM_TEST_WINSIZE=宽x高 设内容区大小；DM_TEST_FULLSCREEN_AT=<秒> 进全屏；DM_TEST_QUIT_AT=<秒> 走一次退出 | Tests (for when nobody is there to click the window): DM_TEST_WINSIZE=WxH sets the content size; DM_TEST_FULLSCREEN_AT=<seconds> enters full screen; DM_TEST_QUIT_AT=<seconds> goes through one quit
          int w, h; if ((e = getenv("DM_TEST_WINSIZE")) && sscanf(e, "%dx%d", &w, &h) == 2) { [win setContentSize:NSMakeSize(w, h)]; if (bg) { g_emu_win = NSMakeSize(w, h); bg_place(g_emu_win); } layout_game(); }
          if ((e = getenv("DM_TEST_FULLSCREEN_AT"))) for (const char *q = e; q && *q; q = strchr(q, ';') ? strchr(q, ';') + 1 : NULL)   // 「秒[;秒…]」：每个时刻切一次全屏（来回切） | "seconds[;seconds...]": toggle full screen at each time (back and forth)
              dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(atof(q) * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ [win toggleFullScreen:nil]; });
          // DM_TEST_PRESENT_SHOT=<seconds>:<path>[;<seconds>:<path>...]: at each time (counted from the window's creation), one grab of the next live present
          // written as a PNG (present_shot): what the player sees, bars included
          if ((e = getenv("DM_TEST_PRESENT_SHOT")))
              for (NSString *it in [@(e) componentsSeparatedByString:@";"]) { NSRange c = [it rangeOfString:@":"]; if (c.location == NSNotFound) continue;
                  double at = [it substringToIndex:c.location].doubleValue; NSString *path = [it substringFromIndex:c.location + 1];
                  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(at * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ present_shot(path); }); }
          // DM_TEST_NSMOUSE=<文件>：合成真正的系统鼠标事件（NSEvent）投进 App 的事件队列，走与真人点击同一条分发路（事件监视器 → 换算 → 状态机），不经测试入口。
          // 每行「秒 down|move|up|hover x,y」，x,y 是内容区里的点（左上角为原点；窗口缺省 1280×720），时刻自窗口建好起算。
          // 坐标后可带锚点「@c」「@b」：按 1280×720 写的 y 换算到实际内容区高度——@c 上下居中的界面（前端页、大面板）加 (高 − 720) / 2，@b 贴底的（局内 HUD）加 (高 − 720)；
          // 不带 = 原样（贴顶）。真全屏下窗口比例跟着屏幕（16:10 屏 1280×803），同一份脚本两种比例都能用
          // DM_TEST_NSMOUSE=<file>: synthesizes real system mouse events (NSEvent) and posts them into the App's event queue, taking the same dispatch path as a real click (event monitor -> conversion -> state machine), not a test entry.
          // Each line is "seconds down|move|up|hover x,y", where x,y is a point in the content area (origin at top-left; window default 1280x720), timed from when the window is created.
          // An anchor "@c" / "@b" may follow the coordinates: a y written for 1280x720 is converted to the actual content height - @c for vertically centered UI (front-end pages, large panels) adds (height - 720) / 2, @b for bottom-anchored UI (in-game HUD) adds (height - 720);
          // none = as is (top-anchored). In true full screen the window aspect follows the screen (1280x803 on a 16:10 screen), so the same script works at both aspects
          { NSTimeInterval t0 = NSProcessInfo.processInfo.systemUptime;   // 测试输入的行解释（同一套给 DM_TEST_NSMOUSE 文件与控制口 fe 命令）：一行 =「秒 动作 参数」，秒自此刻起算；返回 1 = 排好、0 = 不认识 | the test-input line interpreter (shared by the DM_TEST_NSMOUSE file and the control port's fe command): one line = "seconds action arguments", seconds counted from now; returns 1 = scheduled, 0 = not understood
              dispatch_queue_t tq = dispatch_queue_create("dm.test.nsevent", DISPATCH_QUEUE_SERIAL);   // 不排在主队列上：模态弹框（如键位对照）在主队列的一个块里跑模态循环，那期间主队列上别的块不执行，事件就投不进弹框 | not queued on the main queue: a modal dialog (such as the key map) runs its modal loop inside a block on the main queue, during which other blocks on the main queue do not execute, so events could not be delivered into the dialog
              int (^fe_line)(NSString *) = ^int(NSString *ln) { double sec, x = 0, y = 0; char op[8];
                  if (sscanf(ln.UTF8String, "%lf %7s %lf,%lf", &sec, op, &x, &y) < 2 || ln.UTF8String[0] == '#') return 0;
                  const char *at = strchr(ln.UTF8String, '@'); double anc = at && at[1] == 'c' ? 0.5 : at && at[1] == 'b' ? 1 : 0;   // 锚点（见上）：在投事件那一刻按当时的内容区高度换算 | Anchor (see above): converted using the content area height at the moment the event is posted
                  if (!strcmp(op, "sheet")) {   // 「秒 sheet ok|cancel [字]」：往开着的输入框表单里填这些字（不写 = 空）再按确定 / 取消（text_input_test） | "<seconds> sheet ok|cancel [text]": fill the open input sheet with this text (omitted = empty), then press OK / Cancel (text_input_test)
                      char how[16] = "", txt[64] = ""; sscanf(ln.UTF8String, "%*lf %*7s %15s %63s", how, txt); NSString *t = @(txt); int ok = !strcmp(how, "ok");
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{ text_input_test(t, ok); }); CFRunLoopWakeUp(CFRunLoopGetMain()); });
                      return 1; }
                  if (!strcmp(op, "skey")) {   // 「秒 skey <键码> [字]」：合成一次键盘按下 / 松开，直接交给 App 的事件分发（[NSApp sendEvent:]，走事件监视器，同真键盘按在游戏窗口上），不靠 App 在前台 | "<seconds> skey <key code> [chars]": synthesize one key press / release and hand it straight to the App's event dispatch ([NSApp sendEvent:], through the event monitors, like a real key on the game window), without needing the App in front
                      char kcs[16] = "", chs[32] = ""; sscanf(ln.UTF8String, "%*lf %*7s %15s %31s", kcs, chs); unsigned short kc = (unsigned short)atoi(kcs); NSString *chars = @(chs);
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{
                          LOG("DM_TEST_NSMOUSE：%.2f 秒 skey %d「%s」", NSProcessInfo.processInfo.systemUptime - t0, kc, chars.UTF8String);
                          for (int dn = 1; dn >= 0; dn--) [NSApp sendEvent:[NSEvent keyEventWithType:dn ? NSEventTypeKeyDown : NSEventTypeKeyUp location:NSZeroPoint modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:win.windowNumber context:nil characters:chars charactersIgnoringModifiers:chars isARepeat:NO keyCode:kc]]; });
                          CFRunLoopWakeUp(CFRunLoopGetMain()); });
                      return 1; }
                  if (!strcmp(op, "pads")) {   // 「秒 pads 键,键,…」：虚拟手柄依次按这些键，每下 0.1 秒、间隔 0.15 秒，自己掐时（一条一条排定时会被系统合并成同一刻） | "<seconds> pads key,key,...": the virtual controller presses these in turn, 0.1 s each with 0.15 s gaps, timed by itself (one scheduled line per press gets merged into the same instant by the system)
                      char arg[512] = ""; sscanf(ln.UTF8String, "%*lf %*7s %511s", arg); NSString *all = @(arg); NSArray<NSString *> *list = [all componentsSeparatedByString:@","];
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{
                          void dm_gamepad_inject(uint64_t b, int32_t lx, int32_t ly, int32_t rx, int32_t ry); uint64_t dm_key_mask(const char *names, const char **bad);
                          LOG("DM_TEST_NSMOUSE：%.2f 秒 pads %s（%lu 下）", NSProcessInfo.processInfo.systemUptime - t0, all.UTF8String, (unsigned long)list.count);
                          for (NSString *k in list) { const char *bad = NULL; uint64_t m = dm_key_mask(k.UTF8String, &bad); if (!m) { LOG("DM_TEST_NSMOUSE：不认识的手柄键 %s", k.UTF8String); continue; }
                              CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{ dm_gamepad_inject(m, 0, 0, 0, 0); }); CFRunLoopWakeUp(CFRunLoopGetMain()); usleep(100000);
                              CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{ dm_gamepad_inject(0, 0, 0, 0, 0); }); CFRunLoopWakeUp(CFRunLoopGetMain()); usleep(150000); } });
                      return 1; }
                  if (!strcmp(op, "pad") || !strcmp(op, "navpad") || !strcmp(op, "nav")) {
                      // 「秒 pad <键>」：虚拟手柄按 0.1 秒（键名同控制口 press：A B X Y LS RS L R ZL ZR PLUS MINUS LEFT UP RIGHT DOWN，可用 + 连），走 dm_gamepad 同一条路（屏幕键盘开着时归它），不靠 App 在前台；
                      // 「秒 navpad <键>」同 pad，但输入框 / 屏幕键盘开着时跳过；「秒 nav <键码>」把这个键直接交给游戏的键盘处理（同真键盘按在游戏窗口上，但不靠 App 在前台），输入框开着时也跳过。
                      // 带游戏到起名页用 nav / navpad：读取快慢不一，多排几下也不怕，框一弹出来后面的就不按了
                      // "<seconds> pad <buttons>": a virtual controller press for 0.1 s (names as the control port's press: A B X Y LS RS L R ZL ZR PLUS MINUS LEFT UP RIGHT DOWN, joined with +), through the same dm_gamepad path (owned by the on-screen keyboard while it is open), without needing the App in front;
                      // "<seconds> navpad <buttons>" is like pad but skipped while an input box / the on-screen keyboard is open; "<seconds> nav <key code>" hands the key straight to the game's keyboard handling (like a real key on the game window, without needing the App in front), also skipped while an input box is open.
                      // nav / navpad bring the game to the naming page: loading speed varies, so extra presses are harmless; once the box is up the rest are not pressed
                      char arg[32] = ""; sscanf(ln.UTF8String, "%*lf %*7s %31s", arg);
                      int nav = op[0] == 'n', pad = strcmp(op, "nav") != 0; unsigned short kc = (unsigned short)atoi(arg); uint64_t m = 0;
                      if (pad) { uint64_t dm_key_mask(const char *names, const char **bad); const char *bad = NULL; if (!(m = dm_key_mask(arg, &bad))) { LOG("DM_TEST_NSMOUSE：不认识的手柄键 %s", arg); return 0; } }
                      NSString *what = [NSString stringWithFormat:@"%s %s", op, arg];
                      void (^perform)(void (^)(void)) = ^(void (^b)(void)) { CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, b); CFRunLoopWakeUp(CFRunLoopGetMain()); };
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ perform(^{
                          if (nav && (text_input_up() || dm_vkbd_ui_active())) { LOG("DM_TEST_NSMOUSE：%.2f 秒 %s 跳过（输入框开着）", NSProcessInfo.processInfo.systemUptime - t0, what.UTF8String); return; }
                          LOG("DM_TEST_NSMOUSE：%.2f 秒 %s", NSProcessInfo.processInfo.systemUptime - t0, what.UTF8String);
                          void dm_gamepad_inject(uint64_t b, int32_t lx, int32_t ly, int32_t rx, int32_t ry);
                          NSEvent *(^kev)(NSEventType) = ^(NSEventType t) { return [NSEvent keyEventWithType:t location:NSZeroPoint modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:win.windowNumber context:nil characters:@"" charactersIgnoringModifiers:@"" isARepeat:NO keyCode:kc]; };
                          if (pad) dm_gamepad_inject(m, 0, 0, 0, 0); else on_key(kev(NSEventTypeKeyDown), 1);
                          dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.1 * NSEC_PER_SEC)), tq, ^{ perform(^{ if (pad) dm_gamepad_inject(0, 0, 0, 0, 0); else on_key(kev(NSEventTypeKeyUp), 0); }); }); }); });
                      return 1; }
                  if (!strcmp(op, "key") || !strcmp(op, "type")) {
                      // "<seconds> key <key code>": a real key press, released 0.08 s later (Apple virtual key codes: Return 36, Tab 48, J 38); "<seconds> type <text>": the text
                      // as an input method would commit it. Both go where a real keyboard would: the key window, or with none (a background run, the app not in
                      // front) the window that would be key - the sheet when one is attached, else the game window. AppKit routes keys to the key window only, so
                      // a key for a sheet with no key window is handed to that window directly, and typing goes to its first responder. One line records the target.
                      // Run in the main run loop's common modes (they also run while a modal dialog is up; the main queue does not)
                      int ty = !strcmp(op, "type"); char word[64] = ""; if (ty) sscanf(ln.UTF8String, "%*lf %*7s %63s", word); NSString *chars = ty ? @(word) : (x == 36 ? @"\r" : @"");
                      NSWindow *(^target)(void) = ^NSWindow *{ return NSApp.keyWindow ?: (win.attachedSheet ?: win); };
                      const char *(^tname)(NSWindow *) = ^const char *(NSWindow *w) { return w == NSApp.keyWindow ? (w == win ? "the key game window" : "the key window (a dialog)") : w == win ? "the game window (not key)" : "the sheet (no key window)"; };
                      void (^perform)(void (^)(void)) = ^(void (^b)(void)) { CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, b); CFRunLoopWakeUp(CFRunLoopGetMain()); };
                      if (ty) {
                          dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ perform(^{
                              NSWindow *tw = target(); id fr = tw.firstResponder; BOOL ok;
                              if (NSApp.keyWindow) ok = [NSApp sendAction:@selector(insertText:) to:nil from:chars];
                              else if ((ok = [fr respondsToSelector:@selector(insertText:)])) [(NSResponder *)fr insertText:chars];
                              LOG("DM_TEST_NSMOUSE: %.2f s typed \"%s\" into %s, first responder %s, %s", NSProcessInfo.processInfo.systemUptime - t0, chars.UTF8String, tname(tw),
                                  fr ? NSStringFromClass([fr class]).UTF8String : "none", ok ? "taken" : "nobody took it"); }); });
                          return 1; }
                      for (int dn = 1; dn >= 0; dn--) dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)((sec + (dn ? 0 : 0.08)) * NSEC_PER_SEC)), tq, ^{ perform(^{
                          NSWindow *tw = target(); int direct = !NSApp.keyWindow && tw != win;
                          NSEvent *ev = [NSEvent keyEventWithType:dn ? NSEventTypeKeyDown : NSEventTypeKeyUp location:NSZeroPoint modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:tw.windowNumber
                                                          context:nil characters:chars charactersIgnoringModifiers:chars isARepeat:NO keyCode:(unsigned short)x];
                          if (dn) LOG("DM_TEST_NSMOUSE: %.2f s key code %d to %s%s", NSProcessInfo.processInfo.systemUptime - t0, (int)x, tname(tw), direct ? ", handed to it directly" : "");
                          if (direct) [tw sendEvent:ev]; else [NSApp postEvent:ev atStart:NO]; }); });
                      return 1; }
                  if (!strcmp(op, "uiscr") || !strcmp(op, "pshot")) {   // "<s> uiscr": the uiscreen res and rect events now (dm_uiscreen_report); "<s> pshot <path>": one grab of the
                      // next live present as a PNG (present_shot; a relative path lands in DM_APP_SUPPORT, a scenario run's support folder)
                      char a1[1024] = ""; sscanf(ln.UTF8String, "%*lf %*7s %1023s", a1); NSString *path = @(a1); int shot = op[0] == 'p';
                      if (shot && !path.length) return 0;
                      if (shot && !path.absolutePath) { const char *sup = getenv("DM_APP_SUPPORT"); path = [(sup ? @(sup) : NSFileManager.defaultManager.currentDirectoryPath) stringByAppendingPathComponent:path]; }
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{
                          if (shot) present_shot(path); else dm_uiscreen_report(); }); CFRunLoopWakeUp(CFRunLoopGetMain()); });
                      return 1; }
                  if (!strcmp(op, "screen")) {   // "<s> screen <w>x<h>|off": the window's screen counts as w x h pixels (off = the real one again), then the check runs (picture_screen_check)
                      char a1[32] = ""; sscanf(ln.UTF8String, "%*lf %*7s %31s", a1); unsigned tw = 0, th = 0; int on = sscanf(a1, "%ux%u", &tw, &th) == 2 && tw && th;
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{
                          g_test_win_on = on; g_test_win = (scr_px){ tw, th, th }; LOG("DM_TEST_NSMOUSE: the window's screen counts as %s", on ? [NSString stringWithFormat:@"%ux%u px", tw, th].UTF8String : "the real one");
                          picture_screen_check(); }); CFRunLoopWakeUp(CFRunLoopGetMain()); });
                      return 1; }
                  if (!strcmp(op, "scale") || !strcmp(op, "layout") || !strcmp(op, "fs") || !strcmp(op, "menukey")) {
                      // Window test hooks, on the main run loop (they work in background runs, with no key window):
                      // "<s> scale <f>|0": the backing scale counts as f (0 = the real one again), entering through the window delegate's
                      //   windowDidChangeBackingProperties:, the call a move to a display of that scale makes;
                      // "<s> layout": a layout event with the values of that moment (layout_event);
                      // "<s> fs 0|1": full screen off / on through front_video_fullscreen, the Options page's path (toggleFullScreen:, emulated in a
                      //   background run);
                      // "<s> menukey <char> [cmd,ctrl,opt,shift]": that key equivalent through the main menu ([NSApp.mainMenu performKeyEquivalent:], after
                      //   the menus validate their items), as a real key press reaches a menu item; an item with an explicit target needs no key window
                      char a1[16] = "", a2[32] = ""; sscanf(ln.UTF8String, "%*lf %*7s %15s %31s", a1, a2); NSString *k1 = @(a1), *k2 = @(a2);
                      int what = op[0] == 's' ? 0 : op[0] == 'l' ? 1 : op[0] == 'f' ? 2 : 3;
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{
                          if (what == 0) { double f = k1.doubleValue; g_test_scale = f > 0 ? f : 0; LOG("DM_TEST_NSMOUSE: backing scale %s", f > 0 ? k1.UTF8String : "real again");
                              [(id<NSWindowDelegate>)win.delegate windowDidChangeBackingProperties:[NSNotification notificationWithName:NSWindowDidChangeBackingPropertiesNotification object:win]]; }
                          else if (what == 1) layout_event("ask");
                          else if (what == 2) { LOG("DM_TEST_NSMOUSE: full screen %s (the Options page's path)", k1.intValue ? "on" : "off"); front_video_fullscreen(k1.intValue); }
                          else {
                              NSEventModifierFlags mf = ([k2 containsString:@"cmd"] ? NSEventModifierFlagCommand : 0) | ([k2 containsString:@"ctrl"] ? NSEventModifierFlagControl : 0) |
                                                        ([k2 containsString:@"opt"] ? NSEventModifierFlagOption : 0) | ([k2 containsString:@"shift"] ? NSEventModifierFlagShift : 0);
                              NSEvent *ev = [NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:mf timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:win.windowNumber
                                                              context:nil characters:k1 charactersIgnoringModifiers:k1 isARepeat:NO keyCode:0];
                              NSMenuItem *hit = nil;   // the item with this key equivalent, for the log: AppKit takes the key for a disabled item too, and does nothing
                              for (NSMenuItem *it in NSApp.mainMenu.itemArray) { [it.submenu update];
                                  for (NSMenuItem *x in it.submenu.itemArray) if ([x.keyEquivalent isEqualToString:k1] && (x.keyEquivalentModifierMask & 0x1e0000) == (mf & 0x1e0000)) hit = x; }
                              BOOL took = [NSApp.mainMenu performKeyEquivalent:ev];
                              LOG("DM_TEST_NSMOUSE: menu key %s%s%s -> %s%s%s (%s)", k2.UTF8String, k2.length ? "+" : "", k1.UTF8String, hit ? "\"" : "", hit ? hit.title.UTF8String : "no item",
                                  hit ? (hit.enabled ? "\" enabled" : "\" disabled") : "", took ? "taken" : "not taken"); }
                      }); CFRunLoopWakeUp(CFRunLoopGetMain()); });
                      return 1; }
                  if (!strcmp(op, "unit") || !strcmp(op, "unith")) {   // 「秒 unit <类型>,<类号>」：盯住这类单位（类号 16777214 = 敌对且可选中的怪、16777215 = 任意），它一在画面里就在它身体框中心投一次真正的鼠标点击；unith = 按住 2.5 秒才抬起 | "<seconds> unit <type>,<class>": watch for units of this kind (class 16777214 = hostile and selectable monster, 16777215 = any) and post one real mouse click at the centre of its body box as soon as it is on screen; unith = hold for 2.5 seconds before releasing
                      double hold = !strcmp(op, "unith") ? 2.5 : 0.1;
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ void dm_world_watch(int, uint32_t); int dm_world_watch_pos(float *, float *); float nx = 0, ny = 0; int ok = 0;
                          dm_world_watch((int)x, (uint32_t)y); for (int i = 0; i < 60 && !(ok = dm_world_watch_pos(&nx, &ny)); i++) usleep(50000); dm_world_watch(-1, 0);
                          if (!ok) { LOG("DM_TEST_NSMOUSE: %.2f s unit %d,%u not on screen within 3 s, no click", NSProcessInfo.processInfo.systemUptime - t0, (int)x, (unsigned)y); return; }
                          __block NSPoint pt; dispatch_sync(dispatch_get_main_queue(), ^{ pt = [v convertPoint:NSMakePoint(nx * v.bounds.size.width, (1 - ny) * v.bounds.size.height) toView:nil]; });
                          LOG("DM_TEST_NSMOUSE：%.2f 秒 unit %d,%u 在画面 (%.3f,%.3f) → 投按下，%.1f 秒后抬起", NSProcessInfo.processInfo.systemUptime - t0, (int)x, (unsigned)y, nx, ny, hold);
                          for (int dn = 1; dn >= 0; dn--) { if (!dn) usleep((useconds_t)(hold * 1e6));
                              [NSApp postEvent:[NSEvent mouseEventWithType:dn ? NSEventTypeLeftMouseDown : NSEventTypeLeftMouseUp location:pt modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:win.windowNumber context:nil eventNumber:0 clickCount:1 pressure:dn ? 1 : 0] atStart:NO]; } });
                      return 1; }
                  if (!strcmp(op, "dbl") || !strcmp(op, "dragto")) {   // 「秒 dbl x,y」：同一点连点两下（间隔 0.15 秒，时刻自己掐，不靠两条定时——定时有零点几秒的误差，凑不出双击）； | "<seconds> dbl x,y": click the same point twice (0.15 s apart, timed by itself rather than by two scheduled lines - scheduling is off by a few tenths of a second and cannot produce a double click);
                      // 「秒 dragto x,y」：从上一条 down 的位置拖到这里（0.6 秒里匀速 12 步）再抬起，前面要先有一条 down
                      // "<seconds> dragto x,y": drag from the position of the previous down to here (12 even steps within 0.6 s) and release; a down must come before it
                      int dbl = !strcmp(op, "dbl");
                      dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ __block NSPoint from, to; dispatch_sync(dispatch_get_main_queue(), ^{ from = g_test_last; to = NSMakePoint(x, v.bounds.size.height - (y + anc * (v.bounds.size.height - 720))); if (dbl) from = to; g_test_last = to; });
                          NSEvent *(^mk)(NSEventType, NSPoint, int) = ^(NSEventType t, NSPoint p, int cc) { __block NSPoint wp; dispatch_sync(dispatch_get_main_queue(), ^{ wp = [v convertPoint:p toView:nil]; });
                              return [NSEvent mouseEventWithType:t location:wp modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:win.windowNumber context:nil eventNumber:0 clickCount:cc pressure:t == NSEventTypeLeftMouseUp ? 0 : 1]; };
                          LOG("DM_TEST_NSMOUSE：%.2f 秒 %s 内容区 (%.0f,%.0f)", NSProcessInfo.processInfo.systemUptime - t0, dbl ? "双击" : "拖到", to.x, v.bounds.size.height - to.y);
                          if (dbl) { for (int i = 0; i < 2; i++) { [NSApp postEvent:mk(NSEventTypeLeftMouseDown, to, i + 1) atStart:NO]; usleep(60000); [NSApp postEvent:mk(NSEventTypeLeftMouseUp, to, i + 1) atStart:NO]; usleep(150000); } }
                          else { for (int i = 1; i <= 12; i++) { [NSApp postEvent:mk(NSEventTypeLeftMouseDragged, NSMakePoint(from.x + (to.x - from.x) * i / 12, from.y + (to.y - from.y) * i / 12), 1) atStart:NO]; usleep(50000); } usleep(200000); [NSApp postEvent:mk(NSEventTypeLeftMouseUp, to, 1) atStart:NO]; } });
                      return 1; }
                  NSEventType ty = !strcmp(op, "hover") ? NSEventTypeMouseMoved : !strcmp(op, "down") ? NSEventTypeLeftMouseDown : !strcmp(op, "up") ? NSEventTypeLeftMouseUp : !strcmp(op, "rdown") ? NSEventTypeRightMouseDown : !strcmp(op, "rup") ? NSEventTypeRightMouseUp : NSEventTypeLeftMouseDragged; int has = !strcmp(op, "up") || !strcmp(op, "rup") ? 0 : 1;   // rdown / rup: the right button (PC mode: the right skill)
                  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(sec * NSEC_PER_SEC)), tq, ^{ static NSPoint last;
                      if (has) { last = NSMakePoint(x, v.bounds.size.height - (y + anc * (v.bounds.size.height - 720))); g_test_last = last; }   // 内容区的点 → 窗口坐标（原点左下） | point in the content area -> window coordinates (origin at bottom-left)
                      NSEvent *ev = [NSEvent mouseEventWithType:ty location:[v convertPoint:last toView:nil] modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:win.windowNumber context:nil eventNumber:0 clickCount:1 pressure:ty == NSEventTypeLeftMouseUp ? 0 : 1];
                      LOG("DM_TEST_NSMOUSE：%.2f 秒投 %s 内容区 (%.0f,%.0f)（窗口%s是主窗口，App %s在前台，背板缩放 %.1f）", NSProcessInfo.processInfo.systemUptime - t0, ty == NSEventTypeMouseMoved ? "悬停" : ty == NSEventTypeLeftMouseDown ? "按下" : ty == NSEventTypeLeftMouseUp ? "抬起" : "拖动", last.x, v.bounds.size.height - last.y, win.isKeyWindow ? "" : "不", NSApp.isActive ? "" : "不", win.backingScaleFactor);
                      [NSApp postEvent:ev atStart:NO]; }); return 1; };
              g_fe_line = fe_line; g_dm_ctl_fe_fn = fe_line_c;
              if ((e = getenv("DM_TEST_NSMOUSE"))) { NSString *txt = [NSString stringWithContentsOfFile:@(e) encoding:NSUTF8StringEncoding error:nil]; int n = 0;
                  for (NSString *ln in [txt componentsSeparatedByString:@"\n"]) n += fe_line(ln);
                  LOG("DM_TEST_NSMOUSE：%d 条排好", n); } }
          if ((e = getenv("DM_TEST_SHARELOG"))) { NSString *to = @(e); dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(8 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ NSString *er = share_logs(to); LOG("DM_TEST_SHARELOG：第 8 秒打包到 %s → %s", to.lastPathComponent.UTF8String, er ? er.UTF8String : "OK"); }); }   // 测试：不弹存储面板，第 8 秒直接把压缩包写到这个路径 | test: no save panel, write the archive directly to this path at second 8
          if ((e = getenv("DM_TEST_QUIT_AT"))) dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(atof(e) * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ app_quit("DM_TEST_QUIT_AT"); });
          // DM_TEST_TERMINATE_AT=<seconds>: go through one system quit (the quit Apple event, same as Quit in the Dock); DM_TEST_MINI_AT=<seconds>[;<seconds>...]:
          // toggle minimize at each time (back and forth). The window is minimizable (Window > Minimize, Cmd-M); the switch only schedules the toggles
          // 退出走主线程运行循环的公共模式（不排主队列）：模态弹框（如键位对照）的模态循环跑在主队列的一个块里，那时主队列不走，真的「程序坞退出」却照样进来
          // The quit goes through the main run loop's common modes (not the main queue): a modal dialog's (such as the key map's) modal loop runs inside a main-queue block, during which the main queue does not run, yet a real "Quit in the Dock" still comes in
          if ((e = getenv("DM_TEST_TERMINATE_AT"))) dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(atof(e) * NSEC_PER_SEC)), dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
              CFRunLoopPerformBlock(CFRunLoopGetMain(), kCFRunLoopCommonModes, ^{ send_quit_event(); }); CFRunLoopWakeUp(CFRunLoopGetMain()); });
          if ((e = getenv("DM_TEST_MINI_AT"))) for (const char *q = e; q && *q; q = strchr(q, ';') ? strchr(q, ';') + 1 : NULL)   // background: emulated (emu_minimize)
              dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(atof(q) * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ if (bg) emu_minimize(!g_mini_emul); else if (win.miniaturized) [win deminiaturize:nil]; else [win miniaturize:nil]; }); }
        // 生命周期（hle.h / dm.h）：失焦 → 2、拿回焦点 → 1；最小化 → 3 + 音频暂停 + GPU 挂起，还原 → 恢复（随后拿回焦点 → 1）
        // Lifecycle (hle.h / dm.h): focus lost → 2, focus regained → 1; minimized → 3 + audio paused + GPU suspended, restored → resume (followed by focus regained → 1)
        NSNotificationCenter *nc = NSNotificationCenter.defaultCenter;
        // Occlusion (occl_apply). DM_TEST_COVER=<seconds>,<duration>: at that time the game window is wholly covered and uncovered after the duration (acceptance
        // tests, never set in the product). A front run covers it with an opaque window ordered just above the game window (never above another app's
        // window); a background run's window is off every screen, so its cover is virtual (the same handling, no window), and real occlusion only shows as
        // `desk covered|uncovered` (it never discards a background run's presents: the off-screen window reads "not visible" from the start)
        { const char *e = getenv("DM_OCCL"); g_occl_on = !(e && !strcmp(e, "0"));
          [nc addObserverForName:NSWindowDidChangeOcclusionStateNotification object:win queue:nil usingBlock:^(NSNotification *n) { (void)n;
              int hidden = !(win.occlusionState & NSWindowOcclusionStateVisible);
              if (bgrun()) { desk_ev(hidden ? "covered" : "uncovered", NULL); return; }
              occl_apply(hidden, 0); }];
          double at = 0, dur = 0;
          if ((e = getenv("DM_TEST_COVER")) && sscanf(e, "%lf,%lf", &at, &dur) == 2 && at > 0 && dur > 0)
              dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(at * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
                  test_cover(1); LOG("DM_TEST_COVER: covered for %.1f s (%s; the game window %s the key window)", dur, bgrun() ? "virtual cover, background run" : "a window just above the game window",
                                     win.isKeyWindow ? "is" : "is not");
                  dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(dur * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ test_cover(0); LOG("DM_TEST_COVER: uncovered"); });
              }); }
        // Thermal state and Low Power Mode changes (REC-13): logged only, as on iOS. The launch values are on the picture line (mac_rec); whether a hot
        // Mac or Low Power Mode should lower the picture at run time needs a fanless Mac under a sustained load to decide
        { static _Atomic long thermal; atomic_store(&thermal, (long)NSProcessInfo.processInfo.thermalState);
          [nc addObserverForName:NSProcessInfoThermalStateDidChangeNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n;
              long t = (long)NSProcessInfo.processInfo.thermalState, was = atomic_exchange(&thermal, t); if (t != was) LOG("thermal state %ld → %ld", was, t); }];
          [nc addObserverForName:NSProcessInfoPowerStateDidChangeNotification object:nil queue:nil usingBlock:^(NSNotification *n) { (void)n;
              LOG("Low Power Mode %s", NSProcessInfo.processInfo.lowPowerModeEnabled ? "on" : "off"); }]; }
        desk_watch();
        [nc addObserverForName:NSWindowDidResignKeyNotification object:win queue:nil usingBlock:^(NSNotification *n) { (void)n; key_lost(resign_cause(), 0); }];
        [nc addObserverForName:NSWindowDidBecomeKeyNotification object:win queue:nil usingBlock:^(NSNotification *n) { (void)n; key_gained(0); }];
        [nc addObserverForName:NSWindowDidMiniaturizeNotification object:win queue:nil usingBlock:^(NSNotification *n) { (void)n; mini_enter(0); }];
        [nc addObserverForName:NSWindowDidDeminiaturizeNotification object:win queue:nil usingBlock:^(NSNotification *n) { (void)n; mini_leave(0); }];
        // Background: the window never becomes key, so a sheet (the name / quantity box, the save-failed notice) takes the key state as AppKit would give it:
        // lost when the sheet begins, regained when it ends (the 2 -> 1 focus sequence of a front run)
        if (bg) {
            [nc addObserverForName:NSWindowWillBeginSheetNotification object:win queue:nil usingBlock:^(NSNotification *n) { (void)n; g_sheet_t = CACurrentMediaTime(); key_lost("sheet", 1); }];
            [nc addObserverForName:NSWindowDidEndSheetNotification object:win queue:nil usingBlock:^(NSNotification *n) { (void)n; key_gained(1); }];
        }
        // 客体线程：栈 64 MiB（Switch 主线程栈由 npdm 指定，宿主给足）
        // Guest thread: 64 MiB stack (the Switch main thread stack is specified by npdm; the host gives plenty)
        static guest_arg ga; ga.fn = guest;
        pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setstacksize(&a, 64u << 20);
        pthread_t th; if (pthread_create(&th, &a, guest_tramp, &ga)) die("pthread_create guest");
        [NSApp run];
    }
}

// 软键盘输入框（front.h）：用手柄玩时走手柄屏幕键盘（dm_vkbd_ui.m）；否则主线程在游戏窗口上弹 NSAlert 表单 + 文本框（标题缺省、按钮走字符串表），客体线程（游戏的键盘线程）等信号量拿结果。无窗口模式不弹（返回 -1，调用方按取消）。
// 表单不开模态循环：主队列照走，表单开着时游戏窗口的鼠标 / 滚轮不交给游戏（键盘本来就进键窗口 = 表单）。
// 两种可来回换，打了的字带过去：屏幕键盘开着时键盘按键 / 鼠标点击 → 收起换成表单；表单开着时手柄按键 → 关掉换成屏幕键盘（text_input_handoff_pad）。
// 框开着时退出（app_quit）先按「取消」放走键盘线程：开着的框冻着客体时钟（hle_swkbd.c），不放走一拍也走不了、存不了盘（同 iOS 壳 background_wait_save 关掉输入框）。
// Software keyboard input box (front.h): when played with a controller, the on-screen controller keyboard (dm_vkbd_ui.m); otherwise the main thread shows an NSAlert sheet + text field on the game window (default title and buttons from the string table); the guest thread (the game's keyboard thread) waits on a semaphore for the result. Not shown in windowless mode (returns -1, the caller treats it as cancel).
// A sheet runs no modal loop: the main queue keeps running, and while the sheet is up the game window's mouse / wheel input is not passed to the game (typing already goes to the key window = the sheet).
// The two hand over to each other, keeping what was typed: a key press / mouse click while the on-screen keyboard is open → it closes and the sheet takes over; a controller press while the sheet is open → it closes and the on-screen keyboard takes over (text_input_handoff_pad).
// A quit while the box is up (app_quit) first answers "Cancel" to release the keyboard thread: the open box freezes the guest clock (hle_swkbd.c), so otherwise no tick runs and nothing can be saved (as the iOS shell's background_wait_save closes the input box).
@interface DmTextReq : NSObject <NSTextFieldDelegate> { @public dispatch_semaphore_t sem; int done, ok, kind, num_max; NSString *text; NSAlert *alert; } @end
@implementation DmTextReq
// 同 iOS 系统输入框，打字时就按游戏规则拦：起名只留英文字母 / 汉字、- 与 _ 合计一个、UTF-8 合计 15 字节，不合规则（太短、首尾是 - _）时「确定」置灰；
// 数量框只留数字、超过上限当场改成上限。输入法还在组字时不动，上屏后再量
// As the iOS system input box, the game's rules are enforced while typing: naming keeps only English letters / Chinese characters, one - or _ in total, 15 UTF-8 bytes, and greys out "OK" while the name breaks a rule (too short, starts or ends with - _);
// the quantity box keeps only digits and turns a value over the limit into the limit on the spot. Nothing changes while an input method is still composing; it is measured after commit
- (void)controlTextDidChange:(NSNotification *)n {
    NSTextField *f = n.object; if ([(NSTextView *)f.currentEditor hasMarkedText]) return;
    NSString *x = f.stringValue; NSMutableString *o = [NSMutableString string];
    if (kind == DM_VKBD_NUM) { long long v = 0;
        for (NSUInteger i = 0; i < x.length && o.length < 10; i++) { unichar c = [x characterAtIndex:i]; if (c >= '0' && c <= '9') { [o appendFormat:@"%C", c]; v = v * 10 + (c - '0'); } }
        if (v > num_max) [o setString:[NSString stringWithFormat:@"%d", num_max]]; }
    else if (kind == DM_VKBD_NAME) { int dash = 0; NSUInteger bytes = 0;
        for (NSUInteger i = 0; i < x.length; i++) { unichar c = [x characterAtIndex:i]; NSUInteger nb = 0;
            if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) nb = 1;
            else if ((c == '-' || c == '_') && !dash) { nb = 1; dash = 1; }
            else if ((c >= 0x4E00 && c <= 0x9FFF) || (c >= 0x3400 && c <= 0x4DBF)) nb = 3;   // 中日韩统一表意文字（基本区 + 扩展 A） | CJK Unified Ideographs (basic block + Extension A)
            if (!nb || bytes + nb > 15) continue;
            [o appendFormat:@"%C", c]; bytes += nb; } }
    else return;
    if (![o isEqualToString:x]) f.stringValue = o;
    if (kind == DM_VKBD_NAME) alert.buttons.firstObject.enabled = dm_vkbd_name_check(o.UTF8String) == DM_VKBD_HINT_NONE;   // 留空也能确定 = 随机取名 | OK also works when empty = random name
}
@end
static DmTextReq *g_text_req;   // 只在主线程读写：屏上那个输入框的请求 | read and written on the main thread only: the request of the box on screen
enum { SHEET_TO_PAD = 1100 };   // 表单收起的返回码：换成屏幕键盘 | sheet return code: hand over to the on-screen keyboard
static void text_req_finish(DmTextReq *q, int ok, NSString *text) {   // 主线程；只交一次结果（ok：1 确定 / 0 取消 / 2 换成屏幕键盘） | main thread; the result is handed over once (ok: 1 OK / 0 cancel / 2 hand over to the on-screen keyboard)
    if (q->done) return;
    q->done = 1; q->ok = ok; q->text = text; dispatch_semaphore_signal(q->sem);
}
static int text_input_up(void) { return g_text_req != nil; }   // 主线程：输入框在屏上 | main thread: the input box is on screen
static void text_input_test(NSString *text, int ok) {   // 测试（DM_TEST_NSMOUSE 的 sheet）：往开着的表单里填字（照打字时的规则过一遍）、按确定 / 取消，不靠 App 在前台 | test (DM_TEST_NSMOUSE sheet): fill the open sheet (passed through the same rules as typing) and press OK / Cancel, without needing the App in front
    DmTextReq *q = g_text_req; if (!q || q->done) { LOG("DM_TEST_NSMOUSE：sheet——没有开着的表单"); return; }
    NSTextField *f = (NSTextField *)q->alert.accessoryView; f.stringValue = text;
    [q controlTextDidChange:[NSNotification notificationWithName:NSControlTextDidChangeNotification object:f]];
    NSButton *b = q->alert.buttons[ok ? 0 : 1];
    LOG("DM_TEST_NSMOUSE：sheet 填「%s」→「%s」，确定%s，按%s", text.UTF8String, f.stringValue.UTF8String, q->alert.buttons[0].enabled ? "可按" : "置灰", ok ? "确定" : "取消");
    if (b.enabled) [b performClick:nil];
}
static void text_input_handoff_pad(void) {   // dm_gamepad.m 的按键回调（主线程）：表单开着时手柄有按键 → 换成屏幕键盘 | dm_gamepad.m's press callback (main thread): a controller press while the sheet is open → hand over to the on-screen keyboard
    if (g_live) dm_padmode_request_pc(0);   // a controller press: back to the console interface (PC mode, dm_padmode.c)
    DmTextReq *q = g_text_req; if (q && !q->done) [g_win endSheet:q->alert.window returnCode:SHEET_TO_PAD];
}
static int text_input_cancel(void) {   // 主线程：有开着的输入框就按「取消」交结果并收起表单；返回 1 = 有 | main thread: if an input box is open, hand over "Cancel" and close the sheet; returns 1 if there was one
    DmTextReq *q = g_text_req; if (!q || q->done) return 0;
    text_req_finish(q, 0, nil); [g_win endSheet:q->alert.window returnCode:NSAlertSecondButtonReturn]; return 1;
}
static int text_sheet(const char *title, const char *sub, const char *guide, const char *initial, char *out, int out_cap) {   // 表单：1 确定 / 0 取消 / 2 换成屏幕键盘（out 是已打的字） | the sheet: 1 OK / 0 cancel / 2 hand over to the on-screen keyboard (out holds what was typed)
    DmTextReq *q = [DmTextReq new]; q->sem = dispatch_semaphore_create(0);
    dispatch_async(dispatch_get_main_queue(), ^{
        extern int g_swkbd_name_panel, g_swkbd_numeric_max; q->num_max = g_swkbd_numeric_max; q->kind = q->num_max >= 0 ? DM_VKBD_NUM : g_swkbd_name_panel ? DM_VKBD_NAME : DM_VKBD_TEXT;
        NSAlert *a = [NSAlert new];
        a.messageText = title && *title ? @(title) : @(ui(q->kind == DM_VKBD_NAME ? "dmNameTitle" : q->kind == DM_VKBD_NUM ? "dmQtyTitle" : "dmInputTitle"));
        NSString *info = [NSString stringWithFormat:@"%s%s%s", sub ? sub : "", sub && *sub && guide && *guide ? "\n" : "", guide ? guide : ""];
        if (q->kind == DM_VKBD_NAME) info = info.length ? [info stringByAppendingFormat:@"\n%s", ui("dmNameRule")] : @(ui("dmNameRule"));
        if (q->kind == DM_VKBD_NUM) info = [NSString stringWithFormat:@"0 – %d", q->num_max];
        a.informativeText = info;
        [a addButtonWithTitle:@(ui("dmConfirm"))]; [a addButtonWithTitle:@(ui("dmCancel"))];
        a.buttons[1].keyEquivalent = @"\033";   // Esc = 「取消」（系统只给英文标题「Cancel」自动配 Esc） | Esc = "Cancel" (the system assigns Esc automatically only to the English title "Cancel")
        NSTextField *f = [[NSTextField alloc] initWithFrame:NSMakeRect(0, 0, 300, 24)];
        f.stringValue = initial ? @(initial) : @"";
        if (q->kind == DM_VKBD_NAME) f.placeholderString = @(ui("dmNameBlankRandom")); else if (guide && *guide) f.placeholderString = @(guide);
        f.delegate = q;
        a.accessoryView = f; [a layout]; a.window.initialFirstResponder = f;
        f.target = a.buttons.firstObject; f.action = @selector(performClick:);   // 在输入框里按回车 = 点「确定」（明确接上，不靠系统把回车转给缺省按钮） | pressing Return in the input field = clicking "OK" (wired explicitly, not relying on the system forwarding Return to the default button)
        g_text_req = q; q->alert = a;
        [q controlTextDidChange:[NSNotification notificationWithName:NSControlTextDidChangeNotification object:f]];   // 带过来的字（屏幕键盘交过来的）也按规则量一次 | text carried over (handed over by the on-screen keyboard) is checked by the rules once too
        [a beginSheetModalForWindow:g_win completionHandler:^(NSModalResponse m) {
            if (g_text_req == q) g_text_req = nil;
            DM_EV("sheet", "result:s len:d", m == NSAlertFirstButtonReturn ? "ok" : m == SHEET_TO_PAD ? "pad" : "cancel", (int)f.stringValue.length);   // tests: how the box closed and how much text it held (never the text)
            text_req_finish(q, m == NSAlertFirstButtonReturn ? 1 : m == SHEET_TO_PAD ? 2 : 0, f.stringValue);   // 退出时已按取消交过结果的，这里不再交 | if the quit already handed over "Cancel", nothing more is handed over here
        }];
        // 表单出来后光标要在输入框里：只指定「初始第一响应者」不保险（模态框时实测第一响应者是弹框自己，要先点一下输入框才能打字），显式指定一次
        // The cursor must be in the input field once the sheet appears: specifying only the "initial first responder" is not reliable (measured with the modal dialog: the first responder was the dialog itself, and the field had to be clicked before typing), so it is specified explicitly once
        [a.window makeFirstResponder:f];
        LOG("前端：输入框已弹出（游戏窗口上的表单，%s）", a.window.visible ? "在屏上" : "还没上屏：窗口最小化着或另一个表单还开着");
    });
    dispatch_semaphore_wait(q->sem, DISPATCH_TIME_FOREVER);
    if (!q->ok) return 0;
    snprintf(out, out_cap, "%s", q->text.UTF8String);
    if (q->ok == 1 && q->kind == DM_VKBD_NAME && !*out && !dm_name_blank_random(out, out_cap)) return 0;   // 名字留空确定 = 随机取名（同屏幕键盘、iOS） | name left empty and confirmed = random name (as the on-screen keyboard and iOS)
    return q->ok;
}
int front_text_input(const char *title, const char *sub, const char *guide, const char *initial, int max_chars, char *out, int out_cap) {
    if (!g_layer || !g_win) return -1;
    // 用手柄玩：游戏画面上的屏幕键盘（dm_vkbd_ui.m）；用键盘鼠标：表单。中途换了设备就换另一种，已打的字带过去。截断按 UTF-16 单元在 hle_swkbd.c 统一做
    // Played with a controller: the on-screen keyboard over the game picture (dm_vkbd_ui.m); with keyboard and mouse: the sheet. Switching devices midway switches to the other, keeping what was typed. Truncation is done uniformly in hle_swkbd.c in UTF-16 units
    char cur[1024]; snprintf(cur, sizeof cur, "%s", initial ? initial : "");
    for (int pad = dm_vkbd_wanted();; pad = !pad) {
        int r = pad ? dm_vkbd_input(title, cur, max_chars, out, out_cap) : text_sheet(title, sub, guide, cur, out, out_cap);
        if (r != 2) return r;
        snprintf(cur, sizeof cur, "%s", out);
        LOG("前端：输入框——%s（带过去「%s」）", pad ? "键盘 / 鼠标有输入，屏幕键盘换成表单" : "手柄有按键，表单换成屏幕键盘", cur);
    }
}

// 存档没写进去（front.h；宿主 hle_fs.c 在游戏线程调，盖过那里只记日志的弱实现）：同 iOS 壳，告诉玩家「存储空间不足，进度未保存」，只通知、不改存档流程。
// 在主线程弹成游戏窗口上的表单：不开模态循环，游戏线程不等它，主队列上别的事照走；已有一个在屏上就不再叠，只记一行。没有窗口（命令行没开 DM_WINDOW）只记日志
// Save not written (front.h; called by the host's hle_fs.c on the game thread, overriding the weak implementation there that only logs): like the iOS shell, tell the player 「存储空间不足，进度未保存」(Not enough storage. Progress was not saved) -- notify only, the save flow is unchanged.
// Shown on the main thread as a sheet on the game window: no modal loop, so the game thread does not wait for it and other main-queue work keeps going; if one is already on screen no second one is stacked, only a log line. Without a window (command line without DM_WINDOW) only a log line
static _Atomic int g_save_alert_on;
void front_save_failed(int err) {
    if (!g_win) { LOG("前端：存档写失败 errno=%d（没有窗口，只记日志）", err); return; }
    if (atomic_exchange(&g_save_alert_on, 1)) { LOG("前端：存档写失败 errno=%d，提示已在屏上，不再叠一个", err); return; }
    LOG("前端：存档写失败 errno=%d，异步提示玩家", err);
    dispatch_async(dispatch_get_main_queue(), ^{
        NSAlert *a = [NSAlert new]; a.messageText = @(ui("dmSaveNoSpace")); [a addButtonWithTitle:@(ui("dmConfirm"))];
        [a beginSheetModalForWindow:g_win completionHandler:^(NSModalResponse r) { (void)r; atomic_store(&g_save_alert_on, 0); LOG("前端：存档失败提示已关"); }];
        LOG("前端：存档失败提示已显示 errno=%d（%s）", err, a.window.visible ? "在屏上" : "窗口最小化着，还原后出现");
    });
}
