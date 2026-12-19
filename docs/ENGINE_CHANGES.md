# What this port changes in the game's engine

D2R Metal runs the Switch build's own aarch64 code. This page lists everything we change on top of it: what the engine does by itself, what we do instead, why, how to turn it off, what test pins it, and what it measured. `dm/tools/enginemap.py check` (gate step `quick_enginemap`) keeps the page and the sources in step: a rewrite entry, shader rule, hard-coded shader key, raised engine field or replay-layer file (`dm/gfx/nvn/*.inc`, tools aside) with no row turns the gate red, and so does a row that cites a switch, test, commit or address that no longer exists. Other host take-overs and present-path changes have rows too, but no check finds them: they are reviewed by hand.

**When you change engine behaviour, add or update its row in the same commit.** A row's status is `confirmed` when we know what the engine does there, or `assumes:<id>` when it rests on an open question in the private analysis ledger. Addresses are offsets into the original 3.4.95035 `main` image. Everything here is in our own words. No game content or analysis output belongs on this page.

Measurements name their device and date because a number without them doesn't mean much: the Mac's GPU lowers its clock when it has room, so whole-frame GPU time can't rank costs there. Costs are per-pass sums or ABBA runs on an M6 (12 GPU cores) unless a row says otherwise. No other Mac chip has been measured.

## The frame

The game builds one frame as a graph of GPU and CPU jobs and hands the result to its NVN driver. We keep that graph. It runs unchanged in the game's own code, and each NVN call is recorded and replayed as Metal on one translation thread (EC-029). The table follows the GPU order.

"Kept" means the game's pass runs as the game wrote it, through the translated shader. Costs are from an M6 at 2560 × 1440, Recommended, town, rays Full (2026-11-07), except where noted. All the game's passes together are about 4.7 ms of a 19.2 ms GPU frame; the rest is what this port adds.

| Stage | What runs in Metal | Kind | Cost | Off with | Rows |
|---|---|---|---|---|---|
| Frame constants and the camera | Kept, with the game's own Halton jitter switched on under the temporal scaler | Kept + switch | - | `DM_MFXT=0` | EC-018 |
| Interface mask | Kept | Kept | - | - | - |
| Lights gathered | Kept, with more effect lights at High | Kept + field | No cost seen | `DM_ENV_DETAIL=0` | EC-019 |
| Directional shadow map, two layers | Kept, at a larger edge and with environment models casting | Kept + switch | 0.65 + 0.19 ms at 4096 | `DM_SHADOW_SIZE`, `DM_ENV_SHADOWS=0` | EC-016, EC-017 |
| Colour grading table (compute) | Kept | Kept | - | - | EC-047 |
| Terrain composite (compute, one tile at a time) | Kept, with the arrays at the assets' size | Kept | - | - | EC-020 |
| Grass and clutter node | Kept; on Switch most of it is compiled out or empty | Kept | - | - | - |
| Depth prepass | Kept; we note each draw for motion vectors and rays | Kept + notes | - | `DM_MV=0` | EC-040 |
| Light grid (compute) | Kept | Kept | - | - | - |
| Rays (Mac only): structures, traces, blurs | Added before the first forward draw | Added | 5.2 ms kernels, 0.7 ms builds (8.4 in the Cathedral) | `DM_RT=0` | EC-034 to EC-038 |
| Forward opaque | Kept; four shader hooks read the rays' planes | Kept + hooks | About 27% of the game's passes (2026-10-29) | `DM_RT=0` | EC-035 to EC-037 |
| Depth and colour pyramid | Kept | Kept | - | - | - |
| Transparent layers | Kept; tile memory instead of load and store where proven safe | Optimised | About 9% of the game's passes (2026-10-29) | `DM_NVN_TBDR=0` | EC-049 |
| Outline | Kept; its blur is skipped when its input is empty | Optimised | - | `DM_NVN_ZSKIP=0` | EC-046 |
| Bloom | Starts at a quarter size instead of the game's full chain | Replaced | Equal to the full chain in the picture | `DM_NVN_BLOOM_Q=0` | EC-044 |
| Anti-aliasing | The game's own SMAA, selected by its mode byte; off under the temporal scaler | Field | 0.31 ms edge pass | `DM_AA_MODE=0` | EC-021, EC-032 |
| 3D upscale | MetalFX replaces the game's pass | Replaced | About 2.8 ms with motion (2026-11-04) | `DM_MFX3D=0`, `DM_MFXT=0` | EC-039, EC-040 |
| Compose with the interface | Kept; the frame interpolator's result goes in underneath | Kept + added | About 4.6 ms (2026-11-04) | `DM_FG=0` | EC-041, EC-042 |
| Present | Our own present thread, no display link under frame generation; a queue of its own on iPhone and iPad, the game's queue on Macs | Replaced | 0.13 to 0.16 ms | `DM_PRESENT_LINK=1`, `DM_PRESENT_QUEUE` | EC-053 |

## Register

### EC-001 Thread and system-register rewrite
- **Layer:** binary rule
- **Engine:** Reads its thread area through `x18` and `tpidr_el0`, calls the kernel with `svc`, reads the clock through `cntpct_el0`.
- **Ours:** Each such instruction becomes a thread slot access or a jump to a fixed gate into host C. Slot numbers sit in a read-only key page. Nothing is written as code at run time.
- **Why:** Apple's kernel owns those registers, and iOS forbids writing code at run time.
- **Setting:** none
- **Switch:** none
- **Test:** unit_regress
- **Commit:** 46578a2
- **Measured:** none: structural; `dm/verify/regress.sh` proves the rewrite equivalent.
- **Status:** confirmed
- **Covers:** K18, KTLS, KTLR, KGATE

### EC-002 GPU heap 0 budget
- **Layer:** binary rule
- **Engine:** Reserves 260 MiB for render targets, depth and display textures at boot. Texture creation doesn't check for a failed allocation, so a full heap crashes.
- **Ours:** 768 MiB, with the same amount added to the application pool so the main heap keeps its free space.
- **Why:** 260 MiB failed above about 3.45 megapixels, and 512 MiB failed at 3840 x 2160.
- **Setting:** none
- **Switch:** none
- **Test:** native_2940_mac, dm/verify/scenarios/heap
- **Commit:** 3a4628f
- **Measured:** Boots 3840 x 2160 to 3840 x 2880 at 3D 67 to 100%, resident memory unchanged at 1440p (M6, 2026-10-30).
- **Status:** confirmed
- **Covers:** main+0x855514

### EC-003 Upload heap budget
- **Layer:** binary rule
- **Engine:** Reserves 400 MiB for per-frame constants and draw data at boot, unchecked. A crowd of about 80 monsters ran it out.
- **Ours:** 640 MiB, with the same 240 MiB added to the application pool.
- **Why:** The crash came at any picture setting.
- **Setting:** none
- **Switch:** none
- **Test:** crowd_upload
- **Commit:** 7ea9998
- **Measured:** Holds about 155 monsters (M6, 2026-11-05). Unverified on a phone.
- **Status:** confirmed
- **Covers:** main+0x855520

### EC-004 Offline play without Battle.net
- **Layer:** binary rule
- **Engine:** Allows offline play for 30 days after the last online check.
- **Ours:** The check always passes, and it reads a setting key that always exists.
- **Why:** The port has no online play. The system service layer can't get around the check.
- **Setting:** none
- **Switch:** none
- **Test:** enter_game
- **Commit:** 46578a2
- **Measured:** none: a gate, not a cost.
- **Status:** confirmed
- **Covers:** main+0x1979bc, main+0x1d5af9b

### EC-005 Straight to the main menu
- **Layer:** binary rule
- **Engine:** Shows the logo video and the press-A page, and sets online mode on the way.
- **Ours:** Boot goes straight to the main menu. Online mode stays off, so no network check or lost-connection page appears.
- **Why:** There's nothing to connect to, and the console's press-A page means nothing here.
- **Setting:** none
- **Switch:** none
- **Test:** enter_game
- **Commit:** 46578a2
- **Measured:** none: a flow change.
- **Status:** confirmed
- **Covers:** main+0x803e8c

