# Antigravity release team

Use this checkout from Terminal with Python 3.11+ and the signed-in Antigravity CLI. The team runner uses no Codex API or Codex session. The existing [local opt-in and removal procedure](README.md) also controls this runner. The operator keeps one [roadmap item](../../docs/ROADMAP.md) active. There is no unattended loop.

## Start

```sh
python3 -B plugins/neon-delegate/scripts/neon.py status
python3 -B plugins/neon-delegate/team.py 1 pair --starter
```

The second command starts two Neon workers on a synthetic C recorder contract. Skip it if you already have the pilot outputs. Substitute a stage number from 1 to 8 to exercise that stage's starting contract. A starter is an independent prototype, never evidence that the stage passed.

Keep assignments small. In the pilot, one request covering a complete asynchronous writer and one covering its full test suite exceeded the five-minute window. A single file-offset function fit. Split the remaining work into callback order, draining on close, write failures and final publication. Give both workers exactly the same signatures and state transitions. Use the single-role form when one deliverable is already available.

For actual work, agree on an interface and paste a short JSON task in place of `--starter`. Use synthetic examples or minimal, manually reviewed public source excerpts only. Label excerpts with identifiers. Keep input under 48 KiB. No automatic redaction is performed. Never pipe a file, diff, private evidence, command output or a whole repository. The CLI sends supplied material to Google and can retain history.

```sh
python3 -B plugins/neon-delegate/team.py 1 pair <<'TASK'
{"task":"Use the supplied public signature. Draft the smallest change to ensure the writer handles an error on GPU completion. Include an exact before/after anchor. Identify missing context rather than inventing fields.","excerpts":{"callback":"static void fr_done(int i)","call":"fr_done(fr_i);"}}
TASK
```

1. Choose `pair` for concurrent implementation and independent tests, or just `implement` or `test`. Both roles see the same brief in different workspaces. The first line gives a fresh, ignored folder under `artifacts/neon/`. Inspect `implement.md` and `test.md` as untrusted text. A failure can leave a partial result. Rerun only the missing role after resolving the cause.
2. Compare both proposals against the actual source. For the independent `review` role, paste a manually checked, public-safe description or synthetic excerpt. Output stays in a new folder. The reviewer receives no automatic access to earlier proposals.
3. Integrate only reviewed edits locally. Run [project checks](../../docs/CODEX.md) on the appropriate source. Save the tested revision, settings, verdict, gaps and next action. No generated reply is executed, applied, committed or published by this runner. A receipt confirms tool delivery only.

```sh
python3 -B plugins/neon-delegate/team.py 1 review <<'TASK'
{"task":"Review this synthetic change. Use check_edit on the anchor. Find a counterexample and propose a deterministic local test.","excerpts":{"change":"Close the files when the capture window ends if the serial writer queue is empty."}}
TASK
```

## Review three gameplay frames

Use this option only when the user has authorized sharing gameplay images with Google. The CLI can retain history. Review the pixels locally and exclude player names, chat, personal information and unrelated content. Never point the CLI at a checkout or recording directory. Use the project Python with Pillow. Choose absolute paths to three ordered, matching RGB PNG crops from the active `~/dm-work/versions/1.0.35.0/run` tree. Use at most 1,048,576 pixels and 4 MiB per image.

```sh
artifacts/ci-venv/bin/python -B plugins/neon-delegate/team.py 6 review \
  --frames "$before" "$middle" "$after" <<'TASK'
{"task":"Describe two shared landmarks and their movement. Locate any middle-only patch and describe its color and size. State uncertainty.","excerpts":{}}
TASK
```

