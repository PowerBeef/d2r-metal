---
name: d2r-verify
description: Select and run D2R Metal checks, diagnose test failures, compare performance, or investigate audio regressions. Use for this repository's verification work, including fresh checkouts without a game workspace.
---

Run from the checkout root. Read AGENTS.md and docs/CODEX.md. Start with git status and dm/verify/dev.sh doctor. Missing private inputs leave independent checks usable. Bootstrap the pinned environment when needed.

1. Reproduce the issue on the current tree before editing. Use dm/verify/dev.sh quick for source changes, ci for tool and gate changes, native for host, launcher, Metal formats or iOS shell changes. Inspect the printed log directory. Retry capability failures with the specific permission needed. Never label an unavailable check as passed.
2. On a prepared workspace, activate its Python, run dm/verify/fork_gate.sh auto, and run the applicable short checks printed by dm/tools/gate_pick.py explain. For a failed gate inspect summary.json and the failed step's log.txt and result.json. Keep real runs in the external workspace. Preserve the Mac game lock.
3. For performance, first run dm/verify/dev.sh bench. Read dm/verify/bench/README.md. Choose a timed route and primary metric before measuring. Use six interleaved runs per side, match picture and backend, and check thermal state, missing segments and disturbances. Use --keep for evidence. Report per-segment medians, B minus A, confidence intervals and significance. Reserve regression claims for judged results. Separate profiling and capture from timing.
4. For audio, run dm/verify/dev.sh audio. Follow dm/verify/AUDIO.md to distinguish downmix, queue, callback, underrun, PCM and listening evidence. Never use a PCM dump run as a timing reference.
5. Report commands, verdicts, skipped coverage, revision, local evidence paths and next steps. Keep private output local. Renew baselines or perform signing, device installs, uploads and releases only on request.
