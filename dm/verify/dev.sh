#!/bin/bash
# Development checks from a clean checkout. The analysis self-test uses its own venv. Only game-audio and capture use the game.
set -euo pipefail
cd "$(dirname "$0")/../.."
venv="$PWD/artifacts/ci-venv"
mode=${1:-help}

case "$mode" in
  bootstrap)
    if command -v uv >/dev/null; then
      if [ ! -x "$venv/bin/python" ]; then uv venv --python 3.14 "$venv"; fi
      uv pip install --python "$venv/bin/python" -r .github/requirements/tests.txt
    else
      if [ ! -x "$venv/bin/python" ]; then python3.14 -m venv "$venv"; fi
      "$venv/bin/python" -m pip install -r .github/requirements/tests.txt
    fi
    exit ;;
  doctor)
    for tool in python3.14 uv shellcheck timeout xcodegen spirv-cross dotnet iproxy ideviceinfo; do
      command -v "$tool" || echo "Missing $tool"
    done
    for tool in metal xctrace gpucapture gpudebug metalperftrace lldb-mcp; do xcrun -f "$tool" || echo "Missing $tool"; done
    llvm=${LLVM_BIN:-/opt/homebrew/opt/llvm/bin}
    for tool in llvm-objdump llvm-objcopy; do [ -x "$llvm/$tool" ] || command -v "$tool" || echo "Missing $tool"; done
    dotnet --list-sdks | grep '^10\.' || echo "Check translator SDK (net10.0)"
    dotnet --list-runtimes | grep '^Microsoft.NETCore.App 10\.' || echo "Missing .NET 10 runtime for default translator roll-forward"
    [ -x "$venv/bin/python" ] || echo "Run dm/verify/dev.sh bootstrap for independent tests"
    exec ./setup.sh check ;;
  analysis)
    exec timeout 180 dm/tools/re/re.sh smoke ;;
  game-audio|capture)
    export DM_ROOT="${DM_ROOT:-$HOME/dm-work}"
    py="$DM_ROOT/build/cache/dm/venv/bin/python3"
    if [ ! -x "$py" ] || [ ! -x dm/host/dmhost ]; then
      echo "⚪ AUDIO needs a prepared workspace and built host"
      exit 3
    fi
    unset DM_AUDIO_DUMP DM_AUDIO_OUT_DUMP
    if [ "$mode" = game-audio ]; then
      exec "$py" dm/tools/scenario.py run dm/verify/scenarios/manual/audio.scn --backend cli --front
    fi
    mkdir -p "$DM_ROOT/run/audio"
    out=$(mktemp -d "$DM_ROOT/run/audio/capture.XXXXXX")
    echo "Private audio run $out"
    "$py" dm/tools/scenario.py run dm/verify/bench/town_loop.scn --backend cli --front --redo 0 --out "$out" \
      --env 'DM_AUDIO=1 DM_AUDIO_DUMP={run}/input.pcm DM_AUDIO_OUT_DUMP={run}/output.pcm'
    "$py" dm/tools/audio_qc.py "$out/output.pcm" --min-seconds 1 | tee "$out/qc.txt"
    exit ;;
  ci|quick|tools|native|audio|bench) ;;
  *) echo "Usage: $0 bootstrap|doctor|quick|ci|tools|native|audio|bench|analysis|game-audio|capture"; exit 2 ;;
esac

if [ -x "$venv/bin/python" ]; then export PATH="$venv/bin:$PATH"; fi
python3 - <<'PY'
from importlib.metadata import version
from pathlib import Path
import sys
if sys.version_info[:2] != (3, 14):
    sys.exit('Need Python 3.14. Run dm/verify/dev.sh bootstrap')
for line in Path('.github/requirements/tests.txt').read_text().splitlines():
    if '==' in line:
        package, pin = line.split('==')
        if version(package) != pin:
            sys.exit(f'{line} required. Run dm/verify/dev.sh bootstrap')
