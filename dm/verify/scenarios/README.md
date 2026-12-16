# Scenarios

A scenario drives a running game step by step through the [control port](../control_port.md) and judges the run by events, state and final checks. Each step waits until its effect has gone through, so there are no timing guesses. `dm/tools/scenario.py` runs them:

```bash
python3 dm/tools/scenario.py run dm/verify/scenarios/inventory.scn                     # Mac command-line host (window)
python3 dm/tools/scenario.py run dm/verify/scenarios/*.scn --headless                   # every scenario, no window
python3 dm/tools/scenario.py run dm/verify/scenarios/background.scn --backend ios-mac   # the iOS package on this Mac
python3 dm/tools/scenario.py check dm/verify/scenarios/*.scn                           # parse only
python3 dm/tools/scenario.py run dm/verify/scenarios/inventory.scn --env "DM_AA_MODE=1 DM_NVN_ANISO=0"   # extra env, wins over the file's
python3 dm/tools/scenario.py run dm/verify/scenarios/inventory.scn --front [--redo 2]  # in front, to watch it (windowed runs are background runs otherwise)
```

`--env "K=V …"` (repeatable; shell quoting keeps a value with spaces whole) is merged into every scenario's `env` and wins over it: a negative control or a one-off variant without editing the file.

Each scenario prints `STEP` lines, `CHECK` lines, a `SCENARIO <name> OK|RED <reason>` verdict and a final `RESULT {json}`. The result folder (`$DM_ROOT/run/scenario/<name>_<backend>_<time>/`) holds `host.log`, `events.ndjson` (CLI host), `port.log`, `steps.tsv`, `result.json` and the screenshots.

