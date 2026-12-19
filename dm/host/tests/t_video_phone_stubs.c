// The iOS front end's picture-setting hooks for t_video_phone, the phone build of dm_video.c (the single iOS stub file).
// Simulate both a conservative device and one eligible for the measured A19 Pro profile. When front_ios.m, dm_video.c's
// REC_V or the phone presets change, change this file and t_video_phone.c's expectations in the same commit.
// P2's tests of dm_video_on_uimsg (Apply / Discard / Default) add their dm_custom_* stubs here rather than in a second phone build.
#include <stdio.h>
#include <string.h>
#include "../hle.h"

module_t g_mod[MAX_MOD]; int g_nmod;
char g_dir[512];   // the settings directory (one per test run, under TMPDIR)
int g_fb_calls, g_color_calls, g_color_last = -1;   // what the code under test asked of the front end (read back in each forked case)
int g_mfx = 1;   // MetalFX support (a case sets 0 before it forks)
int g_fgok = 1;   // the system offers MetalFX Temporal and the frame interpolator (a case sets 0 before it forks)
int g_osz = 0;    // the Picture Size this device's chip gets (dm_picios_tier; a case sets it before it forks)
int g_lighting, g_pressure;

int dm_custom_path(const char *name, char *p, size_t n) { snprintf(p, n, "%s/%s", g_dir, name); return 1; }
int front_video_mfx_ok(void) { return g_mfx; }   // every phone the game runs on has MetalFX; g_mfx = 0 tries the path without it
int front_video_firstboot(int rec[3], int cur[3]) {
    g_fb_calls++; rec[0] = 0; rec[1] = g_lighting ? 3 : 4; rec[2] = g_fgok ? 2 : front_video_mfx_ok() ? 1 : 0; for (int i = 0; i < 3; i++) cur[i] = rec[i];
    return 1;
}
int front_video_rec(const char *key) {   // front_ios.m: aa SMAA, aniso 16x, color Accurate, Frame Generation where offered; -1 = no recommendation (0, the original look)
    if (!strcmp(key, "fg")) return g_fgok;
    if (!strcmp(key, "aa")) return 1;
    if (!strcmp(key, "aniso")) return 3;
    if (!strcmp(key, "color")) return 1;
    if (!strcmp(key, "osz")) return g_osz;
    if (!strcmp(key, "rt") || !strcmp(key, "shq") || !strcmp(key, "envsh") || !strcmp(key, "envd")) return g_lighting;
    return -1;
}
void front_video_color(int accurate) { g_color_calls++; g_color_last = accurate; }   // front_ios.m tags the present layer; here it is only counted
// The custom settings store (dm_custom.c) as dm_video_on_uimsg reaches it (Default resets a page's Frame Drops row): the Video tab is
// taken as not on screen, so Default leaves the picture keys alone, and nothing is recorded
int dm_custom_shown(void) { return 0; }
void dm_custom_set_pending(const char *key, int v) { (void)key; (void)v; }
int dm_custom_default(const char *key) { (void)key; return 0; }

int dm_ios_pressure(void) { return g_pressure; }
