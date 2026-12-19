// Ray-traced key-light shadows and ambient occlusion, first version: the Mac's Ray Tracing row (dm_video.c dm_video_rt; DM_RT=0/1/2 forces it), live, off by default. Included by nvn_mtl.m after nvn_mv.inc; replay
// thread. Needs hardware ray tracing and the motion vector pass, whose record of the depth prepass it reuses (mv_note_draw): every opaque object the prepass drew, with what it takes to draw it again.
//
// Before the first forward draw of a frame, rtx_frame:
//   1. draws again what is new or has moved, with the shader's own vertex code (dm_capture, dmsh_rules.py capture_entry) and no rasterization: skinning, cloth and the object's transform come out of the game's
//      code, as world positions in a buffer;
//   2. builds one primitive acceleration structure per object from those positions and the draw's own index buffer. What hasn't moved keeps the one it has, so a static scene costs nothing here;
//   3. builds one instance acceleration structure over them (the geometry is already in world space, the transforms are identity);
//   4. traces one ray toward the key light per pixel of half the picture each way (DM_RT_KEY_HALF=0: the whole of it), spread over a small sun (DM_RT_SUN=<radius, tangent>), then a depth-aware box over the 4 x 4
//      pattern of those spreads, into the mask in the support buffer (support_buf), which every shader has bound: sharp at contact, softer with distance;
//   Each pass skips what was black in last frame's picture (DM_RT_DARK=<linear luminance, 0 = nothing skipped>): it shows nothing whatever a ray finds, and most of a dungeon's picture is black.
//   7. traces mirror rays off every surface at half the picture each way, every other pixel, and reads what they hit from last frame's picture; the forward shaders (dmsh_rules.py rt_env_hook) add that to each surface by its own normal, roughness and reflectance, the game's image lighting cube standing in where a ray hit nothing (DM_RT_SHOW=1 roughness bands, 2 normals, 3 this term alone, 4 reflectance, 5 the cube's part, 6 the rays' part; DM_RT_REFL=0 turns it
//      off, DM_RT_REFL_REACH=<world units>, DM_RT_REFL_K=<times the physical strength, 1 by default>, DM_RT_WET=<0..1 forces how damp the place is, else dm_video.c's table by level>, DM_RT_REFL_SEEN=<how lit a surface must be to show them all, 0 = always>: a floor in the dark stays dark, as the light radius is gameplay);
//   6. traces rays to the first four local lights of each pixel's tile (torches, spot lights, the hero's light, missiles) at half the picture each way, then the same box (DM_RT_LOCAL=0 turns it off, DM_RT_LOCAL_SRC=<world
//      units> is the size of the flame, DM_RT_LOCAL_STOP=<world units> how far short of the light a ray stops, so a torch doesn't shadow itself, DM_RT_LOCAL_FILL=<0..1> what a blocked ray leaves, for the bounced light nothing traces);
//   5. traces short rays (DM_RT_AO=<rays>, 1 by default, 0 = none) around each pixel's normal (from depth) into a plane of their own, then a box over the 4 x 4 pattern of their directions into the plane behind the mask.
// The forward shaders read both at their own pixel (dmsh_rules.py rt_shadow_hook, rt_ao_hook): for layer 0 the darker of the mask and the game's shadow map (DM_RT=2: the mask alone), and the colour times the occlusion,
// which the key and local lights divide back out, so it stays on the ambient terms. Alpha-tested casters (foliage, hair) aren't in the structures, as opaque triangles would cast solid cards: they stay in the map. Characters (what the game draws
// into its layer 1, nvn_mv.inc rtu_*) stay out of the key light's rays by their instance mask, since that view's axis differs by a few degrees and they would have two shadows. They get rays of their own along it (DM_RT_CHAR=0
// turns those off, DM_RT_CHAR_SUN=<radius, tangent> spreads them), which hit characters only, and the game's layer 1 then draws only what can't be in the structures (hair, cloaks), so the rays decide the shape: sharp at
// the feet, softer toward the head. The occlusion's rays hit them too.
// DM_RT_BIAS=<world units> moves the ray's start off the surface, DM_RT_AO_R=<world units> is the occlusion's reach, DM_RT_AO_P=<power> its curve, DM_RT_AO_HALF=0 traces it at the whole picture rather than half each way, DM_RT=3 traces no key light, DM_RT_AO_CHARS=2/1/0 lets its rays hit every character, the hero alone or none, DM_RT_DUMP=<frame>:<file.pgm> writes the planes as they stand.
@interface RtBlas : NSObject { @public __strong id<MTLAccelerationStructure> as; uint64_t last, hash; NSUInteger tris, bytes; int built, chr, sized; float pos[3]; NSUInteger sz_tris; MTLAccelerationStructureSizes sz; } @end
@implementation RtBlas @end
enum { RT_NEW_PER_FRAME = 24, RT_WORLD = 1, RT_CHAR = 2, RT_MAX_INST = 8192, RT_CAP_BYTES = 32 << 20, RT_SCRATCH_BYTES = 96 << 20, RT_U_STRIDE = 512, RT_KEEP_FRAMES = 600, RT_KEEP_RADIUS = 70, RT_AS_MAX_MB = 256 };
typedef struct { float ivp[16]; float iview[16]; float pvp[16]; float vp[16]; float view[4]; float dir[4]; uint32_t size[2]; float bias, maxd; float ao_r, ao_cam[3], ao_pow; uint32_t ao_rays, ao_shift, tiles[2]; float l_src, l_stop, sun; uint32_t key_shift; float l_fill; float dir2[3], char_sun, refl_reach, dark; } rtx_u;
_Static_assert(sizeof(rtx_u) <= RT_U_STRIDE - 16, "RT uniforms overlap the blur mask");
_Static_assert(offsetof(rtx_u, view) == 256, "RT matrix layout differs from Metal");
static struct {
    uint64_t history_frame, history_ok, history_skipped;
    MTLResourceID history_target;
    float history_view[4];
    uint32_t history_size[2];
    int inited, bad, reported_level; NSMutableDictionary<NSNumber *, RtBlas *> *blas;
    __strong id<MTLBuffer> cap, scratch, inst, unif; __strong id<MTLAccelerationStructure> tlas; NSUInteger tlas_bytes; __strong id<MTLComputePipelineState> noppso, rpso, rbpso, cpso, kpso, kblurpso, aopso, blurpso, lpso, lblurpso, allpso; __strong id<MTLBuffer> aoraw, lraw, kraw, craw, rraw; __strong id<MTL4ArgumentTable> ct, bt;
    uint64_t built_frame, frames, built_blas, built_tris, reused, since; float cam[3]; float dir[3]; size_t as_bytes; float bias, ao_r, ao_p; int dir_logged, mode, ao_rays, ao_shift, ao_chars, local, key_shift; float l_src, l_stop, sun, l_fill, char_sun, char_dir[3], refl_reach, refl_k, refl_seen, dark; int show; int char_on, refl_on;
} g_rtx;
static const char *g_rtx_who = "";
// The row's level, read at each submission: Light traces the key light, the occlusion and the materials; Standard adds the characters' own shadows; Full adds the local lights. DM_RT_CHAR, DM_RT_LOCAL and DM_RT_AO can still turn a part off at launch
static int g_rtx_lv = 3;
#define RTX_TG MTLSizeMake(32, 32, 1)   // the kernels' threadgroup (16 x 16 measured the same, 2026-11-07)
typedef struct { __unsafe_unretained id<MTLComputePipelineState> pso; uint64_t raw, plane; MTLSize grid; int kind; } blur_t;   /* kind: 0 key, 1 characters, 2 occlusion, 3 local lights, 4 mirror rays (rt_blur_all's order) */   // a trace's blur, run after every trace is in flight: one barrier for all of them instead of one per part (Cathedral −1.1 ms a frame, ABBA 4+4, 2026-11-07; the picture is the same by construction)
#define RTX_CHAR_NOW() (g_rtx.char_on && g_rtx_lv >= 2)
#define RTX_LOCAL_NOW() (g_rtx.local && g_rtx_lv >= 3)
int rtx_chars_traced(void) { return g_rtx.inited && !g_rtx.bad && RTX_CHAR_NOW(); }
static const char *g_rtx_msl =
    "kernel void rt_nop(uint id [[thread_position_in_grid]]) {}\n"   // one thread, nothing: a timestamp after the structure builds lands on it (DM_NVN_PASSGPU rt_build)
    "#include <metal_stdlib>\n#include <metal_raytracing>\nusing namespace metal;\nusing namespace metal::raytracing;\n"
    "struct U { float4x4 ivp; float4x4 iview; float4x4 pvp; float4x4 vp; float4 view; float4 dir; uint2 size; float bias; float maxd; float ao_r; packed_float3 ao_cam; float ao_pow; uint ao_rays; uint ao_shift; packed_uint2 tiles; float l_src; float l_stop; float sun; uint key_shift; float l_fill; packed_float3 dir2; float char_sun; float refl_reach; float dark; };\n"
    "constant float bayer[16] = {0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5};\n"
    "static float3 rt_world(constant U& u, uint2 id, float d) { float2 ndc = float2(2 * (id.x + 0.5 - u.view.x) / u.view.z - 1, 1 - 2 * (id.y + 0.5 - u.view.y) / u.view.w); float4 w = u.ivp * float4(ndc, d, 1); return w.xyz / w.w; }\n"
    // What was black last frame shows nothing whatever a ray finds, and most of a dungeon's picture is black: those pixels trace nothing
    "static bool rt_dark(constant U& u, texture2d<float> last, uint2 fp) { return u.dark > 0.0 && dot(last.read(min(fp, uint2(last.get_width() - 1, last.get_height() - 1))).rgb, float3(0.2126, 0.7152, 0.0722)) < u.dark; }\n"
    "kernel void rt_shadow(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], instance_acceleration_structure as [[buffer(1)]], device uchar *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> u.key_shift; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; uint2 fp = id << u.key_shift; float d = dp.read(fp);\n"
    "  if (d <= 0.0 || rt_dark(u, last, fp)) { out[at] = 255; return; }\n"
    "  float3 p = rt_world(u, fp, d), dir = u.dir.xyz; float3 t = abs(dir.y) < 0.9 ? normalize(cross(dir, float3(0, 1, 0))) : normalize(cross(dir, float3(1, 0, 0))), b = cross(dir, t);\n"
    "  float dith = (bayer[(id.y & 3) * 4 + (id.x & 3)] + 0.5) / 16.0, a = 6.2831853 * fract(dith * 5.0), rr = sqrt(dith) * u.sun; float3 dj = normalize(dir + t * (rr * cos(a)) + b * (rr * sin(a)));\n"
    "  ray r; r.origin = p + dir * u.bias; r.direction = dj; r.min_distance = 0; r.max_distance = u.maxd;\n"
    "  intersector<instancing> i; i.accept_any_intersection(true); i.force_opacity(forced_opacity::opaque);\n"
    "  auto h = i.intersect(r, as, 1); out[at] = h.type == intersection_type::none ? 255 : 0; }\n"
    "kernel void rt_shadow_blur(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], const device uchar *in [[buffer(1)]], device uchar *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> u.key_shift; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; if (rt_dark(u, last, id << u.key_shift)) { out[at] = in[at]; return; } float d = dp.read(id << u.key_shift), sum = 0, wt = 0;\n"
    "  for (int y = -2; y < 2; y++) for (int x = -2; x < 2; x++) { int2 q = int2(id) + int2(x, y); if (q.x < 0 || q.y < 0 || q.x >= int(gs.x) || q.y >= int(gs.y)) continue; float dq = dp.read(uint2(q) << u.key_shift); if (abs(dq - d) < 0.0015) { sum += float(in[uint(q.y) * gs.x + uint(q.x)]); wt += 1; } }\n"
    "  out[at] = wt > 0 ? uchar(sum / wt + 0.5) : in[at]; }\n"
    "kernel void rt_char(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], instance_acceleration_structure as [[buffer(1)]], device uchar *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> u.key_shift; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; uint2 fp = id << u.key_shift; float d = dp.read(fp);\n"
    "  if (d <= 0.0 || rt_dark(u, last, fp)) { out[at] = 255; return; }\n"
    "  float3 p = rt_world(u, fp, d), dir = float3(u.dir2); float3 t = abs(dir.y) < 0.9 ? normalize(cross(dir, float3(0, 1, 0))) : normalize(cross(dir, float3(1, 0, 0))), b = cross(dir, t);\n"
    "  float dith = (bayer[(id.y & 3) * 4 + (id.x & 3)] + 0.5) / 16.0, a = 6.2831853 * fract(dith * 5.0), rr = sqrt(dith) * u.char_sun; float3 dj = normalize(dir + t * (rr * cos(a)) + b * (rr * sin(a)));\n"
    "  ray r; r.origin = p + dir * 0.1; r.direction = dj; r.min_distance = 0; r.max_distance = 30;\n"
    "  intersector<instancing> i; i.accept_any_intersection(true); i.force_opacity(forced_opacity::opaque);\n"
    "  auto h = i.intersect(r, as, 2); out[at] = h.type == intersection_type::none ? 255 : 0; }\n"
    "constexpr sampler rt_mip(filter::linear, mip_filter::linear, address::clamp_to_edge);\n"
    "kernel void rt_refl(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], instance_acceleration_structure as [[buffer(1)]], device uchar4 *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> 1; if (id.x >= gs.x || id.y >= gs.y || ((id.x + id.y) & 1u) != 0) return; uint at = id.y * gs.x + id.x; uchar4 o = uchar4(0); uint2 fp = id * 2; float d = dp.read(fp);\n"
    "  if (d <= 0.0 || fp.x < 2 || fp.y < 2 || fp.x + 2 >= u.size.x || fp.y + 2 >= u.size.y || rt_dark(u, last, fp)) { out[at] = o; return; }\n"
    "  float3 p = rt_world(u, fp, d);\n"
    "  float dl = dp.read(uint2(fp.x - 2, fp.y)), dr = dp.read(uint2(fp.x + 2, fp.y)), du = dp.read(uint2(fp.x, fp.y - 2)), dd = dp.read(uint2(fp.x, fp.y + 2));\n"
    "  float3 ax = abs(dl - d) < abs(dr - d) ? p - rt_world(u, uint2(fp.x - 2, fp.y), dl) : rt_world(u, uint2(fp.x + 2, fp.y), dr) - p;\n"
    "  float3 ay = abs(du - d) < abs(dd - d) ? p - rt_world(u, uint2(fp.x, fp.y - 2), du) : rt_world(u, uint2(fp.x, fp.y + 2), dd) - p;\n"
    "  float3 n = cross(ax, ay); float nn = length(n); if (nn < 1e-9) { out[at] = o; return; } n /= nn; float3 cam = float3(u.ao_cam); if (dot(n, cam) < 0) n = -n;\n"
    "  float3 dir = reflect(-cam, n);\n"
    "  ray r; r.origin = p + n * u.bias; r.direction = dir; r.min_distance = 0; r.max_distance = u.refl_reach;\n"
    "  intersector<instancing> i; i.force_opacity(forced_opacity::opaque); auto h = i.intersect(r, as, 3);\n"
    "  if (h.type == intersection_type::none) { out[at] = o; return; }\n"
    // The depth prepass is current, while the forward colour still belongs to the preceding view.
    "  float4 q = float4(r.origin + dir * h.distance, 1); float4 prev = u.pvp * q, cur = u.vp * q;\n"
    "  if (!(prev.w > 0 && cur.w > 0)) { out[at] = o; return; }\n"
    "  float3 a = prev.xyz / prev.w, b = cur.xyz / cur.w; float2 flip = float2(0.5, -0.5);\n"
    "  float2 uv = a.xy * flip + 0.5, now = b.xy * flip + 0.5;\n"
    "  if (!(all(uv >= 0) && all(uv < 1) && all(now >= 0) && all(now < 1) && a.z > 0 && a.z <= 1 && b.z > 0 && b.z <= 1)) { out[at] = o; return; }\n"
    "  float2 px = u.view.xy + uv * u.view.zw, hit = u.view.xy + now * u.view.zw;\n"
    "  if (!(all(px >= 0) && all(px < float2(u.size)) && all(hit >= 0) && all(hit < float2(u.size)))) { out[at] = o; return; }\n"
    "  float dq = dp.read(uint2(hit)); if (!(dq > 0 && abs(dq - b.z) <= 0.004)) { out[at] = o; return; }\n"
    "  float2 fade = min(min(uv, 1 - uv), min(now, 1 - now));\n"
    "  float conf = saturate(min(fade.x, fade.y) * 10.0) * saturate(1 - h.distance / u.refl_reach);\n"
    "  float3 rgb = last.sample(rt_mip, px / float2(u.size), level(0.0)).rgb;\n"
    "  if (!all(isfinite(rgb))) { out[at] = o; return; } float3 col = clamp(rgb, 0.0, 16.0) * conf;\n"
    "  out[at] = uchar4(uchar3(sqrt(col / 16.0) * 255.0 + 0.5), uchar(conf * 255)); }\n"
    "kernel void rt_ao(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], instance_acceleration_structure as [[buffer(1)]], device uchar *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> u.ao_shift; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; uint st = 1u << u.ao_shift; uint2 fp = id * st; float d = dp.read(fp);\n"
    "  if (d <= 0.0 || fp.x < st || fp.y < st || fp.x + st >= u.size.x || fp.y + st >= u.size.y || rt_dark(u, last, fp)) { out[at] = 255; return; }\n"
    "  float3 p = rt_world(u, fp, d);\n"
    "  float dl = dp.read(uint2(fp.x - st, fp.y)), dr = dp.read(uint2(fp.x + st, fp.y)), du = dp.read(uint2(fp.x, fp.y - st)), dd = dp.read(uint2(fp.x, fp.y + st));\n"
    "  float3 ax = abs(dl - d) < abs(dr - d) ? p - rt_world(u, uint2(fp.x - st, fp.y), dl) : rt_world(u, uint2(fp.x + st, fp.y), dr) - p;\n"
    "  float3 ay = abs(du - d) < abs(dd - d) ? p - rt_world(u, uint2(fp.x, fp.y - st), du) : rt_world(u, uint2(fp.x, fp.y + st), dd) - p;\n"
    "  float3 n = cross(ax, ay); float nl = length(n); if (nl < 1e-9) { out[at] = 255; return; } n /= nl; float3 cam = float3(u.ao_cam); if (dot(n, cam) < 0) n = -n;\n"
    "  float3 t = abs(n.y) < 0.9 ? normalize(cross(n, float3(0, 1, 0))) : normalize(cross(n, float3(1, 0, 0))); float3 b = cross(n, t);\n"
    "  float dith = (bayer[(id.y & 3) * 4 + (id.x & 3)] + 0.5) / 16.0; float occ = 0;\n"
    "  intersector<instancing> i; i.force_opacity(forced_opacity::opaque);\n"
    "  for (uint k = 0; k < u.ao_rays; k++) {\n"
    "    float a = 6.2831853 * fract(dith + k * 0.61803398), rr = sqrt((k + fract(dith * 7.0 + 0.5)) / float(u.ao_rays)); float3 dir = normalize(t * (rr * cos(a)) + b * (rr * sin(a)) + n * sqrt(max(0.0, 1 - rr * rr)));\n"
    "    ray r; r.origin = p + n * u.bias; r.direction = dir; r.min_distance = 0; r.max_distance = u.ao_r;\n"
    "    auto h = i.intersect(r, as, 0xff); if (h.type != intersection_type::none) { float f = 1 - h.distance / u.ao_r; occ += f * f; } }\n"
    "  out[at] = uchar(clamp(1 - occ / float(u.ao_rays), 0.0, 1.0) * 255 + 0.5); }\n"
    "kernel void rt_local(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture_buffer<float> lights [[texture(1)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], instance_acceleration_structure as [[buffer(1)]], device uchar4 *out [[buffer(2)]], const device uint *cnt [[buffer(3)]], const device uint *list [[buffer(4)]]) {\n"
    "  uint2 gs = u.size >> 1; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; uchar4 o = uchar4(255); uint2 fp = id * 2; float d = dp.read(fp);\n"
    "  if (d <= 0.0 || fp.x < 2 || fp.y < 2 || fp.x + 2 >= u.size.x || fp.y + 2 >= u.size.y || rt_dark(u, last, fp)) { out[at] = o; return; }\n"
    "  uint tx = min(uint((float(fp.x) + 0.5 - u.view.x) / u.view.z * float(u.tiles.x)), u.tiles.x - 1), ty = min(uint((float(fp.y) + 0.5 - u.view.y) / u.view.w * float(u.tiles.y)), u.tiles.y - 1), tile = tx + ty * u.tiles.x;\n"
    "  uint c = cnt[tile], n1 = c & 63, n2 = (c >> 6) & 1023, nl = n2 + ((c >> 16) & 255) + (c >> 24); if (nl == 0) { out[at] = o; return; }\n"
    "  float3 p = rt_world(u, fp, d);\n"
    "  float dl = dp.read(uint2(fp.x - 2, fp.y)), dr = dp.read(uint2(fp.x + 2, fp.y)), du = dp.read(uint2(fp.x, fp.y - 2)), dd = dp.read(uint2(fp.x, fp.y + 2));\n"
    "  float3 ax = abs(dl - d) < abs(dr - d) ? p - rt_world(u, uint2(fp.x - 2, fp.y), dl) : rt_world(u, uint2(fp.x + 2, fp.y), dr) - p;\n"
    "  float3 ay = abs(du - d) < abs(dd - d) ? p - rt_world(u, uint2(fp.x, fp.y - 2), du) : rt_world(u, uint2(fp.x, fp.y + 2), dd) - p;\n"
    "  float3 n = cross(ax, ay); float nn = length(n); if (nn < 1e-9) { out[at] = o; return; } n /= nn; if (dot(n, float3(u.ao_cam)) < 0) n = -n;\n"
    "  float dith = (bayer[(id.y & 3) * 4 + (id.x & 3)] + 0.5) / 16.0; float a = 6.2831853 * dith, b = fract(dith * 7.0 + 0.5); float3 jit = float3(cos(a) * sqrt(1 - (2 * b - 1) * (2 * b - 1)), 2 * b - 1, sin(a) * sqrt(1 - (2 * b - 1) * (2 * b - 1))) * u.l_src;\n"
    "  intersector<instancing> i; i.accept_any_intersection(true); i.force_opacity(forced_opacity::opaque);\n"
    "  for (uint k = 0; k < min(nl, 4u); k++) {\n"
    "    uint li = list[(tile << 8) + n1 + k]; float3 lv = lights.read(li).xyz; float3 lw = (u.iview * float4(lv, 1)).xyz + jit; float3 L = lw - p; float ds = length(L);\n"
    "    if (k < n2) { float rad = lights.read(li + 1).w; if (rad > 0 && ds > rad + u.l_src) continue; }\n"
    "    if (ds <= u.l_stop || dot(n, L) <= 0) continue;\n"
    "    ray r; r.origin = p + n * u.bias; r.direction = L / ds; r.min_distance = 0; r.max_distance = ds - u.l_stop;\n"
    "    auto h = i.intersect(r, as, 1); if (h.type != intersection_type::none) o[k] = uchar(u.l_fill * 255); }\n"
    "  out[at] = o; }\n"
    "kernel void rt_local_blur(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], const device uchar4 *in [[buffer(1)]], device uchar4 *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> 1; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; if (rt_dark(u, last, id * 2)) { out[at] = in[at]; return; } float d = dp.read(id * 2), wt = 0; float4 sum = 0;\n"
    "  for (int y = -2; y < 2; y++) for (int x = -2; x < 2; x++) { int2 q = int2(id) + int2(x, y); if (q.x < 0 || q.y < 0 || q.x >= int(gs.x) || q.y >= int(gs.y)) continue; float dq = dp.read(uint2(q) * 2); if (abs(dq - d) < 0.0015) { sum += float4(in[uint(q.y) * gs.x + uint(q.x)]); wt += 1; } }\n"
    "  out[at] = wt > 0 ? uchar4(sum / wt + 0.5) : in[at]; }\n"
    // The mirror rays leave every other pixel out, a checkerboard: what they find is smooth, so half the rays look the same
    "kernel void rt_refl_blur(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], const device uchar4 *in [[buffer(1)]], device uchar4 *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> 1; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; if (rt_dark(u, last, id * 2)) { out[at] = uchar4(0); return; } float d = dp.read(id * 2), wt = 0; float4 sum = 0;\n"
    "  for (int y = -2; y < 2; y++) for (int x = -2; x < 2; x++) { int2 q = int2(id) + int2(x, y); if (q.x < 0 || q.y < 0 || q.x >= int(gs.x) || q.y >= int(gs.y) || ((q.x + q.y) & 1) != 0) continue; float dq = dp.read(uint2(q) * 2); if (abs(dq - d) < 0.0015) { sum += float4(in[uint(q.y) * gs.x + uint(q.x)]); wt += 1; } }\n"
    "  out[at] = wt > 0 ? uchar4(sum / wt + 0.5) : uchar4(0); }\n"
    "kernel void rt_ao_blur(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]], const device uchar *in [[buffer(1)]], device uchar *out [[buffer(2)]]) {\n"
    "  uint2 gs = u.size >> u.ao_shift; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; if (rt_dark(u, last, id << u.ao_shift)) { out[at] = in[at]; return; } float d = dp.read(id << u.ao_shift), sum = 0, wt = 0;\n"
    "  for (int y = -2; y < 2; y++) for (int x = -2; x < 2; x++) { int2 q = int2(id) + int2(x, y); if (q.x < 0 || q.y < 0 || q.x >= int(gs.x) || q.y >= int(gs.y)) continue; float dq = dp.read(uint2(q) << u.ao_shift); float w = abs(dq - d) < 0.0015 ? 1.0 : 0.0; sum += w * float(in[uint(q.y) * gs.x + uint(q.x)]); wt += w; }\n"
    "  float v = (wt > 0 ? sum / wt : float(in[at])) / 255.0; out[at] = uchar(pow(v, u.ao_pow) * 255 + 0.5); }\n"
    // The five blurs in one kernel, for when every plane is on the half grid (the default): each of them compares the same 16 depths around the same
    // pixel, so one pass reads them once and sums each plane that was traced (mask bit 0 key, 1 characters, 2 occlusion, 3 local lights, 4 mirror rays).
    // Each plane's sum runs in the order its own kernel has, so the bytes written are the same (rays_replay.sh compares them)
    "kernel void rt_blur_all(uint2 id [[thread_position_in_grid]], depth2d<float> dp [[texture(0)]], texture2d<float> last [[texture(2)]], constant U& u [[buffer(0)]],\n"
    "    const device uchar *kin [[buffer(1)]], device uchar *kout [[buffer(2)]], const device uchar *cin [[buffer(3)]], device uchar *cout [[buffer(4)]], const device uchar *ain [[buffer(5)]], device uchar *aout [[buffer(6)]],\n"
    "    const device uchar4 *lin [[buffer(7)]], device uchar4 *lout [[buffer(8)]], const device uchar4 *rin [[buffer(9)]], device uchar4 *rout [[buffer(10)]], constant uint& mask [[buffer(11)]]) {\n"
    "  uint2 gs = u.size >> 1; if (id.x >= gs.x || id.y >= gs.y) return; uint at = id.y * gs.x + id.x; uint m = mask;\n"
    "  if (rt_dark(u, last, id * 2)) { if (m & 1) kout[at] = kin[at]; if (m & 2) cout[at] = cin[at]; if (m & 4) aout[at] = ain[at]; if (m & 8) lout[at] = lin[at]; if (m & 16) rout[at] = uchar4(0); return; }\n"
    "  float d = dp.read(id * 2), wt = 0, wr = 0, ks = 0, cs = 0, as = 0; float4 ls = 0, rs = 0;\n"
    "  for (int y = -2; y < 2; y++) for (int x = -2; x < 2; x++) { int2 q = int2(id) + int2(x, y); if (q.x < 0 || q.y < 0 || q.x >= int(gs.x) || q.y >= int(gs.y)) continue; float dq = dp.read(uint2(q) * 2); if (!(abs(dq - d) < 0.0015)) continue;\n"
    "    uint qa = uint(q.y) * gs.x + uint(q.x); wt += 1; if (m & 1) ks += float(kin[qa]); if (m & 2) cs += float(cin[qa]); if (m & 4) as += float(ain[qa]); if (m & 8) ls += float4(lin[qa]);\n"
    "    if ((m & 16) && ((q.x + q.y) & 1) == 0) { rs += float4(rin[qa]); wr += 1; } }\n"
    "  if (m & 1) kout[at] = wt > 0 ? uchar(ks / wt + 0.5) : kin[at];\n"
    "  if (m & 2) cout[at] = wt > 0 ? uchar(cs / wt + 0.5) : cin[at];\n"
    "  if (m & 4) { float v = (wt > 0 ? as / wt : float(ain[at])) / 255.0; aout[at] = uchar(pow(v, u.ao_pow) * 255 + 0.5); }\n"
    "  if (m & 8) lout[at] = wt > 0 ? uchar4(ls / wt + 0.5) : lin[at];\n"
    "  if (m & 16) rout[at] = wr > 0 ? uchar4(rs / wr + 0.5) : uchar4(0); }\n";
