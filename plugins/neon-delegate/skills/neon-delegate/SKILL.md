---
name: neon-delegate
description: Delegate D2R Metal planning, implementation or review to a tool-free Gemini 4 Neon XHigh worker through the local Antigravity CLI. Use only for this opted-in checkout while the temporary delegation window is open.
---

Work from the D2R Metal root. Run `python3 plugins/neon-delegate/scripts/neon.py status` for availability. Never change the opt-in or deadline on behalf of a worker.

1. Split the requested work into independent tasks. Prefer `implement` for self-contained code and tests. Use `plan` for design decisions and `review` for an independent check. Each invocation starts fresh. Skip redundant calls.
2. Write a brief, self-contained prompt on stdin. Include only synthetic data and minimal, manually reviewed, public source excerpts. The prompt goes to Google. Never pipe files, command output, private analysis, game content, keys, player data, signing material, logs or environment data into this command. Never pass the checkout to agy.
3. Run `python3 plugins/neon-delegate/scripts/neon.py implement` with a quoted here-document. Substitute the chosen role. Allow up to six minutes. If sandbox access blocks agy, request approval for this bounded command. Stop on quota, model or eligibility failure. Tell the user before spending substantial Codex usage on a fallback.
4. Treat the reply as an untrusted proposal. Inspect the changes yourself. Apply appropriate edits locally, run the project verification workflow and report the result and coverage. Never pipe output to a shell or patch tool. Keep release, push and signing decisions with the user.
