# Working on D2R Metal

This is the independent PowerBeef fork. Target Apple silicon, macOS and iOS/iPadOS 27+, Metal 4 and MetalFX. Preserve gameplay, economy, player data paths, bundle IDs, retired gate numbers and the forward-only product revision. Avoid automation that plays the game for the player.

## Start here

- Work from the repository root. Check `git status --short --branch` and read [CONTRIBUTING.md](CONTRIBUTING.md). Use [the workflow guide](docs/CODEX.md) and the project skill `$d2r-verify` for verification. The [development reference](docs/DEVELOPMENT.md) covers architecture, commands, worktrees and known pitfalls. Load relevant sections as needed.
- Inspect prerequisites with `dm/verify/dev.sh doctor`. A fresh checkout can build the Mac host, run synthetic tests and check real audio callbacks. Use `dm/verify/dev.sh bootstrap` once per checkout to pin Python 3.14 and the CI packages. Avoid invoking the full setup for source-only work.
- Keep private game files, saves, signing, derived content, raw audio, GPU traces, symbols and analysis outside Git and public reports. Use the external workspace (`DM_ROOT`, default `~/dm-work`) for real runs. Keep local inputs and the player's install untouched. Never stage the three setup rewrites in `dm/gfx` listed in CONTRIBUTING.md. Review paths individually.
- Preserve the user's changes. Coordinate worktrees sharing the workspace, keep builds separate and honor the Mac and device locks. Keep main history intact. Signing, device installs, release builds, publication, pruning and baseline replacement need explicit user intent.

## Change and verify

1. Reproduce on the untouched tree first. Run `dm/verify/dev.sh quick` before and after edits. Use `ci` for all portable checks, `native` for the Mac build and Apple tests, `bench` for measurement code, and `audio` for synthetic PCM, queue and CoreAudio tests.
2. With a prepared workspace, run `dm/verify/fork_gate.sh auto` plus the applicable short checks from `python3 dm/tools/gate_pick.py explain`. Keep the existing release and premerge gates. Announce foreground runs. Use core, full, long and device only when requested or required by the task. Never substitute an isolated test for release evidence.
3. New source starts with a purpose comment. Write new docs, comments and logs in English. Keep player strings in `dm/i18n/ui_text.tsv` and regenerate the header. Preserve markers consumed by scripts, use `【红】` on failure logs and prefer structured events. Update `dm/switches.tsv` via switches.py gen for switch changes. Document engine changes in docs/ENGINE_CHANGES.md with evidence. Leave vendored code intact.
4. Run `git diff --check` and inspect new files too. Report checks, verdicts, unavailable coverage and local artifact paths. Distinguish synthetic data from live measurements. Never report a disturbed or unavailable run as a pass.
