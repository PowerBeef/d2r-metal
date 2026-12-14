"""Write the Mac host's compile database from the flags and sources passed by make compdb."""

import json
import sys
import tempfile
from pathlib import Path


def main(args):
    split = args.index("--")
    flags, sources = args[:split], args[split + 1 :]
    host = Path(__file__).resolve().parents[1] / "host"
    if not flags[0] or "" in flags or not sources or Path.cwd() != host:
        sys.exit("Run make -C dm/host compdb with Xcode selected")
    rows = []
    for src in sources:
        path = (host / src).resolve(strict=True)
        rows.append({"directory": str(host), "file": str(path), "arguments": [*flags, "-c", str(path)]})
    target = host.parents[1] / "compile_commands.json"
    with tempfile.NamedTemporaryFile("w", dir=target.parent, delete_on_close=False) as f:
        json.dump(rows, f, indent=1)
        f.close()
        Path(f.name).replace(target)
    print(f"Indexed {len(rows)} source files in {target}")


if __name__ == "__main__":
    main(sys.argv[1:])
