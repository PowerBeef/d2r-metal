# Next Mac release

**Player goal** — Install or upgrade to the 1.0.35.0 game update, keep existing characters and settings, and play through town, the wilderness and a dungeon on Recommended without a crash, a loading failure or distracting flashes.

## Current work

**Mac v2.2.1 startup fix · 19 December 2026.** A hidden controls dialog could block the first launch of v2.2.0 before the game thread started. The guide now opens on demand from Help. The development host passed a fresh fullscreen character-screen check. Run that check again through the signed update with installed resource paths, verify the upgrade and rollback from v2.2.0, and confirm the published feed. The game update and product revision stay the same.

### Mac v2.2.0 release

**8. Mac v2.2.0 published · 19 December 2026.** Build 875 targets update 1.0.35.0 and product `3.4.95035-r55`. The owner approved Mac publication after verification. Retain build 873 and local traces. Mobile qualification is separate.

**Mac mini** — The M6 with 16 GB used 2560 × 1440 backing pixels on a 4K panel. Full ray tracing, High detail and Ultra shadows ran with a 2176 × 1224 world. The [crowd test](../dm/verify/bench/README.md#crowds-lighting-and-sustained-play) measured 1,824 seconds of continuous steady scenes over 120 rounds. Display callbacks confirmed 54,719 real frames and 54,719 generated frames. There were 20 late intervals, zero discards and a longest gap of 50 ms. Every round stayed within the screening budget. An additional artificial load raised GPU time enough to trigger review. Keep that run separate.

**External screens** — With audio enabled on the M6, simulated 3840 × 2160, 3440 × 1440 and 6016 × 3384 screens and matching drawables each produced 1,368 real and 1,368 generated frames in roughly 46 measured seconds. There were zero, one and six late intervals respectively, with no discards. Recommended used Full rays, a 2560 × 1440 picture at 85% world scale on 4K and 6K, and a 3440 × 1440 picture at 75% on ultrawide. These are short runs on one GPU. Other chips remain estimates.

**Visual checks** — The four matched Mac lighting runs passed Metal API validation. Shading and reflections stood out in town and in torchlit scenes. The difference on the open plains was smaller. In short moving samples of Rogue Encampment and the Cold Plains, the scan found no world flash outside the HUD. Two generated frames lacked both reference neighbours. Keep [#1](https://github.com/PowerBeef/d2r-metal/issues/1) open.

**Mobile** — On iPhone 17 Pro with Full output and Full rays at 67%, the first sustained run reached Serious pressure in about 12½ minutes. The High picture and Light rays trial at minimum brightness ended on focus loss. At 40% brightness the phone reached Fair at 11 minutes, reduced world scale from 67% to 62%, then reached Serious at 21½ minutes. The guard stopped the run. Brightness was restored and the isolated app removed. Lower sustained work and repeat the controlled test before a mobile release.

**Build 874** — The foreground video test still assumed the old 99% world scale. Its two right presses sent the new 85% default to 67% and back. The test now selects 75%, the 99% temporal maximum and 85% again. It checks both live MetalFX rebuilds and the restored size. The runtime is unchanged. [Issue #2](https://github.com/PowerBeef/d2r-metal/issues/2) passed 84 steps and 12 checks. The release notes credit the patch and report.

**Recovery** — Keep the previous app and game files available for players who defer migration. Follow the [release decision](#release-decision) for each patch.

### Last verified Mac checkpoint

Mac v2.2.0 build 873 (`957309f`) targets 1.0.35.0 and product `3.4.95035-r55`. [v2.1.0](https://github.com/PowerBeef/d2r-metal/releases/tag/v2.1.0) is the rollback version for 1.0.34.0. Keep the older install playable until the user opts into migration. See the [upgrade checklist](releases/mac-upgrade.md) and [player notes](releases/mac-1.0.35-draft.md).

**What changed** — Build 872 lost the mounted executable between the pipeline check and the first iOS-on-Mac scenario. The pipeline check now shares the smoke wrapper, leaving the second verified copy for the scenario suite. All 19 scenarios passed in the isolated comparison and again inside the complete gate.

**Verification** — Premerge, automatic selection and all 38 steps of `quick unit core full` passed on the exact development commit. The gate accepted its clean evidence. All 37 Mac app scenarios, four Metal validations including ray tracing, and seven fault cases passed. The motion test at 800×500 showed 600 frames, 300 generated, with a 16.67 ms median interval and no late frames. The active Mac profile passed all 11 checks. Portable CI, native, benchmark harness and audio checks passed. The live audio check saw advancing callbacks and no new underruns over ten seconds.

**Private upgrade** — Local ad-hoc packs passed a clean install, launcher self-update from 860 to 873, refusal of bad checksums and signatures, rejection of old game input without changing the install, interrupted migration and repair recovery, offline and busy checks, rollback, return and app relocation across an APFS test volume. Seven foreground launches across the two builds retained 1,300 character gold and 5,000 stash gold. Saves, settings, app signatures and version-specific game paths were checked after installer operations.

**Limits** — The gate reported 11 unavailable results. A separate run passed all four inventory double-tap assertions with a disposable Cube fixture. The Cube screenshot and nine historical replay, screenshot and ray comparisons remain unavailable. Keep graphics error [#1](https://github.com/PowerBeef/d2r-metal/issues/1) open. Physical controller handoff, audio route changes, interruption recovery and physical media removal still need hardware testing. M4 Max is additional coverage.

**Promotion requirements** — Check the public base and launcher requirements again before promotion. Any new commit requires fresh gate evidence. After approval, rehearse the actual signed packages on separate clean and upgrade roots, review the draft and verify the feed after publication. Keep the previous version for rollback. Follow the [storage checklist](CODEX.md#storage-and-duplicate-test-apps) before allocating space.

### Upgrade rehearsal

**3. Keep the opt-in game update.** Two clean installations used tools 4 and a private 1.0.35.0 runtime with an ad-hoc launcher. The in-place upgrade started from the published v2.1.0 runtime (build 860). Tests used extracted folders and a disposable offline character. An old folder was refused without changing the installed app, state or saves. The launcher showed the requirement and offered Play and Back. A separate launcher model test took the file selector back to Play and opened the previous app with isolated support files.

- Stopping after import, resuming, an unavailable feed, repair refusal while running, a terminated repair, retry, rollback and return all behaved as expected. Both app binaries, paths and signatures checked out. The running-game check also passed after an older revert command recorded the wrong test bundle ID.
- All 15 files matched across installation, repair and rollback. The copied character reopened with 1,300 gold and 5,000 in the stash on both builds. A separate explicit save and relaunch on the new game retained both balances and identical settings. We used pre-upgrade copies on the older game. Backward compatibility of newer saves remains unverified.
- A separate ad-hoc launcher built from the older tag updated itself, restarted and retained the previous launcher. Wrong checksum and invalid signature cases were refused. Relocation and swaps worked on a second APFS volume in a disk image. Production team verification, installation from raw packages, physical drive removal and signed distribution remain separate checks.

### Completed development checks

- **1. Keep the recorder fix.** Reproduced an index published with only one of two payloads. The writer now waits for accepted GPU copies, writes at the assigned offsets and withholds the final index on failure. [Native tests](../dm/gfx/tests/t_framerec.m) exercise late and reordered feedback, failed copies, write errors and drops. All 14 [motion tests](../dm/verify/test_motion_scan.py) passed. A four-second M6 movement capture had 240 ordered frames, split evenly between real and generated, zero drops and no Metal API validation messages. This confirms recording integrity only.
- **2. Keep the isolated build.** Restored 1,415 verified sources, applied the checkpoint and recorder changes and built a fresh command-line host. The active profile passed all 11 checks including rewrite equivalence. The candidate entered play as a Warlock. Both PC repairs survived relaunch with 1,277 gold and three items at full durability. The [version checks](../dm/tools/test_release_identity.py) exposed five stale guides, corrected in the private copy. Launcher core and installer tests passed. The Metal compiler, pinned SPIRV-Cross and a matching local signing identity are available. Production packages, notarization and release gates remain unverified.
- **4. Keep the Mac startup changes.** A forced pipeline backlog produced a fatal panel and returned to the menu after 15,001 ms despite exit code zero. With a two-second budget the character stayed in game after a 2,001 ms wait. The [first-minute scenario](../dm/verify/bench/entry_minute.scn) passed on three fresh Metal caches and three warm repeats with both changes. The longest normal wait was 273 ms. Delaying the helper by 30 seconds exercised the synchronous fallback. Both fault tests on the final code passed Metal validation.
- **5. Keep the main fence fix and scene diagnostics.** The final M6 test host completed 18 transitions at 3024 × 1900 and 60 Hz in each of Full, rays off and frame generation off. The [checker](../dm/verify/scene_check.py) confirmed feedback for all 3,180 main submissions and 3,171 allocator reuses across those three runs. Each included two visits to the Den of Evil. See the [validation procedure](../dm/verify/debugging.md#scene-change-checks).
- **6. Keep the renderer unchanged.** On the M6 at 2560 × 1440 with Full rays and frame generation, four five-second foreground captures covered Cold Plains rocks and Rogue Encampment tents on two seeds. All 1,201 tickets were present. There were 596 generated frames bracketed by real frames, five unbracketed endpoints and 592 real-frame comparisons. The [edge scan](../dm/verify/debugging.md#edge-flashes-during-motion) caught the archived rock duplicate and tent strip and stayed quiet on the corrected controls. Current world-edge alerts tracked a moving shield. Neither known defect nor whole-texture whitening appeared in the sampled sequences. This short sample cannot exclude intermittent flashes. If whitening recurs, preserve the event and repeat with interpolation off, then rays off.

- **7. Keep the tested settings and session checks.** On the same staged M6 host, single repair cost 7 gold and repairing the rest cost 16. Both layouts reopened at 1,277 gold with all three items at full durability. All four [skill pages](../dm/verify/debugging.md#desktop-skill-tabs-and-controller-handoff) changed and the original tree returned. Controller mode, Xbox prompts and return to keyboard input passed. Live audio added no underruns in town or across the gate. The dialogue and movement sample matched the stereo reference on all 1,268,736 output frames.

### Session pacing on the M6

The [town and field walk](../dm/verify/bench/README.md#town-and-field-presentation-intervals) used Recommended at 60 Hz with a 2560 × 1440 game surface and a 2340 × 1316 window drawable. The control and comparison each used six interleaved runs per side, without tracing, recording or validation. Both 1.0.35.0 builds measured a median p95 of 33.334 ms between real frames in each segment. The comparison found no measurable change at that percentile. The earlier build had eight real frames over 41.6 ms and the candidate had seven. Both peaked at 50 ms. A separate candidate trace showed 460 real and 460 generated frames at 59.87 displayed FPS with zero discards and two late intervals of 33.33 ms. These results cover a short windowed route.

### Scene changes and remaining uncertainty

- A windowed shader-validation crash inside `applyResidencySets:` reproduced on the stage 4 host and on the initial instrumented host. Headless validation succeeded. The final Mac host queues residency changes during Metal 4 submission when shader validation is enabled. Windowed validation passed with tracing on and off. This failure is distinct from a confirmed GPU hang. The cause of the original player report remains unknown.
- A separate Recommended run at 2560 × 1440 on the M6 held one session for 30 minutes 52 seconds between markers with tracing and validation off. All 110 state probes and save checks passed. This was a scripted area-change and idle test with a disposable character.
- The soak's 783 ms reading came from a counter that skips presentations while interpolation is off. Delaying the first forced map change moved the large reading from the first 600 intervals to the next 600. Two [first-jump traces](../dm/verify/bench/README.md#first-scene-change) reproduced readings of 817 and 783 ms. They included 51 and 49 real frames without interpolation. The longest actual gaps during the jumps were 16.667 and 33.334 ms. The original soak has no trace. A separate 350 ms gap during early startup appeared in both repeats, before entry into town.
- The reference for the development changes is [7a1ad7f](https://github.com/PowerBeef/d2r-metal/commit/7a1ad7f) plus the scene diagnostics and validation change. Recheck the exact release build separately.

### First-use ray tracing on the M6

At 2560 × 1440 the longest cold frame took 458–493 ms across three runs with the shorter wait alone. With rays off it took 89 ms in one run, with frame generation off it took 473 ms in another. A diagnostic build spent 480 ms setting up rays, including 327 ms compiling the library. With compilation on the helper queue, setup took 137–153 ms and the longest frame took 152–179 ms cold and 60–76 ms warm. A hitch remains. These were sequential development runs. Use the interleaved comparison below before making performance claims.

## Release baseline

The upgrade reference is v2.1.0 with game update 1.0.34.0. The [current installer](../dm/tools/install.py) and [active Mac profile](CODEX.md#active-mac-development) target 1.0.35.0. Record the tested revision and resolved settings for every comparison.

## Queue

Limit this release to compatibility, reliability and regressions. Work down the list one change at a time. End each item with a decision to keep, revise or remove the change.

| Order | Player outcome | Evidence needed to advance |
| --- | --- | --- |
| 3 | **Safe upgrades** | In isolated roots, test fresh installation and upgrade from a copy of v2.1.0. With the older game inputs alone, explain the new requirement and leave the existing install usable. With the new inputs, reopen a copied character and verify stash, gold, settings and save paths after relaunch. Exercise interruption, recovery and repair. Keep the previous build for recovery only. |
| 4 | **Reliable entry into play** | Compare genuine cold starts with warm repeats and a forced pipeline backlog. Check that the character stays in game. Exit code zero can hide a return to the menu. Compare the first minute of frame times and compilation stalls before adopting the proposed two-second wait. |
| 5 | **Stable scene changes** | Investigate [graphics error #1](https://github.com/PowerBeef/d2r-metal/issues/1) separately from startup. Record the first unfinished submission, mesh and scene builds, first ray dispatch and GPU errors. Repeat the same route on the M6 at 60 Hz with Full, rays off and frame generation off. Include the Den of Evil. Stop on a hang, crash or validation error and isolate the change. |
| 6 | **Stable terrain and buildings** | Compare consecutive real and generated frames while moving past Cold Plains rocks and Rogue Encampment buildings. Verify the known rock duplicate and edge strip stay gone. Track whole-texture whitening separately. If it recurs, compare the same scene with interpolation and rays disabled one at a time. |
| 7 | **A complete play session** | Freeze the candidate. Test both [PC repairs](https://github.com/PowerBeef/d2r-metal/issues/2), durability and gold after relaunch, skill tabs, controller handoff and both layouts. Check [audio](../dm/verify/AUDIO.md) for new underruns and listen for dialogue, music and stereo cues. Measure [frame pacing](CODEX.md#benchmark-and-audio-evidence) separately with capture and validation off. |
| 8 | **A release users can trust** | Follow the release checks below. Prepare notes listing supported inputs, upgrade steps, measured improvements, limitations and recovery instructions. |

## Proposed Mac test targets

Use these as a first repeatable sample. Record the result, revision, settings and remaining uncertainty for each. They supplement the existing checks.

- Three cold launches with warm repeats. No fatal panel, unexpected return to menu or lost save.
- One matched 18-transition route per graphics setting in item 5, then a 30-minute uninterrupted session on Recommended. No crash, hang or new Metal validation error. Run validation separately from the uninterrupted session.
- Two map seeds per visual route. Keep frame triplets around each suspect event. An incomplete capture needs a repeat.
- At 1440p on the M6, check the 30 rendered / 60 displayed target with presentation timestamps. Compare town and field against an unchanged build of the same game version. Use an A/A control and six interleaved runs per side for A/B. Report long frames as well as averages.

## Release decision

- **Hold** for a broken install, unsafe update, save or economy error, reproducible crash or GPU hang on the proposed defaults, recurring severe visual corruption, a confirmed performance or audio regression, or a required check that failed or could not run. Revert or disable an implicated optional feature and retest before considering it safe.
- **Report uncertainty.** M4 Max at 120 Hz is additional coverage if available. Keep #1 open without confirming evidence. A clean M6 run cannot establish a fix on another GPU. Describe only the visual defects actually reproduced and corrected.
- **Verify the exact candidate.** Follow [premerge and release checks](CODEX.md#public-installer-and-release-checks) in a matching workspace. Require a clean commit on `origin/main`, `quick unit core full` and `gate_pick.py passed`. Recheck after changes. Keep the existing [fork gate](../dm/verify/FORK_GATE.md) intact.
- **Distribute only with explicit approval.** Follow the [launcher guide](LAUNCHER.md#for-maintainers), including update and self-update rehearsals against the actual packages, signature checks, draft review and post-publication `--check-latest`. A signed dry run sends the build to Apple.

## Keeping focus

Answer questions as they arise. Record new ideas under **Later** with the player problem and a test that would show improvement, then continue the current item. Switch for an explicit priority change, a risk to player data or a blocker that prevents progress. Save a handoff first.

At a pause or milestone, replace **Current work** with the item, state, last verified result, blocker and next concrete action. Keep private logs, captures, game data and analysis outside Git. If blocked, name what would unblock the item and select the earliest independent task. Revisit scope after the release decision.

## Later

Higher ray counts and new effects, additional display targets, mobile-specific work pending devices, broad engine research and tooling unrelated to a release blocker. Keep shared-platform regression checks in place.
