# Benchmarks

A benchmark route is a [scenario](../scenarios/README.md) with `mark <segment>` steps. `dm/tools/bench.py` runs it several times and reads two per-frame records:
- `DM_FRAMES`: the present interval of every frame, on the event clock;
- `DM_NVN_TSV` (timing rows only): frame, NVN, GPU and frame-thread CPU time per frame, keyed by the frame number that each `mark` event also carries.

The results are statistics per segment.

```bash
python3 dm/tools/bench.py run dm/verify/bench/town_loop.scn --reps 3                 # bench.json in $DM_ROOT/run/bench/; this Mac's Recommended in full screen
python3 dm/tools/bench.py ab dm/verify/bench/town_loop.scn --reps 6 \
    --a-env DM_3D_SCALE=1.0 --b-env DM_3D_SCALE=0.5 --metric gpu_ms.p50             # or --a-host / --b-host: two dmhost builds
python3 dm/tools/bench.py show bench.json
```

## Evidence checks

Run `dm/verify/dev.sh bench` to test the analysis and parse every route without game files. For timings, use a route with distinct named marks followed by `mark end`. The two survey tours have no timed segments. Choose the primary metric in advance, match the picture, resolution, save, build options and backend, and leave the machine idle. Start with an A/A control and then six repetitions per side. Keep captures, validation, audio dumps and profiling separate from timed runs.

Read the last RESULT and the JSON file together. A real failure exits 1, invalid arguments exit 2 and unjudged results exit 3. A run needs measurements in every requested segment of each accepted repetition. A/B and regression tests require at least two runs per side and a finite value for each selected metric in every accepted run of each segment. Missing comparisons still count toward the planned Holm family. Profiling needs samples attributed to each segment. Headroom requires all requested segments at each load and a valid fit. Disturbed or incomplete comparisons stay out of the ledger. Check per-run thermal and focus records, including those in regress.json. The cooldown is bounded, so inspect warnings even after a successful run. An inconclusive difference cannot establish equivalence.

### Interpreting variation

For A/B and regression measurements, inspect `run_spread` in the JSON or use `bench.py show <file>`. The report lists each side's lowest and highest per-run median for CPU time, process CPU time, process energy (`proc_mj` in mJ per frame), GPU time and draw count. It also reports presented frame counts. The JSON identifies the corresponding one-based slots. A segment requires active foreground evidence and presented frames for every accepted slot. Missing counters stay absent.

For complete ABBA groups, `mean_ab` and `mean_ba` both express B minus A. One averages adjacent pairs with A first and the other uses pairs with B first. Large swings between orders warrant checking for workload or clock changes. Process energy is a system estimate. These descriptive figures retain every sample and leave the primary test and Holm correction unchanged. A same-source comparison can reveal noise before evaluating a patch.

## Picture

The meaning of `--picture rec` depends on the backend. Always compare the same backend, output size and graphics configuration. The sets live in `dm/tools/picture.py`.

- On `mac-app` the test app computes the current hardware and display recommendation on first boot and starts full screen.
- On `cli` the same flag selects the historical 2560 × 1440 reference with a fixed 100% world setting (`DM_3D_SCALE_DYN=0`), temporal upscaling, frame generation, 16x filtering, accurate colour and Ultra shadows. Fixed fixtures stay comparable across changes to Recommended.
- `rec75` and `phone` pin older reference images. The phone fixture renders on the Mac at 2622 × 1206 with a 50% world setting. Test current mobile settings on the physical device.
- `--picture orig` keeps the host's defaults in a window.
- `--env`, `--a-env` and `--b-env` win over the picture; a run that sets `DM_TEST_WINSIZE` or `DM_TEST_FULLSCREEN_AT` itself gets no full-screen switch.

`{dir}` in an env value becomes the run's own folder, e.g. `DM_NVN_PASSGPU={dir}/passgpu.tsv`: one file per run and variant, beside its `host.log` and `nvn.tsv`.

The picture is recorded in `bench.json`, `ab.json`, `regress.json` and the ledger's route column (`town_loop@rec`). Results from before this default (the original look in a window: the command-line host drew its picture at 1170 × 658 points inside a 1280 × 658 point window) are not comparable with it.

## What is measured

