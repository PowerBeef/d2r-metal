#!/bin/bash
# 引擎分析库的总入口：环境（Java 25、Ghidra 12.2、$DM_ROOT/re/venv）、工程锁、查询服务的起停。产物全在 $DM_ROOT/re，不入库。
#   setup     建 $DM_ROOT/re 与 Python 3.13 venv（pyghidra 取 Ghidra 自带的、pyghidra-mcp 定版）
#   convert   游戏 ExeFS 的 main → re/in/main.elf（nso2elf.py）
#   reflect   引擎反射表（类、字段、枚举）→ re/export/reflect.json（reflect.py，用项目 venv 的 unicorn，不碰工程）
#   tables    数据表的列描述与表根位置 → re/export/tables.json（tables.py：lldb 下跑一次无窗口游戏到读完表；查询服务开着时拒跑）
#   import | analyze | baseline | check | autoname | seed | export   → ghidra_db.py / autoname.py / seed.py / export.py（要求查询服务没在跑：工程同一时刻只能有一个进程打开）
#   serve [--index] | stop | status   查询服务 pyghidra-mcp（serve.py；127.0.0.1:${DM_RE_PORT:-8000}，唯一持有工程的进程）
#   q …       查询服务的命令行客户端（q.py：反编译 / 交叉引用 / 改名 / 注释，地址一律写 main+0x…）
#   addrcheck 源码里引用的 main+0x… 与游戏程序 / 分析库导出对得上（addrcheck.py；不碰工程）
# Entry point for the engine-analysis database: environment (Java 25, Ghidra 12.2, $DM_ROOT/re/venv), the project lock, starting and stopping the query server. All output stays in $DM_ROOT/re, never committed.
#   setup     creates $DM_ROOT/re and the Python 3.13 venv (pyghidra from Ghidra's own bundle, pyghidra-mcp at a pinned version)
#   doctor    checks the static toolchain without opening the game project
#   smoke     imports and decompiles a temporary, original C fixture, then reopens it
#   convert   the game's ExeFS main -> re/in/main.elf (nso2elf.py)
#   reflect   the engine's reflection tables (classes, fields, enums) -> re/export/reflect.json (reflect.py, with unicorn from the project venv; does not touch the project)
#   tables    the data tables' column descriptors and where each table hangs -> re/export/tables.json (tables.py: runs the headless game under lldb until the tables are read; refuses while the query server is up)
#   import | analyze | baseline | check | autoname | seed | export   -> ghidra_db.py / autoname.py / seed.py / export.py (the query server must not be running: only one process can open the project at a time)
#   serve [--index] | stop | status   the pyghidra-mcp query server (serve.py; 127.0.0.1:${DM_RE_PORT:-8000}, the only process that holds the project)
#   q ...     command-line client for the query server (q.py: decompile / xrefs / rename / comment, addresses always written main+0x...)
#   snap      saves a verified local checkpoint. verify-snap and restore-copy take its directory.
#   addrcheck the main+0x... addresses the sources cite match the game program and the database export (addrcheck.py; does not touch the project)
#   profile [check|show]         which inputs and tool revisions produced the export, and what changed since (dbprofile.py; each step stamps what it used, export writes the profile)
set -euo pipefail
umask 077
HERE="$(cd "$(dirname "$0")" && pwd)"
DM_ROOT="${DM_ROOT:-$HOME/dm-work}"
case "$DM_ROOT" in /*) ;; *) echo "DM_ROOT must be an absolute path" >&2; exit 2;; esac
RE="$DM_ROOT/re"
GHIDRA="${GHIDRA_INSTALL_DIR:-/opt/homebrew/opt/ghidra/libexec}"
export GHIDRA_INSTALL_DIR="$GHIDRA"
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home}"
export DM_ROOT
PY="$RE/venv/bin/python"
PORT="${DM_RE_PORT:-8000}"
LOCK="$RE/ghidra/d2r.lock~"           # Ghidra 持有通道锁的是这个文件 | the file Ghidra holds the channel lock on
PIDF="$RE/log/serve.pid"
PYGHIDRA_MCP_VERSION=0.2.7

die() { echo "【红】$*" >&2; exit 1; }
need_free() {   # 工程没被别的进程打开：锁文件在、且有进程开着它（Ghidra 用通道锁，进程退出后留下的锁文件不算） | the project is not open in another process: the lock file exists and a process has it open (Ghidra uses channel locks; a lock file left by an exited process does not count)
  [ -e "$LOCK" ] && lsof "$LOCK" >/dev/null 2>&1 && die "the Ghidra project is open (lock $LOCK): run 're.sh stop' first, or close the Ghidra window"
  return 0
}
serving() { [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; }

cmd="${1:-status}"; shift || true
case "$cmd" in
  verify-snap|restore-copy)
    if [ "$#" -eq 1 ] && [[ "$1" != /* ]]; then set -- "$PWD/$1"; fi ;;
esac
case "$cmd" in
  doctor|status|profile|verify-snap) ;;
  *)
    python3 -I - "$HERE" "$RE" <<'PY'
import sys
from pathlib import Path
repo = Path(sys.argv[1]).resolve().parents[2]
target = Path(sys.argv[2]).resolve()
folders = [target, *(target / d for d in ("log", "snap", "ghidra", "export", "notes", "recovered", "in", "venv"))]
if any(p == repo or repo in p.parents or p.is_symlink() for p in folders):
    sys.exit("Keep private analysis outside the source checkout. Set DM_ROOT to a separate workspace.")
PY
    mkdir -p "$RE/log"; cd "$RE/log"  # Keep JVM crash files outside the checkout.
  ;;
esac
case "$cmd" in
  setup|smoke|import|analyze|baseline|check|live-index|ingest|live-decomp|seed|export|autoname|serve|snap|restore-copy)
    grep -Fqx 'application.version=12.2' "$GHIDRA/Ghidra/application.properties" || die "Use Ghidra 12.2 for this project" ;;
esac
case "$cmd" in
  analyze|baseline|check|live-index|ingest|live-decomp|seed|export|autoname|serve|snap)
    if [ ! -f "$RE/ghidra/d2r.gpr" ] || [ ! -d "$RE/ghidra/d2r.rep" ]; then
      echo "⚪ Private game database absent or incomplete"
      exit 3
    fi ;;
esac
case "$cmd" in
  setup)
    need_free
    [ -x "$JAVA_HOME/bin/java" ] || die "Java 25 not found at $JAVA_HOME (brew install openjdk@25)"
    [ -d "$GHIDRA/Ghidra" ] || die "Ghidra not found at $GHIDRA (brew install ghidra; then brew pin ghidra)"
    mkdir -p "$RE"/{ghidra,export,notes,snap,in,ref}
    [ -x "$PY" ] || uv venv --python python3.13 "$RE/venv"
    "$PY" -I -c 'import sys; sys.exit(sys.version_info[:2] != (3, 13))' || die "Expected a Python 3.13 analysis environment"
    dist="$GHIDRA/Ghidra/Features/PyGhidra/pypkg/dist"
    uv pip install --python "$PY" --find-links "$dist" "$dist"/pyghidra-*.whl "JPype1==1.5.2" \
      "$GHIDRA"/docs/ghidra_stubs/ghidra_stubs-12.2-*.whl \
      "pyghidra-mcp==$PYGHIDRA_MCP_VERSION" 'lz4==4.4.5'
    uv pip check --python "$PY"
    # Preserve any old local history, but leave new research outside version control.
    if [ -d "$RE/.git" ]; then
      if [ ! -e "$RE/.git/hooks/pre-push" ]; then
        printf '#!/bin/sh\necho "Private engine analysis stays local." >&2\nexit 1\n' > "$RE/.git/hooks/pre-push"
        chmod +x "$RE/.git/hooks/pre-push"
      fi
      for folder in ghidra snap log ref in venv live notes export recovered; do
        grep -Fqx "/$folder/" "$RE/.gitignore" 2>/dev/null || printf '/%s/\n' "$folder" >> "$RE/.gitignore"
      done
      for file in names.tsv names_auto.tsv enums.tsv; do
        grep -Fqx "/$file" "$RE/.gitignore" 2>/dev/null || printf '/%s\n' "$file" >> "$RE/.gitignore"
      done
    fi
    uv pip freeze --python "$PY" > "$RE/log/toolchain.txt"
    echo "RE-SETUP OK"
    ;;
  doctor|smoke)
    [ -x "$PY" ] || { echo "⚪ Run dm/tools/re/re.sh setup first"; exit 3; }
    if [ "$cmd" = smoke ]; then need_free; fi
    "$PY" -I "$HERE/toolcheck.py" "$cmd" "$PYGHIDRA_MCP_VERSION"
    ;;
  convert)
    "$PY" -I "$HERE/nso2elf.py" "$DM_ROOT/data/switch/3.3.94012/Update/ExeFS/main" "$RE/in/main.elf"
    ;;
  reflect)
    "$DM_ROOT/build/cache/dm/venv/bin/python" -I "$HERE/reflect.py" "$@"
    ;;
  tables)
    python3 -I "$HERE/tables.py" "$@"
    ;;
  profile)
    python3 -I "$HERE/dbprofile.py" "$@"
    ;;
  addrcheck)
    "$DM_ROOT/build/cache/dm/venv/bin/python" -I "$HERE/addrcheck.py" "$@"
    ;;
  import|analyze|baseline|check)
    need_free; "$PY" -I "$HERE/ghidra_db.py" "$cmd" "$@"
    ;;
  live-index)   # the live harness's snapshot: the image part (project venv), then the map part (the project closed elsewhere)
    need_free
    "$DM_ROOT/build/cache/dm/venv/bin/python" -I "$HERE/live_index.py" image && "$PY" -I "$HERE/live_index.py" ghidra "$@"
    ;;
  ingest)   # a live run's findings into the project as evidence (ingest.py): comments, computed-call references, coverage bookmarks
    need_free; "$PY" -I "$HERE/ingest.py" "$@"
    ;;
  live-decomp)
    need_free; "$PY" -I "$HERE/live_index.py" decomp "$@"
    ;;
  seed|export|autoname)
    need_free; "$PY" -I "$HERE/$cmd.py" "$@"
    ;;
  serve)
    export ANONYMIZED_TELEMETRY=False
    serving && { echo "already serving on 127.0.0.1:$PORT (pid $(cat "$PIDF"))"; exit 0; }
    need_free
    JAVA_TOOL_OPTIONS="-Xmx${GHIDRA_SERVE_MAXMEM:-6g}" nohup "$PY" -I "$HERE/serve.py" --project-path "$RE/ghidra/d2r.gpr" \
      -t streamable-http -o 127.0.0.1 -p "$PORT" --no-force-analysis "$@" > "$RE/log/serve.log" 2>&1 &
    echo $! > "$PIDF"
    for _ in $(seq 1 120); do
      curl -s -o /dev/null "http://127.0.0.1:$PORT/mcp" && { echo "SERVE OK 127.0.0.1:$PORT pid $(cat "$PIDF")"; exit 0; }
      kill -0 "$(cat "$PIDF")" 2>/dev/null || { tail -20 "$RE/log/serve.log"; die "the server exited"; }
      sleep 1
    done
    die "the server did not answer within 120 s (see $RE/log/serve.log)"
    ;;
  q)
    "$PY" -I "$HERE/q.py" "$@"
    ;;
  stop)
    if serving; then
      "$PY" -I "$HERE/q.py" save >/dev/null || die "the server did not save; it is left running (pid $(cat "$PIDF"))"
      # SIGINT：服务存盘后关工程；它还在等手头的索引活时，第二次 SIGINT 直接退出（上一步已存盘，不丢改动）
      # SIGINT: the server saves, then closes the project; while it still waits for in-flight indexing, a second SIGINT exits at once (saved in the step above, nothing lost)
      kill -INT "$(cat "$PIDF")"
      for _ in $(seq 1 60); do kill -0 "$(cat "$PIDF")" 2>/dev/null || break; sleep 1; done
      kill -0 "$(cat "$PIDF")" 2>/dev/null && kill -INT "$(cat "$PIDF")"
      for _ in $(seq 1 30); do kill -0 "$(cat "$PIDF")" 2>/dev/null || break; sleep 1; done
      kill -0 "$(cat "$PIDF")" 2>/dev/null && die "the server did not stop (pid $(cat "$PIDF"))"
    fi
    rm -f "$PIDF"; echo "STOP OK"
    ;;
  status)
    serving && echo "serving: 127.0.0.1:$PORT pid $(cat "$PIDF")" || echo "server: stopped"
    [ -e "$LOCK" ] && lsof "$LOCK" >/dev/null 2>&1 && echo "project: open" || echo "project: free"
    if [ -f "$RE/ghidra/d2r.gpr" ] && [ -d "$RE/ghidra/d2r.rep" ]; then du -sh "$RE/ghidra" | sed 's/^/project size: /'
    else echo "⚪ game database absent"; fi
    python3 -I "$HERE/dbprofile.py" check | grep -E '^(PROFILE|⚪)' || true
    ;;
  snap|verify-snap|restore-copy)
    if [ "$cmd" != verify-snap ]; then need_free; fi
    "$PY" -I "$HERE/checkpoint.py" "$cmd" "$@"
    ;;
  *) die "usage: re.sh setup|doctor|smoke|convert|reflect|tables|import|analyze|baseline|check|autoname|seed|export|serve|stop|status|snap|verify-snap|restore-copy|q|addrcheck|profile" ;;
esac
