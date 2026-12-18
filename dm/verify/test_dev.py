"""Exercise checkout integration without launching the host or modifying the user's Git index."""

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Workflow(unittest.TestCase):
    def test_regression_missing_product_and_empty_gate_table(self):
        with tempfile.TemporaryDirectory(prefix="rewrite test ") as tmp:
            out = Path(tmp) / "fixture"
            out.mkdir()
            fake = Path(tmp) / "tools"
            fake.mkdir()
            # Only exercise the shell driver's exit handling. No compiler or game input is required.
            cc = fake / "cc"
            cc.write_text('#!/bin/sh\nprintf \'#!/bin/sh\\ntest "$#" = 1 && test -f "$1"\\n\' > "$3"\nchmod +x "$3"\n')
            cc.chmod(0o700)
            env = dict(os.environ, DM_ROOT=tmp, DM_PY="/usr/bin/true", PATH=f"{fake}:{os.environ['PATH']}")
            cmd = ["/bin/bash", str(ROOT / "dm/verify/regress.sh"), str(out), "sample"]
            result = subprocess.run(cmd, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("missing rewrite output", result.stdout)
            self.assertNotIn("unbound variable", result.stderr)
            for ext in ("patched.bin", "fixups.tsv", "sites.tsv", "gates.tsv"):
                (out / f"sample.{ext}").touch()
            result = subprocess.run(cmd, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("REGRESS OK", result.stdout)

    def test_actions(self):
        env = tomllib.loads((ROOT / ".codex/environments/environment.toml").read_text())
        self.assertEqual(env["setup"]["script"], "")
        actions = [shlex.split(a["command"]) for a in env["actions"]]
        self.assertCountEqual(
            actions,
            [["dm/verify/dev.sh", mode] for mode in (
                "doctor", "storage", "bootstrap", "quick", "ci", "mac", "native", "bench", "audio", "analysis",
                "mac-status", "mac-build", "mac-verify", "mac-check", "mac-menus", "mac-repair", "mac-bench", "game-audio", "capture",
            )],
        )
        for action in actions:
            self.assertTrue((ROOT / action[0]).stat().st_mode & 0o111)
        config = tomllib.loads((ROOT / ".codex/config.toml").read_text())
        self.assertIs(config["mcp_servers"]["d2r-lldb"]["enabled"], False)

    def test_private_mac_profile(self):
        with tempfile.TemporaryDirectory(prefix="Mac test ") as tmp:
            home = Path(tmp).resolve()
            repo = home / "test checkout"
            script = repo / "dm/verify/dev.sh"
            script.parent.mkdir(parents=True)
            shutil.copy2(ROOT / "dm/verify/dev.sh", script)
            # Exercise dispatch independently of available space on the CI host.
            guard = repo / "dm/tools/workspace_storage.py"
            guard.parent.mkdir()
            guard.write_text('import sys\nprint("checked", sys.argv[-1])\n')
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "DM_"))}
            env.update(HOME=str(home), GIT_CONFIG_NOSYSTEM="1")
            subprocess.run(["git", "init", "-q"], cwd=repo, env=env, check=True)
            pin = "1.0.35.0@1.2.34567-r89"

            def select(value, op="--replace-all"):
                subprocess.run(["git", "config", "--local", op, "d2r.macProfile", value],
                               check=True, cwd=repo, env=env)

            def run(expected, *args, **variables):
                result = subprocess.run([str(script), *args], cwd=repo, env=env | variables, text=True, capture_output=True)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if expected:
                    self.assertNotIn("driver ran", result.stdout)
                return result.stdout

            run(3, "mac-status")
            for invalid in ("", "../old", "1.0.34.0@1.2.34567-r89", pin + "/extra"):
                select(invalid)
                run(2, "mac-status")
            select(pin)
            select(pin, "--add")
            run(2, "mac-status")
            select(pin)
            select("", "--add")
            run(2, "mac-status")
            select(pin)
            run(3, "capture")
            root = home / "dm-work/versions/1.0.35.0"
            py = root / "build/cache/dm/venv/bin/python"
            marker = root / "build/port/dm/PRODUCT"
            driver = root / "re/port-tools/mac_dev.py"
            for path in (py, marker, driver):
                path.parent.mkdir(parents=True, exist_ok=True)
            py.symlink_to(sys.executable)
            marker.write_text("1.2.34567-r88\n")
            driver.write_text('import os, sys\nprint("driver ran", os.environ["DM_ROOT"], *sys.argv[1:])\n')
            run(1, "mac-build")
            marker.write_text("1.2.34567-r89\n")
            run(2, "game-audio", DM_ROOT=str(home / "dm-work"))
            for action in ("mac-status", "mac-verify", "mac-qa", "mac-menus", "mac-bench", "game-audio", "capture", "analysis"):
                self.assertIn(f"driver ran {root} {action}", run(0, action))
            self.assertIn("mac-check --item-notes", run(0, "mac-check", "--item-notes", DM_ROOT=str(root)))
            self.assertIn("checked build", run(0, "mac-build"))
            self.assertIn("checked verify", run(0, "mac-verify"))
            self.assertIn("checked audio", run(0, "mac-qa", "--record"))
            guard.write_text('raise SystemExit(1)\n')
            for action in ("mac-build", "mac-verify", "capture"):
                run(1, action)
            run(1, "mac-qa", "--record")
            run(0, "mac-status")
            guard.write_text('raise SystemExit(0)\n')
            original = driver.with_suffix(".orig")
            driver.rename(original)
            driver.symlink_to(original)
            run(1, "mac-build")

    def test_release_checks_do_not_use_pinned_workspaces(self):
        with tempfile.TemporaryDirectory(prefix="gates with spaces ") as tmp:
            home = Path(tmp).resolve()
            repo = home / "checkout"
            ref, separate = home / "dm-work", home / "release"
            active = ref / "versions/1.0.35.0"
            active.mkdir(parents=True)
            (home / "alias").symlink_to(ref, target_is_directory=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "DM_"))}
            env.update(HOME=str(home), GIT_CONFIG_NOSYSTEM="1")
            subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env)
            for name in ("tools/gate_pick.py", "verify/premerge.sh", "verify/fork_gate.sh"):
                path = repo / "dm" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / "dm" / name, path)

            def invoke(*command, work=None):
                return subprocess.run(command, cwd=repo, text=True, capture_output=True,
                                      env=env if work is None else env | {"DM_ROOT": str(work)})

            guard = (sys.executable, "dm/tools/gate_pick.py", "workspace")
            self.assertEqual(invoke(*guard).returncode, 0)
            self.assertEqual(invoke("git", "config", "--local", "d2r.macProfile", "selected").returncode, 0)
            self.assertEqual(invoke(*guard, work=separate).returncode, 0)
            for work in (None, ref, active, home / "alias"):
                for script, args in (("fork_gate", ("auto",)), ("premerge", ())):
                    result = invoke("bash", f"dm/verify/{script}.sh", *args, work=work)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("mac-verify", result.stdout)
                    self.assertIn(script.upper().replace("_", "") + " RED", result.stdout)
            for path in (ref, active, separate):
                self.assertFalse((path / "run").exists())

    def test_scenario_arguments(self):
        with tempfile.TemporaryDirectory(prefix="checkout with spaces ") as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "tools/scenario.py").write_text(
                "import sys\nfrom pathlib import Path\n"
                "assert sys.argv[1:-1] == ['run', '--backend', 'cli', '--headless']\n"
                "print(Path(sys.argv[-1]).read_text().strip())\n"
            )
            (root / "one two.scn").write_text("name test1\n")
            (root / "a'b.scn").write_text("name test2\n")
            (root / "front.scn").write_text("name test3\nfront focus\n")
            gate = (ROOT / "dm/verify/fork_gate.sh").read_text()
            functions = gate[gate.index("split_scenarios() {") : gate.index("export -f par_scenarios")]
            script = (
                functions
                + """
DM=$1
split_scenarios "$DM/"*.scn
[ "${#front[@]}" = 1 ] && [ "${front[0]}" = "$DM/front.scn" ] || exit 1
par_scenarios cli 2 "${headless[@]}"
"""
            )
            result = subprocess.run(["bash", "-uc", script, "_", tmp], check=True, capture_output=True, text=True)
            self.assertCountEqual(result.stdout.splitlines(), ["name test1", "name test2"])

    def test_private_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:

            def git(*args):
                return subprocess.run(["git", *args], cwd=tmp, check=True, capture_output=True, text=True)

            git("init", "-q")
            Path(tmp, ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
            for name in [
                "prod.keys",
                "Title.KEYS",
                "MyKeys-v1.zip",
                "copy.Nsp",
                "file.xCi",
                "output.pcm",
                "frame.gputrace/info",
                "run.nvncap.1",
                "private-work/re/snap/main-test/manifest.json",
                "private-work/re/recovered/copy-1/re/names.tsv",
                "fixture.rep/idata/example",
                "fixture.gzf",
            ]:
                git("check-ignore", "--", name)
            Path(tmp, "TestKeys.zip").write_text("fake")
            git("add", "-f", "TestKeys.zip")
            result = subprocess.run(
                ["bash", str(ROOT / "dm/tools/git-hooks/pre-commit")],
                cwd=tmp,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("TestKeys.zip", result.stdout)


if __name__ == "__main__":
    unittest.main()
