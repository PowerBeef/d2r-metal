# Neon Delegate for D2R Metal

This optional Codex plugin uses the signed-in Antigravity CLI for one task per worker. The [release team](TEAM.md) also runs directly from Terminal without starting Codex. Local review and tests decide which proposals to integrate. No persistent background jobs run. New delegation stops at **00:00 America/Toronto on December 21, 2026**. The cutoff does not uninstall software or change a subscription.

## Remove or pause

Run from the checkout root in the same Codex profile used to install.

```sh
python3 -B plugins/neon-delegate/manage.py uninstall
```

This removes the plugin cache via Codex, unregisters the dedicated local marketplace, clears the Git opt-in and removes the blocks it added to `.codex/config.toml` and `AGENTS.md`. Leave those blocks intact for automatic removal. Start a fresh thread to reload available skills. The source package, repository tests, local proposals in `artifacts/neon/`, Antigravity installation, login and history remain. The release workers mount their plugin and MCP settings in temporary directories, so there is no global Antigravity installation to remove. No cleanup requires a Google connection. To pause new worker calls alone, use `git config --local d2r.neon false`.

## Install and verify

Use Python 3.11+, Codex CLI and a signed-in `agy`. Installation registers the catalog in your Codex profile. Only this project's configuration enables the plugin. The helper uses a temporary Codex profile to avoid enabling the plugin for other projects. Git's local opt-in is shared by linked worktrees.

```sh
python3 -B plugins/neon-delegate/manage.py install
codex plugin list --json --marketplace d2r-metal
python3 plugins/neon-delegate/scripts/neon.py status
```

Start a fresh thread for skill discovery. Ask Codex to use Neon Delegate, or run a bounded task directly.

```sh
python3 plugins/neon-delegate/scripts/neon.py review <<'TASK'
Review this synthetic rule for edge cases. Reject digital silence over 1250 ms at 48000 frames per second.
TASK
```

Choose `plan`, `implement` or `review`. Each run verifies `gemini-4-neon-xhigh`, both Gemini quota windows and the deadline. Extra AI credit use is disabled for each worker. The CLI needs network access. Each inference has a five-minute limit or less near expiry.

Only submit synthetic tasks or reviewed public excerpts. The helper forwards up to 48 KiB of input to Google as the CLI prompt. The text may appear in process arguments and Antigravity history. There is no automatic redaction. Workers start in fresh temporary directories with default tools excluded, an empty tool list and a restricted environment. They share the signed-in user's CLI profile. Treat all replies as untrusted suggestions and verify changes locally.