### EC-006 Data block decompression in the host
- **Layer:** binary rule
- **Engine:** Inflates each data block with its own zlib code.
- **Ours:** The entry jumps to the host, which uses libdeflate. Before the main menu the host also decodes blocks ahead of the game on two background threads, from a list of the blocks this machine's game asked for at its last launch. The host learns that list itself: it notes the archive pages the game reads and the blocks it decodes, finds each block in those pages at the menu, and writes the list beside the saves. A list that no longer fits (more than 5% of a launch's blocks missing from it, or more than 10% of it unused) is written again. A block is handed over only when its whole compressed content matches.
- **Why:** Load speed. Output matched on every block compared.
- **Setting:** none
- **Switch:** DM_BOOT_LEARN (0 off; on by default on the Mac, off on iPhone and iPad until its memory at launch is measured there), DM_BOOT_LIST, DM_TACT_PREFETCH (0 no prefetch at all, or a developer's list), DM_TACT_PREFETCH_MB, DM_TACT_PREFETCH_THREADS
- **Test:** unit_host, t_bootlist, core_bootlist
- **Commit:** 46578a2, ada1886
- **Measured:** Launch to the main menu on the headless host with the learned list against none: 1.27 to 0.94 s (5 pairs, every pair lower; M6, 2026-11-10); 5,113 of 5,125 listed blocks handed over decoded, the list written in 0.3 s on a background thread after the menu. A launch that only learns costs nothing measurable (1.290 against 1.284 s, 4 pairs). Until 2026-11-10 the prefetch never ran in this port: its list had to come from the repository and holds game data, so it was never there. No iPhone measurement.
- **Status:** confirmed
- **Covers:** main+0x1b15d60

### EC-007 Observation and replay gates
- **Layer:** binary rule
- **Engine:** Delivers client packets to the server loop, runs one server tick, posts interface messages.
- **Ours:** Gates at those points let the host log ticks, packets and interface messages, and replay recorded packets. With nothing attached, a gate goes in and out once, or forwards the call unchanged.
- **Why:** Tick-identical replays are how we prove a change leaves the game's behaviour alone.
- **Setting:** none
- **Switch:** DM_C2S_REPLAY
- **Test:** full_golden_replay, core_scenarios
- **Commit:** 46578a2
- **Measured:** none: test machinery.
- **Status:** confirmed
- **Covers:** main+0x5d4e18, main+0x5d4d58, main+0xb230e0, main+0x5d4f50, main+0x6e7110, main+0x6325d0

### EC-008 Output resolution from the host
- **Layer:** binary rule
- **Engine:** Knows two output sizes, 1280 x 720 and 1600 x 900, with a 1920 x 1080 cap, and derives a bit mask from those two widths.
- **Ours:** The host fills both sizes, the cap is 4096 x 2160, and the width is read whole instead of through the mask.
- **Why:** Native output on any screen. With the mask, a width of 2868 came out as 768.
- **Setting:** Resolution, Picture Size (phones)
- **Switch:** DM_GAME_RES
- **Test:** native_2940_mac, true_full_wide_mac, t_picios, t_picrec
- **Commit:** 46578a2
- **Measured:** none: enables a setting.
- **Status:** confirmed
- **Covers:** main+0x2124af0, main+0xe175b8, main+0xe195f8, main+0xe194fc, main+0xe1958c, main+0xe174d0, main+0xe174cc, KRES0, KRES1

### EC-009 Wider screens
- **Layer:** binary rule
- **Engine:** Caps the aspect ratio at 19:9 and draws black bars outside it; the interface canvas stops at 4560 units.
- **Ours:** The host fills the cap with the screen's own ratio, and the canvas follows the screen.
- **Why:** Phones and wide Mac screens. At 16:9 the result is unchanged.
- **Setting:** none
- **Switch:** none
- **Test:** true_full_wide_mac, true_full_1610_mac, t_geom
- **Commit:** 46578a2
- **Measured:** none: enables a shape.
- **Status:** confirmed
- **Covers:** main+0xb1fae0, main+0x166a788, main+0xb1a73c, main+0x23e888, KASPECT, KASPECTUI

### EC-010 Classic picture toggle removed
- **Layer:** binary rule
- **Engine:** Can cross-fade to the classic 2D picture.
- **Ours:** The two state writes that start the fade are gone, so the target stays the new picture.
- **Why:** The classic renderer's assets aren't part of this port's picture path.
- **Setting:** none
- **Switch:** none
- **Test:** full_golden_shots
- **Commit:** 46578a2
- **Measured:** none: a removal.
- **Status:** confirmed
- **Covers:** main+0xb1b2a0, main+0xb1b2a4

### EC-011 Language tables
- **Layer:** binary rule
- **Engine:** Loads a legacy string table, then selects between it and the new one by a flag the classic toggle controls.
- **Ours:** The legacy table isn't loaded: after EC-010 nothing reads it. A gate at language selection lets the host follow changes.
- **Why:** Load time and memory.
- **Setting:** none
- **Switch:** none
- **Test:** lang_es, lang_zh
- **Commit:** 46578a2
- **Measured:** none: inherited; not remeasured here.
- **Status:** confirmed
- **Covers:** main+0x7f848c, main+0x318298

### EC-012 Model segment decoding gates
- **Layer:** binary rule
- **Engine:** Decodes model data block by block on its streaming paths.
- **Ours:** The call sites go through the host. Model files the boot prefetch has decoded (EC-006) have their animation segments decoded ahead on two background threads with the game's own decoder; the cached result requires matching compressed bytes, output length and initial decoder state. The initial state is a fixed scalar independent of the versioned function offsets. Anything else is forwarded unchanged.
- **Why:** Load speed before the main menu.
- **Setting:** none
- **Switch:** DM_GRANNY_PRE (0 off), DM_GRANNY_PRE_MB, DM_GRANNY_THREADS, DM_GRANNY_VERIFY
- **Test:** unit_host, unit_bootlist, core_bootlist
- **Commit:** 46578a2, ada1886
- **Measured:** With the learned boot list, 3,408 of 3,540 segments asked for before the menu were ready (M6, 2026-11-10); its share of the 0.33 s in EC-006 was not measured apart. It did nothing in this port until the boot list was learned on the machine. On the private 1.0.35.0 Mac candidate (M6, 2026-12-18), a changed initial state caused a second-launch crash. Restoring the scalar gave 3,508 matching segments and zero differences in verification mode. Three cold and warm pairs reached the game with cached animations enabled.
- **Status:** confirmed
- **Covers:** main+0x11f6a4c, main+0x11f7084

### EC-013 Item appearance and drop sound gates
- **Layer:** binary rule
- **Engine:** Looks up an item's appearance path and its drop sound.
- **Ours:** The host makes the same call, then may pick a variant for items on the ground.
- **Why:** Inherited hook points for item visibility. Items in storage or worn aren't touched.
- **Setting:** none
- **Switch:** none
- **Test:** unit_host
- **Commit:** 46578a2
- **Measured:** none: inherited.
- **Status:** confirmed
- **Covers:** main+0x469efc, main+0x8ff960

### EC-014 Where a run starts
- **Layer:** binary rule
- **Engine:** Picks a spawn point for the player and another for the corpse when joining.
- **Ours:** In town both land beside the waypoint.
- **Why:** Inherited convenience. Replays turn it back with `DM_TOWNWP_OFF=0`.
- **Setting:** none
- **Switch:** DM_TOWNWP_OFF
- **Test:** enter_game
- **Commit:** 46578a2
- **Measured:** none: a placement.
- **Status:** confirmed
- **Covers:** main+0x5d93d0, main+0x5d9790

### EC-015 A failed save write no longer stops later saves
- **Layer:** binary rule
- **Engine:** After one failed open for writing, it skips its own unmount, so no later commit ever happens. The player loses progress silently on a full disk.
- **Ours:** The failure path unmounts as the success path does, and the file is rewritten at the next save.
- **Why:** A real bug found by reading the save path.
- **Setting:** none
- **Switch:** DM_TEST_FS_FAILAT
- **Test:** save_open_fails
- **Commit:** 715ed80
- **Measured:** Before, one injected failure meant no later commit; after, later saves commit (M6, 2026-10-26).
- **Status:** confirmed
- **Covers:** main+0xe127bc

### EC-016 Environment shadows
- **Layer:** binary rule
- **Engine:** On Switch, nearly every non-character model is kept out of the shadow casters by its platform tier.
- **Ours:** That test also takes its "may cast" branch when a host slot is set, latched at launch.
- **Why:** Roofs, walls and props cast the shadows PC players see.
- **Setting:** Environment Shadows
- **Switch:** DM_ENV_SHADOWS
- **Test:** full_golden_picture
- **Commit:** 4f952ed
- **Measured:** M6 (12-core GPU), town_loop, 6 + 6 ABBA, 2026-11-04. At 3840 x 2160 (`DM_GAME_RES=3840x2160 DM_3D_SCALE_DYN=0`) with `DM_NVN_PASSGPU`: shadow passes +0.70 ms in town and +0.38 in the Blood Moor with the 4096 map, +0.55 and +0.32 with the 2100 map; whole-frame GPU p50 +0.24 ms (no difference). At Recommended (Native 2560, no pass timing): GPU p50 +0.33 ms, and slow frames (over 20.8 ms, one missed refresh) in 0.9 to 1.9% of town frames with and without, in all 12 runs: open, not a shadow cost. Pass sums are the cost; whole-frame GPU time can't rank costs at Recommended on this Mac. An earlier figure (+0.5 and +0.25 ms) used the old 1024 map. Unmeasured on a phone.
- **Status:** confirmed
- **Covers:** main+0x15d5200, KESHADOW

### EC-017 Shadow map size
- **Layer:** binary rule
- **Engine:** Edge 2100 at the Switch's quality level, up to 4096 at its top level. Shaders carry a bias tuned for 2100.
- **Ours:** The instruction loads the edge from a host slot: 2100, 3072 or 4096, latched at launch.
- **Why:** Character self-shadowing looks better. An inherited cut to 1024 caused coarse acne and is gone.
- **Setting:** Shadow Quality
- **Switch:** DM_SHADOW_SIZE
- **Test:** full_golden_picture
- **Commit:** 92bcad1
- **Measured:** Ultra against Standard (2100), environment shadows on, at 3840 x 2160: shadow passes +0.59 ms in town, +0.55 in the Blood Moor; whole-frame GPU p50 -0.28 ms, which is the clock and not a gain (M6, 6 + 6 ABBA, 2026-11-04). Shadow passes 1.07 ms at 1024 against 2.14 ms at 4096 (M6, 2026-10-30).
- **Status:** confirmed
- **Covers:** main+0x1690e20, KSHSIZE

### EC-018 Camera jitter
- **Layer:** binary rule
- **Engine:** Has a Halton(2,3) jitter of 32 steps that no path on Switch selects.
- **Ours:** The two selectors take a host slot's value when it's set, refreshed as each command buffer begins recording.
- **Why:** The temporal scaler needs it, and using the game's own means every shader stays in step.
- **Setting:** none (on with MetalFX Temporal)
- **Switch:** DM_MFXT
- **Test:** rect, rec75t, core_picture
- **Commit:** 190d9d2
- **Measured:** See EC-040.
- **Status:** confirmed
- **Covers:** main+0x163e850, main+0x1630fd4, KJITTER

### EC-019 Environment Detail: terrain tier and effect lights
- **Layer:** engine field
- **Engine:** Copies a boot config into the renderer at its init. On Switch the terrain tier is 0 and the effect-light budget 2.
- **Ours:** A gate at that init raises the tier to 3 and the budget to 4, latched at launch.
- **Why:** Torches light the walls near them and glint on polished floors. The tier changes terrain colours a little.
- **Setting:** Environment Detail
- **Switch:** DM_ENV_DETAIL, DM_TEST_RCFG
- **Test:** recfg, full_metal_validation_rec, full_metal_validation_rt
- **Commit:** ff85299
- **Measured:** No GPU cost at 2560 x 1440, ABBA x4, Far Oasis -0.12 ms, Burial Grounds +0.05 (M6, 2026-11-05). Each alone, share of pixels changed against Standard: the tier 13% in the Outer Cloister (its lawn texture only), 0.1 to 0.3% elsewhere; the lights 2.7% in the Barracks and 1.7% in the Cathedral, where torches burn (M6, fixed clock, 2026-11-07).
- **Status:** confirmed
- **Covers:** main+0x1605c00, renderer+0x663a, renderer+0x66d4

### EC-020 Material arrays stay the size of the assets
- **Layer:** replay layer
- **Engine:** Keeps ground materials and masks in three texture arrays whose edge comes from the boot config (128 px on Switch, 512 at the game's top level), and copies each source level into the array level with the same index, assuming source and array are the same size. The terrain composite reads these arrays only at level 0, for terrain stamps and terrain decals.
- **Ours:** Environment Detail High leaves the edge at the Switch's 128 px, the size of every channel texture the Switch ships (2,524 of them). A copy larger than its source, which only a raised edge asks for, is refused with a red line instead of reading past the source.
- **Why:** Raising the edge to 512 (2026-11-05 to 2026-11-07) shrank each stamp and terrain decal to one corner, a sixteenth of its area: the Outer Cloister lost its authored lawn and moss beds, and the Barracks its paving, uncovering floor blood the artists had paved over. The data, the level's geometry and an artist's 2019 capture of the Cloister agree on the lawn; the player chose the authored look. Related, not a change of ours: the Switch build never draws its ordinary decals (blood stains, ash): at `main+0x165a960` every one of them fails its visibility test (1 against a bound of 0; 12,240 of 12,240 tests in the Barracks, 2026-11-07). The artists' Barracks captures show them.
- **Setting:** Environment Detail
- **Switch:** DM_TEST_RCFG, DM_NVN_ARRDUMP
- **Test:** recfg, t_video, full_golden_picture
- **Commit:** 02ffbbb
- **Measured:** At 512 px the arrays took 73.4 MB and changed 51% of the Outer Cloister's pixels against Standard; at 128 px they take 4.6 MB and match the source textures byte for byte (M6, 2026-11-07).
- **Status:** confirmed
- **Covers:** none

### EC-021 Anti-aliasing mode
- **Layer:** engine field
- **Engine:** Picks FXAA, SMAA or temporal SMAA from a mode byte; the Switch uses FXAA.
- **Ours:** The host writes that byte each tick: SMAA at the conventional picture, none under the temporal scaler. Temporal modes crash without a velocity target, so they're refused.
- **Why:** The game's own better option.
- **Setting:** Anti-Aliasing
- **Switch:** DM_AA_MODE
- **Test:** aa_toggle, core_picture
- **Commit:** cc9cdb1
- **Measured:** SMAA about +0.5 ms before EC-032 (M6, 2026-10-27).
- **Status:** confirmed
- **Covers:** none

### EC-022 3D scale and Frame Drops
- **Layer:** engine field
- **Engine:** Sets its 3D target size through a resolution field. Its own dynamic resolution never shrinks the view here, as our timestamps don't feed it real per-scope times.
- **Ours:** The host writes the field from the 3D Resolution row, and Frame Drops steps it down at most three levels on judged frames.
- **Why:** The world can be upscaled while the interface stays at screen resolution.
- **Setting:** 3D Resolution, Frame Drops
- **Switch:** DM_3D_SCALE_DYN
- **Test:** mfx3d_dyn, t_oe, fg_drops_mac
- **Commit:** b811b90
- **Measured:** none: a controller; the settings it serves are measured in EC-039 and EC-040.
- **Status:** assumes:u-nvn-14
- **Covers:** none

### EC-023 Input: PC, controller and touch
- **Layer:** host take-over
- **Engine:** On Switch takes a controller and touch. PC mouse code and key bindings are in the binary, unused.
- **Ours:** `dm_cursor.c`, `dm_kbm.c`, `dm_world.c`, `dm_padmode.c` and `hle_hid.c` read and write the game's input state. PC mode uses the game's bindings, hover target and click handler. On Mac, a click on a skill tree tab passes through to the native pointer handler in PC mode. Controller mode still pages by the signed tab distance.
- **Why:** Mouse and keyboard behave as on PC, and touch works on phones. No rule changes.
- **Setting:** Controls
- **Switch:** DM_PC_MODE
- **Test:** pc_mode, npc_talk, pc_combat_mac, pc_items_mac, t_kbm, t_touch, t_ui_taps
- **Commit:** 46578a2, bdc2e06
- **Measured:** none: behaviour, judged by tick-identical replays and scenarios.
- **Status:** confirmed
- **Covers:** none

### EC-024 Interface overlay and our Options pages
- **Layer:** host take-over
- **Engine:** Reads layouts and strings from its data archives.
- **Ours:** An overlay holds only differences (layout patches, string rows) and is checked before the game's files. `dm_custom.c` and `dm_video.c` run the added pages. The Mac PC vendor layout includes the two native repair buttons in the controller background's slots. The game handles selection, confirmation, pricing and durability. See [issue #2](https://github.com/PowerBeef/d2r-metal/issues/2#issuecomment-7619926845).
- **Why:** Video and Extras tabs, PC layouts, touch layouts.
- **Setting:** none
- **Switch:** DM_ROMFS_OVERLAY
- **Test:** quick_hudgen, t_custom, t_video, t_widget, test_overlay_contract, pc_repair_mac
- **Commit:** 46578a2
- **Measured:** On an Apple silicon Mac, the vendor test restored the selected item and charged the quoted price. Repair All restored the rest. Repeating the click charged nothing. A new process loaded a copy of the committed save with 1,277 gold and all three items at full durability. The original test save stayed byte-for-byte intact. A separate zero-gold run left durability unchanged. Both item-note variants changed only the PC vendor panel among the layout inputs.
- **Status:** confirmed
- **Covers:** none

### EC-025 Test reads of engine state
- **Layer:** host take-over
- **Engine:** Keeps panels, focus, saves, items and units in its own structures.
- **Ours:** `diag.c` and `dm_engine.c` read them for the control port's `state` and `engine` and for the events tests judge. They only read, except the test-only paths: packet replay (EC-007) and the world freeze, which no player path attaches.
- **Why:** Tests assert what the game knows, not what a picture shows.
- **Setting:** none
- **Switch:** DM_CTL_PORT
- **Test:** engine_state, game_state, t_events
- **Commit:** 46578a2
- **Measured:** none: test machinery.
- **Status:** confirmed
- **Covers:** none

### EC-026 Platform services
- **Layer:** host take-over
- **Engine:** Calls Horizon's services for files, accounts, friends, network, time, audio, video and text input.
- **Ours:** Named take-overs in `hle_*.c`, each with a reason in its file, and a logging stub for anything else.
- **Why:** None of those services exist here.
- **Setting:** none
- **Switch:** DM_SVC
- **Test:** unit_host, t_fs, t_audio, t_audio_spsc, t_movie, t_swkbd, t_unimpl
- **Commit:** 46578a2
- **Measured:** A synthetic six-channel test reproduced truncated diagnostic taps on immediate exit. The recorder now drains both rings before exit and excludes a rejected buffer. The test checks all 28,416 accepted input bytes and 9,472 mixed bytes, ring wrap and overflow. See [audio QC](../dm/verify/AUDIO.md).
- **Status:** confirmed
- **Covers:** none

### EC-027 Saves
- **Layer:** host take-over
- **Engine:** Writes saves through a mounted save directory, committing transactions.
- **Ours:** The game reads and writes a working folder. A commit clones it and swaps it into place atomically, is refused when a write failed, and then raises an alert.
- **Why:** Saves must survive a crash, a full disk or the app being killed.
- **Setting:** none
- **Switch:** DM_TEST_SAVE_DELAY
- **Test:** full_faults, save_open_fails, swipe_away_saves, system_quit_saves, t_save_hooks
- **Commit:** 46578a2
- **Measured:** none: behaviour.
- **Status:** confirmed
- **Covers:** none

### EC-028 Shader translation
- **Layer:** shader rule
- **Engine:** Ships Tegra machine code.
- **Ours:** Offline chain: bundled Ryujinx translator, SPIR-V, `spirv-cross`, Metal libraries, keyed by a hash of each control section. Compiled with `-fpreserve-invariance`, or the prepass and colour pass round positions differently and the depth-equal test drops pixels.
- **Why:** Nothing can be translated at run time on iOS.
- **Setting:** none
- **Switch:** DM_MSL_DIR
- **Test:** test_compile_convention, test_c1_guard, t_refl
- **Commit:** 46578a2, c8cd85c
- **Measured:** Black one-frame grass flashes, about 20 a minute, gone with the flag (M6, 2026-10-29).
- **Status:** confirmed
- **Covers:** none

### EC-029 NVN on Metal
- **Layer:** replay layer
- **Engine:** Calls NVN, records command memory and submits it.
- **Ours:** `hle_nvn.c` records into the game's own command memory, and `nvn_mtl.m` replays it as Metal at submit, on one translation thread. Memory pools are zero-copy buffers, so a GPU address is a CPU address. The NVN driver never runs.
- **Why:** The core of the port. See `dm/gfx/nvn_metal_mapping.md` and the Metal 4 section below.
- **Setting:** none
- **Switch:** DM_NVN_SYNC
- **Test:** unit_gfx, t_nvn, t_replay_fix
- **Commit:** 46578a2
- **Measured:** Translation thread 2.3 to 2.7 ms per drawn frame in town, 5 to 6 ms in the Cathedral with rays (M6, 2026-11-07).
- **Status:** confirmed
- **Covers:** none

### EC-030 Filter repeated state binds
- **Layer:** replay layer
- **Engine:** Binds state freely, relying on the driver to be cheap.
- **Ours:** The recorder drops a state bind equal to the one this recording last made, and since 2026-11-10 a uniform-buffer, sampler or vertex-buffer bind that names what its slot already holds in this recording. The replay keeps every slot until its next bind and already treated an equal bind as nothing to do, so a repeat left out changes nothing drawn. Texture binds aren't filtered, since replay rewrites them.
- **Why:** Translation thread time, and fewer writes to fresh command memory on the game's threads.
- **Setting:** none
- **Switch:** DM_NVN_BINDFILT, DM_NVN_BINDFILT_BUF (0 records every buffer and sampler bind, 2 verify: each bind the filter would drop is compared at replay with the slot it would store into, a difference is a red line)
- **Test:** t_ub, t_nvn, quadrun_verify
- **Commit:** 3178a1b, d09708a
- **Measured:** Binds -57%, submit-thread instructions -13%, replay -10% (M6, 2026-10-27). Buffer and sampler binds, in-process A/B, M6, headless camp, 10 pairs, 2026-11-10: 1.05 million fewer instructions a frame on the translation thread (0.91 to 1.19), about 5%; process CPU within noise (-0.32 ms, interval -0.87 to +0.14). Verify mode: 3.7 million binds in the camp and 19.4 million over the 43-area tour, none differed. An earlier try (2026-11-09) measured the thread in cycles (-2.6%) and was removed as too small. Until the host of r54 the depth-stencil state and the program shared one "seen" bit, so a recording's first program bind after a depth-stencil bind could be dropped when it equalled the previous recording's last program; it never happened in a measured run (0 of 11,884 recordings) and is fixed (t_nvn 11a).
- **Status:** confirmed
- **Covers:** none

### EC-031 Precise pass barriers
- **Layer:** replay layer
- **Engine:** Issues its own barriers against NVN's model, with deferred bits.
- **Ours:** Level 1: a render pass's vertex stage waits only for compute and copies, and compute and copy encoders get a full end barrier. Level 0 serialises everything.
- **Why:** Metal 4's explicit barriers let passes overlap.
- **Setting:** none
- **Switch:** DM_NVN_BARRIER, DM_NVN_PASSGPU_SERIAL
- **Test:** t_bar
- **Commit:** 96e291a
- **Measured:** GPU -0.54 ms, -8.5% (M6, 2026-10-27).
- **Status:** confirmed
- **Covers:** none

### EC-032 SMAA without the HDR curve
- **Layer:** shader rule
- **Engine:** Seven fragment shaders compute the PQ curve for every sample and then choose by an HDR switch that's always off here. The Metal compiler doesn't move that work under the test.
- **Ours:** The rule splits each shader at the switch, so the off copy has the curve as dead code. Each copy computes what the original did for its switch value.
- **Why:** The SMAA edge pass was 18% of the phone's GPU work with its blend pass.
- **Setting:** none
- **Switch:** none
- **Test:** test_dmsh_rules
- **Commit:** e070b94
- **Measured:** Edge pass 0.681 to 0.308 ms, whole-frame GPU 7.25 to 6.72 ms at Recommended (M6, ABBA x4, 2026-10-29).
- **Status:** confirmed
- **Covers:** hdr_switch_split

### EC-033 Anisotropic filtering and colour
- **Layer:** replay layer
- **Engine:** Uses trilinear samplers, and draws for a Switch's display.
- **Ours:** Trilinear, non-compare samplers are raised to 16x. On the Mac the layer can be tagged sRGB ("Accurate").
- **Why:** Sharper floors at the game's angle, and a Mac display's colours.
- **Setting:** Anisotropic Filtering, Color
- **Switch:** DM_NVN_ANISO, DM_COLORSPACE, DM_NVN_SAMPHIST
- **Test:** t_aniso, core_picture
- **Commit:** c988d27, 5c407c0
- **Measured:** 16x about +0.2 ms (M6, 2026-10-27). No measurable cost on an iPhone 17 Pro (2026-10-28).
- **Status:** confirmed
- **Covers:** none

### EC-034 Ray tracing: structures
- **Layer:** replay layer
- **Mac startup, 2026-12-17.** Request the ray shader library on the helper queue when rays are first enabled. Use the finished library only on its original device. If it is unavailable, compile on the submit thread as before. Pipeline creation and scene resources remain on that thread. The `rt_init` event measures elapsed setup time separately from game pipeline counts. On the M6 at 1440p one cold run spent 327 ms compiling the library within 480 ms of setup. In three fresh-cache runs with the change, setup took 137–153 ms and the longest frame in the first minute took 152–179 ms. A deliberately delayed helper exercised the synchronous fallback with zero Metal validation messages. See `t_pso_warm` for demand, reuse and counter checks.
- **Engine:** Has no ray tracing on Switch.
- **Ours:** Before the first forward draw of a frame, `nvn_rt.inc` draws again what moved, with the shader's own vertex code and no rasterization, which yields world positions. It builds one structure per object and one instance structure. Opaque shadow draws are recognised by their pixel shader. At most 24 new structures a frame enter the scene. Mac only. The CPU sizes captured positions from the validated index range. The GPU publishes and clears the ray header in submission order.
- **Why:** Skinning and transforms come from the game's own code. A hundred new structures in one frame could stall the GPU for good.
- **Setting:** Ray Tracing
- **Switch:** DM_RT
- **Test:** video_rt_mac, full_metal_validation_rt, dm/verify/rays_replay.sh, t_rt_geometry
- **Commit:** 52d7e81, 6bb74db, Mac renderer checkpoint
- **Measured:** Builds 0.7 ms per drawn frame (M6, 2026-11-07). Level-change freezes 12 of 120 before the limit, 0 of 60 after (M6, 2026-11-05). M6 checkpoint (2026-12-16). The synthetic geometry test went from 11 failures to zero in 14 checks. The reported GPU hang remains open.
- **Status:** confirmed
- **Covers:** capture_entry, 949495670492f2e4

### EC-035 Ray-traced key shadows and occlusion
- **Layer:** shader rule
- **Engine:** Reads a shadow map for the key light, and has no ambient occlusion in the Switch's forward shaders.
- **Ours:** Half-size traces with a depth-aware box write planes every shader has bound, and hooks multiply them in. Occlusion is divided back out of key and local lights so it stays on ambient. The shadow map stays.
- **Why:** Sharp at contact, softer with distance.
- **Setting:** Ray Tracing
- **Switch:** DM_RT, DM_RT_AO, DM_RT_CHAR
- **Test:** video_rt_mac, full_metal_validation_rt
- **Commit:** 52d7e81
- **Measured:** Full against off: Cathedral +11 ms per drawn frame, town +6.4 at 2560 x 1440 under load (M6, 2026-11-05).
- **Status:** confirmed
- **Covers:** rt_shadow_hook, rt_ao_hook

### EC-036 Fire that casts shadows
- **Layer:** shader rule
- **Engine:** On Switch only a few local lights cast shadows, through small maps.
- **Ours:** Rays go to the first four local lights of each tile, stopping short so a torch doesn't shadow itself. They're traced in compute and read by a hook, which keeps ray tracing code out of the shaders every Mac runs.
- **Why:** Torches and braziers shape a dungeon.
- **Setting:** Ray Tracing (Full)
- **Switch:** DM_RT_LOCAL
- **Test:** video_rt_mac
- **Commit:** cb30a77
- **Measured:** Standard, without them, +7.0 ms against Full's +11.0 (M6, Cathedral, 2026-11-06).
- **Status:** confirmed
- **Covers:** rt_local_hook

### EC-037 One material response for every surface
- **Layer:** shader rule
- **Engine:** The Switch's forward shaders leave out the image lighting and the specular response to surroundings that PC has.
- **Ours:** Mirror rays off every surface read the hit from last frame's picture, and a miss takes the game's image lighting cube at its per-place intensity. The shaders' own normal, roughness and reflectance drive it. A per-level damp table is art direction, as the game has no such value.
- **Why:** The player's direction: one cohesive world, each material believable.
- **Setting:** Ray Tracing
- **Switch:** DM_RT_REFL, DM_RT_WET
- **Test:** video_rt_mac
- **Commit:** d0875c3
- **Measured:** Part of EC-035's figure. The pale wash on the pole near Charsi comes from this term (M6, 2026-11-07).
- **Status:** assumes:u-material-40
- **Covers:** rt_env_hook

### EC-038 Rays: traces first, one barrier
- **Layer:** replay layer
- **Engine:** Has no ray tracing on Switch.
- **Ours:** All traces run in one go, then one barrier, then the blurs. Since 2026-11-11 the five blurs are one kernel when every plane is on the half grid (the default): each of them compared the same 16 depths around a pixel, so they are read once and each plane that was traced is summed in its own order.
- **Why:** Fewer stalls between kernels, and four fifths of the blurs' depth reads gone. The result planes are byte-identical to the old order and to one blur per plane.
- **Setting:** Ray Tracing
- **Switch:** DM_RT, DM_RT_BLUR1 (0: one blur per plane)
- **Test:** video_rt_mac, dm/verify/rays_replay.sh
- **Commit:** acb1b72, b660127
- **Measured:** Cathedral -1.1 ms (M6, ABBA, p 0.03, 2026-11-07). The merged blur, camp at Recommended with rays, ABBA: the blurs fall from 7.0 and 7.5% of the GPU frame to 2.7 and 2.7%, about 0.9 ms of a 19.4 ms frame (M6, 2026-11-11; shares, because the GPU's clock moved the frame between 17 and 24 ms from run to run). Every plane matches the kept ones byte for byte either way.
- **Status:** confirmed
- **Covers:** none

### EC-039 MetalFX replaces the 3D upscale
- **Layer:** replay layer
- **Engine:** Upscales the 3D picture with bilinear sampling, a 5-tap sharpen and an R8 mask.
- **Ours:** Below 100% 3D scale, that draw becomes a copy, MetalFX, and a write-back of colour times the mask. On the Mac, the spatial scaler can also enlarge at the present, once per frame. The spatial scaler creates small buffers of its own that are in no residency set, which Metal's shader validation reports at every draw; the host catches them as the scaler is made and keeps them resident.
- **Why:** Sharper world, and the interface stays at screen resolution.
- **Setting:** 3D Resolution
- **Switch:** DM_MFX, DM_MFX3D, DM_MFX_STACK, DM_MFX_RESIDENT
- **Test:** mfx3d_dyn, rec75, t_mfx_on, t_mfx_life
- **Commit:** 4ac0543, 7c2f892, 0a944cf
- **Measured:** iPhone 17 Pro: 11.65 to 12.28 ms, edge variance 404 to 728 (2026-10-25). M6: no significant cost in ABBA x4 (2026-10-29). The buffers kept resident: 19 buffers, 1,096 bytes; shader validation over the 43-area tour then reports nothing (M6, 2026-11-10).
- **Status:** confirmed
- **Covers:** 52aac1f2306b8fc5

### EC-040 MetalFX Temporal and motion vectors
- **Layer:** shader rule
- **Engine:** Has no velocity pass on Switch, and its camera is orthographic in the world.
- **Ours:** The rule adds a second vertex entry that runs the shader's body on this frame's and last frame's constants. At the upscale we fill motion from depth and the two view-projections, then redraw what changed, depth-equal. A sharpen on write-back restores detail. Code: `dm/gfx/nvn/nvn_mv.inc`. Stationary rigid copies reserve their previous placements. The renderer replaces the velocity and foreground textures together and accounts for rounding on both scale axes.
- **Why:** Stable edges and the input frame generation needs.
- **Setting:** none (on where the chip has it)
- **Switch:** DM_MFXT, DM_MV
- **Test:** rect, rec75t, core_motion, t_motion_history
- **Commit:** b27766f, 190d9d2, 16b1e92, Mac renderer checkpoint
- **Measured:** M6, 2560 x 1440, town_loop, 2026-11-04. About 2.8 ms with motion at full clock. At a lowered clock (`DM_NVN_PASSGPU_SERIAL=1`): the MetalFX block 1.4 to 5 ms, the motion passes 0.3 ms, the frame 8 to 13 ms; translation thread +0.7 ms; energy per frame +15% in town, +7% in the wild. Slow frames at 100% against SMAA, 6 + 6 ABBA: town 1.06% to 0.00% (p 0.002), wild 1.58% to 0.00% (p 0.10); the longest frame of a town run (median) 33.3 to 16.7 ms. Why the slow frames go is not established (the GPU staying at a higher clock is the lead). M6 checkpoint (2026-12-16). See the matched synthetic tests in EC-042.
- **Status:** confirmed
- **Covers:** velocity_entry

### EC-041 Frame generation
- **Layer:** replay layer
- **Engine:** Presents the frames it draws.
- **Ours:** MetalFX's frame interpolator runs between two Final Results, and this frame's interface is blended over at the game's compose draw, so it's never warped. Code: `dm/gfx/nvn/nvn_fg.inc`. Interpolation waits for valid clip distances and resets its history on invalid input.
- **Why:** Render 30, show 60, which pays for rays.
- **Setting:** none (on where the chip has it)
- **Switch:** DM_FG
- **Test:** video_fg_mac, core_motion, t_fgpace, t_framerec, dm/verify/test_motion_scan.py, dm/verify/test_assertlib.py
- **Commit:** ff8b6b8, Mac renderer checkpoint
- **Measured:** About 4.6 ms. Input to picture 96 ms against 73.5 at real 60 (M6, 2026-11-04). M6 checkpoint (2026-12-16). The verifier now catches one-line MetalFX clip and scale diagnostics. Its five tests passed. A recorder regression on the M6 (2026-12-17) previously published two rows for one payload. Indexed writes and delayed publication preserved both payloads in reverse feedback order. A four-second 1440p town capture contained 120 real and 120 generated frames, with consecutive tickets and zero drops. This verifies recording integrity only.
- **Status:** confirmed
- **Covers:** 9a650561e5c40791

### EC-042 Moving things stay solid in generated frames
- **Layer:** replay layer
- **Engine:** Has no frame interpolation.
- **Ours:** What really moves is painted out of the interpolator's input and put back half way along its own motion. Within one camera step plus half a pixel of a border, use current colour to avoid stretching old scenery into view.
- **Why:** The interpolator alone loses thin things against sliding scenery and keeps a pale copy.
- **Setting:** none
- **Switch:** DM_FG_FORE
- **Test:** core_motion, t_motion_history
- **Commit:** ed27fbe, Mac renderer checkpoint
- **Measured:** +0.5 ms GPU at 2560 x 1440 (M6, 2026-11-05). On the open-ground walk the ground sits half way between the two real frames (off by 0.4%) and detail is 0.999 of a real frame's with sharpen 0.2. M6 checkpoint (2026-12-16). The combined matcher and border test for EC-040 and EC-042 went from nine failures to zero in 16 synthetic checks.
- **Status:** confirmed
- **Covers:** none

### EC-043 Skipping FXAA for comparison
- **Layer:** replay layer
- **Engine:** Runs FXAA at its AA mode.
- **Ours:** A test switch redirects FXAA's reader to its input and skips the draw. Off by default.
- **Why:** A/B of what FXAA costs.
- **Setting:** none
- **Switch:** DM_NVN_NOFXAA
- **Test:** none: a test switch, nothing the player reaches.
- **Commit:** 46578a2
- **Measured:** FXAA edge 0.20 ms against SMAA's 0.68 before EC-032 (M6, 2026-10-29).
- **Status:** confirmed
- **Covers:** ebcfcd1fa0a77dbc

### EC-044 Bloom from a quarter size
- **Layer:** replay layer
- **Engine:** Runs its bloom chain from a larger size.
- **Ours:** The cutoff and downsample are redirected to start at a quarter size, when the cutoff's viewport covers its target. A chain left unfinished clears its output to black.
- **Why:** GPU time with no visible loss.
- **Setting:** none
- **Switch:** DM_NVN_BLOOM_Q
- **Test:** t_bloom_lut, full_golden_shots
- **Commit:** 46578a2, 85eda5f
- **Measured:** Measured equal to the game's full chain in the picture (M6, 2026-10-27).
- **Status:** confirmed
- **Covers:** 2938a5b71b8e21b2, 019ce2f82edbda84, cc264583f2000c81, 2e2d6700a2569795

### EC-045 Extrapolated 3D frames (off)
- **Layer:** replay layer
- **Engine:** Draws the whole 3D scene each frame.
- **Ours:** An inherited extrapolation path keeps only skinned units on alternate frames and moves last frame's picture. Off by default: it stuttered in released builds upstream. The ten keys name skinned vertex shaders. Code: `dm/gfx/nvn/nvn_rtex.inc`.
- **Why:** Inherited as a power saver.
- **Setting:** none
- **Switch:** DM_RT_AB, DM_RT_AB_TOGGLE
- **Test:** none: off by default, no player path.
- **Commit:** 46578a2
- **Measured:** none: not used.
- **Status:** confirmed
- **Covers:** 0fa4eb7559f1637a, 1d97d33ab66abcba, 3deaf68fd65b5298, 4dffa355f2fbcdaf, 54c93fa22abff9ee, 64dd7d022f3fae39, 67e2ebc28c830f44, add86ee8e20f89b9, b3ae9be5cc670f35, fbf6dc1873a449e9

### EC-046 Zero-source skip
- **Layer:** replay layer
- **Engine:** Blurs its outline target every frame, empty or not.
- **Ours:** When every texture a proven shader samples is known to be all zero, the draw is skipped and its target counts as zero. The proof is written in the source for each key.
- **Why:** Most frames have no outline.
- **Setting:** none
- **Switch:** DM_NVN_ZSKIP
- **Test:** t_zskip
- **Commit:** 46578a2
- **Measured:** none: inherited; not remeasured here.
- **Status:** confirmed
- **Covers:** 4a819818b8e489c5

### EC-047 Colour table probe
- **Layer:** replay layer
- **Engine:** Computes its colour grading table in a compute pass.
- **Ours:** Notes the table when that dispatch runs, so a probe can copy a few cells at present and log a red line when the picture turns magenta.
- **Why:** A player's video showed that on an A16 phone under heavy load; the cause was never found on our side.
- **Setting:** none
- **Switch:** none
- **Test:** unit_gfx
- **Commit:** 42283dc
- **Measured:** none: diagnostic.
- **Status:** confirmed
- **Covers:** 552f45c348a61b86

### EC-048 Texture re-upload and block-linear layout
- **Layer:** replay layer
- **Engine:** Writes textures into pool memory in Tegra block-linear layout.
- **Ours:** Deswizzled at upload. Write protection detects a later rewrite, and the texture is uploaded again.
- **Why:** Metal textures aren't block-linear.
- **Setting:** none
- **Switch:** DM_TEST_NO_BC
- **Test:** t_deswz_gpu, t_dirty_slots, t_dirty_race
- **Commit:** 46578a2
- **Measured:** none: structural.
- **Status:** confirmed
- **Covers:** none

### EC-049 Tile memory: load, store and pass merging
- **Layer:** replay layer
- **Engine:** Is written for an immediate GPU: attachments stay live across passes.
- **Ours:** Attachments not read later aren't stored, and ones not read first aren't loaded. Neighbouring passes merge when they can read the tile, using "readable tile" fragment shader variants.
- **Why:** On tile-based GPUs, load and store are the expensive part.
- **Setting:** none
- **Switch:** DM_NVN_TBDR, DM_NVN_UNWRITTEN_DC, DM_NVN_XV, DM_NVN_FUSE_CHECK
- **Test:** t_fuse_check, t_reorder_chain, t_defer_chain, t_xv, t_pfv, t_rt_range, test_tbdr_budget
- **Commit:** 46578a2
- **Measured:** none: inherited; not remeasured here.
- **Status:** confirmed
- **Covers:** none

### EC-050 Pipeline warm-up
- **Layer:** replay layer
- **Engine:** Has its shaders ready, as a console driver's are.
- **Ours:** Pipelines are built in the background from a seed manifest and from what this machine used last time, plus a predicted background compile. Pipeline states are cached by state hash.
- **Why:** No hitches at first use of a pipeline.
- **Setting:** none
- **Switch:** DM_PSO_MANIFEST, DM_PSO_USER, DM_PSO_PREDICT, DM_PSO_WARM_WORKERS
- **Test:** core_pso_cli, full_pso_mac, full_pso_ios, t_pso_warm, t_pso_skey
- **Mac entry, 2026-12-17.** The first loading screen waits up to two seconds for foreground pipelines. Remaining work continues on the existing workers. Other platforms retain fifteen seconds. On an M6 with the foreground queue forced to stay pending, the old 15,001 ms wait returned to the menu with a fatal panel and exit code zero. The 2,001 ms trial stayed in game. Three separate cold starts and three warm repeats at 2560 × 1440 passed [the first-minute route](../dm/verify/bench/entry_minute.scn) on the development host. The cold runs still had a 458–493 ms frame near first world rendering. No game pipeline or library creation was counted in those frames.
- **Commit:** 46578a2, c3e2693
- **Measured:** Warm compiles about 2 in 1000 frames (M6, 2026-10-27). The seed's routes since 2026-11-11 include one that casts every skill of the Warlock (`bench/skill_tour.scn`): a skill's effects use pipelines no walk through the areas builds, and that route alone added 117 rows (87 to 116 new ones per picture setting). The same route for the seven other classes added 273 more (17 to about 100 a class), and a second recording of every class 15 more (Paladin and Druid only: a few of their effects vary from run to run); the seed holds 1,145 rows.
- **Status:** confirmed
- **Covers:** none

### EC-051 Timestamps, colour outputs and LOD bias
- **Layer:** replay layer
- **Engine:** Reads GPU timestamps and expects colour outputs and sampler LOD bias to work as on NVN.
- **Ours:** Real timestamps through a counter heap, per-target colour outputs and LOD bias, adapted from nxnative. Each frame's GPU span is one value, so the game sees no real per-scope times (EC-022).
- **Why:** Correctness and measurement.
- **Setting:** none
- **Switch:** DM_NVN_PASSGPU
- **Test:** t_timestamp, t_rt_srgb_view
- **Commit:** bb88916, 6429431, 6886351
- **Measured:** none: correctness.
- **Status:** confirmed
- **Covers:** none

### EC-052 Frame capture and pass records
- **Layer:** replay layer
- **Engine:** Has no such tools.
- **Ours:** Test switches record a frame or per-pass data, and dump the texture arrays.
- **Why:** Measurement and proof.
- **Setting:** none
- **Switch:** DM_NVN_CAPTURE, DM_NVN_PASSDUMP, DM_NVN_PASSGPU, DM_NVN_ARRDUMP, DM_LINK_TRACE
- **Test:** t_capture, test_passgpu_top
- **Commit:** 3458763
- **Measured:** none: tools. Usage in `dm/verify/debugging.md`.
- **Status:** confirmed
- **Covers:** none

### EC-053 Present
- **Layer:** present
- **Engine:** Acquires a texture, waits for vertical sync there, and queues a present.
- **Ours:** The present thread draws the swap texture to a `CAMetalLayer`. With frame generation there's no display link: as in Apple's guide, each image stays on screen at least 90% of a refresh, a frame starts from the last generated image's real time plus two refreshes minus a lead. On an iPhone or iPad presents go on a queue of their own; on Macs they share the game's queue. A second queue hung the Mac's GPU, and the cause was found on 2026-11-11: the present queue waited on the event the game's queue signals, and a queue waiting on another queue's event stalls the GPU there now and then. On a Mac the present thread now does that wait itself whenever presents have their own queue.
- **Why:** A late link callback cost a whole refresh on the Mac; on the phone a late generated frame discarded the real one.
- **Setting:** none
- **Switch:** DM_PRESENT_LINK, DM_PRESENT_QUEUE, DM_PRESENT_EVWAIT, DM_FG_LEAD_MS, DM_PRESENT_HZ
- **Test:** native_2940_mac, t_fgpace, t_pace, t_adaptive_pace, t_link_ticks
- **Commit:** 4eda105, 4d31858
- **Measured:** Mac town: 15 late and 12 discarded to 0 (M6, 2026-11-06). iPhone 17 Pro town: 1.7 to 1.9% late to 0.06 to 0.11%, none discarded (2026-11-06). The Mac's own present queue: native_2940_mac in the background, 5 of 40 runs with a 4 s GPU hang (kernel `AGX: Channel error 2`) against 0 of 40 on the game's queue (M6, 2026-11-08). With the own queue and the queue's event wait 13 of 60 hung; with the present thread's wait 0 of 60, and 0 of 30 more once it was the default (M6, macOS 27.2, 2026-11-11).
- **Status:** confirmed
- **Covers:** none

### EC-054 The button legend keeps to its eight slots
- **Layer:** binary rule
- **Engine:** The controller button legend lays out eight entries and its relayout doesn't check that bound: a ninth entry is read past the eight slots, a crash at main+0x390b44 (seen with the mercenary page and the inventory open).
- **Ours:** Every new entry goes through a capacity gate at the legend's append call (host call 0x8f). At eight entries our own optional hints on the bottom legend make room first, newest first; if the legend is still full, the new entry is skipped. Replacing an existing entry's text never reaches the gate.
- **Why:** Our hints already stayed under eight, but the game's own additions could still push past it while ours were shown. Ported from D2R Mobile.
- **Setting:** none
- **Switch:** none
- **Test:** t_legend
- **Commit:** the commit that adds this row (ported from D2R Mobile)
- **Measured:** none: a bound check.
- **Status:** confirmed
- **Covers:** main+0xaaf368

### EC-055 Pipeline sets skip true repeats
- **Layer:** binary rule
- **Engine:** Before nearly every draw its pipeline-set function (main+0x174cdf8) binds a whole pipeline again with 12 to 14 NVN calls, with no check for a repeat. About four sets in five repeat the pipeline already set: three quarters of the 36,500 NVN calls a frame in the Rogue Encampment.
- **Ours:** A block at the function's entry returns at once when the engine's current pipeline and the host's record of the last pipeline set in full on this recording both equal the new one, the context's two side inputs are unchanged (no sample locations, the same depth-bounds flag) and a host slot says so. A block at its end records the pipeline. The host clears its record whenever anything that can change such state is recorded, when a recording begins and after copied commands. Slot 0 runs the original function every time.
- **Why:** CPU work on the game's own threads; the bind filter (EC-030) could only keep the repeats off the translation thread.
- **Setting:** none
- **Switch:** DM_PIPESET (0 off, 1 on, 2 verify: every set the fast path would skip is compared with what the recording last bound, a difference is a red line)
- **Test:** t_nvn, pipeset_verify, structck
- **Commit:** a09f480
- **Measured:** In-process A/B, M6, 2026-11-09, 20 paired phases each. Off against on, headless camp: process CPU +0.39 ms a frame (+2.6%), main thread +0.12 ms (+3.3%), translation thread +4.7% cycles, energy +5.9%. At Recommended (2560 x 1440, Temporal, Frame Generation): process CPU +0.38 ms (+2.2%), main thread +0.16 ms (+3.9%), energy +7.4% (interval 3 to 12%). NVN calls a frame 23,950 to 12,476 on the walk into the Blood Moor. Verify mode: about 8.3 million sets checked over camp, moor, a fight, a dungeon, panels and a crowd, none differed. No iPhone measurement.
- **Status:** confirmed
- **Covers:** main+0x174cdf8, main+0x174d028, KPIPESET

### EC-056 Interface quads drawn as runs
- **Layer:** replay layer
- **Engine:** Draws its interface one quad at a time: a new 80-byte vertex range, the same samplers and textures bound again, a 4-vertex strip. With the automap open that is about 790 draws a frame, of which about 140 change anything but the vertex range.
- **Ours:** From such a draw the replay looks ahead; while the next commands change nothing else, it copies the quads' vertices back to back and draws them as one indexed strip with a restart index after each quad. A run never starts on the draw that opens a pass and ends at any command the look-ahead does not list. Untextured quads stay single while the interface occupies only part of the target.
- **Why:** CPU work on the translation thread; the picture is the same.
- **Setting:** none
- **Switch:** DM_NVN_QUADRUN (0 off, 1 on, 2 verify: every merged quad is checked against its run when its own command comes up, a difference is a red line)
- **Test:** t_quadrun, quadrun_verify
- **Commit:** b17d8ac
- **Measured:** In-process A/B, M6, headless, camp with the automap open, 10 pairs, 2026-11-10: 641 quads a frame merged into 37 runs, 3.0 million fewer instructions a frame on the translation thread (2.8 to 3.2), about 12%. A captured frame replays to the same digest off, on and checked. No iPhone measurement.
- **Status:** confirmed
- **Covers:** none

### EC-057 Effect draws wait for their pipeline
- **Layer:** replay layer
- **Engine:** Has every pipeline ready, as a console driver has.
- **Ours:** A pipeline met for the first time is normally compiled on the translation thread while the frame waits. When the draw is an overlay (it blends onto every colour output it writes, is depth-tested with a test that can fail, writes no depth or stencil, its pass has a depth plane and its fragment is not a specialised one), the pipeline is built off the frame instead and the draw is left out until it lands, a frame or two later. Everything else is compiled in the frame as before. A build that fails off the frame is compiled in the frame from then on.
- **Why:** A new effect's pipeline stalled a frame for 48 to 123 ms; a missing effect for a frame or two is the smaller fault.
- **Setting:** none
- **Switch:** DM_PSO_ASYNC (0 compiles every miss in the frame), DM_PSO_ASYNC_TEST_MS
- **Test:** t_pso_pend, pso_wait
- **Commit:** a72687d
- **Measured:** M6, headless, the 43-area tour with the system's Metal cache moved away and the warm-up list from before the tours, 2026-11-10: with compiles in the frame three frames stalled 48, 55 and 72 ms; with the wait the longest frame with a new pipeline took 7.4 ms, seven pipelines were built off the frame and 12 draws in all were left out. No iPhone measurement.
- **Status:** confirmed
- **Covers:** none

### EC-058 Shortcuts on the translation thread
- **Layer:** replay layer
- **Engine:** Hands each call to its driver; none of this exists there.
- **Ours:** Seven shortcuts in the replay, none of which changes what is sent to the GPU. Hot lookups return unowned pointers, so nothing is retained and released per draw. Each thread remembers the last four memory pools it found, by the pool table's generation. The 2,560-byte driver-segment block of a stage is used again while the tables it copies have not changed. An argument-table write that repeats what the table holds is skipped. The scan that indexes each submission before it is replayed takes a draw's reads from a list of slots kept per shader, and does not apply a texture bind that repeats the last one for its stage. Opening a pass fetches each attachment descriptor once instead of some sixty times. A fragment shader's part in the frame (the bloom chain's steps, the upscale, the compose) is worked out from its key once per shader, where every draw compared key strings; a draw with no part in the bloom chain skips the chain's bookkeeping unless a chain is in progress.
- **Why:** CPU work on the translation thread.
- **Setting:** none
- **Switch:** DM_NVN_POOLFAST, DM_NVN_DRVCACHE, DM_NVN_SDXFAST, DM_NVN_FSROLE (each: 0 off, 1 on, 2 verify), DM_NVN_ATDEDUP
- **Test:** t_replay_cuts, quadrun_verify
- **Commit:** b17d8ac, a0158b7, bc19855
- **Measured:** M6, headless camp, 2026-11-10. Unowned lookups: 13,680 to 12,340 instructions per draw, the Objective-C runtime's share of the thread 11.4% to 1.7%. The other three together: 19.06 to 16.97 million instructions a frame (11% fewer); remembered pools alone 2.2 million (in-process A/B, 10 pairs), reused blocks 0.3 million. The faster scan: 0.36 million fewer (0.20 to 0.53, 10 pairs), compared with the reference scan over 9,605 submissions of the 43-area tour with no difference. With EC-056, the camp with the automap open went from 27.2 to 19.65 million instructions a frame. A captured frame replays to the same digest with each on and off. No iPhone measurement. Descriptors fetched once: 18.43 to 18.31 million instructions a frame; shader roles: 18.31 to 18.21, with 2.7 million answers compared with the string compares in verify mode and none different (2026-11-11, host at -O2; the count repeats within 0.02 million between runs).
- **Status:** confirmed
- **Covers:** none

### EC-059 A GPU that stops taking work

- **Mac scene diagnostics, 2026-12-17.** Publish the completed main fence atomically. Keep the mutex for condition waits. `DM_SCENE_TRACE=1` records allocator reuse and submission feedback and adds a mesh timestamp after the mesh builds. The existing `rt_build` follows the scene build. An unfinished timestamp alone does not establish a cause. See [scene checks](../dm/verify/debugging.md#scene-change-checks) and `t_gpu_lost`.
- **Windowed shader validation.** On macOS 27.3 the GPU validation layer crashed applying residency sets in the present thread on both the earlier and diagnostic hosts. With `MTL_SHADER_VALIDATION=1` the Mac host serializes its three Metal 4 submit paths and defers shared residency edits until the current queue commit returns. The residency mutex remains available to callbacks. The windowed route then passed with and without tracing on the M6. This workaround applies only to validation. It leaves the cause of the player-reported graphics error open.
- **Layer:** host take-over
- **Engine:** Waits on the GPU without a limit.
- **Ours:** A watchdog: with work waiting and no main submission finished for 10 s, the GPU is taken as lost. Nothing more is sent to it, every wait on it returns, and the front end saves and quits; the next launch tells the player. A hang recorder keeps two timestamps per pass, one the command buffer writes before each pass (in only once all earlier work is complete, so the record can say exactly which pass the GPU is on), marks around MetalFX and frame generation and a log of the last queue operations, and prints them 2 s into such a stall and again when the GPU is taken as lost.
- **Why:** The Mac's GPU driver has hung for about 4 s, and once for good with the display off; the game then waited for ever and could not save. The cause is not known (`dm/verify/debugging.md` "The GPU hangs for 4 s").
- **Setting:** none
- **Switch:** DM_GPU_LOST_S (0 turns the watchdog off), DM_HANGREC, DM_HANGREC_PRE, DM_HANGREC_ALL, DM_HANGREC_EARLY_S, DM_HANGREC_SLOW_MS, DM_SCENE_TRACE
- **Test:** gpu_lost, t_gpu_lost, t_hangrec, scene_change
- **Commit:** da472b3, 6f7cddd, 0a944cf, 28f0979
- **Measured:** The recorder on against off, town_loop on the Mac App at Recommended, 6 + 6 ABBA: no measurable difference, every p at least 0.23 (M6, 2026-11-09). The watchdog has never fired on a real hang; its test stalls the GPU on purpose.
- **Status:** confirmed
- **Covers:** none

### EC-060 Display and thermal budgets for temporal lighting

- **Layer:** replay layer
- **Engine:** The original scene supplies depth, camera transforms, surfaces and light lists. Display pacing and Apple hardware capabilities are host concerns.
- **Ours:** Validate reflection hits against current depth in the current camera and sample the previous colour target in its own camera. Reject discontinuous history, fade boundary hits and check the allocated mask capacity. Full on Mac uses two occlusion rays with stronger contact shadows and reflections. Mobile Light limits animated occluders to the centre. MetalFX validates both content axes against device limits and restarts temporal history after fallback. The initial picture accounts for viewport, cadence, GPU, cooling and memory. The mobile thermal controller limits live cost without changing saved settings.
- **Why:** Reduce edge artefacts, bound writes to the lighting buffer and leave room for dense scenes at a 30 to 60 fps target.
- **Setting:** Recommended, 3D Resolution, Picture Size, Frame Drops, Ray Tracing
- **Switch:** DM_RT, DM_RT_AO, DM_RT_AO_CHARS, DM_RT_AO_R, DM_RT_AO_P, DM_RT_REFL_K, DM_THERMAL_NOFALLBACK
- **Test:** t_picrec, t_picios, t_video_phone, t_screen_mac, graphics_stress, dm/tools/test_graphics_stress.py, mac_firstboot_mini_4k
- **Commit:** the commit that adds this row
- **Measured:** On 19 December 2026 the M6 Mac mini drew 2176 × 1224 into 2560 × 1440 with Full lighting. Matched classic and traced runs reported zero Metal API validation messages. Two movement samples covered 240 frames with no white-patch candidates outside the HUD. On the iPhone 17 Pro an earlier full-size 67% RT trial reached serious thermal pressure after about 12½ minutes. See [the roadmap](ROADMAP.md#current-work) for sustained results and limits. Other hardware profiles are estimates.
- **Status:** confirmed
- **Covers:** none

## Metal 4

The port runs only on Metal 4 (macOS and iOS 27 and later, decided 2026-10-27). The encoder macros at the top of `nvn_mtl.m` name the Metal 4 types.

- **Queues and allocators:** one `MTL4CommandQueue` for replay; presents go on a second one on iPhone and iPad and share the replay's on Macs. On a Mac a queue never waits on another queue's event: that hung the GPU (EC-053). There are `MTL4CommandAllocator`s per frame in flight. Fences come from an `MTLSharedEvent`, so a game `Sync` only clears after the GPU has really finished.
- **Argument tables:** vertex, fragment and compute each have an `MTL4ArgumentTable`, filled from each shader's reflection. Encodes came to about one per draw (M6, 2026-11-07). Since 2026-11-10 a table write that repeats what the table already holds is skipped and the encode's lookups are cheaper (EC-058); encodes per draw have not been counted again.
- **Residency:** one residency set per device, holding every pool buffer and texture, attached to the queues. A new pool is committed on the spot, before any command buffer that can reach it. A commit costs about 5 µs per allocation added and 4 µs per one removed: 0.9 ms in the median frame of an area change, 0.13 ms a frame over a tour of 43 areas (M6, 2026-11-10; `@res_commit_ms`, `@res_changes`, `@res_adds` in the frame table).
- **Barriers:** explicit, at two levels (EC-031). The game's own deferred barriers come through as at most one per draw, dispatch or pass.
- **Tile work:** load, store and pass merging (EC-049). There are no heaps, memoryless targets, indirect command buffers, mesh or tile shaders.
- **Pipelines:** still built through the device path, warmed in the background (EC-050); an effect's missing pipeline is built off the frame while its draws wait (EC-057). `MTL4Compiler` is used only for MetalFX.
- **MetalFX:** the spatial and temporal scalers and the frame interpolator, using the 27 systems' matrices, which suit the orthographic world camera (EC-039 to EC-042).
- Metal 4 builds the ray tracing acceleration structures on supported Macs and mobile devices. Compute kernels trace the rays and fragment shaders sample the lighting masks (EC-034 to EC-038 and EC-060).
- **Timing:** `MTL4CounterHeap` for per-pass timestamps. Whole-frame GPU time can't rank costs on a fast Mac, so compare pass sums, energy and slow frames.

## Tried and rejected

Ideas that broke the picture or the game, or measured nothing at all. Listed so they aren't tried again without new evidence. All on an M6 unless noted.

| Idea | Result | Date |
|---|---|---|
| Refit acceleration structures instead of rebuilding | Nothing measurable, ABBA 4 + 4; removed | 2026-11-07 |
| 16 x 16 threadgroups for the ray kernels | Nothing measurable; removed | 2026-11-07 |
| Fast-intersection structure usage | Nothing measurable; removed | 2026-11-07 |
| Rays replace the raster shadow map | Dropped on the look at the player's decision; about 0.8 ms in town | 2026-11-07 |
| The engine's dynamic resolution on real GPU times | Reverted experiment; real per-scope times are still missing (EC-022) | 2026-11-07 |
| Zeroed top levels in the material arrays | Stamps and terrain decals vanish entirely | 2026-11-07 |
| Filter repeated stencil masks and polygon offsets at record time | 5,900 fewer records a frame, translation thread -4.8% cycles; made moot by EC-055, which skips the sets that sent them | 2026-11-09 |
| Write-prefetch or zero whole cache lines ahead of the record pointer | Neither moved main-thread or process CPU, in-process A/B, 20 pairs each; removed | 2026-11-09 |
| 512 px material arrays at Environment Detail High | Stamps and terrain decals shrink to a corner with the Switch's 128 px assets: the Outer Cloister's lawn became a stone court (EC-020) | 2026-11-07 |
| Game quality level 2 and above | Level 2 mirrors characters on the ground; levels 3 and 4 crash | 2026-10-27 |
| Temporal SMAA | Needs a velocity target the Switch build doesn't create; crashes | 2026-10-27 |
| Reflections field at `renderer+0x6634` | Everything turns into a mirror: nothing writes the target it reads | 2026-11-05 |
| Bloom mode 2 | Misfires our quarter-size bloom | 2026-11-05 |
| Game sharpening over MetalFX | Over-sharpens | 2026-10-27 |
| Negative mip bias under the temporal scaler | Nothing measurable | 2026-11-04 |
| Asking for residency right after the residency set's commit (`requestResidency`) | Over the 43-area tour at Recommended the commits took the same time (1.19 against 1.22 s in all) and the frames after an area change no less GPU time; removed | 2026-11-10 |
| Folding a clear-only pass into the next pass's load | The clear-only passes store 57 MB a frame but take under 0.012 ms each, and the one pass that loads what such a pass stored takes 0.014 ms in all: about 0.01 ms to gain on an M6; not built. A phone may differ | 2026-11-10 |
| Thread quality of service by role | No energy change on the Mac | 2026-10-27 |

## Measured small, open again

These were closed because the gain was small. Since 2026-11-10 the rule is that small gains count: a change that keeps gameplay and the picture as they are lands when it measures a real gain, however small, and "within noise" means measure it better (instructions on the thread, or an in-process A/B), not drop it. Taken up again so far: the record-time filter for buffer and sampler binds (built, EC-030); the host at -O2 (adopted 2026-11-11: measured in instructions and cycles this time, eight ABBA pairs on a camp hold: the process runs 2.4% fewer instructions and about 2% fewer cycles, the translation thread 4.9% fewer instructions; -O3 adds half a percent only). The four GPU-side rows below were measured again on 2026-11-11 at this Mac's Recommended picture with rays: each ceiling is still under 1% of the GPU frame, which at 30 drawn frames a second has 11 ms to spare, and each has a cost that is not small; they stay open, not built.

| Idea | What it measured | What building it would cost | Date |
|---|---|---|---|
| Compose into the drawable | The present costs 0.13 to 0.16 ms (2026-11-07). The ceiling is that copy | The last pass, or frame generation's output, would write into a drawable taken before the GPU work it waits for: a drawable held longer, in the part of the present path the GPU hangs were found in | 2026-11-11 |
| Small pass skips | At Recommended with rays (21.7 ms frame, camp): the 48 smallest passes take 1.6 ms together, none above 0.15 ms; the pyramid levels the transparency resolve reads take about 0.1 ms in all | Proof, every frame, that a pass's output is not read; a wrong skip is a wrong picture | 2026-11-11 |
| Forward pass switch specialisation | At most -0.06 ms: the work sits in real branches (2026-10-29). The pass is 2.0 ms of 21.7 today | A pipeline variant per switch set: more rows to warm up and more first-use compiles | 2026-11-11 |
| Pass overlap beyond the barrier levels | Upper bound -0.1 ms (2026-10-27). Passes overlap by 15.6% today at barrier level 1 | Fewer barriers between passes that share targets, in the code the pass marks and the hang record rely on | 2026-11-11 |
| A newer or system Opus decoder in place of the SDK's software one | Never built. Sampled in a fight (2 ms sampler, 58 s): the mixer and stream threads use 5.7% of one core, 3.8% of it inside the SDK's decoder, which is native ARM code already; the bound for a replacement is a fraction of that | A second decoder to carry, and its sound would have to match | 2026-11-11 |

## Mac update verification for 3.4.95035-r55

This private development revision targets update 1.0.35.0. The reference workspace remains intact. The host runs the supplied game code with the current patch and the Reign of the Warlock content. Product identifiers, saves and screenshots for tests stay in this version's workspace. No player saves have been imported.

### Renderer layout and startup

Confirmed on the Mac host on December 14, 2026. The new main program moved independently from the unchanged SDK. Applying main-module address changes to the SDK caused a startup failure. The SDK's three allocator references are bound to its own image again. The three product variants passed fresh instruction comparison for all three modules.

Moving code addresses alone left the 3D scene black despite normal game state. The renderer's 213-byte configuration moved 24 bytes and the paired dimensions moved 32 bytes. The old sharpening write landed on the gamma value. The shared layout in `dm/host/dm_renderer_layout.h` keeps those fields separate. The host tests exercise the layout, including the gamma sentinel. No user setting is disabled.

The 75% rendering test observed gamma 2.4, sharpening 0.22 and the expected upscale path. A full-screen 2560 by 1440 run checked both the game surface and the presented image and reported no Metal API validation messages. The reference scene passed the new visibility check, and the original black captures failed it. The Mac character screen uses the same check. Use it on lit, settled scenes.

### Gameplay evidence

The isolated manual run opened the waypoint, map, NPC dialogue and all three class skill pages, crossed into the Blood Moor, used the Warlock skill, saved outdoors and while paused, returned to selection and reloaded. The save and commit routines matched the independent hook checks. See `re/log/recovery` and `re/live/runs/20261214_204340_mac_fixed` in the versioned workspace. These observations cover a development build on one Mac. They do not certify release packaging, every act, controller type, display or device.

### Mac keyboard pages and controller handoff

On December 15 the direct skill and character shortcuts displayed the nearby NPC name over the page. Closing the target display also removed its health information. Changing the page's draw priority alone did not resolve the name. A separate frame on its own could strand a blank panel on close or input handoff. These experiments were discarded.

The 1.0.35.0 shortcut path now uses the game's inventory binding to create the menu group. It selects the requested page via the same method as the mouse in that poll. It looks up the live panel ID across the group's slots including hidden tabs, and checks the handler, count and current page before switching. An existing group changes pages directly. Dialogs, held items, pending transactions, target selection and other bindings retain their original handling. The host writes no widget flags.

The menu_tabs01 observations, group01 handoff and menutest01 run in re/live/qa confirm that the keyboard pages, pointer selection and controller Back use the same group. The automated route checks event coverage, state and visible frames. Review the shots for overlap and the highlighted tab. The first isolated run passed 61 steps and 15 checks, with 42 passing UI assertions in t_ui_taps plus the keyboard test. Use the checkout command dm/verify/dev.sh mac-menus to repeat this check.

### Mac first launch and the controls guide

On December 19, 2026, the v2.2.0 launcher opened a black fullscreen window on the M6 Mac mini. Two samples of the stalled process showed the main thread waiting in the controls alert before it created the game thread. Marking the guide as seen let the same install reach character selection. The Mac host now presents the guide only from Help, attached to the game window. This changes no game code or save format.

The first-launch scenario starts with an empty save, checks fullscreen and verifies the captured image. A matching development build reached the character screen at 2560 × 1440 without input. The upgrade rehearsal also runs this check using the installed resource paths, since passing a test resource path used to skip the alert.
