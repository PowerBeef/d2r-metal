# Codex development and verification

Start from the checkout root. [AGENTS.md](../AGENTS.md) is the short project policy. Use the [development reference](DEVELOPMENT.md) for architecture and the [contribution rules](../CONTRIBUTING.md) for landing changes. Measurements and machine paths in historical notes need local confirmation.

## Daily workflow

Start release work with the [current item and acceptance criteria](ROADMAP.md#current-work). The [queue](ROADMAP.md#queue) records what comes next.

```bash
git status --short --branch
dm/verify/dev.sh doctor
dm/verify/dev.sh bootstrap
dm/verify/dev.sh quick
```

Doctor reports tools and delegates to `setup.sh check`. Missing game files are expected on a fresh checkout. Bootstrap uses uv or Python 3.14 with pip to prepare the ignored `artifacts/ci-venv` from the [test pins](../.github/requirements/tests.txt). Repeat it when pins change. The full setup has separate prerequisites and rewrites tracked machine-specific files.

| Run with `dm/verify/dev.sh` | What the result covers |
| --- | --- |
| `quick` | Source registries, strings, scenario parsing, gate lint, Git checks and whitespace |
| `tools` | Python test files with a five-minute timeout per file |
| `ci` | Quick, shell syntax, ShellCheck and tools, also used by [GitHub Actions](../.github/workflows/tests.yml) |
| `mac` | Mac host build, Swift launcher core, Metal formats, graphics, controls, display geometry, Mac and phone profiles and saved video settings |
| `native` | All `mac` checks plus the synthetic iOS tests |
| `bench` | Analysis, attribution, boot history, picture tests, display callbacks, graphics stress scoring and route parsing |
| `audio` | Synthetic PCM, routing, queue, ThreadSanitizer, suspend and resume with real CoreAudio callbacks |

These checks use an empty per-run `DM_ROOT`. Look under the printed `artifacts/<mode>.<suffix>` for logs. The quick gate also writes `work/run/gate/latest/summary.json` and per-step logs, JSON and JUnit. Record unavailable coverage even with exit 0. HUD generation needs resources and address checking needs private symbols. Some tests need loopback sockets. SwiftPM, Metal and CoreAudio may need access to the host outside a restricted sandbox. Request just the access the command needs. Keep network, feed and game installation tests opt-in.

### Private analysis tools

Use [the analysis guide](../dm/tools/re/README.md) for the separate Python 3.13 and Ghidra installation. Run `dm/tools/re/re.sh doctor` and `dm/verify/dev.sh analysis` or choose **Ghidra self-test**. This test uses a disposable ARM64 fixture. Keep program data, notes and checkpoints outside the checkout. Checkpoint before major changes and verify recovery on a copy.

### Editor and Codex setup

- The [repository skill](../.agents/skills/d2r-verify/SKILL.md) can be invoked with `$d2r-verify`. The [local environment](../.codex/environments/environment.toml) exposes checkout checks and live Mac actions. Setup is intentionally empty. Choose bootstrap once per worktree. All actions also work from the terminal.
- Run `make -C dm/host compdb` on macOS to regenerate the ignored root `compile_commands.json` after moving the checkout or changing sources, SDK or flags. It uses the same flags and source list as dmhost. Pass the same build variables, including optional movie support. Use clangd for navigation and Clang or Make to confirm diagnostics.
- [Pyright](../pyrightconfig.json) targets Python 3.14 and the isolated environment. Run Pyright and Ruff on the edited Python files. Address existing diagnostics incrementally before making whole-tree checks blocking. Optional analysis packages belong in their own environment.
- The only [project MCP entry](../.codex/config.toml) is the optional disabled LLDB bridge. Follow [debugging](../dm/verify/debugging.md) for a local session. Keep live-game tooling opt-in and local. Keep signing files, keys, raw captures and generated content outside the checkout. Check new files as well as tracked diffs.
- Codex references cover [project configuration](https://developers.openai.com/codex/config-basic/), [local environments](https://developers.openai.com/codex/app/local-environments/), [skill discovery](https://developers.openai.com/codex/skills/) and [MCP](https://developers.openai.com/codex/mcp/).

## Storage and duplicate test apps

Before a new package rehearsal, long capture or GPU trace, run `dm/verify/dev.sh storage`. It reads metadata
under `DM_ROOT` (default `~/dm-work`), leaves files in place and reports free space, the largest groups and
app names found outside `.noindex` folders. Use `--root "$candidate"` to inspect one candidate or `--json` to
save an inventory privately. App counts describe folders on disk. They do not query the macOS app registry.
The **Inspect workspace storage** action opens the same read-only report in Codex.

### Plan a run

Use `dm/verify/dev.sh storage --root "$destination" --gib 6` to check a custom 6 GiB job without scanning or
creating files. The check uses the nearest existing directory and leaves an 8 GiB reserve on its volume.
The following estimates are starting points. Increase the budget for large or simultaneous jobs.

| Plan | Estimated output | When the check runs |
| --- | ---: | --- |
| `verify` | 1 GiB | Active Mac verification |
| `build` | 3 GiB | Active incremental build and Mac or native test builds |
| `audio` | 1 GiB | Audio capture and interactive QA with `--record` |
| `package` | 8 GiB | Release script checks output, cache and temporary locations |
| `rehearsal` | 12 GiB | Explicit preparation of an isolated candidate |

Use `--plan build` or another plan name for a manual check. A check only samples available space.
Full setup, extraction, installation and GPU trace tools retain their own space requirements.
For CLI and Mac app scenario recordings, the runner checks the raw output before launch using the crop
or game resolution, four bytes per pixel and the duration. It assumes 3840 × 2160 when dimensions are
unknown and 120 Hz unless pinned to 30 or 60. Check larger, faster or unbounded sessions separately.
The limit is 5 GiB per recording. For standard `run/scenario/<run>` output, that budget also
includes existing raw and archived clips in the area. Shorten or crop the capture, or for a planned exception set
`DM_QA_LARGE_CAPTURE=1`. The 8 GiB free-space reserve still applies.

### Retain test evidence

Use `--keep` on `scenario.py run` or a benchmark when the original files matter. For Mac runs,
put `.keep` in the run directory before starting another run. Pin the whole area with
`run/<area>/.keep` before a release investigation. Explicit output paths stay outside automatic cleanup.

After successful default runs, the checkout records replaceable PNG screenshots and benchmark
`frames.tsv` and `nvn.tsv` samples in `.qa-disposable.json`. This covers `scenario`, `bench` and the
Mac enter, menus, repair and check commands when the driver produces one identifiable result.
Each area keeps its newest two managed runs. On subsequent runs, older marked files expire after
seven days or when they no longer fit the area's 1 GiB budget. These are soft limits. Saved games,
reports, logs, baselines, private analysis, GPU traces, unmarked runs, edited files, failed or disturbed
results and the `latest` target stay. Keep the release workspace's explicit benchmark pins.

Default scenario recordings of at least 64 MiB get lossless Zstandard compression after success.
For a completed custom recording, use
`dm/verify/dev.sh storage --root "$workspace" --compress "$recording.raw"` with Python 3.14.
The tool checks the frame count and verifies a SHA-256 round trip before removing the raw file.
Keep the TSV index alongside the archive. `motion_scan.py` reads the original prefix, using temporary
space for random access. To restore a raw copy use `zstd -dk "$recording.raw.zst"`.
Recordings stay local and do not expire automatically.

### Prepare one candidate

Set `workspace` to the existing private QA workspace on the intended disk. Choose a stable ID based on
the product, revision and local patch. Only `--prepare` creates folders. It never launches an app.

```sh
dm/verify/dev.sh storage --root "$workspace" --plan rehearsal
dm/verify/dev.sh storage --root "$workspace" --prepare "$candidate_id"
```

The second command creates or reopens `run/candidates.noindex/<id>.noindex/{clean,upgrade}` and labels
each root empty or populated. It refuses symlinks and unrelated candidate folders. Use the printed paths
for the installer tests. Keep the marker and the run evidence together. Reusing a populated root cannot
prove a fresh install. Before starting another candidate, review any previous clean or upgrade root
containing game data or a build cache. Pin required rollback roots with a separate `.keep` inside
each one. Retire obsolete fixtures only after confirming they are inactive and verifying retained
game inputs and evidence. The preparation command never deletes a previous candidate.

- **Read the sizes correctly.** Allocated bytes include blocks shared by APFS clones. Exclusive bytes cover only
  blocks private to individual files. Unknown bytes have no usable private-size measurement. Hard links are
  counted once. No column predicts how much deleting a tree would reclaim. The report skips symlinks and
  other volumes. Check read errors before relying on a total.
- **Reuse one candidate workspace.** Keep one `<candidate>.noindex` directory for each candidate under test.
  Give it a matching checkout, caches and two independent install roots (`clean` and `upgrade`). Keep a
  small record of the source revision, local patch, product, feed hashes, shader chain and command next to
  each result. Resume interrupted work in the matching root. Successful reruns in a populated root count
  as repeat installs. Start with an empty root for fresh-install evidence.
- **Share immutable inputs.** Use same-volume APFS clones for private fixtures and extracted game inputs,
  and the normal keyed caches for unchanged builds. Keep saves, writable caches, staging and app state
  isolated. Never hard-link writable test data to the player’s files. Use a distinct test bundle ID.
- **Keep captures short.** Estimate bytes per second from a short pilot. Compare the planned recording plus
  build space with available disk space. Keep a short event window, settings, hashes, metrics and verdict
  for each case. Keep full traces and recordings that reproduce an open issue. Before considering local
  removal, verify a private archive by checksum and reopen the evidence.
- **Finish a rehearsal.** Use the default disposable runs of `launcher_update.py` and
  `launcher_selfupdate.py`. With `--keep` they unregister and rename their closed test apps to
  `.app.noindex`. Inspect any cleanup failure before retrying. For manual runs, close the QA apps,
  unregister their exact paths and park the inactive bundles the same way. A parent folder ending
  in `.noindex` alone still allows launched bundles to appear in Apps. Record original paths and
  restore the names of both rollback partners before reuse. Leave player installs untouched.
- **Check for duplicates.** Run `dm/verify/dev.sh storage --root ~/dm-work --check-apps` after QA.
  This filesystem check lists D2R bundles even inside hidden folders and fails above one active app.
  Keep only the development build in `macapp_test` active. Check macOS registrations separately.
  `--prepare` refuses a new candidate with leftover apps in its candidate tree, while allowing
  a matching rehearsal to resume. Never reset the system registration database.

Use `python3 dm/tools/workspace_prune.py` for a preview in a matching workspace. Its size estimate
includes shared blocks. Under `run/` it considers only scenarios and benchmarks. It skips trees with
private analysis, GPU traces, nested pins or redirected directories. Review the paths and obtain
explicit approval before `--apply`. Moving a folder to Trash does not immediately free its storage.

## Active Mac development

The active development target is **1.0.35.0 on macOS**. The source installer and launcher target this same update. Older builds stay available for historical comparison and rollback. Keep the Mac build, analysis and game QA on the selected version.

Run `dm/verify/dev.sh mac-status` before live work. The checkout-local Git key `d2r.macProfile` selects the installed private profile. Its value is the update number, an `@` and the exact product revision. The profile reads the versioned source in `~/dm-work/versions/<update>/build/port`. Setting the key does not install a game, import keys, generate a port or migrate saves. Conflicting roots and missing or stale profiles stop the command.

| Command after `dm/verify/dev.sh` | Purpose |
| --- | --- |
| `mac-status` | Check the local game, product, executable and both desktop layouts |
| `mac-build` | Build the selected source and refresh stale layouts while keeping the previous ones |
| `mac-verify` | Run host, graphics, tool and rewrite checks against the active source and record separate logs |
| `mac-enter` | Load a disposable character on the headless host |
| `mac-check` | Check a lit fullscreen scene with an empty save |
| `mac-menus` | Check keyboard pages, mouse tabs, controller handoff and the return to town on a disposable save |
| `mac-repair` | Test both PC repair actions, save, then check gold and durability in a new process |
| `mac-qa --fixture town` | Start an isolated interactive test copy for [Skydive](#interactive-mac-checks) |
| `mac-bench` | Measure the stationary merchant screen in the foreground |
| `game-audio` and `capture` | Check real callbacks and record a separate private mix comparison |
| `mac-play` | Play in the development profile with its own persistent saves |

Run `python3 dm/tools/gate_pick.py explain` to choose the short checks. When a Mac profile is set, start with `dm/verify/dev.sh mac-verify` and run the listed Mac actions from the checkout. Commands marked `matching checkout only` require a separate prepared checkout and workspace. The private check records its source manifest and separate step logs.

Use `--item-notes` with `mac-check`, `mac-menus`, `mac-repair` or `mac-play` to select the alternate layout. The active profile never uses the installed player's save folder. For QA, keep using disposable fixtures.

Run `mac-bench --mode calibrate` to measure variation with the same layout on both sides. Run `mac-bench --mode compare` to compare the verified earlier and current layouts on the same game update and host. Each mode uses six runs per side in ABBA order. The primary measure is median CPU frame time during the stationary merchant panel. Keep the Mac in the foreground and avoid other work during the run. See the [benchmark guide](../dm/verify/bench/README.md) for interpretation.

Edit version-specific code in the active source. Integrate generic checkout changes explicitly and compare the affected files before building. A successful checkout test alone cannot verify the active binary. Keep all private changes, mappings, profiles and saved evidence outside the checkout. Use the versioned recovery guide for rebuilding the private tree.

## Public installer and release checks

Use this section for a matching release checkout. In a checkout with a selected Mac profile the fork and premerge gates stop before writing to the reference or active Mac workspace. Point `DM_ROOT` at a separate prepared release workspace.

Follow [dependencies](DEPENDENCIES.md) and [game files](GAME_FILES.md). Use the correct workspace and its Python for all live work. The shell below assumes setup has succeeded.

```bash
: "${DM_ROOT:?Select a prepared workspace matching the release checkout}"
source "$DM_ROOT/build/cache/dm/venv/bin/activate"
python3 dm/tools/gate_pick.py explain --release-checkout
dm/verify/fork_gate.sh auto
```

Run the short checks printed for the change too. The [fork gate](../dm/verify/FORK_GATE.md) explains the tiers. Run `dm/verify/premerge.sh` before landing. An app rebuild or release needs `quick unit core full` on the clean committed revision and `python3 dm/tools/gate_pick.py passed`. Preserve the separate long and device tiers. Confirm the target, signing and install scope before changing a device or the player's install. Follow [Mac](MAC.md), [launcher](LAUNCHER.md) and [iOS](../dm/ios/README.md) procedures. Verify signatures, launch, resources and save continuity on the intended target. Keep publication separate.

Use the existing Mac and device locks. The scenario runner and benchmark harness take them for windowed runs. Announce foreground activity. Use separate output directories per worktree. Regenerate checkout-specific indexes and follow [worktree setup](DEVELOPMENT.md#project-workflow) for locally generated files. Avoid copying signing state or running setup automatically in fresh worktrees.

For a prepared workspace, announce the following short fullscreen check first. It uses an empty test save. The check measures a fresh screenshot of the lit character screen. It can catch a black scene even when the host reports healthy events. A scene with intentional darkness needs a different check.

```bash
python3 dm/tools/scenario.py run --backend cli --redo 0 dm/verify/scenarios/picture/character_picture_mac.scn
```

In a clean tree extracted from a source archive, run `dm/tools/re/re.sh addrcheck --source-archive` with matching private symbols. The default uses the Git index. Either mode fails on an empty list of addresses, symbols or names. The check confirms code alignment and containment, and reports data addresses separately. It cannot establish the meaning of a field or instruction.

If the graphics gate lacks a reflection sample, check the generated shader chain header against the cache in this workspace. Use the matching checkout and translation chain. Never relabel another chain's cache. If the default regression lacks its product, use `bash dm/tools/product.sh build keypage` in the matching checkout after confirming its output directory. The fresh comparison uses a per-run directory, and reports a failure for missing or stale output.

### Interactive Mac checks

Use Skydive computer use when a change affects what a player sees or clicks. Announce the foreground session, acquire the shared Mac lock and use the test host with an empty or disposable save. Identify the running test app by its full path. If the test app is absent or the target is ambiguous, stop input and check the launch log. Leave the player's install and saves alone.

1. Check the visible scene, then use normal mouse and keyboard input. Read the current accessibility tree after each action. For a Metal surface with no accessible controls, use a fresh window screenshot to locate the control. Recheck after changes to focus, window size or layout.
2. Verify the effect on screen and cross-check the test host's events and state. For example, verify a repair quote, the resulting gold and durability, then a second click with no further charge. For a skill tab, verify the selected tab and the changed tree. A click or hover alone proves neither outcome.
3. End the test host cleanly, check the exit and release the lock. Keep screenshots, traces, save copies and logs in the private workspace. Record the input method, fixture, observations and any interruptions. When Skydive is unavailable, run the applicable scenario and report interactive coverage as unavailable.

Use disposable QA sessions only. Keep timed benchmarks and audio callback checks separate from these interactions. Use the test harness for repeatable regression, CI, timing and sample comparisons.

### Benchmark and audio evidence

For graphics defaults use the [crowd and thermal test](../dm/verify/bench/README.md#crowds-lighting-and-sustained-play). Run `dm/verify/bench/graphics_stress.sh mac-app` with the isolated Mac build, then use 40 rounds for a sustained comparison. The physical-device variant needs the approved QA bundle and its own local profile. Run it separately. Never infer a phone's sustained performance from the Mac, a simulator or a short run. Keep the per-run reports private.

1. Choose a fixed save, route, picture, backend and primary metric. Run an A/A control, then an interleaved A/B with six runs per side. Record revision, dirty state, hardware, OS, toolchain, thermal conditions and focus changes. Use `--keep` on cited comparisons. Inspect segment medians, B minus A, confidence intervals and the corrected regression verdict. Do not renew baselines automatically.
2. Use a separate run for profiling, GPU capture or validation. See [benchmarks](../dm/verify/bench/README.md). Invalid arguments exit 2. An unjudged run exits 3. Incomplete comparisons and disturbed attempts must stay out of the benchmark ledger.
3. Run `dm/verify/dev.sh game-audio` for an undisturbed interval with advancing callbacks and no new underruns. Use `dm/verify/dev.sh capture` separately for private PCM analysis. Both run in front and need the warlock fixture. Check dialogue, stereo cues, music, interruptions and route changes on the actual output device. See [audio QC](../dm/verify/AUDIO.md).

## Assessing a new game build

The installer requires **1.0.35.0** (`v2293760`, engine 3.4.95035). The launcher warns about files labeled 1.0.34.0 (`v2228224`). The installer verifies the program files even when the filename looks correct. Keep the previous game and installer together for rollback.

Keep an unmodified candidate in a separate private directory. For a local import, the optional first argument `--inspect` to `dm/tools/extract_game.sh` reserves `$DM_ROOT/re/candidate/Update` without changing the active install. An occupied candidate or staging directory stops the import. Supply the extracted Update directory or direct parent to the read-only comparison.

```bash
artifacts/ci-venv/bin/python dm/tools/check_update.py "/path/to/candidate/Update"
```

The RESULT record compares SHA-256 for ExeFS/main, sdk and subsdk0, requires RomFS/data/build_manifest.psv, compares 18 required archive sizes and lists extra archives. Exit codes are 0 for MATCH, 1 for DIFFERENT, 2 for ERROR and 3 for INCOMPLETE. Missing files take precedence over differences. Matching archive sizes cannot establish identical contents. Additional language archives are allowed. Keep the report private.

Before declaring support, verify the candidate's build identity and every layout-dependent use, check host and resource compatibility, and regenerate version-specific tables, symbols and caches in an isolated workspace. Keep the known-good build reproducible. Validate rewrite equivalence, boot, save round trips on copies, expansion content, rendering, sound and the complete release gate. Establish separate performance and visual evidence for each version. Update the launcher, installer, host expectations, product metadata and docs together only when validated.