PY
unset DM_ROMFS_SRC DM_ROMFS DM_MSL_DIR DM_AUDIO DM_AUDIO_DUMP DM_AUDIO_OUT_DUMP DM_AUDIO_NQOS
unset DM_LAUNCHER_TEST_NETWORK DM_LAUNCHER_TEST_FEED DM_LAUNCHER_TEST_GAME
mkdir -p artifacts
logs=$(mktemp -d "$PWD/artifacts/$mode.XXXXXX")
export DM_ROOT="$logs/work"
echo "Development logs $logs"
trap 'rc=$?; echo "DEV $mode exit=$rc logs=$logs"' EXIT

run_check() {
  local name="$1" rc
  shift
  if "$@" > "$logs/$name.log" 2>&1; then
    echo "OK  $name"
  else
    rc=$?
    if [ "$rc" = 3 ]; then echo "UNAVAILABLE  $name"; else echo "FAIL  $name ($rc)"; fi
    tail -40 "$logs/$name.log"
    return "$rc"
  fi
}

if [ "$mode" = ci ] || [ "$mode" = quick ]; then
  if ! dm/verify/fork_gate.sh quick; then
    for log in "$DM_ROOT"/run/gate/latest/*/log.txt; do
      if [ -f "$log" ]; then tail -20 "$log"; fi
    done
    exit 1
  fi
  git diff --check
  if [ "$mode" = quick ]; then exit; fi
  scripts=(dm/verify/dev.sh dm/tools/re/re.sh dm/tools/{release_mac,launcher_app,extract_game,product}.sh)
  for f in "${scripts[@]}"; do bash -n "$f"; done
  shellcheck -S warning "${scripts[@]}"
fi
case "$mode" in
  tools|ci)
    failed=0
    for t in dm/tools/test_*.py dm/tools/re/test_*.py dm/verify/test_*.py dm/verify/touchcases/test_*.py; do
      run_check "${t//\//-}" timeout 300 python3 "$t" || failed=1
    done
    exit "$failed" ;;
  bench)
    for t in dm/tools/test_{bench,bench_why,boothist,picture}.py; do run_check "$(basename "$t")" python3 "$t"; done
    python3 dm/tools/scenario.py check dm/verify/bench/*.scn ;;
  native)
    run_check ios timeout 180 make -C dm/ios/tests -j4 synthetic
    run_check launcher timeout 300 swift test --package-path dm/launcher --filter CoreTests
    grep 'skipped\.' "$logs/launcher.log" || true
    run_check formats-build make -C dm/gfx/tex/tests t_fmt_mtl
    run_check formats timeout 60 dm/gfx/tex/tests/t_fmt_mtl
    run_check host timeout 300 make -C dm/host dmhost
    gfx=(t_nvn t_builtin t_deswz_gpu t_pace t_timestamp t_presproj t_fgpace t_adaptive_pace)
    run_check gfx-build timeout 300 make -C dm/gfx/tests -j4 "${gfx[@]}"
    for test in "${gfx[@]}"; do run_check "$test" timeout 90 "dm/gfx/tests/$test"; done
    for t in dm/gfx/tests/test_*.py; do run_check "$(basename "$t")" timeout 90 python3 "$t"; done
    for test in t_loader_weak t_events t_padmap t_map_guard t_aim_cone t_ctl; do
      run_check "$test-build" make -C dm/host/tests "build/$test"
      run_check "$test" timeout 60 "dm/host/tests/build/$test"
    done
    run_check ctl_transport timeout 60 python3 dm/host/tests/test_ctl_transport.py ;;
  audio)
    run_check pcm python3 dm/tools/test_audio_qc.py
    run_check build make -C dm/host/tests build/t_audio build/t_audio_spsc build/t_audio_spsc_tsan
    run_check queue timeout 60 dm/host/tests/build/t_audio_spsc
    run_check tsan timeout 90 dm/host/tests/build/t_audio_spsc_tsan
    run_check callbacks timeout 30 dm/host/tests/build/t_audio --require-output
    tail -1 "$logs/callbacks.log" ;;
esac