__attribute__((weak)) int dm_video_rt(void) { return 0; }   // the host's dm_video.c
__attribute__((weak)) int dm_video_rt_level(void) { return 3; }
__attribute__((weak)) float dm_env_wetness(void) { return 0.0f; }   // the host's dm_video.c: how damp this place is
__attribute__((weak)) float dm_env_ibl_intensity(void) { return 1.0f; }   // the host's dm_video.c: the iblIntensity this environment's artists set
// Hardware ray tracing only: supportsRaytracing also answers yes on older chips, which do it in software
int mtl_rt_supported(void) { static dispatch_once_t once; static int supported;
    dispatch_once(&once, ^{ id<MTLDevice> d = MTLCreateSystemDefaultDevice(); supported = [d supportsRaytracing] && [d supportsFamily:MTLGPUFamilyApple9]; });
    return supported; }
static int g_rtx_on;   // read at the start of each submission
int rtx_want(void) { return g_rtx_on; }
#if TARGET_OS_OSX
// Prepare only the immutable library. The submit thread still owns every scene resource.
static id<MTLLibrary> g_rt_library;
static void rtx_prewarm(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        id<MTLDevice> device = g_dev;
        dispatch_async(g_aux_q, ^{ @autoreleasepool {
            uint64_t start = bp_now();
            id<MTLLibrary> lib = [device newLibraryWithSource:@(g_rtx_msl) options:nil error:NULL];
            if (!lib) return;  // rtx_init retries with normal error reporting
            host_built(0, start, "ray tracing (prebuilt)");
            os_unfair_lock_lock(&g_aux_lk);
            g_rt_library = lib;
            os_unfair_lock_unlock(&g_aux_lk);
        } });
    });
}
#endif
// Strengthen contact shadows and polished surfaces only on the Mac Full tier.
// Refresh when the live row changes, keeping explicit diagnostic overrides.
static void rtx_lighting_defaults(void) {
    int full = TARGET_OS_OSX && g_rtx_lv >= 3;
    const char *rays = getenv("DM_RT_AO"), *reach = getenv("DM_RT_AO_R");
    const char *power = getenv("DM_RT_AO_P"), *mirror = getenv("DM_RT_REFL_K");
    g_rtx.ao_rays = rays ? atoi(rays) : full ? 2 : 1;
    g_rtx.ao_r = reach ? (float)atof(reach) : full ? 4.5f : 4.0f;
    g_rtx.ao_p = power ? (float)atof(power) : full ? 2.6f : 2.0f;
    g_rtx.refl_k = mirror ? (float)atof(mirror) : full ? 1.12f : 1.0f;
}
static int rtx_init(void) {
    if (g_rtx.inited) return !g_rtx.bad; g_rtx.inited = 1;
    // These host pipelines are outside the game's warm-up counters.
    uint64_t start_ns = bp_now();
    NSError *e = nil; id<MTLLibrary> lib = nil;
#if TARGET_OS_OSX
    os_unfair_lock_lock(&g_aux_lk);
    lib = g_rt_library;
    os_unfair_lock_unlock(&g_aux_lk);
    if (lib.device != g_dev) lib = nil;
#endif
    int prebuilt = lib != nil;
    if (!lib) lib = [g_dev newLibraryWithSource:@(g_rtx_msl) options:nil error:&e];
    uint64_t library_ns = bp_now() - start_ns;
    id<MTLFunction> fn = [lib newFunctionWithName:@"rt_shadow"], fa = [lib newFunctionWithName:@"rt_ao"], fb = [lib newFunctionWithName:@"rt_ao_blur"];
    g_rtx.kpso = fn ? [g_dev newComputePipelineStateWithFunction:fn error:&e] : nil;
    { id<MTLFunction> fz = [lib newFunctionWithName:@"rt_nop"]; g_rtx.noppso = fz ? [g_dev newComputePipelineStateWithFunction:fz error:&e] : nil; }
    { id<MTLFunction> fk = [lib newFunctionWithName:@"rt_shadow_blur"]; g_rtx.kblurpso = fk ? [g_dev newComputePipelineStateWithFunction:fk error:&e] : nil; g_rtx.kraw = [g_dev newBufferWithLength:(NSUInteger)3840 * 2160 options:MTLResourceStorageModePrivate]; const char *kh = getenv("DM_RT_KEY_HALF"), *su = getenv("DM_RT_SUN"); g_rtx.key_shift = kh ? atoi(kh) > 0 : 1; g_rtx.sun = su ? (float)atof(su) : 0.03f; if (g_rtx.kraw) res_add(g_rtx.kraw);
      { const char *re_ = getenv("DM_RT_REFL"), *rr_ = getenv("DM_RT_REFL_REACH"), *rg_ = getenv("DM_RT_REFL_SEEN"), *rs_ = getenv("DM_RT_SHOW"); g_rtx.show = rs_ ? atoi(rs_) : 0; g_rtx.refl_seen = rg_ ? (float)atof(rg_) : 0.005f; g_rtx.refl_on = re_ ? atoi(re_) > 0 : 1; g_rtx.refl_reach = rr_ ? (float)atof(rr_) : 40.0f; rtx_lighting_defaults();
        if (g_rtx.refl_on) { id<MTLFunction> fr_ = [lib newFunctionWithName:@"rt_refl"]; g_rtx.rpso = fr_ ? [g_dev newComputePipelineStateWithFunction:fr_ error:&e] : nil; { id<MTLFunction> frb_ = [lib newFunctionWithName:@"rt_refl_blur"]; g_rtx.rbpso = frb_ ? [g_dev newComputePipelineStateWithFunction:frb_ error:&e] : nil; } g_rtx.rraw = [g_dev newBufferWithLength:(NSUInteger)1920 * 1080 * 4 options:MTLResourceStorageModePrivate]; if (!g_rtx.rpso || !g_rtx.rbpso || !g_rtx.rraw) { MLOG("【红】ray tracing: can't start the reflections (%s)", e.localizedDescription.UTF8String); g_rtx.refl_on = 0; } else res_add(g_rtx.rraw); } }
      { const char *dk_ = getenv("DM_RT_DARK"); g_rtx.dark = dk_ ? (float)atof(dk_) : 0.0005f; }
      const char *ce_ = getenv("DM_RT_CHAR"), *cs_ = getenv("DM_RT_CHAR_SUN"); g_rtx.char_on = ce_ ? atoi(ce_) > 0 : 1; g_rtx.char_sun = cs_ ? (float)atof(cs_) : 0.06f;
      if (g_rtx.char_on) { id<MTLFunction> fc_ = [lib newFunctionWithName:@"rt_char"]; g_rtx.cpso = fc_ ? [g_dev newComputePipelineStateWithFunction:fc_ error:&e] : nil; g_rtx.craw = [g_dev newBufferWithLength:(NSUInteger)3840 * 2160 options:MTLResourceStorageModePrivate]; if (!g_rtx.cpso || !g_rtx.craw) { MLOG("【红】ray tracing: can't start the character rays (%s)", e.localizedDescription.UTF8String); g_rtx.char_on = 0; } else res_add(g_rtx.craw); } }
    { const char *le = getenv("DM_RT_LOCAL"), *sr = getenv("DM_RT_LOCAL_SRC"), *st = getenv("DM_RT_LOCAL_STOP"); g_rtx.local = le ? atoi(le) > 0 : 1; g_rtx.l_src = sr ? (float)atof(sr) : 1.0f; { const char *fi = getenv("DM_RT_LOCAL_FILL"); g_rtx.l_fill = fi ? (float)atof(fi) : 0.35f; } g_rtx.l_stop = st ? (float)atof(st) : 2.0f;
      if (g_rtx.local) { id<MTLFunction> fl = [lib newFunctionWithName:@"rt_local"], flb = [lib newFunctionWithName:@"rt_local_blur"]; g_rtx.lpso = fl ? [g_dev newComputePipelineStateWithFunction:fl error:&e] : nil; g_rtx.lblurpso = flb ? [g_dev newComputePipelineStateWithFunction:flb error:&e] : nil; g_rtx.lraw = [g_dev newBufferWithLength:(NSUInteger)1920 * 1080 * 4 options:MTLResourceStorageModePrivate];
          if (!g_rtx.lpso || !g_rtx.lblurpso || !g_rtx.lraw) { MLOG("【红】ray tracing: can't start the local lights (%s)", e.localizedDescription.UTF8String); g_rtx.local = 0; } else { res_add(g_rtx.lraw); MLOG("ray tracing: local lights on, source %.2f, stop %.2f short", g_rtx.l_src, g_rtx.l_stop); } } }
    if (g_rtx.ao_rays > 0) {
      const char *hf = getenv("DM_RT_AO_HALF"); g_rtx.ao_shift = hf ? atoi(hf) > 0 : 1;
      // Mobile Light keeps animated occluders near the player. Rebuilding every
      // enemy mesh per frame is expensive in swarms. Character shadows on
      // Standard and Full still request every character in rtx_char_wanted's caller.
      const char *ch = getenv("DM_RT_AO_CHARS");
      g_rtx.ao_chars = ch ? atoi(ch) : TARGET_OS_IPHONE ? 1 : 2;
        g_rtx.aopso = fa ? [g_dev newComputePipelineStateWithFunction:fa error:&e] : nil; g_rtx.blurpso = fb ? [g_dev newComputePipelineStateWithFunction:fb error:&e] : nil; g_rtx.aoraw = [g_dev newBufferWithLength:(NSUInteger)3840 * 2160 options:MTLResourceStorageModePrivate];
        if (!g_rtx.aopso || !g_rtx.blurpso || !g_rtx.aoraw) { MLOG("【红】ray tracing: can't start ambient occlusion (%s)", e.localizedDescription.UTF8String); g_rtx.ao_rays = 0; } else { res_add(g_rtx.aoraw); MLOG("ray tracing: ambient occlusion on, %d rays, reach %.2f, power %.2f", g_rtx.ao_rays, g_rtx.ao_r, g_rtx.ao_p); } }
    g_rtx.cap = [g_dev newBufferWithLength:RT_CAP_BYTES options:MTLResourceStorageModePrivate]; g_rtx.scratch = [g_dev newBufferWithLength:RT_SCRATCH_BYTES options:MTLResourceStorageModePrivate];
    g_rtx.inst = [g_dev newBufferWithLength:RT_MAX_INST * sizeof(MTLIndirectAccelerationStructureInstanceDescriptor) * MV_RING options:MTLResourceStorageModeShared]; g_rtx.unif = [g_dev newBufferWithLength:RT_U_STRIDE * MV_RING options:MTLResourceStorageModeShared];
    MTL4ArgumentTableDescriptor *ad = [MTL4ArgumentTableDescriptor new]; ad.maxTextureBindCount = 3; ad.maxBufferBindCount = 5; g_rtx.ct = [g_dev newArgumentTableWithDescriptor:ad error:&e];
    { const char *b1 = getenv("DM_RT_BLUR1"); if (!(b1 && !strcmp(b1, "0"))) {   // the five blurs as one kernel (rt_blur_all); without it the per-plane kernels run as before
        id<MTLFunction> fa_ = [lib newFunctionWithName:@"rt_blur_all"]; NSError *e2 = nil; g_rtx.allpso = fa_ ? [g_dev newComputePipelineStateWithFunction:fa_ error:&e2] : nil;
        MTL4ArgumentTableDescriptor *bd = [MTL4ArgumentTableDescriptor new]; bd.maxTextureBindCount = 3; bd.maxBufferBindCount = 12; g_rtx.bt = g_rtx.allpso ? [g_dev newArgumentTableWithDescriptor:bd error:&e2] : nil;
        if (!g_rtx.allpso || !g_rtx.bt) { g_rtx.allpso = nil; MLOG("ray tracing: the merged blur is not available (%s), one blur per plane", e2.localizedDescription.UTF8String); } } else MLOG("ray tracing: one blur per plane (DM_RT_BLUR1=0)"); }
    if (!g_rtx.kpso || !g_rtx.kblurpso || !g_rtx.kraw || !g_rtx.cap || !g_rtx.scratch || !g_rtx.inst || !g_rtx.unif || !g_rtx.ct) { MLOG("【红】ray tracing: can't start (%s)", e.localizedDescription.UTF8String); g_rtx.bad = 1; return 0; }
    res_add(g_rtx.cap); res_add(g_rtx.scratch); res_add(g_rtx.inst); res_add(g_rtx.unif); res_commit();
    g_rtx.blas = [NSMutableDictionary dictionary];
    const char *b = getenv("DM_RT_BIAS"); g_rtx.bias = b ? (float)atof(b) : 0.02f; g_rtx.mode = g_rtx_on;
    MLOG("ray tracing: on, ray start %.3f toward the light", g_rtx.bias);
    DM_EV("rt_init", "frame:u prebuilt:d library_ms:f total_ms:f", (unsigned long long)atomic_load(&g_cur_frame),
          prebuilt, library_ns / 1e6, (bp_now() - start_ns) / 1e6);
    return 1;
}
// A moving draw's capture pipeline: the shader's dm_capture entry, no rasterization. Built on the background queue, as mv_pso
static void *rtx_cap_pso_p(__unsafe_unretained NvShader *vs) {
    uint32_t cfmt[8] = {0}; pso_key k; pso_key_fill(&k, vs, nil, nil, cfmt, MTLPixelFormatInvalid, MTLPixelFormatInvalid, 1, NULL);
    k.blend_en = 0; k.chmask = 0xfffffffe; k.a2c = 0; memset(k.blend, 0, sizeof k.blend);
    void *ps = hm_get_ptr(&g_mv_pso, &k);
    if (ps) return ps == (__bridge void *)g_mv_marker ? NULL : ps;
    if (!g_mv_marker) { g_mv_marker = [NSObject new]; g_mv_done = [NSMutableArray array]; }
    hm_put_id(&g_mv_pso, &k, g_mv_marker);
    MTLRenderPipelineDescriptor *d = pso_desc(&k, vs, nil, nil, 0);
    d.vertexFunction = vs->cap_fn; d.fragmentFunction = nil; d.rasterizationEnabled = NO;
    for (int i = 0; i < 8; i++) d.colorAttachments[i].pixelFormat = MTLPixelFormatInvalid;
    d.depthAttachmentPixelFormat = MTLPixelFormatInvalid; d.stencilAttachmentPixelFormat = MTLPixelFormatInvalid;
    NSData *key = [NSData dataWithBytes:&k length:sizeof k]; NSString *who = @(vs->key);
    dispatch_async(mv_queue(), ^{ NSError *e = nil; id<MTLRenderPipelineState> r = [g_dev newRenderPipelineStateWithDescriptor:d error:&e];
        if (!r) { MLOG("【红】ray tracing: capture pipeline for %s failed (%s)", who.UTF8String, e.localizedDescription.UTF8String); return; }
        os_unfair_lock_lock(&g_mv_done_lk); [g_mv_done addObject:@[key, r]]; os_unfair_lock_unlock(&g_mv_done_lk); });
    return NULL;
}
static uint64_t rtx_fnv(uint64_t h, const void *p, size_t n) { const uint8_t *b = p; for (size_t i = 0; i < n; i++) h = (h ^ b[i]) * 1099511628211ull; return h; }
// What says an object is where it was: its position and its bones
static uint64_t rtx_state_hash(const mv_draw *d) {
    const uint8_t *base = g_mv.snap[g_mv.ri].contents; float w[6]; mv_where(d, base, w); uint64_t h = rtx_fnv(1469598103934665603ull, w, 3 * sizeof(float));
    const mv_cb *b = mv_cb_of(d, 2); if (b) h = rtx_fnv(h, base + b->off, b->size);
    return h;
}
static uint32_t rtx_vmax(const mv_draw *d) {
    uint32_t m = 0; if (d->itype == 1) { const uint16_t *p = d->ib_cpu; for (int i = 0; i < d->count; i++) if (p[i] > m) m = p[i]; } else { const uint32_t *p = d->ib_cpu; for (int i = 0; i < d->count; i++) if (p[i] > m) m = p[i]; }
    return m;
}
// Whether a character goes into the structures at all: only the occlusion's rays hit them. Each moving one is rebuilt every frame, so DM_RT_AO_CHARS=1 keeps the hero alone (the camera holds her at the middle of the
// picture) and 0 none, which holds the cost steady in a crowd
static int rtx_char_wanted(const mv_draw *d, int c) {
    if (!g_rtx.ao_rays || !g_rtx.ao_chars) return 0;
    if (g_rtx.ao_chars >= 2) return 1;
    const float *V = g_mv.vp[c]; float w[6]; mv_where(d, g_mv.snap[g_mv.ri].contents, w);
    float x = V[0] * w[0] + V[4] * w[1] + V[8] * w[2] + V[12], y = V[1] * w[0] + V[5] * w[1] + V[9] * w[2] + V[13];
    return fabsf(x) < 0.08f && fabsf(y) < 0.15f;
}
// Whether this draw's object changed lately. Its slot (d->key) is the same from frame to frame, so a change of position or shape shows up here: anything that changed in the last second keeps its slot's structure, rebuilt in
// place. A key made of its state would be a new structure every frame for anything animated, and they would pile up
enum { RT_SLOTS = 16384 }; static struct { uint64_t key, hash, until; } g_rt_slot[RT_SLOTS];
static int rtx_slot_moving(uint64_t key, uint64_t h, uint64_t frame) {
    for (int i = 0; i < 32; i++) { typeof(&g_rt_slot[0]) e = &g_rt_slot[(key + (uint64_t)i) % RT_SLOTS];
        if (e->key == key) { if (e->hash != h) { e->hash = h; e->until = frame + 30; } return frame < e->until; }
        if (!e->key) { e->key = key; e->hash = h; e->until = 0; return 0; } }
    return 1;   // the table is full around here: treat it as moving, which never adds a structure
}
// Replay thread, at a draw that reads the shadow map, before its pass opens: this frame's mask, once. Leaves the state so that the draw goes on as usual
// The CPU may already be preparing the next frame when a previous forward pass reads
// the shared header. Publish and invalidate it on the same queue as its consumers.
enum { RT_HEADER_OFFSET = 2048, RT_HEADER_WORDS = 26 };
static int rtx_header_live, rtx_reset_pending;
static void rtx_clear_header(CENC ce) {
    [ce fillBuffer:support_buf() range:NSMakeRange(RT_HEADER_OFFSET, sizeof(uint32_t)) value:0];
    rtx_header_live = rtx_reset_pending = 0;
}
static void rtx_mask_off(void) {
    if (!rtx_header_live) return;
    // Toggling RT is latched just before the submission has a command buffer.
    if (!g_cb) { rtx_reset_pending = 1; return; }
    rp_end();
    CENC ce = enc_c_begin(NULL);
    if (!ce) { rtx_reset_pending = 1; MLOG("【红】ray tracing: no encoder to clear the header"); return; }
    rtx_clear_header(ce);
    m4_end(ce);
    args_dirty_all(); g_pso_dirty = g_dss_dirty = 1;
}
static void rtx_header_begin(void) {
    if (rtx_reset_pending) rtx_mask_off();
}
// The five planes the rays leave in the support buffer, from the header the last traced frame wrote (rtx_frame): what dm/gfx/tests/nvn_replay --planes compares byte
// for byte. Returns 0 when no rays ran or the header names planes past n bytes
typedef struct { const char *name; size_t off, len; } rtx_plane;
__attribute__((unused)) static int rtx_planes(const uint8_t *sb, size_t n, rtx_plane p[5]) {
    if (n < 2048 + 64) return 0;
    const uint32_t *h = (const uint32_t *)(sb + 2048); if (!h[0] || !h[1] || !h[2]) return 0;
    size_t w = h[1], hh = h[2], wh = w * hh, ks = wh >> (2 * h[6]), half = (w >> 1) * (hh >> 1) * 4;
    p[0] = (rtx_plane){"key", 4096, ks}; p[1] = (rtx_plane){"occlusion", 4096 + wh, wh >> (2 * h[4])}; p[2] = (rtx_plane){"local", 4096 + 2 * wh, half};
    p[3] = (rtx_plane){"character", 4096 + 3 * wh, ks}; p[4] = (rtx_plane){"reflection", h[10], half};
    for (int i = 0; i < 5; i++) if (p[i].off + p[i].len > n) return 0;
    return 5;
}
static void rtx_trace_begin(CENC ce, const char *label) {
    if (g_scene_trace.enabled && !(g_scene_trace.mask & SC_RAY)) {
        g_scene_trace.mask |= SC_RAY;
        g_scene_trace.first_ray = label;
    }
    pg_host_begin(ce, label);
}
// Reject cuts using the same quarter-screen threshold as the velocity pass.
static int rtx_continuous_view(const float prev[16], const double inv[16]) {
    double clip[4] = {0};
    for (int k = 0; k < 4; ++k) {
        double q = inv[8 + k] * 0.5 + inv[12 + k];
        for (int r = 0; r < 4; ++r) clip[r] += prev[k * 4 + r] * q;
    }
    return isfinite(clip[3]) && clip[3] > 1e-9 &&
           fabs(clip[0]) <= 0.5 * clip[3] && fabs(clip[1]) <= 0.5 * clip[3];
}
static void rtx_frame(void) {
    uint64_t frame = atomic_load(&g_cur_frame); int c = g_mv.cur;
    if (g_rtx.built_frame == frame) return;
    g_rtx.built_frame = frame;
    { static long ln; if (getenv("DM_RT_LIGHTLOG") && g_rtx.inited && ++ln % 120 == 0) { void *mb; uint64_t mo; const p_bind_buf *sc = &S.ssbo[1][4];   // how many lights each tile's list holds, by kind (last frame's, the CPU sees it late)
          if (sc->addr && mtl_addr(sc->addr, 4, &mb, &mo)) { const uint32_t *cnt = (const uint32_t *)((const uint8_t *)((__bridge id<MTLBuffer>)mb).contents + mo); unsigned c1 = 0, c2 = 0, c3 = 0, c4 = 0, t2 = 0, t3 = 0, t4 = 0, mx = 0;
              for (int i = 0; i < 640; i++) { uint32_t v = cnt[i]; unsigned a1 = v & 63, a2 = v >> 6 & 1023, a3 = v >> 16 & 255, a4 = v >> 24; c1 += a1; c2 += a2; c3 += a3; c4 += a4; t2 += !!a2; t3 += !!a3; t4 += !!a4; if (a2 + a3 + a4 > mx) mx = a2 + a3 + a4; }
              MLOG("ray tracing: frame %llu tile lists: decals %u, point %u in %u tiles, spot %u in %u, unit %u in %u; most in a tile %u", (unsigned long long)frame, c1, c2, t2, c3, t3, c4, t4, mx); } } }
    // Only the world: its camera is orthographic. Elsewhere (the character screen) and in a frame with no prepass the shaders must not read an old mask
    { const float *V = g_mv.vp[c]; if (g_mv.frame[c] != frame || !g_mv.n[c] || !g_mv.depth || !g_mv.has_vp[c] || V[3] != 0 || V[7] != 0 || V[11] != 0 || V[15] != 1 || !rtx_init()) { rtx_mask_off(); return; } }
    { static long want = -2; static char path[512]; if (want == -2) { const char *e = getenv("DM_RT_DUMP"), *q = e ? strchr(e, ':') : NULL; want = q ? atol(e) : -1; if (q) strlcpy(path, q + 1, sizeof path); }   // DM_RT_DUMP=<frame>:<file.pgm>: the mask as it stands, for looking at it alone
      if (want >= 0 && (long)frame >= want) { want = -1; const uint32_t *h = (const uint32_t *)((const uint8_t *)support_buf().contents + 2048); FILE *f = h[0] ? fopen(path, "wb") : NULL; if (f) { fprintf(f, "P5\n%u %u\n255\n", h[1] >> h[6], h[2] >> h[6]); fwrite((const uint8_t *)support_buf().contents + 4096, 1, (size_t)(h[1] >> h[6]) * (h[2] >> h[6]), f); fclose(f); MLOG("ray tracing: mask written to %s", path); if (h[5]) { const uint8_t *pl = (const uint8_t *)support_buf().contents + 4096 + 2 * (size_t)h[1] * h[2]; unsigned w2 = h[1] >> 1, h2 = h[2] >> 1; for (int ch = 0; ch < 2; ch++) { char pl2[540]; snprintf(pl2, sizeof pl2, "%s.l%d.pgm", path, ch); FILE *fl = fopen(pl2, "wb"); if (!fl) continue; fprintf(fl, "P5\n%u %u\n255\n", w2, h2); for (unsigned i = 0; i < w2 * h2; i++) fputc(pl[i * 4 + ch], fl); fclose(fl); } } if (h[3]) { char p2[540]; snprintf(p2, sizeof p2, "%s.ao.pgm", path); f = fopen(p2, "wb"); if (f) { fprintf(f, "P5\n%u %u\n255\n", h[1] >> h[4], h[2] >> h[4]); fwrite((const uint8_t *)support_buf().contents + 4096 + (size_t)h[1] * h[2], 1, (size_t)(h[1] >> h[4]) * (h[2] >> h[4]), f); fclose(f); } } } } }
    // The key light: the axis of the game's own shadow view (scene block rows 14..17, columns), so that the rays agree with its map. Those rows take a position in view space, as all the forward lighting does, and
    // the structures are in world space, hence the camera's rotation. Rows 0 and 1 of that matrix say where in the map a point lands: what they leave unchanged is the light's axis. The light comes from above
    float q[12]; for (int r = 0; r < 3; r++) for (int i = 0; i < 3; i++) if (!ubo_float(1, (uint16_t)(10 << 8 | (14 + r) << 2 | i), &q[r * 3 + i])) { static int once; if (!once++) MLOG("ray tracing: can't read the shadow view, shader %s", g_rtx_who); rtx_mask_off(); return; }
    double r0[3] = {q[0], q[3], q[6]}, r1[3] = {q[1], q[4], q[7]}, ax[3] = {r0[1] * r1[2] - r0[2] * r1[1], r0[2] * r1[0] - r0[0] * r1[2], r0[0] * r1[1] - r0[1] * r1[0]};
    const float *vm = g_mv.view_m[c]; double wd[3]; for (int i = 0; i < 3; i++) wd[i] = vm[i * 4] * ax[0] + vm[i * 4 + 1] * ax[1] + vm[i * 4 + 2] * ax[2];
    double len = sqrt(wd[0] * wd[0] + wd[1] * wd[1] + wd[2] * wd[2]); if (!isfinite(len) || len < 1e-12) { rtx_mask_off(); return; } if (wd[1] < 0) len = -len;
    for (int i = 0; i < 3; i++) g_rtx.dir[i] = (float)(wd[i] / len);
    if (!g_rtx.dir_logged++) MLOG("ray tracing: toward the key light %.3f %.3f %.3f", g_rtx.dir[0], g_rtx.dir[1], g_rtx.dir[2]);
    { float q1[9]; int ok1 = 1; for (int r = 0; r < 3; r++) for (int i = 0; i < 3; i++) if (!ubo_float(1, (uint16_t)(10 << 8 | (18 + r) << 2 | i), &q1[r * 3 + i])) ok1 = 0;   // the character shadow's view, the same way
      if (ok1) { double a0[3] = {q1[0], q1[3], q1[6]}, a1[3] = {q1[1], q1[4], q1[7]}, ac[3] = {a0[1] * a1[2] - a0[2] * a1[1], a0[2] * a1[0] - a0[0] * a1[2], a0[0] * a1[1] - a0[1] * a1[0]}, w1[3]; for (int i = 0; i < 3; i++) w1[i] = vm[i * 4] * ac[0] + vm[i * 4 + 1] * ac[1] + vm[i * 4 + 2] * ac[2];
          double l1 = sqrt(w1[0] * w1[0] + w1[1] * w1[1] + w1[2] * w1[2]); if (l1 > 1e-12) { if (w1[1] < 0) l1 = -l1; for (int i = 0; i < 3; i++) g_rtx.char_dir[i] = (float)(w1[i] / l1); } } }
    double vd[16], inv[16]; for (int i = 0; i < 16; i++) vd[i] = g_mv.vp[c][i]; if (!mat4_inv(vd, inv)) { rtx_mask_off(); return; }
    rtx_u u = {0};
    memcpy(u.vp, g_mv.vp[c], sizeof u.vp);
    for (int i = 0; i < 16; i++) u.ivp[i] = (float)inv[i];
    { double vv[16], iv[16]; for (int i = 0; i < 16; i++) vv[i] = g_mv.view_m[c][i]; if (!mat4_inv(vv, iv)) { rtx_mask_off(); return; } for (int i = 0; i < 16; i++) u.iview[i] = (float)iv[i]; }
    for (int i = 0; i < 4; i++) u.view[i] = (float)g_mv.view[i];
    for (int i = 0; i < 3; i++) u.dir[i] = g_rtx.dir[i]; u.dir[3] = 0; u.size[0] = (uint32_t)g_mv.depth.width; u.size[1] = (uint32_t)g_mv.depth.height; u.bias = g_rtx.bias; u.maxd = 120; u.ao_r = g_rtx.ao_r; u.ao_rays = (uint32_t)g_rtx.ao_rays; u.ao_pow = g_rtx.ao_p; for (int i = 0; i < 3; i++) u.dir2[i] = g_rtx.char_dir[i]; u.ao_shift = (uint32_t)g_rtx.ao_shift; u.l_src = g_rtx.l_src; u.l_stop = g_rtx.l_stop; u.sun = g_rtx.sun; u.refl_reach = g_rtx.refl_reach; u.dark = g_rtx.dark; { const float *pv = g_mv.has_vp[!c] ? g_mv.vp[!c] : g_mv.vp[c]; memcpy(u.pvp, pv, sizeof u.pvp); } u.char_sun = g_rtx.char_sun; u.l_fill = g_rtx.l_fill; u.key_shift = (uint32_t)g_rtx.key_shift;
    { float tc[2]; u.tiles[0] = u.tiles[1] = 0; if (ubo_float(1, (uint16_t)(10 << 8 | 13 << 2 | 2), &tc[0]) && ubo_float(1, (uint16_t)(10 << 8 | 13 << 2 | 3), &tc[1])) { memcpy(&u.tiles[0], &tc[0], 4); memcpy(&u.tiles[1], &tc[1], 4); } }   // the tile grid's size, integers in the scene block
    { double c2[3]; for (int i = 0; i < 3; i++) c2[i] = inv[8 + i]; double ln = sqrt(c2[0] * c2[0] + c2[1] * c2[1] + c2[2] * c2[2]); for (int i = 0; i < 3; i++) u.ao_cam[i] = (float)(ln > 0 ? c2[i] / ln : 0); }   // the orthographic camera's axis: depth grows toward the viewer
    // Each raw plane fits at most one 4K image, independently of the larger shared buffer.
    const size_t pixels = (size_t)u.size[0] * u.size[1];
    if (u.size[0] < 2 || u.size[1] < 2 || pixels > g_rtx.kraw.length ||
        support_buf().length < 4096 + 256 + pixels * 4 + (pixels >> (2 * g_rtx.key_shift))) {
        if (!g_rtx.bad++) MLOG("【红】ray tracing: the mask doesn't fit a %ux%u picture", u.size[0], u.size[1]);
        rtx_mask_off(); return;
    }
    // Last frame's picture, still in the forward pass's own colour target since that pass hasn't opened
    id<MTLTexture> last = R.has_rt && R.rt.n >= 1 && R.rt.color[0] ? tex_mtl(R.rt.color[0]) : nil; if (!last) { rtx_mask_off(); return; }
    MTLResourceID target = last.gpuResourceID;
    int history = frame > 0 && g_mv.has_vp[!c] && g_mv.frame[!c] == frame - 1 &&
        g_rtx.history_frame == frame - 1 && last.width == u.size[0] && last.height == u.size[1] &&
        !memcmp(&target, &g_rtx.history_target, sizeof target) &&
        !memcmp(u.size, g_rtx.history_size, sizeof u.size) &&
        !memcmp(u.view, g_rtx.history_view, sizeof u.view) && rtx_continuous_view(u.pvp, inv);
    if (!history) { u.dark = 0; g_rtx.history_skipped++; }
    else if (!g_rtx.history_ok++) MLOG("ray tracing: continuous colour history available at %ux%u", u.size[0], u.size[1]);
    NSUInteger ui = (NSUInteger)g_mv.ri * RT_U_STRIDE; memcpy((uint8_t *)g_rtx.unif.contents + ui, &u, sizeof u); uint64_t u_gpu = g_rtx.unif.gpuAddress + ui;
    rp_end();
    // 1. what is new or has moved, drawn again with no rasterization
    enum { MAXB = 2048 }; static mv_draw *todo[MAXB]; static uint64_t toff[MAXB], tlen[MAXB], thash[MAXB]; static RtBlas *tb[MAXB]; int nt = 0, nfresh = 0; size_t cap_at = 0, scr_at = 0;
    static uint64_t ikey[RT_MAX_INST], tkey[2048]; int ni = 0;
    for (int i = 0; i < g_mv.n[c] && ni < RT_MAX_INST; i++) {
        mv_draw *d = &g_mv.d[c][i]; if (!d->rt_opaque || !d->ib_cpu || d->count < 3 || (d->rt_char && !RTX_CHAR_NOW() && !rtx_char_wanted(d, c))) continue;
        uint64_t h = rtx_state_hash(d), okey = d->rt_char || rtx_slot_moving(d->key, h, frame) ? d->key : d->base ^ h; NSNumber *k = @(okey); RtBlas *b = g_rtx.blas[k]; if (b) b->chr = d->rt_char;   // what stands still is known by its mesh and place, so a rock keeps its structure whatever else comes and goes; what moves keeps its slot
        if (b && b->built && b->hash == h) { b->last = frame; ikey[ni++] = okey; g_rtx.reused++; continue; }
        int fresh = !b || !b->built;   // a level brings hundreds of new structures at once: they come in over a few frames (RT_NEW_PER_FRAME), as over a hundred in one frame stalled the GPU for good in about one level change in ten
        if (!d->cap_pso || nt >= MAXB || (fresh && nfresh >= RT_NEW_PER_FRAME)) { if (b && b->built) { b->last = frame; ikey[ni++] = okey; } continue; }   // its pipeline is still building: last frame's shape, or none yet
        uint32_t vm = rtx_vmax(d); uint64_t len = ((uint64_t)vm + 1u) * 16u; if (len > RT_CAP_BYTES - cap_at) { if (b && b->built) { b->last = frame; ikey[ni++] = okey; } continue; }
        if (!b) { b = [RtBlas new]; g_rtx.blas[k] = b; b->chr = d->rt_char; }
        { float w[6]; mv_where(d, g_mv.snap[g_mv.ri].contents, w); b->pos[0] = w[0]; b->pos[1] = w[1]; b->pos[2] = w[2]; }
        nfresh += fresh; tkey[nt] = okey; todo[nt] = d; toff[nt] = cap_at; tlen[nt] = len; thash[nt] = h; tb[nt] = b; nt++; cap_at += len; ikey[ni++] = okey; b->last = frame;
    }
    // What the prepass didn't draw this frame but drew lately is still there, just off the picture: the rays go on seeing it, or the shading at the picture's edges would change as it scrolls away. A jump of the camera
    // is a new place: nothing before it counts
    { const float *vm = g_mv.view_m[c]; float cx = -(vm[0] * vm[12] + vm[1] * vm[13] + vm[2] * vm[14]), cy = -(vm[4] * vm[12] + vm[5] * vm[13] + vm[6] * vm[14]), cz = -(vm[8] * vm[12] + vm[9] * vm[13] + vm[10] * vm[14]);
      float jx = cx - g_rtx.cam[0], jy = cy - g_rtx.cam[1], jz = cz - g_rtx.cam[2]; if (jx * jx + jy * jy + jz * jz > 40 * 40) g_rtx.since = frame; g_rtx.cam[0] = cx; g_rtx.cam[1] = cy; g_rtx.cam[2] = cz;
      for (NSNumber *k in g_rtx.blas) { RtBlas *b = g_rtx.blas[k]; if (ni >= RT_MAX_INST) break; if (!b->built || b->chr || b->last == frame || b->last < g_rtx.since) continue;
          float dx = b->pos[0] - cx, dy = b->pos[1] - cy, dz = b->pos[2] - cz, al = dx * vm[2] + dy * vm[6] + dz * vm[10], ox = dx - al * vm[2], oy = dy - al * vm[6], oz = dz - al * vm[10]; if (ox * ox + oy * oy + oz * oz < RT_KEEP_RADIUS * RT_KEEP_RADIUS) ikey[ni++] = k.unsignedLongLongValue; } }   // near the picture only: the distance from the camera's axis
    if (nt) {
        MTL4RenderPassDescriptor *rp = [MTL4RenderPassDescriptor new]; rp.renderTargetWidth = 16; rp.renderTargetHeight = 16; rp.defaultRasterSampleCount = 1;
        pg_host_render("rt_cap");   // DM_NVN_PASSGPU: the rays' blocks as H rows, labelled
        RENC en = [g_cb renderCommandEncoderWithDescriptor:rp];
        if (en) {
            [en barrierAfterQueueStages:MTLStageAll beforeStages:MTLStageAll visibilityOptions:MTL4VisibilityOptionDevice];
            pg_render_begin(en);
            [en setArgumentTable:g_mv.vt atStages:MTLRenderStageVertex]; [g_mv.vt setAddress:g_mv.zero.gpuAddress atIndex:VB_ZERO]; [g_mv.vt setAddress:u_gpu atIndex:3];
            uint8_t *ab = g_mv.snap[g_mv.ri].contents; uint64_t ab_gpu = g_mv.gpu[g_mv.ri];
            for (int i = 0; i < nt; i++) {
                mv_draw *d = todo[i]; size_t need = (d->vs->arg_len + 15) & ~(size_t)15; if (g_mv.used + need > MV_SNAP_BYTES) { nt = i; break; }
                uint64_t *cs = (uint64_t *)(ab + g_mv.used); uint64_t cg = ab_gpu + g_mv.used; g_mv.used += need; memset(cs, 0, need);
                for (int k = 0; k < d->ncb; k++) { const mv_cb *a = &d->cb[k]; cs[a->aid] = ab_gpu + a->off; }
                [en setRenderPipelineState:d->cap_pso];
                for (int s = 0; s < 15; s++) if (d->vb[s]) [g_mv.vt setAddress:d->vb[s] atIndex:16 + s];
                [g_mv.vt setAddress:cg atIndex:d->vs->rf.abi]; [g_mv.vt setAddress:g_rtx.cap.gpuAddress + toff[i] - (int64_t)d->base_vertex * 16 atIndex:2];   // written by vertex id, which counts the base vertex; the structure reads by index, which doesn't
               
                [en drawIndexedPrimitives:MTLPrimitiveTypeTriangle indexCount:d->count indexType:d->itype == 1 ? MTLIndexTypeUInt16 : MTLIndexTypeUInt32 indexBuffer:d->ib_gpu indexBufferLength:d->ib_len instanceCount:1 baseVertex:d->base_vertex baseInstance:d->base_instance];
            }
            if (nt && g_scene_trace.enabled) g_scene_trace.mask |= SC_CAPTURE;
            pg_render_finish(en); enc_host_r_end(en); pg_end_render();
        } else { nt = 0; pg_end_render(); }
    }
    CENC ce = enc_c_begin(NULL);   // starts with the queue barrier for the capture writes
    if (!ce) { rtx_mask_off(); return; }
    // 2. their structures
    int built_mesh = 0;
    for (int i = 0; i < nt; i++) {
        mv_draw *d = todo[i]; RtBlas *b = tb[i];
        MTL4AccelerationStructureTriangleGeometryDescriptor *g = [MTL4AccelerationStructureTriangleGeometryDescriptor new];
        g.vertexBuffer = MTL4BufferRangeMake(g_rtx.cap.gpuAddress + toff[i], tlen[i]); g.vertexFormat = MTLAttributeFormatFloat3; g.vertexStride = 16;
        g.indexBuffer = MTL4BufferRangeMake(d->ib_gpu, d->ib_len); g.indexType = d->itype == 1 ? MTLIndexTypeUInt16 : MTLIndexTypeUInt32; g.triangleCount = (NSUInteger)d->count / 3; g.opaque = YES;
        MTL4PrimitiveAccelerationStructureDescriptor *desc = [MTL4PrimitiveAccelerationStructureDescriptor new]; desc.geometryDescriptors = @[g]; desc.usage = tkey[i] == d->key ? MTLAccelerationStructureUsagePreferFastBuild : MTLAccelerationStructureUsageNone;   // what stands still is built once: a better structure is worth its build, as every ray goes through it
        if (!b->sized || b->sz_tris != g.triangleCount) { b->sz = [g_dev accelerationStructureSizesWithDescriptor:desc]; b->sized = 1; b->sz_tris = g.triangleCount; } MTLAccelerationStructureSizes sz = b->sz;   // the same mesh takes the same size, and asking costs more than the rest of this loop
        if (scr_at + sz.buildScratchBufferSize > RT_SCRATCH_BYTES) { if (!b->built) { for (int j = 0; j < ni; j++) if (ikey[j] == tkey[i]) { ikey[j] = ikey[--ni]; break; } } continue; }
        if (!b->as || b->bytes < sz.accelerationStructureSize) {
            id<MTLAccelerationStructure> next = [g_dev newAccelerationStructureWithSize:sz.accelerationStructureSize];
            if (!next) {
                b->built = 0;
                MLOG("【红】ray tracing: could not allocate a geometry structure");
                continue;
            }
            if (b->as) { g_rtx.as_bytes -= b->bytes; fg_bury(b->as); }
            b->as = next; b->bytes = sz.accelerationStructureSize;
            g_rtx.as_bytes += b->bytes; res_add(next);
        }
        [ce buildAccelerationStructure:b->as descriptor:desc scratchBuffer:MTL4BufferRangeMake(g_rtx.scratch.gpuAddress + scr_at, sz.buildScratchBufferSize)];
        built_mesh = 1;
        scr_at += (sz.buildScratchBufferSize + 255) & ~(size_t)255; b->built = 1; b->hash = thash[i]; b->tris = g.triangleCount; g_rtx.built_blas++; g_rtx.built_tris += g.triangleCount;
    }
    if (nt) res_commit();
    [ce barrierAfterEncoderStages:MTLStageAccelerationStructure beforeEncoderStages:MTLStageAccelerationStructure | MTLStageDispatch visibilityOptions:MTL4VisibilityOptionDevice];
    if (g_scene_trace.enabled && built_mesh) {
        g_scene_trace.mask |= SC_MESH;
        // A diagnostic dispatch brackets the mesh builds separately from the
        // scene build. This adds a dependency, so leave it out of normal runs.
        if (pg_on() && g_rtx.noppso) {
            pg_host_begin(ce, "rt_mesh");
            [ce setComputePipelineState:g_rtx.noppso];
            [ce dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
            pg_host_end(ce);
            [ce barrierAfterEncoderStages:MTLStageDispatch beforeEncoderStages:MTLStageAccelerationStructure visibilityOptions:MTL4VisibilityOptionDevice];
        }
    }
    // 3. the scene
    MTLIndirectAccelerationStructureInstanceDescriptor *ins = (MTLIndirectAccelerationStructureInstanceDescriptor *)g_rtx.inst.contents + (NSUInteger)g_mv.ri * RT_MAX_INST; int nu = 0;
    for (int i = 0; i < ni; i++) { RtBlas *b = g_rtx.blas[@(ikey[i])]; if (!b || !b->built || !b->as) continue;
        MTLIndirectAccelerationStructureInstanceDescriptor *x = &ins[nu++]; memset(x, 0, sizeof *x); x->transformationMatrix.columns[0] = (MTLPackedFloat3){1, 0, 0}; x->transformationMatrix.columns[1] = (MTLPackedFloat3){0, 1, 0}; x->transformationMatrix.columns[2] = (MTLPackedFloat3){0, 0, 1};
        x->mask = b->chr ? RT_CHAR : RT_WORLD; x->options = MTLAccelerationStructureInstanceOptionOpaque; x->accelerationStructureID = b->as.gpuResourceID; }
    MTL4InstanceAccelerationStructureDescriptor *td = [MTL4InstanceAccelerationStructureDescriptor new];
    td.instanceDescriptorBuffer = MTL4BufferRangeMake(g_rtx.inst.gpuAddress + (uint64_t)g_mv.ri * RT_MAX_INST * sizeof *ins, (uint64_t)nu * sizeof *ins); td.instanceDescriptorStride = sizeof *ins; td.instanceCount = (NSUInteger)nu; td.instanceDescriptorType = MTLAccelerationStructureInstanceDescriptorTypeIndirect; td.usage = MTLAccelerationStructureUsagePreferFastBuild;
    MTLAccelerationStructureSizes ts = {0};
    if (nu) ts = [g_dev accelerationStructureSizesWithDescriptor:td];
    int fits = nu && ts.accelerationStructureSize && scr_at <= RT_SCRATCH_BYTES &&
               ts.buildScratchBufferSize <= RT_SCRATCH_BYTES - scr_at;
    if (fits && (!g_rtx.tlas || g_rtx.tlas_bytes < ts.accelerationStructureSize)) {
        NSUInteger bytes = ts.accelerationStructureSize;
        if (bytes <= NSUIntegerMax / 2) bytes *= 2;
        id<MTLAccelerationStructure> next = [g_dev newAccelerationStructureWithSize:bytes];
        if (!next) {
            MLOG("【红】ray tracing: could not allocate a scene structure");
            fits = 0;
        } else {
            if (g_rtx.tlas) fg_bury(g_rtx.tlas);
            g_rtx.tlas_bytes = bytes; g_rtx.tlas = next;
            res_add(next); res_commit();
        }
    }
    if (fits) {
        [ce buildAccelerationStructure:g_rtx.tlas descriptor:td scratchBuffer:MTL4BufferRangeMake(g_rtx.scratch.gpuAddress + scr_at, ts.buildScratchBufferSize)];
        if (g_scene_trace.enabled) g_scene_trace.mask |= SC_SCENE;
        [ce barrierAfterEncoderStages:MTLStageAccelerationStructure beforeEncoderStages:MTLStageDispatch visibilityOptions:MTL4VisibilityOptionDevice];
        if (pg_on() && g_rtx.noppso) {   // the builds' cost: the build stage lands between no block's timestamps, so a one-thread dispatch right after them carries it as its own increment
            pg_host_begin(ce, "rt_build"); [ce setComputePipelineState:g_rtx.noppso]; [ce dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)]; pg_host_end(ce);
            [ce barrierAfterEncoderStages:MTLStageDispatch beforeEncoderStages:MTLStageDispatch visibilityOptions:MTL4VisibilityOptionDevice]; }
        // 4. the mask
        [ce setArgumentTable:g_rtx.ct]; [g_rtx.ct setTexture:g_mv.depth.gpuResourceID atIndex:0]; [g_rtx.ct setTexture:last.gpuResourceID atIndex:2]; [g_rtx.ct setAddress:u_gpu atIndex:0]; [g_rtx.ct setResource:g_rtx.tlas.gpuResourceID atBufferIndex:1];
        blur_t blurs[6]; int nblur = 0;   // the traces write their own raw buffers and read only depth, last frame and the structures, so they need no barrier between them
        // Where the game gives the key light no strength (scene block row 51: nothing in most dungeons) its rays would change nothing
        int key_rays = g_rtx.mode != 3; if (key_rays) { float kc[3]; int kok = 1; for (int i = 0; i < 3; i++) if (!ubo_float(1, (uint16_t)(10 << 8 | 51 << 2 | i), &kc[i])) kok = 0; if (kok && fabsf(kc[0]) < 0.01f && fabsf(kc[1]) < 0.01f && fabsf(kc[2]) < 0.01f) key_rays = 0; }
        if (key_rays) {
            MTLSize kg = MTLSizeMake(u.size[0] >> u.key_shift, u.size[1] >> u.key_shift, 1);
            rtx_trace_begin(ce, "rt_key");
            [g_rtx.ct setAddress:g_rtx.kraw.gpuAddress atIndex:2]; [ce setComputePipelineState:g_rtx.kpso]; [ce dispatchThreads:kg threadsPerThreadgroup:RTX_TG];
            blurs[nblur++] = (blur_t){g_rtx.kblurpso, g_rtx.kraw.gpuAddress, support_gpu() + 4096, kg, 0};
            pg_host_end(ce);
        }
        int con = 0;
        if (RTX_CHAR_NOW() && (g_rtx.char_dir[0] != 0 || g_rtx.char_dir[1] != 0 || g_rtx.char_dir[2] != 0)) {   // the characters' own shadow, along their own axis, hitting characters only
            MTLSize kg = MTLSizeMake(u.size[0] >> u.key_shift, u.size[1] >> u.key_shift, 1);
            rtx_trace_begin(ce, "rt_char");
            [g_rtx.ct setResource:g_rtx.tlas.gpuResourceID atBufferIndex:1]; [g_rtx.ct setAddress:g_rtx.craw.gpuAddress atIndex:2]; [ce setComputePipelineState:g_rtx.cpso]; [ce dispatchThreads:kg threadsPerThreadgroup:RTX_TG];
            blurs[nblur++] = (blur_t){g_rtx.kblurpso, g_rtx.craw.gpuAddress, support_gpu() + 4096 + 3 * (uint64_t)u.size[0] * u.size[1], kg, 1};
            con = 1;
            pg_host_end(ce);
        }
        if (g_rtx.ao_rays) {   // 5. the occlusion: its rays into a plane of its own, then a box over the 4 x 4 pattern of their directions, into the plane behind the mask
            uint64_t plane = support_gpu() + 4096 + (uint64_t)u.size[0] * u.size[1];
            rtx_trace_begin(ce, "rt_ao");
            [g_rtx.ct setAddress:g_rtx.aoraw.gpuAddress atIndex:2]; [ce setComputePipelineState:g_rtx.aopso]; [ce dispatchThreads:MTLSizeMake(u.size[0] >> u.ao_shift, u.size[1] >> u.ao_shift, 1) threadsPerThreadgroup:RTX_TG];
            blurs[nblur++] = (blur_t){g_rtx.blurpso, g_rtx.aoraw.gpuAddress, plane, MTLSizeMake(u.size[0] >> u.ao_shift, u.size[1] >> u.ao_shift, 1), 2};
            pg_host_end(ce);
        }
        // 6. the first four local lights of each pixel's tile: rays at half the picture each way, then the same box
        int lon = 0;
        if (RTX_LOCAL_NOW() && u.tiles[0] && u.tiles[1] && u.tiles[0] <= 64 && u.tiles[1] <= 64) {
            const p_bind_buf *sc = &S.ssbo[1][4], *sl = &S.ssbo[1][5]; void *mb; uint64_t mo, gc = 0, gl = 0, trid = 0; void *tv = NULL; int tid = (int)(S.tex[1][8] & 0xfffff); if (tid) trid = tex_fast_rid(tid, &tv);
            if (sc->addr && sl->addr && trid && mtl_gpu_addr(sc->addr, sc->size ? sc->size : 1, &mb, &mo, &gc) && mtl_gpu_addr(sl->addr, sl->size ? sl->size : 1, &mb, &mo, &gl)) {
                uint64_t plane = support_gpu() + 4096 + 2 * (uint64_t)u.size[0] * u.size[1];
                rtx_trace_begin(ce, "rt_local");
                [g_rtx.ct setTexture:g_mv.depth.gpuResourceID atIndex:0]; [g_rtx.ct setTexture:(MTLResourceID){trid} atIndex:1]; [g_rtx.ct setAddress:u_gpu atIndex:0]; [g_rtx.ct setResource:g_rtx.tlas.gpuResourceID atBufferIndex:1]; [g_rtx.ct setAddress:g_rtx.lraw.gpuAddress atIndex:2]; [g_rtx.ct setAddress:gc atIndex:3]; [g_rtx.ct setAddress:gl atIndex:4];
                [ce setComputePipelineState:g_rtx.lpso]; [ce dispatchThreads:MTLSizeMake(u.size[0] >> 1, u.size[1] >> 1, 1) threadsPerThreadgroup:RTX_TG];
                blurs[nblur++] = (blur_t){g_rtx.lblurpso, g_rtx.lraw.gpuAddress, plane, MTLSizeMake(u.size[0] >> 1, u.size[1] >> 1, 1), 3};
                lon = 1; pg_host_end(ce);
            } else { static int once; if (!once++) MLOG("ray tracing: the local light lists aren't bound (shader %s)", g_rtx_who); }
        }
        // 7. the mirror direction, off flat surfaces: what's there, read from last frame's picture, still in the forward pass's own colour target since that pass hasn't opened. A surface that isn't in the picture gives nothing
        int ron = 0; uint32_t refl_off = (uint32_t)((4096 + 3 * (uint64_t)u.size[0] * u.size[1] + (((uint64_t)u.size[0] * u.size[1]) >> (2 * u.key_shift)) + 255) & ~(uint64_t)255);
        if (g_rtx.refl_on && history) {
            {
                uint64_t plane = support_gpu() + refl_off;   // four channels: on a four-byte boundary, unlike what the plane before it leaves
                rtx_trace_begin(ce, "rt_refl");
                [g_rtx.ct setTexture:g_mv.depth.gpuResourceID atIndex:0]; [g_rtx.ct setAddress:u_gpu atIndex:0]; [g_rtx.ct setResource:g_rtx.tlas.gpuResourceID atBufferIndex:1]; [g_rtx.ct setAddress:g_rtx.rraw.gpuAddress atIndex:2];
                [ce setComputePipelineState:g_rtx.rpso]; [ce dispatchThreads:MTLSizeMake(u.size[0] >> 1, u.size[1] >> 1, 1) threadsPerThreadgroup:RTX_TG];
                blurs[nblur++] = (blur_t){g_rtx.rbpso, g_rtx.rraw.gpuAddress, plane, MTLSizeMake(u.size[0] >> 1, u.size[1] >> 1, 1), 4};
                ron = 1; pg_host_end(ce);
            }
        }
        if (nblur) {   // every trace is in flight together; one barrier, then the blurs (depth, last frame and the constants are still bound from the traces)
            pg_host_begin(ce, "rt_blurs"); [ce barrierAfterEncoderStages:MTLStageDispatch beforeEncoderStages:MTLStageDispatch visibilityOptions:MTL4VisibilityOptionDevice];
            // One kernel for all of them when every plane is on the half grid (rt_blur_all), else one kernel per plane as before. DM_RT_BLUR1=0: always per plane
            if (g_rtx.allpso && g_rtx.bt && u.key_shift == 1 && u.ao_shift == 1) {
                uint32_t mask = 0; uint64_t mgpu = u_gpu + RT_U_STRIDE - 16;   // the mask sits in the tail of this frame's slot of the constants
                [ce setArgumentTable:g_rtx.bt]; [g_rtx.bt setTexture:g_mv.depth.gpuResourceID atIndex:0]; [g_rtx.bt setTexture:last.gpuResourceID atIndex:2]; [g_rtx.bt setAddress:u_gpu atIndex:0];
                for (int k = 0; k < 5; k++) { [g_rtx.bt setAddress:u_gpu atIndex:(NSUInteger)(1 + 2 * k)]; [g_rtx.bt setAddress:u_gpu atIndex:(NSUInteger)(2 + 2 * k)]; }   // a plane that was not traced is never touched: any valid address
                for (int i = 0; i < nblur; i++) { mask |= 1u << blurs[i].kind; [g_rtx.bt setAddress:blurs[i].raw atIndex:(NSUInteger)(1 + 2 * blurs[i].kind)]; [g_rtx.bt setAddress:blurs[i].plane atIndex:(NSUInteger)(2 + 2 * blurs[i].kind)]; }
                memcpy((uint8_t *)g_rtx.unif.contents + ui + RT_U_STRIDE - 16, &mask, 4); [g_rtx.bt setAddress:mgpu atIndex:11];
                [ce setComputePipelineState:g_rtx.allpso]; [ce dispatchThreads:MTLSizeMake(u.size[0] >> 1, u.size[1] >> 1, 1) threadsPerThreadgroup:RTX_TG];
                [ce setArgumentTable:g_rtx.ct];
                { static int said; if (!said++) MLOG("ray tracing: the %d blurs run as one kernel (mask %#x)", nblur, mask); }
            } else for (int i = 0; i < nblur; i++) { [g_rtx.ct setAddress:blurs[i].raw atIndex:1]; [g_rtx.ct setAddress:blurs[i].plane atIndex:2]; [ce setComputePipelineState:blurs[i].pso]; [ce dispatchThreads:blurs[i].grid threadsPerThreadgroup:RTX_TG]; }
            pg_host_end(ce);
        }
        uint32_t hdr[RT_HEADER_WORDS] = {0};
        hdr[1] = u.size[0]; hdr[2] = u.size[1]; hdr[3] = g_rtx.ao_rays > 0; hdr[4] = (uint32_t)g_rtx.ao_shift; hdr[5] = (uint32_t)lon; hdr[6] = (uint32_t)g_rtx.key_shift; hdr[7] = (uint32_t)con; hdr[8] = (uint32_t)ron; memcpy(&hdr[9], &g_rtx.refl_k, 4); hdr[10] = refl_off; memcpy(&hdr[11], &g_rtx.refl_seen, 4); hdr[12] = (uint32_t)g_rtx.show; { float wt_ = dm_env_wetness(); memcpy(&hdr[13], &wt_, 4); }
        { float ib = dm_env_ibl_intensity(), ex = 1, rot[9];
          if (!isfinite(ib) || ib < 0 || !ubo_float(1, (uint16_t)(10 << 8), &ex) || !isfinite(ex) || ex < 0) { ib = 0; ex = 1; }
          { static float seen_ib = -1; if (fabsf(ib - seen_ib) >= 0.001f) { seen_ib = ib; MLOG("ray tracing: image lighting %.3f, exposure %.3f", ib, ex); } }
          for (int i = 0; i < 3; i++) for (int k = 0; k < 3; k++) rot[i * 3 + k] = u.iview[i * 4 + k]; memcpy(&hdr[15], &ib, 4); memcpy(&hdr[16], &ex, 4); memcpy(&hdr[17], rot, sizeof rot); }
        hdr[0] = key_rays ? (uint32_t)g_rtx.mode : 3;
        // This allocation is held until the submission fence completes. The header
        // and the plane writes must both finish before the next fragment pass.
        __unsafe_unretained id<MTLBuffer> staging = nil;
        size_t off = arena_alloc(sizeof hdr, &staging);
        if (staging && staging.contents) {
            memcpy((uint8_t *)staging.contents + off, hdr, sizeof hdr);
            enc_b_copy_buffer(ce, staging, off, support_buf(), RT_HEADER_OFFSET, sizeof hdr);
            rtx_header_live = 1;
            // Report the encoded tier, not a request from the settings UI.
            if (history && g_rtx.reported_level != g_rtx_lv) {
                g_rtx.reported_level = g_rtx_lv;
                DM_EV("rt_lighting", "level:d ao:d characters:d local:d reflections:d width:d height:d",
                      g_rtx_lv, g_rtx.ao_rays, con, lon, ron, (int)u.size[0], (int)u.size[1]);
            }
        } else {
            MLOG("【红】ray tracing: could not stage the frame header");
            rtx_clear_header(ce);
        }
    } else {
        // No instances, no scratch room or no scene structure. Never reuse the last mask.
        rtx_clear_header(ce);
    }
    m4_end(ce);
    args_dirty_all(); g_pso_dirty = g_dss_dirty = 1;
    g_rtx.history_frame = frame;
    g_rtx.history_target = target;
    memcpy(g_rtx.history_size, u.size, sizeof u.size);
    memcpy(g_rtx.history_view, u.view, sizeof u.view);
    if (++g_rtx.frames % 600 == 1) MLOG("ray tracing: frame %llu, %d objects, %d rebuilt this frame; %llu builds, %llu triangles, %llu reused so far; structures %.1f MiB, history %llu usable / %llu skipped", (unsigned long long)frame, nu, nt, (unsigned long long)g_rtx.built_blas, (unsigned long long)g_rtx.built_tris, (unsigned long long)g_rtx.reused, g_rtx.as_bytes / 1048576.0, (unsigned long long)g_rtx.history_ok, (unsigned long long)g_rtx.history_skipped);
    // a safety net: past this, everything off the picture goes now rather than after its time
    if (g_rtx.as_bytes > (size_t)RT_AS_MAX_MB << 20) { NSMutableArray *gone = [NSMutableArray array]; for (NSNumber *k in g_rtx.blas) { RtBlas *b = g_rtx.blas[k]; if (b->last != frame) { if (b->as) { g_rtx.as_bytes -= b->bytes; fg_bury(b->as); } [gone addObject:k]; } } [g_rtx.blas removeObjectsForKeys:gone]; MLOG("ray tracing: structures over %d MiB, %lu off the picture dropped", RT_AS_MAX_MB, (unsigned long)gone.count); }
    // what hasn't been drawn for a while goes
    if (g_rtx.frames % 120 == 0) { NSMutableArray *gone = [NSMutableArray array]; for (NSNumber *k in g_rtx.blas) { RtBlas *b = g_rtx.blas[k]; if (frame - b->last > RT_KEEP_FRAMES) { if (b->as) { g_rtx.as_bytes -= b->bytes; fg_bury(b->as); } [gone addObject:k]; } } [g_rtx.blas removeObjectsForKeys:gone]; }
}
static void rtx_who(const char *k) { g_rtx_who = k; }
// Replay thread, at the start of a submission: the setting. Off, the shaders go back to the map at once and everything goes down
static void rtx_sub_begin(void) {
    int previous = g_rtx_lv;
    g_rtx_lv = dm_video_rt_level();
    if (previous != g_rtx_lv && g_rtx.inited && !g_rtx.bad) {
        rtx_lighting_defaults();
        if (!g_rtx.aopso || !g_rtx.blurpso || !g_rtx.aoraw) g_rtx.ao_rays = 0;
    }
    int on = g_rtx_lv ? dm_video_rt() : 0; if (on == g_rtx_on) return;
    g_rtx_on = on; MLOG("ray tracing: %s", on ? "wanted" : "no longer wanted");
    if (on) {
#if TARGET_OS_OSX
        if (g_aux_q) rtx_prewarm();
#endif
        g_rtx.mode = on;
        return;
    }
    rtx_mask_off();
    if (!g_rtx.inited) return;
    for (NSNumber *k in g_rtx.blas) fg_bury(g_rtx.blas[k]->as);
    [g_rtx.blas removeAllObjects]; fg_bury(g_rtx.tlas); g_rtx.tlas = nil; g_rtx.tlas_bytes = 0; g_rtx.as_bytes = 0;
    fg_bury(g_rtx.cap); fg_bury(g_rtx.scratch); fg_bury(g_rtx.inst); fg_bury(g_rtx.unif); fg_bury(g_rtx.aoraw); fg_bury(g_rtx.lraw); fg_bury(g_rtx.kraw); fg_bury(g_rtx.craw); fg_bury(g_rtx.rraw); g_rtx.cap = g_rtx.scratch = g_rtx.inst = g_rtx.unif = g_rtx.aoraw = g_rtx.lraw = g_rtx.kraw = g_rtx.craw = g_rtx.rraw = nil;
    g_rtx.reported_level = 0;
    g_rtx.history_frame = g_rtx.history_ok = g_rtx.history_skipped = 0;
    g_rtx.inited = 0; g_rtx.bad = 0; g_rtx.built_frame = 0; memset(g_rt_slot, 0, sizeof g_rt_slot);
}
