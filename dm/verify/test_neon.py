"""Verify the optional Neon worker offline, including refusal before any model call."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[2]


def local_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / "plugins/neon-delegate" / path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


neon = local_module("neon", "scripts/neon.py")
manage = local_module("neon_manager", "manage.py")


class Removal(unittest.TestCase):
    def test_clean_uninstall_and_retry(self):
        with tempfile.TemporaryDirectory(prefix="temporary checkout ") as tmp:
            repo = Path(tmp).resolve()
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(HOME=tmp, GIT_CONFIG_NOSYSTEM="1")
            blocks = {repo / path.relative_to(ROOT): block for path, block in manage.BLOCKS.items()}
            for path in blocks:
                path.parent.mkdir(exist_ok=True)
                path.write_text("# Existing settings\n")
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(manage, "ROOT", repo),
                patch.object(manage, "BLOCKS", blocks),
                patch.object(manage, "codex") as codex,
            ):
                subprocess.run(["git", "init", "-q", str(repo)], check=True)
                git = ["git", "-C", str(repo), "config", "--local"]
                subprocess.run([*git, "d2r.neon", "true"], check=True)
                subprocess.run([*git, "d2r.macProfile", "untouched"], check=True)
                manage.update_blocks(True)
                manage.update_blocks(True)
                for path, block in blocks.items():
                    self.assertEqual(path.read_text().count(block), 1)
                    with path.open("a") as f:
                        f.write("# Later edit\n")
                manage.uninstall(True)
                manage.uninstall(False)
                self.assertEqual(codex.call_args_list, [
                    call("remove", manage.PLUGIN), call("marketplace", "remove", manage.MARKET)
                ])
                self.assertEqual(subprocess.run([*git, "--get", "d2r.neon"]).returncode, 1)
                self.assertEqual(subprocess.check_output([*git, "d2r.macProfile"], text=True).strip(), "untouched")
                for path in blocks:
                    self.assertEqual(path.read_text(), "# Existing settings\n# Later edit\n")


def limits(weekly=0.9, short=0.3):
    return [
        {
            "buckets": [
                {"id": "gemini-weekly", "remaining_fraction": weekly},
                {"id": "gemini-5h", "remaining_fraction": short},
            ]
        }
    ]


class Neon(unittest.TestCase):
    def test_toronto_cutoff(self):
        neon.check_window(datetime.fromisoformat("2026-12-21T04:59:59Z"))
        with self.assertRaisesRegex(RuntimeError, "expired"):
            neon.check_window(datetime.fromisoformat("2026-12-21T05:00:00Z"))

    def test_missing_or_malformed_quotas(self):
        for groups in ([], limits(-1), limits(short=True), limits(float("nan"))):
            with self.assertRaises((RuntimeError, ValueError)):
                neon.quota(groups)

    def setUp(self):
        self.model = {"id": neon.MODEL, "effort": "xhigh"}
        self.groups = limits()
        self.work = []
        self.enabled = True
        self.enterContext(
            patch.object(neon, "datetime")
        ).now.return_value = datetime.fromisoformat("2026-12-14T12:00:00Z")
        self.enterContext(patch.object(neon.shutil, "which", return_value="/usr/bin/agy"))
        self.enterContext(patch.object(neon.subprocess, "run", side_effect=self.fake_cli))
        self.enterContext(patch.dict(os.environ, {"GOOGLE_API_KEY": "dummy"}))
        self.enterContext(contextlib.chdir(ROOT))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def fake_cli(self, args, **kw):
        if args[0] == "git":
            self.assertIn("--local", args)
            return subprocess.CompletedProcess(
                args, 0, "true" if self.enabled else "false"
            )
        self.assertNotIn("GOOGLE_API_KEY", kw["env"])
        tmp = Path(kw["cwd"])
        self.assertFalse(tmp.is_relative_to(ROOT))
        agent = (tmp / ".agents/agents/d2r-neon.md").read_text()
        self.assertIn("excludeDefaultComponents: true", agent)
        self.assertIn("tools: []", agent)
        if args[1] == "usage":
            payload = {"command": {"data": {"groups": self.groups}}}
        else:
            self.assertIn("--sandbox", args)
            self.assertNotIn("--dangerously-skip-permissions", args)
            self.assertIs(
                json.loads(args[args.index("--settings") + 1])["useG1Credits"], False
            )
            self.assertEqual(args[args.index("--model") + 1], "gemini-4-neon-xhigh")
            self.assertEqual(args[args.index("--effort") + 1], "xhigh")
            if args[-1] == "/model":
                payload = {"command": {"data": self.model}}
            else:
                self.assertIn("--disable-slash-commands", args)
                self.work.append((tmp, args[-1]))
                payload = {"response": "proposal"}
        return subprocess.CompletedProcess(
            args, 0, json.dumps({"status": "SUCCESS", **payload})
        )

    def test_status_and_worker(self):
        neon.run("status", "")
        self.assertFalse(self.work)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            neon.run("implement", "synthetic test")
        self.assertEqual(output.getvalue(), "proposal\n")
        self.assertEqual(len(self.work), 1)
        tmp, prompt = self.work[0]
        self.assertFalse(tmp.exists())
        self.assertTrue(prompt.endswith("synthetic test"))

    def test_fail_closed(self):
        for self.groups in (limits(0) + limits(), limits() + limits()):
            with self.assertRaisesRegex(RuntimeError, "Duplicate"):
                neon.run("plan", "test")
        for self.groups in (limits(0), limits(short=0)):
            with self.assertRaisesRegex(RuntimeError, "exhausted"):
                neon.run("plan", "test")
        self.groups = limits()
        for self.model in (
            {"id": "other", "effort": "xhigh"},
            {"id": neon.MODEL, "effort": "low"},
        ):
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                neon.run("review", "test")
        self.enabled = False
        with self.assertRaisesRegex(RuntimeError, "opted in"):
            neon.run("review", "test")
        self.assertFalse(self.work)

    def test_reject_input(self):
        for data in (b" ", b"bad\0", b"x" * (neon.LIMIT + 1), b"\xff"):
            with (
                patch.object(sys, "argv", ["neon.py", "plan"]),
                patch("sys.stdin") as stream,
            ):
                stream.isatty.return_value = False
                stream.buffer = io.BytesIO(data)
                with self.assertRaises(SystemExit):
                    neon.main()
        self.assertFalse(self.work)


if __name__ == "__main__":
    unittest.main()
