"""Check the private analysis installation and exercise Ghidra with an original ARM64 fixture."""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(os.environ.get("DM_ROOT") or Path.home() / "dm-work")
RE = ROOT / "re"
FIXTURE = """// Intentionally simple, freestanding arithmetic for offline tool verification.
int mix_sample(int left, int right) { return (left + right) / 2; }
"""
NOTE = "Synthetic arithmetic fixture, recovery marker"


def doctor(expected_mcp):
    home = Path(os.environ["GHIDRA_INSTALL_DIR"])
    props = (home / "Ghidra/application.properties").read_text().splitlines()
    ghidra = next(row.split("=", 1)[1] for row in props if row.startswith("application.version="))
    java = Path(os.environ["JAVA_HOME"]) / "bin/java"
    runtime = subprocess.run([java, "--version"], capture_output=True, text=True, timeout=15, check=True)
    versions = {pkg: version(pkg) for pkg in ("pyghidra", "pyghidra-mcp", "JPype1", "lz4", "ghidra-stubs")}
    java_version = runtime.stdout.split()[1]
    checks = {
        "python": sys.version_info[:2] == (3, 13),
        "java": java_version.split(".")[0] == "25",
        "ghidra": ghidra == "12.2",
        "binding": any((home / "Ghidra/Features/PyGhidra/pypkg/dist").glob(f"pyghidra-{versions['pyghidra']}-*.whl")),
        "type_stubs": versions["ghidra-stubs"] == ghidra,
        "java_bridge": versions["JPype1"] == "1.5.2",
        "query_package": versions["pyghidra-mcp"] == expected_mcp,
        "decompiler": os.access(home / "Ghidra/Features/Decompiler/os/mac_arm_64/decompile", os.X_OK),
        "compiler": bool(shutil.which("clang")),
        "private_workspace": RE.stat().st_mode & 0o077 == 0,
    }
    return {
        "versions": {"python": platform.python_version(), "java": java_version, "ghidra": ghidra, **versions},
        "checks": checks,
        "project_present": (RE / "ghidra/d2r.gpr").is_file() and (RE / "ghidra/d2r.rep").is_dir(),
        "export_present": (RE / "export/main.names.tsv").is_file(),
    }


def fixture_function(program):
    return next(f for f in program.getFunctionManager().getFunctions(True) if f.getName() == "mix_sample")


def smoke(folder):
    import pyghidra
    from pyghidra.launcher import HeadlessPyGhidraLauncher

    source, binary = folder / "fixture.c", folder / "fixture.o"
    source.write_text(FIXTURE)
    subprocess.run(
        ["clang", "--target=aarch64-none-elf", "-O1", "-ffreestanding", "-c", source, "-o", binary],
        check=True,
        timeout=30,
    )
    launcher = HeadlessPyGhidraLauncher()
    launcher.add_vmargs("-Xmx2g")
    launcher.start()
    from ghidra.app.decompiler import DecompInterface
    from ghidra.util.task import TaskMonitor

    project_dir = folder / "ghidra"
    project_dir.mkdir()
    with closing(pyghidra.open_project(str(project_dir), "fixture", create=True)) as project:
        loader = pyghidra.program_loader().project(project).source(str(binary)).name("main.elf").loaders("ElfLoader")
        with loader.load() as loaded:
            loaded.save(TaskMonitor.DUMMY)
        with pyghidra.program_context(project, "/main.elf") as program:
            pyghidra.analyze(program)
            fn = fixture_function(program)
            decompiler = DecompInterface()
            try:
                if not decompiler.openProgram(program):
                    raise RuntimeError("Decompiler initialization failed")
                result = decompiler.decompileFunction(fn, 30, TaskMonitor.DUMMY)
                if not result.decompileCompleted() or not re.search(
                    r"\breturn\b", str(result.getDecompiledFunction().getC())
                ):
                    raise RuntimeError("Fixture did not decompile to a return statement")
            finally:
                decompiler.dispose()
            with pyghidra.transaction(program, "recovery test"):
                fn.setComment(NOTE)
            program.save("fixture saved", TaskMonitor.DUMMY)
    with (
        closing(pyghidra.open_project(str(project_dir), "fixture")) as project,
        pyghidra.program_context(project, "/main.elf") as program,
    ):
        if fixture_function(program).getComment() != NOTE:
            raise RuntimeError("Annotation missing on reopen")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import checkpoint

    (folder / "notes").mkdir()
    (folder / "notes/test.md").write_text(NOTE)
    saved = checkpoint.save(folder, lambda target: checkpoint.pack_project(project_dir, "fixture", target))
    recovered = checkpoint.restore_copy(saved, folder / "recovered") / "re"
    with (
        closing(pyghidra.open_project(str(recovered / "ghidra"), "d2r")) as project,
        pyghidra.program_context(project, "/main.elf") as program,
    ):
        if fixture_function(program).getComment() != NOTE or (recovered / "notes/test.md").read_text() != NOTE:
            raise RuntimeError("Missing annotation or notes after restoring the fixture")
    return {"fixture": "arm64-elf", "decompiled": True, "reopened": True, "restored": True}


def main(command, expected_mcp):
    report = {"name": "re-" + command, "verdict": "RED"}
    try:
        report.update(doctor(expected_mcp))
        if not all(report["checks"].values()):
            raise RuntimeError("Toolchain checks failed")
        if command == "smoke":
            with TemporaryDirectory(dir=RE / "log", prefix="smoke-") as tmp:
                report.update(smoke(Path(tmp)))
        report["verdict"] = "OK"
    except Exception as error:  # noqa: BLE001 - report Java and Python failures in the same result
        report["reason"] = f"{type(error).__name__}: {error}"
        print("【红】Analysis tool check failed", file=sys.stderr)
    print("RESULT " + json.dumps(report, sort_keys=True))
    return int(report["verdict"] != "OK")


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
