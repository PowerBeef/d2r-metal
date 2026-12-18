# Working on D2R Metal

This is the independent PowerBeef fork. Target Apple silicon, macOS and iOS/iPadOS 27+, Metal 4 and MetalFX. Preserve gameplay, economy, player data paths, bundle IDs, retired gate numbers and the forward-only product revision. Avoid automation that plays the game for the player.

## Start here

- For release work, read the [Mac roadmap](docs/ROADMAP.md#current-work) first. Resume the current item unless the user changes priorities. Record new ideas under Later and update the handoff at a pause or milestone. Keep private evidence outside Git.
- The active Mac development target is 1.0.35.0. Start live work with `dm/verify/dev.sh mac-status` and use the [active Mac commands](docs/CODEX.md#active-mac-development). Build and test the versioned source. Keep older workspace contents for reference and rollback. Do not run setup, regenerate products or renew baselines against them.
- Work from the repository root. Check `git status --short --branch` and read [CONTRIBUTING.md](CONTRIBUTING.md). Use [the workflow guide](docs/CODEX.md) and the project skill `$d2r-verify` for verification. The [development reference](docs/DEVELOPMENT.md) covers architecture, commands, worktrees and known pitfalls. Load relevant sections as needed.
- Inspect prerequisites with `dm/verify/dev.sh doctor`. A fresh checkout can build the Mac host, run synthetic tests and check real audio callbacks. Use `dm/verify/dev.sh bootstrap` once per checkout to pin Python 3.14 and the CI packages. Avoid invoking the full setup for source-only work.
- Keep private game files, saves, signing, derived content, raw audio, GPU traces, symbols and analysis outside Git and public reports. Use the external workspace (`DM_ROOT`, default `~/dm-work`) for real runs. Keep local inputs and the player's install untouched. Never stage the three setup rewrites in `dm/gfx` listed in CONTRIBUTING.md. Review paths individually.
- Preserve the user's changes. Coordinate worktrees sharing the workspace, keep builds separate and honor the Mac and device locks. Keep main history intact. Signing, device installs, release builds, publication, pruning and baseline replacement need explicit user intent.
- Prefer Skydive computer use for visible Mac QA when available. Follow the [interactive check](docs/CODEX.md#interactive-mac-checks) on an isolated test copy. Use the harness for state assertions and reproducible scenarios. Keep interactive input and screen capture out of timed measurements.

## Change and verify

1. Reproduce on the untouched tree first. Run `dm/verify/dev.sh quick` before and after edits. Use `ci` for all portable checks, `native` for the Mac build and Apple tests, `bench` for measurement code, and `audio` for synthetic PCM, queue and CoreAudio tests.
2. Use `python3 dm/tools/gate_pick.py explain` to select the short checks. Run `dm/verify/dev.sh mac-verify` and the suggested Mac checks on the active profile. Run `dm/verify/fork_gate.sh auto` and its additional checks with a prepared workspace matching the release checkout. Keep the existing release and premerge gates. Announce foreground runs. Use core, full, long and device only when requested or required by the task. Keep release evidence separate.
3. New source starts with a purpose comment. Write new docs, comments and logs in English. Keep player strings in `dm/i18n/ui_text.tsv` and regenerate the header. Preserve markers consumed by scripts, use `【红】` on failure logs and prefer structured events. Update `dm/switches.tsv` via switches.py gen for switch changes. Document engine changes in docs/ENGINE_CHANGES.md with evidence. Leave vendored code intact.
4. Run `git diff --check` and inspect new files too. Report checks, verdicts, unavailable coverage and local artifact paths. Distinguish synthetic data from live measurements. Never report a disturbed or unavailable run as a pass.

## Temporary Neon delegation

Until December 21, 2026 at 00:00 Toronto time, if `git config --local --bool d2r.neon` is true, prefer the [Neon worker](plugins/neon-delegate/skills/neon-delegate/SKILL.md) for self-contained planning, implementation and review. Send only reviewed public excerpts or synthetic tasks by default. With explicit user authorization, the [Stage 6 reviewer](plugins/neon-delegate/TEAM.md#review-three-gameplay-frames) may also inspect three manually selected gameplay crops. Exclude personal data and keep full captures, other private work, integration and verification local. Report unavailable delegation before substantial Codex fallback work. After the cutoff resume the normal workflow.
