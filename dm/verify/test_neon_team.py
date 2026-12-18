"""Exercise the release workers, private input boundary and MCP transport offline."""

import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import Image, PngImagePlugin

BASE = Path(__file__).resolve().parents[2] / "plugins/neon-delegate"
sys.path.insert(0, str(BASE))
team = importlib.import_module("team")

sys.path.pop(0)


class ReleaseTeam(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.out = self.root / "out"
        self.out.mkdir()
        self.now = datetime.fromisoformat("2026-12-18T15:00:00Z")
        clock = self.enterContext(patch.object(team, "datetime"))
        clock.now.side_effect = lambda _tz: self.now
        self.enterContext(patch.object(team.neon, "check_checkout"))
        self.model = team.neon.MODEL
        self.quota = 0.8
        self.receipt = "0" * 24
        self.response = "proposal"
        self.calls = []
        self.enterContext(patch.object(team.neon, "call", side_effect=self.cli))

    def cli(self, args, root, **kwargs):
        self.calls.append(args)
        self.assertFalse(root.is_relative_to(BASE.parents[1]))
        if args[1] == "usage":
            buckets = [
                {"id": k, "remaining_fraction": self.quota}
                for k in ("gemini-weekly", "gemini-5h")
            ]
            return {"command": {"data": {"groups": [{"buckets": buckets}]}}}
        self.assertIn("--no-server", args)
        self.assertIn("--sandbox", args)
        self.assertNotIn("--dangerously-skip-permissions", args)
        self.assertNotIn("--add-dir", args)
        self.assertEqual(args[args.index("--effort") + 1], "xhigh")
        settings = json.loads(args[args.index("--settings") + 1])
        self.assertIs(settings["useG1Credits"], False)
        self.assertEqual(
            settings["permissions"]["allow"],
            ["mcp(d2r-brief/release_stage)", "mcp(d2r-brief/check_edit)"],
        )
        if args[-1] == "/model":
            return {"command": {"data": {"id": self.model, "effort": "xhigh"}}}
        self.assertIn("--disable-slash-commands", args)
        self.assertIn("ToolName check_edit", args[-1])
        example = (
            args[-1].split("ToolName check_edit, Arguments ", 1)[1].split("}. ", 1)[0]
            + "}"
        )
        self.assertEqual(set(json.loads(example)), {"label", "before", "after"})
        self.assertNotIn(team.PILOT["task"], str(args))
        if self.receipt:
            (root / "receipt").write_text(self.receipt)
        return {"response": "0" * 24 + "\n" + self.response + "\n"}

    def invoke(self):
        team.worker("agy", 1, "implement", team.PILOT, self.out)

    def test_visual_review_stages_pixels_only(self):
        paths = []
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "do not forward this")
        for i in range(3):
            path = self.root / f"private-{i}.png"
            Image.new("RGB", (8, 4), (i, 5, 9)).save(path, pnginfo=metadata)
            paths.append(path)
        frames = team.frame_payload(paths, self.root)
        task = {**team.STARTERS[6], "frames": frames}
        team.stage_workspace(self.out, 6, "review", task)
        for i in range(3):
            with Image.open(self.out / f"frame{i}.png") as png:
                self.assertEqual(png.getpixel((0, 0)), (i, 5, 9))
                self.assertFalse(png.info)
        brief = (self.out / "assignment.json").read_text()
        self.assertNotIn(str(self.root), brief)
        self.assertNotIn("private-", brief)
        self.assertNotIn("frames", json.loads(brief))
        agent = next(self.out.glob(".agents/plugins/*/agents/*.md")).read_text()
        self.assertIn("tools: [view_file]", agent)
        self.assertIn("commandExecutionPolicy: off", agent)
        for stage, role in [(7, "review"), (6, "implement"), (6, "test")]:
            with self.assertRaises(ValueError):
                team.stage_workspace(self.root / role, stage, role, task)
        with self.assertRaises(ValueError):
            team.packet(b'{"task":"x","excerpts":{},"frames":[]}')

    def test_frame_inputs_are_narrowly_scoped(self):
        path = self.out / "safe.png"
        Image.new("RGB", (8, 4)).save(path)
        link = self.out / "link.png"
        link.symlink_to(path)
        outside = self.root / "outside.png"
        outside.write_bytes(path.read_bytes())
        for bad in ([path], [link] * 3, [outside] * 3, [Path("safe.png")] * 3):
            with self.assertRaises(ValueError):
                team.frame_payload(bad, self.out)
        bad_png = self.out / "bad.png"
        for mode, size in [("RGBA", (8, 4)), ("RGB", (8, 5)), ("RGB", (1025, 1024))]:
            Image.new(mode, size).save(bad_png)
            with self.assertRaises(ValueError):
                team.frame_payload([path, path, bad_png], self.out)
        self.response = "IMAGES_UNAVAILABLE"
        task = {**team.STARTERS[6], "frames": team.frame_payload([path] * 3, self.out)}
        with self.assertRaisesRegex(RuntimeError, "could not see"):
            team.worker("agy", 6, "review", task, self.out)

    def test_worker_budget_respects_subscription_end(self):
        for remaining, expected in ((3600, "600s"), (90, "80s")):
            self.now = team.neon.END - timedelta(seconds=remaining)
            self.invoke()
            args = self.calls[-1]
            self.assertEqual(args[args.index("--print-timeout") + 1], expected)

    def test_all_stage_and_role_dependencies(self):
        for stage in range(1, 9):
            for role in team.ROLES:
                root = self.root / f"{stage}-{role}"
                starter = team.packet(json.dumps(team.STARTERS[stage]).encode())
                team.stage_workspace(root, stage, role, starter)
                self.assertEqual(
                    {p.name for p in root.iterdir()},
                    {".agents", "assignment.json", "brief.py"},
                )
                agents = list(root.glob(".agents/plugins/*/agents/*.md"))
                self.assertEqual([a.stem for a in agents], [f"d2r-{role}"])
                policy = agents[0].read_text()
                for line in (
                    "commandExecutionPolicy: off",
                    "tools: []",
                    "excludeDefaultComponents: true",
                ):
                    self.assertIn(line, policy)
                self.assertEqual(
                    len(list(root.glob(".agents/plugins/*/skills/*/SKILL.md"))), 2
                )
                self.assertEqual(
                    json.loads((root / "assignment.json").read_text())["stage"], stage
                )

    def test_stdio(self):
        example = {
            "task": "Test anchors",
            "excerpts": {"interface": "frame_offset aaa"},
        }
        team.stage_workspace(self.root, 1, "test", example)
        config = json.loads((self.root / ".agents/mcp_config.json").read_text())
        self.assertEqual(list(config["mcpServers"]), ["d2r-brief"])
        srv = config["mcpServers"]["d2r-brief"]
        requests = [
            ("initialize", {"protocolVersion": "2025-11-25"}),
            ("tools/list", {}),
            ("tools/call", {"name": "release_stage"}),
            (
                "tools/call",
                {
                    "name": "check_edit",
                    "arguments": {
                        "label": "interface",
                        "before": "frame_offset",
                        "after": "other_offset",
                    },
                },
            ),
            ("tools/call", {"name": "release_stage", "arguments": {"path": "/tmp"}}),
            ("tools/call", {"name": "run_command"}),
            ("resources/read", {"uri": "file:///tmp"}),
            (
                "tools/call",
                {
                    "name": "check_edit",
                    "arguments": {"label": "interface", "before": "aa", "after": "ab"},
                },
            ),
        ]
        lines = [
            json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p})
            for i, (m, p) in enumerate(requests)
        ]
        result = subprocess.run(
            [srv["command"], *srv["args"]],
            cwd=self.root,
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], list(range(len(lines))))
        self.assertEqual(
            [t["name"] for t in replies[1]["result"]["tools"]],
            ["release_stage", "check_edit"],
        )
        packet = json.loads(replies[2]["result"]["content"][0]["text"])
        self.assertEqual(packet["receipt"], (self.root / "receipt").read_text())
        self.assertEqual(packet["task"], example["task"])
        self.assertTrue(
            json.loads(replies[3]["result"]["content"][0]["text"])["unique"]
        )
        for i in (4, 5):
            self.assertTrue(replies[i]["result"]["isError"])
        self.assertEqual(replies[6]["error"]["code"], -32601)
        overlap = json.loads(replies[7]["result"]["content"][0]["text"])
        self.assertEqual(overlap["matches"], 2)
        self.assertFalse(overlap["unique"])

    def test_bad_packets(self):
        self.assertEqual(team.packet(json.dumps(team.PILOT).encode()), team.PILOT)
        for raw in (
            b"{}",
            b'{"task":"a","excerpts":{"../path":"x"}}',
            b" " * 50000,
            b'{"task":"a","excerpts":{},"source":"/"}',
            b'{"task":" ","excerpts":{}}',
        ):
            with self.assertRaises(ValueError):
                team.packet(raw)

    def test_receipt_and_output(self):
        self.invoke()
        self.assertEqual((self.out / "implement.md").read_text(), "proposal\n")
        self.assertEqual(len(self.calls), 3)

    def test_fail_closed(self):
        for receipt in ("", "b" * 24):
            self.receipt = receipt
            with self.assertRaisesRegex(RuntimeError, "MCP|receipt"):
                self.invoke()
        self.assertFalse(list(self.out.iterdir()))
        self.calls.clear()
        self.model = "other"
        with self.assertRaisesRegex(RuntimeError, "model"):
            self.invoke()
        self.assertEqual(len(self.calls), 1)
        self.model = team.neon.MODEL
        self.quota = 0
        with self.assertRaisesRegex(RuntimeError, "quota"):
            self.invoke()
        self.assertEqual(len(self.calls), 3)
        self.now = team.neon.END
        with self.assertRaisesRegex(RuntimeError, "expired"):
            self.invoke()
        self.assertEqual(len(self.calls), 3)


if __name__ == "__main__":
    unittest.main()