Only this review mode gives the agent a file viewer. It stages three numbered copies rebuilt from RGB pixels in a temporary workspace. The source paths, PNG metadata and original recordings stay out of the brief. The reply goes under the active run directory in `neon-reviews`. Check its landmarks against the actual images, including a known positive control. Treat inaccessible images, wrong landmarks and a missing reply as unjudged. The [local scan](../../dm/verify/debugging.md#edge-flashes-during-motion) and inspection of consecutive tickets remain necessary.

## Time limits

Each team job now allows up to ten minutes per worker, including reasoning and tool use. Even a short independent review hit the original five-minute limit after retrieving the brief. The runner shortens the timeout near the subscription cutoff. An MCP receipt without a response is an incomplete assignment. Preserve the local test results and report the missing review.

## Research and local verification

| Stage | Delegate to Gemini | Prove locally |
| --- | --- | --- |
| 1 | Writer lifetime, ordered payloads, injected failure tests | Check [Metal feedback errors](https://developer.apple.com/documentation/metal/mtl4commitfeedback/error) and [group completion](https://developer.apple.com/documentation/dispatch/dispatchgroup). Exercise late feedback after sealing, short writes, missing frames, then a real capture. |
| 2 | Identity checks, build prerequisite tests | Check `mac-status`, `doctor` and `mac-verify`. Restore the Metal compiler before regeneration. Follow the [new build checklist](../../docs/CODEX.md#assessing-a-new-game-build). Compare the exact tested files. |
| 3 | Interrupted upgrade and rollback state tests | Use the [launcher tests](../../docs/LAUNCHER.md#for-maintainers) on isolated installs. Check recovery and a save round trip before changing public version support. |
| 4 | Startup outcome classifier and wait-limit tests | Compare real cold launches, warm repeats and forced backlog. Measure first-use stalls. Verify in-game state even after exit zero. |
| 5 | Submission accounting, ring reuse and fault diagnostics | Check [Metal synchronization](https://developer.apple.com/documentation/metal/resource-synchronization) and [Xcode captures](https://developer.apple.com/documentation/xcode/metal-debugger). Keep validation separate from performance. No M4 Max claim from the M6. |
| 6 | Synthetic pixel detectors, negative controls and explicitly authorized frame reviews | Inspect [motion inputs](https://developer.apple.com/documentation/metalfx/mtlfxframeinterpolatorbase/motiontexture), history and edge triplets privately. Separate real texture faults from generated frames. |
| 7 | PC repair assertions, audio interval and pacing tests | Use the [benchmark guide](../../dm/verify/bench/README.md) and [audio QC](../../dm/verify/AUDIO.md). Keep real-time callbacks free of blocking work. See [Apple's audio guidance](https://developer.apple.com/library/archive/qa/qa1715/_index.html). |
| 8 | Evidence consistency and release-note drafts using verified public claims | Preserve [the full gate](../../dm/verify/FORK_GATE.md). Check update, self-update, signing and [notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) only within approved release work. |

## Scope and troubleshooting

The launcher creates an isolated project per role with a [workspace plugin](https://antigravity.google/docs/build-plugins/), a [custom agent](https://antigravity.google/docs/subagents/), shared and stage-specific skills, and a [workspace stdio MCP server](https://antigravity.google/docs/cli/mcp/). The server exposes only `release_stage` and `check_edit`. The latter counts literal matches in an assigned excerpt. It cannot validate correctness or edit files. The workspace receives no checkout or private profile. The server has no command or arbitrary path interface. The runner uses the signed-in CLI profile, not a separate Google identity.

Each role is selected explicitly with `--agent`. The runner checks model and effort, both quota windows and the Toronto deadline. [AI credit overages](https://antigravity.google/docs/cli/credits/) are disabled per session. It uses [scoped permissions](https://antigravity.google/docs/permissions/) and an embedded CLI server. No global plugin install, remote workspace, shell grant or external MCP token is required. The CLI's general slash commands can behave like prompts in print mode. Use the status helper for availability.

Run `agy plugin validate plugins/neon-delegate/antigravity --strict --json` for static validation. The plugin lists zero bundled servers because the launcher creates `.agents/mcp_config.json` separately in each disposable workspace. Run `python3 -B dm/verify/test_neon_team.py` to test the transport and limits offline. If a model, quota or receipt check fails, stop and inspect the cause. Do not substitute another model or turn on extra credits. The helper refuses new jobs from **21 December 2026, 00:00 Toronto time**. Private verification and local review can continue after that.
