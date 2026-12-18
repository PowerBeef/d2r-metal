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
        return {"response": "0" * 24 + "\nproposal\n"}

    def invoke(self):
        team.worker("agy", 1, "implement", team.PILOT, self.out)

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