**Windowed runs are background runs.** A windowed `cli` or `mac-app` run gets `DM_TEST_BGRUN=1`: the game window never becomes key and the app never asks for activation, so a run takes no focus and switches no Space while you work. On the Mac the window is borderless and sits outside every screen at the size it would have on screen (windowed: what AppKit gives the titled window; full screen: the screen's full-screen content area, emulated), so the drawable is the same as in front; launch focus, sheets, minimize / restore and `DM_TEST_COVER` are emulated through the same handler bodies AppKit would trigger (`app … emu=true`), the display link keeps ticking off screen and presented times are the link's target timestamps (a classic or rescue present has none, so Frame Drops does not judge it). A background run that comes to the front by itself (within 3 s of launch, or inside a step that asks for lifecycle changes) is red; a later activation is yours and only noted.

**What runs in front, and why:** performance measurements (`bench.py`) and captures for picture analysis or the README run on the real game window, in front and in real full screen, so they measure and show exactly what a player gets. Functional tests run in the background. Give a capture scenario `front fullscreen` (a `DM_TEST_PRESENT_SHOT` capture is put in front by itself), and pass `--front` when a measurement script drives `scenario.py`. Headless captures (`golden.py`, `lookbook.py`, `hostshot.sh`) have no window and are unaffected.

**Front runs** (the `front <why>` header, `--front`, `DM_TEST_BGRUN=0` from the caller as `bench.py` sets, every run that captures the presented picture with `DM_TEST_PRESENT_SHOT`, and every `ios-mac` run: the iOS package on the Mac takes the front even when launched with `open -g`, measured) run as the product does: real activation, real full screen. They are judged for disturbances from the `desk` and `app` events: another app taking the front, a Space switch, display sleep, the session going inactive, a resign that isn't the run's own sheet or minimize, occlusion or minimize outside a step that asked for it (the real full-screen switch excepted), or the game never getting the front. A disturbed run is redone in a new run folder (`--redo N`, default 2; the disturbed folder is kept) and then reported `⚪ SCENARIO <name> not judged: disturbed (…)` with exit code 3; RED wins over not judged in the final code. A front attempt prints its lines behind a `· ` prefix, and only the judged attempt's verdict line is printed bare, so `dmtest.py` counts it once. Partial covers (notification banners, floating panels) are not detected.

`SCN_DMHOST=<executable>` runs another host build on the `cli` backend, for example a sanitizer build (`make -C dm/host dmhost_asan`). Every run scans its logs for sanitizer reports; any report makes it red (`sanitizer.txt`). `--metal-validation api|shader|all|lint` turns on Metal's validation layers (`metal_validation.txt`). Both are described in [debugging.md](../debugging.md).

## Mac vendor regression

Run `dm/verify/dev.sh mac-repair` for the active Mac profile. The windowed CLI check starts with an empty, disposable save. It uses the Mac front end for character creation, the virtual keyboard and NPC selection. The default background window keeps the desktop available.

The fixed seed gives the hero three damaged items. The test checks keyboard focus, pointer hits, the confirmation dialog, two exact gold deductions, three durability changes from the game, a free repeat click and a committed save. Check the screenshots against the quotes before changing any expected price. Use a separate zero-gold save to check the refusal dialog manually.

The active profile starts a second host on a copy of the result. It expects 1,277 gold and all three items at full durability after tick 90. It also checks that the first save stayed byte-for-byte intact. The standalone `pc_repair_mac.scn` covers the first run only. Run it directly with a matching prepared checkout.

`DM_TEST_DUR=observe` reports the initial durability and later changes without damaging items. A numeric value such as `1@110` sets durability once at the requested tick on a disposable fixture. A true `fixture` field on a `test_durability` event marks a setup write. Malformed values emit a red diagnostic and disable the test switch.

## Backends

| Backend | What runs | Control | Needs |
|---|---|---|---|
| `cli` (default) | `dm/host/dmhost` with a copy of the scenario's save | `DM_CTL_PORT` (the host connects to the runner) | `./setup.sh` done, game resources |
| `mac-app` | The Mac App players install (a test copy, `$DM_ROOT/out/macapp_test`, built with `dm/tools/mac_app.sh` when missing; `DM_MAC_APP` points elsewhere), run as a child process | `DM_CTL_PORT` | `DM_APP_SUPPORT` points at the result folder: the save copy, settings and logs live there, iCloud does not sync, and the player's own saves and logs are untouched |
| `ios-mac` | The iOS package on this Mac (`.iosdd_mac/DmMacSmoke.app`, built by `dm/ios/tools/smoke_mac.sh`) | The log port | The same lock, iCloud gate and fresh test save as the Mac smoke test (`dm/ios/tools/scenario_launch.sh`) |
| `device` | The installed app on the device in `dm/ios/local.env` | The log port through `iproxy` | An unlocked device; the device lock |

## File format

One step per line, run in order. `#` starts a comment. Arguments are positional or `name=value`; in widget names `+` stands for a space, as in the touch scripts.

Header lines (anywhere in the file):

| Line | Meaning |
|---|---|
| `name <name>` | Scenario name (default: the file name). |
| `save <name>` | Save to start from: `save_ref_<name>` under `$DM_ROOT/data/switch/` (default `warlock`), `empty`, or an absolute path. The runner always uses a copy. |
| `env K=V …` | Extra environment for the game. `{run}` in a value becomes the run's result folder on the `cli` and `mac-app` backends (`DM_TEST_PRESENT_SHOT=15:{run}/present.png`); the iOS backends pass it unchanged. Every `DM_*` name set here counts as a switch set for `switches.py check`, which turns red when nothing reads it (a misspelt switch would otherwise do nothing). |
| `timeout <s>` | Limit for the whole scenario (default 300). |
| `window 0` | Run the CLI host without a window. |
| `front <why>` | Run this scenario in front (`DM_TEST_BGRUN=0`), judged for disturbances and redone; `<why>` is required (`visibility`, `focus`, `fullscreen`, `timing` …). Not with `env DM_TEST_BGRUN`. |
| `requires <backend> …` | Skip on other backends. |
| `schemes <scheme> …` | The control schemes this scenario is written for (`pc`, `controller`, `touch`): the scheme-neutral steps below are carried out through the run's scheme (`--scheme`, else the first one listed); a run in another scheme is skipped. `pc` runs with the PC interface set (`DM_PC_MODE=1`). |
| `env DM_ROMFS_OVERLAY=auto` | `cli`: generate the iOS package's UI overlay into the run folder (about 3 s) and run with it, as `touchchain.sh` does; the controller / touch switch (`inputmode`) and the touch pages need it. |

Steps (any step can be prefixed with `try`: its failure is noted as `try` in the step list and the scenario goes on; for long runs such as the soak, where one blocked bot walk should not end the run):

| Step | Arguments | Does |
|---|---|---|
| Any control-port command | as in [control_port.md](../control_port.md); positional forms: `press KEYS [frames]`, `stick X Y [frames]`, `tap X Y`, `wheel X Y DY [precise] [view]`, `drag X0 Y0 X1 Y1 [frames]`, `msg SPEC`, `world_tap X Y`, `walk_to X Y [timeout]`, `screenshot PATH` (alias `shot`), `ui_dump [want]`, `step [n]`, `save_now`, `tap_ui NAME`, `await_ui NAME`, `tap_unit TYPE CLS`, `app DO`, `mark NAME`, `crash KIND`, `quit` | Sends the command; red if the reply is `ok:false`. A relative screenshot path lands in the result folder (CLI) or in `Documents/` (iOS). |
| `expect <event> [field=value …] [timeout=30]` | | Waits for the event since the previous step started (so an event triggered by that step is not missed). Only the step right before counts: an event caused two steps back (press, `expect`, release, `expect`) can fall before the baseline when the control port answers slowly, so put the `expect` right after its cause, or check the result with `expect_state` (`panels~=<name>`), which has no such race. |
| `expect_no <event> [field=value …] [for=3]` | | Red if the event appears within `for` seconds. |
| `expect_mem <at> [len] [chain=…] hex=<bytes> [timeout=5]` | `at`, `len` and `chain` as the control port's `mem` | Reads guest memory every 0.2 s until the bytes read are `hex` (an even number of hex digits, compared case-blind); red with what it read otherwise. The read length is `hex`'s byte count: `len` may be left out, and a `len` that disagrees with `hex` is refused when the file is parsed (the control port's own default, 8 bytes, could never equal a shorter `hex`). An error reply (a null pointer on the chain before the object exists, `main` not loaded yet) is read again until the timeout, which reports the last reply. For a value the host or the game writes, e.g. the renderer's anti-aliasing byte: `expect_mem main+0x31e0848 1 chain=0x6614 hex=02`. `hex` and `timeout` are never sent to the host. |
| `expect_state field=value …  [timeout=5]` | `field>=n`, `field<=n`, `field!=v`, `field~=v` too (`~=`: the list holds `v` / the string contains it, e.g. `panels~=PauseLayoutGarden`) | Polls `state` until every condition holds. |
| `expect_live <hook> hits>=1 matched=0 … [timeout=5]` | the hook by its `name=` or number; counters `hits`, `matched`, `recorded`, `dropped`, `acted`, `armed`; the same comparisons as `expect_state` | Polls the live hook's counters (`live do=list`, `DM_LIVE=1`) until every condition holds: a standing check on what the game's code did (`engine_assumptions.scn`). |
| `goto <stop \| area id> [timeout=40] [settle=3]` | a town (`a1_town` … `a5_town`), a warp stop of `pso_seed.WARPS` (`a1_den`, `a2_sewers`, …) or an area id | The control port's `warp`, then waits until `state` says the hero is in the area and lets it settle. A dead hero is refused: long tours set `DM_TEST_KEEP_LIFE=1`. |
| `fight [cls=19[,5,…]] [count=2] [rounds=6] [pace=1.5] [retreat=50] [skill=X[,Y,…]]` | | Spawns `count` monsters of each class by the hero (`spawn`), then each round taps one of them (walk up and attack) and, with `skill=`, presses those controller buttons in turn (the skills bound to them). Stops when none is left on screen or the hero's life is at or under `retreat` %. |
| `sleep <s>`, `log <text>` | | |
| `remember <field> [as=name]` | | Keeps a `state` field, or a live hook's counter with `remember live:<hook>.<counter> as=name`; later values can say `$name`, `$name+N` or `$name-N` (e.g. `expect_state tick<=$tick+30`). |
| `gpu_capture [frames=1] [path=frame.gputrace] [keep=1]` | | `cli` / `mac-app`: captures GPU frames with `gpucapture` and returns the `gpudebug` summary (command buffers, encoders, draws, dispatches). The trace (about 4 GB a frame) is deleted unless `keep=1`. The run gets `MTL_CAPTURE_ENABLED=1` automatically. Capturing stalls presentation, so add `check no_red allow=e6db5cb6`. |
| `export_save <name> [overwrite=1]` | | `cli` / `mac-app`: saves, waits for the commit and copies this run's committed save to `$DM_ROOT/data/switch/save_ref_<name>/` (local only, never committed). `warlock` is never replaced. |
| `enter_game [slot=0]` | | From the main menu into a run: `X` on the main menu, load the character in `slot`, wait for `loading_done`. Does nothing when already in a run. |
| `menu_pick <widget[@panel]> [timeout=10]` | | Waits for the widget and picks it through the run's scheme: pc clicks its centre with the PC mouse (`kbm`), touch taps it (`tap_ui`). The controller can't pick a named widget yet (not judged). Its first name `ui_click` still works. |
| `use_unit <type> <cls> [btn=left\|right] [hold=<s>]` | | Uses the first such unit on screen through the run's scheme: pc presses on it with the mouse (on the Mac App through real AppKit events, `fe unit` / `unith`; elsewhere the host's `act`); controller and touch walk up and interact (a world tap). A right click is pc only. |
| `open pause\|inventory` | | pc: the PC binding (Esc, I); controller and touch: the console way (+, then the pause tab for pause). |
| `back` | | pc: Esc; controller and touch: B. |
| `key <name>` | | A PC key (`esc`, `return`, `space`, `i`, `c`, `t`, `1`): through AppKit on the Mac App, into the PC layer elsewhere. pc only; give it `only=pc`. |
| `open_pause`, `close_pause` | | `+` opens the combined panel and `L` three times reaches the pause page (`pause_open`); `B` closes it. |
| `background [for=3]` | | To the background and back: iOS scene events as `DM_TEST_BG`; on the Mac, minimize and restore. |
| `system_quit` | | Quits through the system path (Mac: the quit Apple event, as Quit in the Dock; iOS `applicationWillTerminate`: save, then quit) and waits for the process to end. |
| `swipe_away` | | iOS: resign active, then kill the process (swiping it away in the app switcher). CLI: kill. |

Final checks (`check …`, evaluated after the run):

Use `check visible_frame` only after a steady, lit scene appears. It needs at least 10% of pixels in luma 8 through 199, a 5th-to-95th percentile range of at least 16, and at least 1.1 bits of entropy across 32 luma bins. These bounds catch a black scene with a few visible HUD elements. Fades and intentionally dark scenes need their own criteria. Use the existing picture comparisons for visual fidelity.

| Check | Passes when |
|---|---|
| `check no_red [allow=code,…]` | No `red`, `fatal`, `crash` or `watchdog` event (except listed red codes). |
| `check no_red_log [allow=regex]` | No red-marker line (`【红】`, `🔴`, `FATAL`, `CRASH`, watchdog) in the game log (`host.log` / `port.log`), including lines that bypass the event stream such as the iOS shell's `plog`. `allow` lets a known line through. |
| `check saved` | At least one save was committed. |
| `check visible_frame <name.png>` | The current run produced a readable PNG in its result folder with enough midtones and contrast for a lit scene. See [the Mac character screen check](picture/character_picture_mac.scn). |
| `check exit <code>` | The process exit code (CLI). |
| `check event <event> [field=value …]` / `check no_event …` | Such an event appeared / did not appear. |
| `check actions seq=a,b,…` | These controller actions (`action` events, `begin`) happened in this order, others allowed between; names or numbers. |
| `check saves_valid` | The run's committed save passes `dm/verify/d2save.py` (the game's load rules). On `cli` / `mac-app` every run also does this as `saves valid` unless the scenario has its own `check saves_valid`; the iOS backends have no save directory to read. |
| `check save_pairs` | Every host save request (`save_request`) got at least two commits (character + shared stash) before the next request. |
| `check log_has <regex> [file=<file>] [min=1] [last=<regex>]` | At least `min` lines of the game log (`host.log`, the Mac App's `support/Logs/host.log`, `port.log` on the iOS backends) match the regex (`re.search`), or of `file`, relative to the result folder (`file=nvn.tsv`). With `last=`, only the last line matching `last` is judged: it passes when that line matches the regex, so a check reads the final state rather than any earlier one (an early windowed layout line cannot pass a full-screen check). A regex containing `=` goes in `re="…"`; one with a backslash must be in double quotes (`"放在 \(0,0\)"`; unquoted, shell rules drop the backslash). The regexes are compiled when the file is parsed, which also refuses a regex given both ways (as an argument and as `re=`), `min=0` (always passes) and `last=` with a `min` other than 1 (it judges one line). Prefer an event check (`check event …`) when the host emits one: a reworded log line turns this red. |

`mem <at> [len] [chain=…]` steps (guest memory reads for engine checks, `control_port.md`) are kept whole in `mem.ndjson` in the run folder, since `steps.tsv` cuts details at 300 characters.

Full-screen geometry: judge it by the `layout` event (event_stream.md), which carries the window's layout and the last live Metal 4 present's viewport, drawable and crop: send `fe "0 layout"` once the picture has settled and `expect layout …` its fields (`check event layout …` for any moment of the run). `env DM_TEST_PRESENT_SHOT=<s>:{run}/present.png` grabs the next live present at that time (count it from the window's creation, after the full-screen switch has settled) for a picture to look at. The layout log line (`window: content …`) reads the same before and after a full-screen switch on this 2x screen, so a log check needs `last=`.

At the first red event, or when a step fails, the runner asks the host for the `engine` snapshot (panels, focus, save state, the latest actions and UI messages) and stores it as `engine.json` in the run folder, beside `crash.txt` when the process crashed.

Scenarios in `picture/` check the picture players get, through events (`picture`, `scale3d`, `mfx`) and the renderer's own bytes (`expect_mem`): the CLI ones pin a picture set through its switches (`dm/tools/picture.py`), the Mac App ones take this Mac's Recommended at first launch (or an M1 stand-in's). `heap/` holds the GPU heap 0 readings behind the Native cap: measurements, run in front in real full screen (the long tier).

Scenarios in `manual/` are run by hand only: no gate step runs them (`hero_select_shot.scn` captures a picture for a person to look at).
**Control schemes.** One scenario per behaviour, written once: the scheme-neutral steps (`use_unit`, `open`, `back`, `menu_pick`, `key`) are carried out through the control scheme of the run, `scenario.py run … --scheme pc|controller|touch` (default: the first of the scenario's `schemes`). `only=<scheme>[,<scheme>]` on any step runs it in those schemes only. A step a scheme cannot do yet ends the run as not judged for that scheme (⚪, exit 3), never RED. `--aspect 16x10` fakes a MacBook-shaped main screen (`DM_TEST_SCREEN_ASPECT`). Example: `npc_talk.scn` runs in all three schemes and replaces the PC-only NPC scenarios.

Fault scenarios live in `faults/` (see [faults/README.md](faults/README.md)): they arm save faults with the `fault` command and check that the player is told, saves keep committing and the save stays valid.

## Generated saves

A scenario can start from a save that another scenario produced. When `save <name>` names a save that does not exist and `saves/<name>.scn` does, the runner first runs that generator on the CLI host; it ends with `export_save <name>`. Example: `saves/belt_two_drunk.scn` drinks two belt potions and exports `save_ref_belt_two_drunk`, and `belt_persists.scn` checks that a new run reads that belt back. The iOS backends use the saves bundled into the app at build time, so such scenarios say `requires cli`.

Touch-script actions map onto steps: `tap_ui`, `await ui` (`await_ui`), `walk_to`, `tap_unit`, `shot`, `pad` (`press` / `stick`). Raw finger lines (`down` / `move` / `up` at fixed times) stay in `DM_TOUCH_SCRIPT`, because they exercise the touch overlay itself.
