"""Install or remove the checkout's temporary Neon integration without enabling it globally."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MARKET = "d2r-metal"
PLUGIN = "neon-delegate@d2r-metal"
BLOCKS = {
    ROOT / ".codex/config.toml": """
# The local marketplace supplies this skill. Worker runs also require local Git opt-in.
[plugins."neon-delegate@d2r-metal"]
enabled = true
""",
    ROOT / "AGENTS.md": """
## Temporary Neon delegation

Until December 21, 2026 at 00:00 Toronto time, if `git config --local --bool d2r.neon` is true, prefer the [Neon worker](plugins/neon-delegate/skills/neon-delegate/SKILL.md) for self-contained planning, implementation and review. Send only reviewed public excerpts or synthetic tasks. Keep private work, integration and verification local. Report unavailable delegation before substantial Codex fallback work. After the cutoff resume the normal workflow.
""",
}


def codex(*args, home=None):
    env = os.environ.copy()
    if home:
        env["CODEX_HOME"] = home
    return json.loads(
        subprocess.check_output(
            ["codex", "plugin", *args, "--json"], cwd=ROOT, env=env, text=True
        )
    )


def update_blocks(install):
    for path, block in BLOCKS.items():
        content = path.read_text()
        if install and block not in content:
            path.write_text(content + block)
        elif not install and block in content:
            path.write_text(content.replace(block, "", 1))


def install():
    from scripts.neon import check_window

    check_window(datetime.now(UTC))
    # The standard add command enables a plugin globally. Stage its cache in a
    # temporary profile, then enable it exclusively through the project config.
    codex("marketplace", "add", str(ROOT))
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    with tempfile.TemporaryDirectory() as tmp:
        codex("marketplace", "add", str(ROOT), home=tmp)
        source = Path(codex("add", PLUGIN, home=tmp)["installedPath"])
        target = home / source.resolve().relative_to(Path(tmp).resolve())
        if not target.exists():
            shutil.copytree(
                source, target, ignore=shutil.ignore_patterns("__pycache__")
            )
    update_blocks(True)
    subprocess.run(
        ["git", "config", "--local", "d2r.neon", "true"], check=True, cwd=ROOT
    )


def uninstall(registered):
    result = subprocess.run(
        ["git", "config", "--local", "--unset", "d2r.neon"], cwd=ROOT, check=False
    )
    if result.returncode not in (0, 5):
        raise RuntimeError("Cannot clear the local Neon opt-in")
    if registered:
        codex("remove", PLUGIN)
        codex("marketplace", "remove", MARKET)
    update_blocks(False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "uninstall"])
    args = parser.parse_args()
    markets = codex("marketplace", "list")["marketplaces"]
    roots = [Path(m["root"]).resolve() for m in markets if m["name"] == MARKET]
    if roots and roots != [ROOT]:
        parser.error("The marketplace name belongs to another directory")
    if args.action == "install":
        install()
    else:
        uninstall(bool(roots))
    print(f"Neon {args.action} complete. Start a fresh Codex thread to reload skills.")


if __name__ == "__main__":
    main()
