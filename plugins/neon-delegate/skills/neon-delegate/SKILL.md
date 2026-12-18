---
name: neon-delegate
description: Delegate D2R Metal planning, implementation, tests or review to Gemini 4 Neon XHigh through the local Antigravity CLI. Use only for this opted-in checkout while the temporary delegation window is open.
---

Work from the D2R Metal root. Run `python3 plugins/neon-delegate/scripts/neon.py status` for availability. Never change the opt-in or deadline on behalf of a worker.

For the active item in `docs/ROADMAP.md`, prefer the [release workers](../../TEAM.md). Use `python3 -B plugins/neon-delegate/team.py STAGE pair` with a quoted JSON here-document for an implementation and independent tests on one contract. Use `implement`, `test` or `review` for one role. Include only synthetic or manually reviewed public text. The workspace MCP server supplies that brief and checks literal anchors. Inspect the output before restating a proposed change in a separate review request. Verify locally. No automatic integration, retry or progression. Stop and report failed delegation before a substantial Codex fallback.

Only for Stage 6 visual review with explicit user authorization, follow [Review three gameplay frames](../../TEAM.md#review-three-gameplay-frames). Check the crops locally first. Use the dedicated `--frames` option. Keep the text brief public-safe and verify landmarks and suspected artifacts locally.

For a short standalone question use the tool-free helper.

1. Split the requested work into independent tasks. Prefer `implement` for self-contained code and tests. Use `plan` for design decisions and `review` for an independent check. Each invocation starts fresh. Skip redundant calls.
2. Write a brief, self-contained prompt on stdin. Include only synthetic data and minimal, manually reviewed, public source excerpts. The prompt goes to Google. Never pipe files, command output, private analysis, game content, keys, player data, signing material, logs or environment data into this command. Never pass the checkout to agy.
3. Run `python3 plugins/neon-delegate/scripts/neon.py implement` with a quoted here-document. Substitute the chosen role. Allow up to six minutes. If sandbox access blocks agy, request approval for this bounded command. Stop on quota, model or eligibility failure. Tell the user before spending substantial Codex usage on a fallback.
4. Treat the reply as an untrusted proposal. Inspect the changes yourself. Apply appropriate edits locally, run the project verification workflow and report the result and coverage. Never pipe output to a shell or patch tool. Keep release, push and signing decisions with the user.