| Series | Source | Notes |
|---|---|---|
| `present.*` (`fps`, `mean_ms`, `p95_ms`, `p99_ms`, `slow_share` = share a refresh late: above 20.8 ms, or 41.6 ms in a run whose frames take two refreshes, `dropped`) | `DM_FRAMES` (`dm_perf_present`, same source as `perf.txt`) | Pinned by vsync on a fast Mac (16.67 ms), so it shows hitches rather than headroom. |
| `cpu_ms.*` | frame-thread CPU time | Not quantized by the refresh rate. |
| `nvn_ms.*` | time inside NVN calls (translation layer) | Default A/B metric (`nvn_ms.p50`). |
| `gpu_ms.*` | GPU time per frame (read 8 frames late) | |
| `frame_ms.*`, `wait_ms.*` | game frame interval, image-acquire wait | |

Each series has `mean`, `p50`, `p95` and `p99`. `bench.json` keeps every run, plus the median over runs per segment and metric (`summary`).

Each result records the Git revision and tree state when available, the machine model, OS, CPU and Game Mode status. Every run checks `pmset -g therm` before and after execution. Apple's explicit no-warning messages count as a valid reading. An unreported CPU speed limit remains null. A failed or unreadable query makes the run unavailable. The runner waits up to `--cool` seconds for known thermal warnings or throttling to clear before launch. A hot reading after the run triggers an in-place retry subject to `--redo`. Only undisturbed runs with nominal readings contribute to a comparison or boot history. `DM_STATEREP=1` is set, so the system's Metal performance recording can be split by game state (`metalperftrace overview --aggregate --domain GameState`).

### Town and field presentation intervals

Use [session_pacing.scn](session_pacing.scn) for a short walk from the camp through the south gate. On the active Mac profile, substitute the verified disposable Warlock fixture in a private copy. Keep the game update, seed, layout, audio setting, picture and display fixed. Record the internal resolution, swap size, actual window size and refresh rate separately.

For the untraced comparison, select `present.p95_ms` before starting, run the same host on both sides as a control, then compare the two hosts. Use `bench.py ab` with `--reps 6 --backend cli --picture rec --metric present.p95_ms --keep` and the explicit A and B hosts. Check both segments, focus, thermal state, dropped and long frames, and the confidence intervals. Use Holm's correction across the two primary comparisons. With frame generation on, this series measures real frames. A stable p95 can hide isolated stalls.

For a separate diagnostic run, pass `--front --redo 0 --env 'DM_LINK_TRACE={run}/pace'` to the scenario runner with the same fixture and picture. Keep the final 3.5 seconds after the end marker so the trace writer can flush complete rows. Use the actual refresh rate for the display.

```sh
python3 dm/tools/shown.py "$run/pace.shown" --hz 60
```

The checker restores ticket order and expects a generated frame followed by a real frame for every source frame from the town marker up to the end marker. Only actual positive presentation times count toward FPS. Zero means a discard. Both frames must reach the screen to count toward `displayed_pairs`. A gap over 1.5 refreshes is late. The whole walk includes the gap at the field marker.

A missing pair of records, repeated ticket, non-increasing display time, disturbed run or missing marker makes the trace unjudged. Each segment needs at least one fully displayed pair to measure interpolation. Inspect discards and the longest gaps even if the trace is complete. Never use this traced run in the untraced comparison.

### Crowds, lighting and sustained play

[graphics_stress.scn](graphics_stress.scn) starts with an isolated Warlock save, a fixed seed, first-boot graphics and real audio. The Den of Evil stresses indoor shadows. The Chaos Sanctuary combines fire, local lights and a dense group of enemies. The Throne of Destruction adds a different mix of geometry and characters. The QA character survives incoming attacks so the same short movement can repeat. Never use this fixture in a player's game.

Use the versioned 1.0.35.0 checkout, its Python environment and an existing private QA build. Check storage on the output volume. Bring the game to the foreground and leave it there. Run one platform at a time. Keep screen capture, interactive input, Metal validation, profiling and other benchmarks out of the timed session.

```sh
dm/verify/bench/graphics_stress.sh mac-app
dm/verify/bench/graphics_stress.sh mac-app 40
dm/verify/bench/graphics_stress.sh mac-app 1 3840x2160
```

For a Mac mini or an external display, the optional size changes both the backing pixels used by Recommended and the size of the Metal drawable. Try 1920x1080, 2560x1440, 3440x1440, 3840x2160 and 5120x2880. Check `graphics.display_override_px` for the two matching measurements. The physical display and refresh rate stay unchanged. Report these as simulated display modes on the actual GPU.

