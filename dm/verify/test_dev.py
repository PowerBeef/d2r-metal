"""Exercise checkout integration without launching the host or modifying the user's Git index."""

import shlex
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Workflow(unittest.TestCase):
    def test_actions(self):
        env = tomllib.loads((ROOT / ".codex/environments/environment.toml").read_text())
        self.assertEqual(env["setup"]["script"], "")
        actions = [shlex.split(a["command"]) for a in env["actions"]]
        self.assertCountEqual(
            actions,
            [["dm/verify/dev.sh", mode] for mode in ("doctor", "bootstrap", "quick", "ci", "native", "bench", "audio", "analysis")],
        )
        for action in actions:
            self.assertTrue((ROOT / action[0]).stat().st_mode & 0o111)
        config = tomllib.loads((ROOT / ".codex/config.toml").read_text())
        self.assertIs(config["mcp_servers"]["d2r-lldb"]["enabled"], False)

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
