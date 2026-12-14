# Codex development and verification

Start from the checkout root. [AGENTS.md](../AGENTS.md) is the short project policy. Use the [development reference](DEVELOPMENT.md) for architecture and the [contribution rules](../CONTRIBUTING.md) for landing changes. Measurements and machine paths in historical notes need local confirmation.

## Daily workflow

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
| `native` | Mac host build, synthetic iOS tests, Swift launcher core, Metal formats, graphics and selected host tests |
| `bench` | Analysis, attribution, boot history, picture tests and route parsing |
| `audio` | Synthetic PCM, routing, queue, ThreadSanitizer, suspend and resume with real CoreAudio callbacks |

These checks use an empty per-run `DM_ROOT`. Look under the printed `artifacts/<mode>.<suffix>` for logs. The quick gate also writes `work/run/gate/latest/summary.json` and per-step logs, JSON and JUnit. Record unavailable coverage even with exit 0. HUD generation needs resources and address checking needs private symbols. Some tests need loopback sockets. SwiftPM, Metal and CoreAudio may need access to the host outside a restricted sandbox. Request just the access the command needs. Keep network, feed and game installation tests opt-in.

### Private analysis tools

Use [the analysis guide](../dm/tools/re/README.md) for the separate Python 3.13 and Ghidra installation. Run `dm/tools/re/re.sh doctor` and `dm/verify/dev.sh analysis` or choose **Ghidra self-test**. This test uses a disposable ARM64 fixture. Keep program data, notes and checkpoints outside the checkout. Checkpoint before major changes and verify recovery on a copy.

### Editor and Codex setup

- The [repository skill](../.agents/skills/d2r-verify/SKILL.md) can be invoked with `$d2r-verify`. The [local environment](../.codex/environments/environment.toml) exposes eight explicit actions. Setup is intentionally empty. Choose bootstrap once per worktree. All actions also work from the terminal.
- Run `make -C dm/host compdb` on macOS to regenerate the ignored root `compile_commands.json` after moving the checkout or changing sources, SDK or flags. It uses the same flags and source list as dmhost. Pass the same build variables, including optional movie support. Use clangd for navigation and Clang or Make to confirm diagnostics.
- [Pyright](../pyrightconfig.json) targets Python 3.14 and the isolated environment. Run Pyright and Ruff on the edited Python files. Address existing diagnostics incrementally before making whole-tree checks blocking. Optional analysis packages belong in their own environment.
- The only [project MCP entry](../.codex/config.toml) is the optional disabled LLDB bridge. Follow [debugging](../dm/verify/debugging.md) for a local session. Keep live-game tooling opt-in and local. Keep signing files, keys, raw captures and generated content outside the checkout. Check new files as well as tracked diffs.
- Codex references cover [project configuration](https://developers.openai.com/codex/config-basic/), [local environments](https://developers.openai.com/codex/app/local-environments/), [skill discovery](https://developers.openai.com/codex/skills/) and [MCP](https://developers.openai.com/codex/mcp/).

## With a prepared game workspace

Follow [dependencies](DEPENDENCIES.md) and [game files](GAME_FILES.md). Use the correct workspace and its Python for all live work. The shell below assumes setup has succeeded.

```bash
export DM_ROOT="${DM_ROOT:-$HOME/dm-work}"
source "$DM_ROOT/build/cache/dm/venv/bin/activate"
python3 dm/tools/gate_pick.py explain
dm/verify/fork_gate.sh auto
```

Run the short checks printed for the change too. The [fork gate](../dm/verify/FORK_GATE.md) explains the tiers. Run `dm/verify/premerge.sh` before landing. An app rebuild or release needs `quick unit core full` on the clean committed revision and `python3 dm/tools/gate_pick.py passed`. Preserve the separate long and device tiers. Confirm the target, signing and install scope before changing a device or the player's install. Follow [Mac](MAC.md), [launcher](LAUNCHER.md) and [iOS](../dm/ios/README.md) procedures. Verify signatures, launch, resources and save continuity on the intended target. Keep publication separate.

Use the existing Mac and device locks. The scenario runner and benchmark harness take them for windowed runs. Announce foreground activity. Use separate output directories per worktree. Regenerate checkout-specific indexes and follow [worktree setup](DEVELOPMENT.md#project-workflow) for locally generated files. Avoid copying signing state or running setup automatically in fresh worktrees.

### Benchmark and audio evidence

1. Choose a fixed save, route, picture, backend and primary metric. Run an A/A control, then an interleaved A/B with six runs per side. Record revision, dirty state, hardware, OS, toolchain, thermal conditions and focus changes. Use `--keep` on cited comparisons. Inspect segment medians, B minus A, confidence intervals and the corrected regression verdict. Do not renew baselines automatically.
2. Use a separate run for profiling, GPU capture or validation. See [benchmarks](../dm/verify/bench/README.md). Invalid arguments exit 2. An unjudged run exits 3. Incomplete comparisons and disturbed attempts must stay out of the benchmark ledger.
3. Run `dm/verify/dev.sh game-audio` for an undisturbed interval with advancing callbacks and no new underruns. Use `dm/verify/dev.sh capture` separately for private PCM analysis. Both run in front and need the warlock fixture. Check dialogue, stereo cues, music, interruptions and route changes on the actual output device. See [audio QC](../dm/verify/AUDIO.md).

## Assessing a new game build

The supported Switch update remains **1.0.34.0** (`v2228224`, engine 3.3.94012). The launcher recognizes a 1.0.35.0 filename (`v2293760`) and warns early. A package title or filename cannot establish the program build.

Keep an unmodified candidate in a separate private directory. Supply its extracted Update directory or direct parent to the read-only comparison.

```bash
artifacts/ci-venv/bin/python dm/tools/check_update.py "/path/to/candidate/Update"
```

The RESULT record compares SHA-256 for ExeFS/main, sdk and subsdk0, requires RomFS/data/build_manifest.psv, compares 18 required archive sizes and lists extra archives. Exit codes are 0 for MATCH, 1 for DIFFERENT, 2 for ERROR and 3 for INCOMPLETE. Missing files take precedence over differences. Matching archive sizes cannot establish identical contents. Additional language archives are allowed. Keep the report private.

Before declaring support, verify the candidate's build identity and every layout-dependent use, check host and resource compatibility, and regenerate version-specific tables, symbols and caches in an isolated workspace. Keep the known-good build reproducible. Validate rewrite equivalence, boot, save round trips on copies, expansion content, rendering, sound and the complete release gate. Establish separate performance and visual evidence for each version. Update the launcher, installer, host expectations, product metadata and docs together only when validated.