For a physical phone use a dedicated development bundle with cloud and app groups disabled. Confirm the user authorized the test, the test container has its own fixtures and the device is unlocked on USB. Set `DM_LOCAL_ENV` to the private QA profile with `DM_BUNDLE_ID`, `DM_DEVICE` and `DM_IOS_UDID`. Pass the expected QA bundle identifier separately. The launcher checks the match, takes the device lock, replaces any existing process of that QA bundle to pick up test controls, then copies the two measurement files from its container. The script never signs, installs or uninstalls an app.

```sh
dm/verify/bench/graphics_stress.sh device 1 "$QA_BUNDLE_ID"
dm/verify/bench/graphics_stress.sh device 40 "$QA_BUNDLE_ID"
```

One round measures roughly 46 seconds across three areas. Forty rounds give about half an hour of gameplay. The runner checks area, life, pause state, monster records, lights and dropped events at each boundary. Monster records include NPCs and enemies outside the camera. Travel and spawning stay in the traces and outside the steady intervals. The device guard checks thermal readings before each short step. Serious or critical pressure, lost foreground or stale readings invalidate the run. Let the phone cool before retrying. Record power source, case, ambient conditions and whether iOS granted the sustained performance profile. iOS reports pressure levels without a temperature reading.

During a phone session, `python3 dm/tools/graphics_stress.py thermal "$run"` reads the local log without interacting with the device. The snapshot includes the peak pressure, the first Fair sample, the number of Fair samples, the brightness range and power conditions. It remains unjudged even after a session stops. Compare runs at similar brightness and power. A missing reading, a brightness change above 2.5 percentage points, Low Power Mode or an unknown or changing battery state flags the completed run for review. Check `battery_states` for a transition between full and unplugged. Both states have zero charging samples.

The continuous totals for each area include the interval between rounds. Use them for frame counts, long gaps and full-area cadence. The individual windows reveal short bursts and drift within the same scene. Real and generated frames count only after a display callback. Compare how many were discarded separately.

Read `stress.json` under the printed private run folder. To rescore the same data, run `python3 dm/tools/graphics_stress.py report "$run"`. The default target is 30 rendered and 60 displayed frames per second. For a display with a different actual presentation cadence, record it and pass `--hz` explicitly. Keep those results separate. The report includes first and last windows per scene, actual MetalFX dimensions, jitter evidence, lighting tiers, power state where available and any instrumented load. A generated frame counts only when the presentation callback confirms it appeared. No completed trace means no performance verdict.

