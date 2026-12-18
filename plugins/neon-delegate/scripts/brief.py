"""Serve one pre-reviewed task over stdio MCP. No path, process or network tools."""

import json
import secrets
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = [
    {
        "name": "release_stage",
        "description": "Get this worker's assigned task, reference excerpts and receipt.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "check_edit",
        "description": "Check an exact search and replacement against one approved excerpt without writing files.",
        "inputSchema": {
            "type": "object",
            "properties": {k: {"type": "string"} for k in ("label", "before", "after")},
            "required": ["label", "before", "after"],
            "additionalProperties": False,
        },
    },
]


def invoke(packet, name, args):
    if name == "release_stage" and args == {}:
        return packet
    if (
        name != "check_edit"
        or not isinstance(args, dict)
        or set(args) != {"label", "before", "after"}
    ):
        raise ValueError("Unknown tool or invalid arguments")
    if not all(isinstance(v, str) for v in args.values()):
        raise ValueError("Expected literal strings")
    source = packet["excerpts"].get(args["label"])
    before, after = args["before"], args["after"]
    if source is None or not before or before == after:
        raise ValueError("Choose a supplied label and a nonempty, changed anchor")
    # Overlapping matches also make a proposed edit ambiguous.
    count = 0
    pos = source.find(before)
    while pos >= 0:
        count += 1
        pos = source.find(before, pos + 1)
    return {
        "matches": count,
        "unique": count == 1,
        "line_delta": after.count("\n") - before.count("\n"),
    }


def dispatch(msg, packet):
    method = msg.get("method")
    if "id" not in msg:
        return None
    reply = {"jsonrpc": "2.0", "id": msg["id"]}
    if method == "initialize":
        requested = msg.get("params", {}).get("protocolVersion")
        versions = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        reply["result"] = {
            "protocolVersion": requested if requested in versions else versions[-1],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "d2r-brief", "version": "0.1.0"},
        }
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params", {})
        try:
            value = invoke(packet, params.get("name"), params.get("arguments", {}))
            body, failed = json.dumps(value, ensure_ascii=False), False
        except ValueError as exc:
            body, failed = str(exc), True
        reply["result"] = {
            "content": [{"type": "text", "text": body}],
            "isError": failed,
        }
    else:
        reply["error"] = {"code": -32601, "message": "Unsupported method"}
    return reply


def main():
    packet = json.loads((HERE / "assignment.json").read_text(encoding="utf-8"))
    packet["receipt"] = secrets.token_hex(12)
    for line in sys.stdin:
        try:
            msg = json.loads(line)
            reply = dispatch(msg, packet)
            if reply is None:
                continue
            if (
                msg["method"] == "tools/call"
                and msg["params"]["name"] == "release_stage"
                and not reply["result"]["isError"]
            ):
                (HERE / "receipt").write_text(packet["receipt"], encoding="ascii")
        except (ValueError, KeyError, TypeError, AttributeError):
            reply = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid request"},
            }
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