The report exits 0 within budget, 1 for review, 2 for a command-line error and 3 for unjudged evidence. A window needs both rates within 1.5% of target or faster, no discarded frames, at most 0.5% late intervals and a 99th percentile interval no greater than 1.5 refreshes. A zero draw count or GPU p95 beyond 85% of the real frame budget also calls for review. Dynamic GPU clocks can lengthen GPU time even when cadence holds. Use the [headroom controls](#real-headroom) separately. Keep experiments with overrides or added load separate from default runs. Repeat short runs and compare cold and warm sessions before recommending a setting.

### First scene change

During a loading screen the renderer can temporarily turn off frame generation and continue presenting ordinary frames. The cumulative `fg_shown` counter only samples while frame generation is active. It can include that entire period in a single interval.

For [scene_change.scn](../scenarios/scene_change.scn), use the same foreground trace option and run `python3 dm/tools/shown.py "$run/pace.shown" --first-jump --hz 60`. This measures the interval from `town` up to `visit_01_83`. The trace must include the neighboring frames and consecutive tickets. Each source frame must have one real presentation attempt, optionally preceded by an interpolated one. `unpaired_real` counts attempts without interpolation. Check discards and gaps between actual presentations separately. Presentation times alone cannot tell whether the scene content changed.

## In front, disturbed reps redone

Benchmarks always run in front (`DM_TEST_BGRUN=0`, unlike every other windowed test run): real activation, real full screen (the Space switch included), real presented times. Projected presented times of background runs would read optimistic intervals, and Game Mode applies only to the Mac App in real full screen. `environment` records `bgrun=0`; each rep records `window` (its last `window` event and whether the game really had the front) and `attempts`.

A rep the desk disturbed (the scenario runner's detector: another app took the front, a Space switch, display sleep, the session going inactive, an unrequested resign or occlusion, the game never in front; [scenarios/README.md](../scenarios/README.md)) is redone in its own slot after cooling, so the ABBA order holds; the disturbed attempt's folder is kept as `<rep>.disturbedK` and boot stages are recorded only for accepted reps. After `--redo N` redos (default 2) the benchmark is reported `⚪ BENCH <route> not judged: k of n runs disturbed (…)` with exit code 3 (`not judged` is never a regression or a speed-up; a real failure still makes it RED). Partial covers (notification banners, floating panels) are not detected.

## A/B

`ab` runs the variants interleaved as ABBA (so slow thermal or clock drift affects both alike), `--reps` runs each. For every segment it compares the chosen metric's per-run values:
- **Mann-Whitney U**: two-sided, exact by permutation when there are at most 20000 arrangements, otherwise the normal approximation with tie correction.
- **Bootstrap**: a 95% interval of the B − A difference in medians, with a fixed seed.

A difference is reported only when the interval lies entirely on one side of 0 and p < 0.05. With 4 runs per variant the smallest possible p is 2/70 ≈ 0.029, so use at least 4 and preferably 6. Each complete A/B comparison is appended to `$DM_ROOT/run/bench/ledger.tsv`.

Checked on this tree (Apple M6, macOS 27):
- **A/A run** (two identical variants): "no difference", town −0.004 ms [−0.032, +0.056], p = 1.0.
- **Half 3D resolution** (`DM_3D_SCALE` 1.0 vs 0.5): "B faster", GPU p50 6.28 → 3.79 ms [−2.51, −2.46], p = 0.029.

## Profiling a run

| Tool | Command | What you get |
|---|---|---|
| Signposts | `xcrun xctrace record --template Logging --attach <pid> --time-limit 10s` | `XTRACE_*` intervals (subsystem `org.d2rmobile`, Points of Interest): the translation thread's `dm-x-submit`, `dm-x-present`, `dm-x-frame`, `dm-x-wait-sub`, `dm-game-syncwait`, plus `dm-count` values. Off the timeline they cost one check. |
| Live Metal stats | `python3 dm/tools/gpucap.py listen --pid <pid> --seconds 10`, or `bench.py run … --mpt` | `metalperftrace listen`: on-glass frame interval, present lateness and skipped frames per second. |
| Always-on Metal record | `metalperftrace collect --last 10m <dir>` then `metalperftrace overview --aggregate --domain GameState <trace>` | The system's own record, split by `game_state` when the run had `DM_STATEREP=1`. |
| GPU capture | `python3 dm/tools/gpucap.py capture --pid <pid>` (or the scenario step `gpu_capture`) | One frame at the layer boundary, about 4 GB; the process must start with `MTL_CAPTURE_ENABLED=1`. `gpucap.py summary <trace>` lists command buffers, encoders, draws and dispatches (`gpudebug --json`). Capturing pauses presentation for a few seconds, so the host logs a red "display link silent" line (code `e6db5cb6`). |
| Reasons | `python3 dm/tools/bench.py profile <route> [--ms 4] [--env K=V]` | One run with every thread of the process sampled, the host's as well as the game's (`DM_SAMPLER`, `dm/host/dm_sampler.c`), read by `dm/tools/bench_why.py`: per segment, what each stage takes of the frame; why each late frame was late, grouped by cause with the time lost; CPU per thread role from the system's clock; hot functions in ms per drawn frame with their sampling range, self and inclusive, and a roll-up by subsystem. `bench_why.py <run> --vs <run>` compares two runs. Writes `why.json` and `stacks.folded`. Names come from the private engine analysis, so the output stays on this machine. |
| Metal HUD | `python3 dm/tools/gpucap.py hud --pid <pid> on|off` | The system performance overlay, switched on a running process (`metalperftrace setup`). |

## Real headroom

The GPU lowers its clock until its work fills the frame, so `gpu_ms` says nothing about what's free. `python3 dm/tools/bench.py headroom <route> [--picture rec] [--steps n,n,…] [--env K=V]` adds known GPU work instead (`DM_TEST_LOAD=gpu:<n>`, `dm/gfx/nvn/nvn_testload.inc`), one run per load. Once the clock is at full, `gpu_ms` rises in step with the load, so a line through the two heaviest steps gives what a step costs, and where it meets no load is the frame's own work at full clock. The rest of the period is free. A step counts as clean with at most 1% of its frames a refresh late or not shown; a frame rate that has fallen to the next even rate counts as missed. Use strictly increasing, nonnegative integer loads. Each segment needs valid GPU, presentation, slow-frame and drop measurements at every step. The report preserves partial rows and withholds the fit for an incomplete sweep. A watchdog failure at a heavy load ends the sweep.

Measured on an M6 (12-core GPU), 2560 x 1440, `town_loop`, town segment, one run per load, in ms:

| Picture | Frame's time | Own work at full clock | Free |
|---|---|---|---|
| Conventional (`conv`), real 60 | 16.7 | 4.5 | 12.2 |
| Temporal 100%, real 60 (`rect`) | 16.7 | 7.3 | 9.4 |
| Temporal 75%, real 60 | 16.7 | 5.5 | 11.2 |
| Frame generation + Temporal 100% (`rec`) | 33.3 | 11.9 | 21.5 |
| Frame generation + Temporal 85% | 33.3 | 10.7 | 22.7 |
| Frame generation + Temporal 75% | 33.3 | 9.8 | 23.6 |
| Frame generation + Temporal 67% | 33.3 | 9.4 | 24.0 |
| Frame generation + Temporal 50% | 33.3 | 8.4 | 25.0 |

The heaviest clean load agrees with the fit: at 100% with frame generation, load 5000 (21.2 ms at 4.24 ms per 1000) was still clean, and 5500 (23.3 ms) wasn't. Running at full clock costs energy, which these figures don't show. Other chips will differ, and this is town without a crowd.

`dm/verify/why_gate.py` (gate tier `long`) is the control for the reasons: known spikes on the game thread and the GPU must come back named, and samples must agree with the CPU clock.

## Regression against a kept baseline

```bash
python3 dm/tools/bench.py baseline save [--name N]      # keep this tree's dmhost with what it runs on as $DM_ROOT/run/bench/baseline/<N, default the rev>, current → it
python3 dm/tools/bench.py regress <route> [--reps 6] [--metrics cpu_ms.p50,nvn_ms.p50,proc_cpu_ms.p50]
```

A baseline is a snapshot of everything the host runs on, so a later regression compares hosts and nothing else:
- `host/dmhost` and the tables it reads beside itself (`host/tables`, `gfx/nvn/*.tsv`);
- `product/`: the rewrite output it was built against (`product.sh path touch`);
- `msl/b-<chain>/`: its shader library;
- `meta.json`: the git revision (and whether the tree was dirty), `dm/PRODUCT`, the shader chain, the time and the host's SHA-256.

The product and the library are APFS clones (`cp -cR`), so they share blocks with the workspace copies until those change; after a chain or product change the baseline keeps its own (a 523 MB library). The snapshot is built in `<N>.new` and renamed into place at the end, so saving twice into one folder never nests a copy in an old one. `baseline save` refuses (red, exit 1) when the shader library is missing or the host was built from another shader chain.

`regress` runs the baseline host (A) on its own rewrite output and shader library (`SCN_PRODUCT`, `DM_MSL_DIR`) against the current host (B) on the current ones, in ABBA order, and judges each metric as `ab` does. It prints both sides (`baseline <N>: <product> b-<chain>; current: …`) and records them in `regress.json`.

Every segment × metric of one regression is one family of comparisons, and the p values get **Holm's correction**: sorted by p, the k-th smallest (from 0) of m stays significant while p ≤ 0.05 / (m − k). Only "B slower" (interval on one side of 0) that also passes Holm is red; the ledger's verdict column says `(Holm ok)` or `(Holm n.s.)`. A **runs guard** refuses (red, exit 2, before any run) a `--reps` too small to ever reach Holm's strictest level: the exact test's smallest p is 2 / C(2n, n), so the defaults (3 metrics × 2 `town_loop` segments = 6 comparisons) need 5 runs a side, and the long tier's 6 keep a margin; 4 metrics need 6. Every segment × metric must also be judged: one that got no p, because any accepted run lacked a value (a `present.*` metric at a picture whose present is not measured, a segment missing from the runs), makes the regression ⚪ (exit code 3) with the metric and segments named, never OK; a significant slowdown elsewhere is still red. A rep still disturbed after its redos (see above) is a `not_judged` reason too (`disturbed`, naming the reps). `regress.json` records the `verdict` and the `not_judged` list.

`gpu_ms` is not in the default metrics: on a fast Mac the GPU lowers its clock when it has room, so a GPU-side change shows up as a clock change rather than as time (the M6 holds 60 fps at 40% of its capacity in town). Pass `--metrics gpu_ms.p50` with an ABBA when a change is GPU-bound, and read it with that in mind. With no baseline, or a baseline kept before snapshots existed (a host alone), it is ⚪ (exit code 3) before any run starts: an old host on a newer rewrite output would read thread slots it does not fill. `regress` runs on the `cli` backend only, since the kept host is a command-line host.

`run`, `ab` and `regress` take `--keep`: it writes `.keep` into the result folder so `workspace_prune.py` never takes it (A/B evidence cited in a commit or the README). `workspace_prune.py` lists baselines other than `current` once they are older than its `--days`.

## Boot-time history

Every benchmark run and every `dm/ios/tools/bootprof.sh` run appends the time from process start to each boot stage to `$DM_ROOT/run/bootprof/history.tsv`, with the git revision. The stages come from the event stream (`boot`, `main_menu`, `game_enter`, `loading_done`) and from the `DM_BOOTPROF` table (⓪–⑥). `python3 dm/tools/boothist.py show --label bench:cli` compares the median of the latest runs with the runs before and marks stages more than 10% and 50 ms slower.

iOS test runs (`DM_SAVE_FRESH`, as `bootprof.sh` and `smoke_mac.sh` start them) keep their pipeline manifest in `Documents/settings.test` (`main.m`) and start each run with an empty one: the warm-up builds the seed (`pso_manifest.tsv`) alone, as on a first install, and the player's own `pso_user.tsv` is neither read nor grown. A true cold start, with the system's Metal cache emptied too, is `dm/tools/pso_seed.py cold` (a row in `$DM_ROOT/run/pso/cold.tsv`; the long tier runs one on the Mac App).

### Checking the first minute

Use [entry_minute.scn](entry_minute.scn) to isolate a loading failure from scene changes. It checks the character immediately and every five seconds, ending with a save check. On a prepared Mac App test workspace, select this route with `pso_seed.py cold --route dm/verify/bench/entry_minute.scn`. This path builds a temporary app. Follow the project's app build requirements. For a CLI development host, use the scenario harness with a disposable copy of the matching character.

The Mac cold command checks that the fresh bundle wrote Metal cache data. Its `entry` result reports the time to dismiss the loading screen, the one-time pipeline wait, the worst frame and the count above 50 ms. `with_creations` lists slow frames with game pipeline or library creation on the submit thread. Host effects can still take time outside those counters. Never interpret a zero exit code alone as a successful entry. Compare warm repeats on the same bundle. Keep validation and forced backlog runs separate from timing.

## Routes

| Route | Segments | Notes |
|---|---|---|
| `combat.scn` | `walk` (to the Blood Moor), `fight` (`tap_unit` on monsters) | `save warlock`, fixed map seed; the path of `golden/fight.scn` |
| `ui_heavy.scn` | `panels` (the combined panel, tabs back and forth, the pause page) | `save warlock` |
| `rejoin.scn` | `leave` (Save and Exit to the front end), `join` (rejoin until the loading screen goes away) | `save warlock` |
| `cathedral.scn` | `cath` (back and forth inside the Cathedral, Act 1) | `save warlock`, fixed map seed, `requires cli`; dark, with reflective floors: the dearest place for ray tracing |
| `warp_tour.scn` | none (no `mark` steps: not a timed route) | Every warp stop of the pipeline seed in one session, a few steps both ways in each; generated by `pso_seed.py warp-tour`. `pso_seed.py gate --route` on it checks that the warm-up seed holds every pipeline those areas need |
| `skill_tour.scn` | Not a timed route (no `mark` steps): the generated Warlock (`scenarios/saves/warlock_hero.scn` makes the save) is given every skill of the class by the test switches and casts each one in the Blood Moor among a few monsters. A route for the pipeline survey and the warm-up seed (`pso_seed.py gate --survey --route …`, `record --set skills`): a skill's effects use pipelines no walk through the areas builds. The other classes' routes are not files: `dm/tools/skill_routes.py route <class>` writes one from the game's skill table. The route ends on a check that the hero is of the class. |
| `town_loop.scn` | `town` (a loop inside the Rogue Encampment), `wild` (out of the south gate into the Blood Moor) | `save warlock`, fixed map seed (`DM_GAME_SEED`), `walk_to` cell coordinates; about 32 s per run. |
| `session_pacing.scn` | `town`, `field` | Foreground CLI, fixed Warlock save and map seed. Includes the first field crossing. |
| `entry_minute.scn` | `town` (first minute after loading) | Stand still in town. Check the character at entry and every five seconds. Reject a fatal panel or a return to the menu even when the process exits successfully. |

To add a route, write a scenario with `mark <name>` before each segment and `mark end` after the last, and keep it deterministic: a fixed save, a fixed `DM_GAME_SEED`, and moves that don't depend on timing.
