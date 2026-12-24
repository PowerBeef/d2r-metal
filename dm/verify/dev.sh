#!/bin/bash
# Keep checkout tests independent. Route live Mac work to the explicitly selected private workspace.
set -euo pipefail
cd "$(dirname "$0")/../.."
venv="$PWD/artifacts/ci-venv"
mode=${1:-help}

storage_check() {
  python3 -B dm/tools/workspace_storage.py --root "$1" --plan "$2"
}

route_mac() {
  local pin rc root product driver interpreter started
  # Preserve trailing empty values so duplicate settings cannot collapse into one.
  if pin=$(git config --local --get-all d2r.macProfile && printf .); then
    pin=${pin%$'\n.'}
    if [[ ! $pin =~ ^1\.0\.35\.0@([0-9]+\.[0-9]+\.[0-9]+-r[0-9]+)$ ]]; then
      echo "【红】 Invalid or duplicate active Mac profile" >&2
      exit 2
    fi
    product=${BASH_REMATCH[1]}
    root="$HOME/dm-work/versions/${pin%@*}"
    driver="$root/re/port-tools/mac_dev.py"
    interpreter="$root/build/cache/dm/venv/bin/python"
    if [ -n "${DM_ROOT:-}" ] && [ "$DM_ROOT" != "$root" ]; then
      echo "【红】 DM_ROOT conflicts with active Mac profile $pin" >&2
      exit 2
    fi
    if [ ! -x "$interpreter" ] || [ ! -f "$driver" ] || [ ! -f "$root/build/port/dm/PRODUCT" ]; then
      echo "⚪ Active Mac profile $pin is incomplete" >&2
      exit 3
    fi
    if [ "$(cd -P "$root" && pwd)" != "$root" ] || [ -L "$driver" ] ||
       [ "$(cd -P "$root/re/port-tools" && pwd)" != "$root/re/port-tools" ] ||
       [ "$(cd -P "$root/build/port/dm" && pwd)" != "$root/build/port/dm" ] ||
       [ -L "$root/build/port/dm/PRODUCT" ] ||
       [ "$(cat "$root/build/port/dm/PRODUCT")" != "$product" ]; then
      echo "【红】 Active Mac workspace or revision mismatch" >&2
      exit 1
    fi
    echo "Active Mac profile $pin"
    export DM_ROOT="$root"
    case "$mode" in
      mac-build) storage_check "$root" build ;;
      mac-verify) storage_check "$root" verify ;;
      mac-enter|mac-menus|mac-repair|mac-check)
        started=$(date +%s)
        "$interpreter" -I -B "$driver" "$@"
        "$interpreter" -I -B dm/tools/workspace_storage.py --root "$root" --finish-mac "$mode" "$started" ||
          echo "QA retention incomplete. Inspect the run before cleanup." >&2
        exit 0 ;;
      mac-qa) if [[ " $* " == *" --record "* ]]; then storage_check "$root/run" audio; fi ;;
      capture) storage_check "$root/run" audio ;;
    esac
    exec "$interpreter" -I -B "$driver" "$@"
  else
    rc=$?
    if [ "$rc" != 1 ]; then echo "【红】 Cannot read local Mac profile" >&2; exit 2; fi
    if [[ $mode == mac-* ]]; then echo "⚪ No local Mac profile selected" >&2; exit 3; fi
  fi
}

# Source-only checks and the public installer never inherit an active game build.
case "$mode" in
  mac-*) route_mac "$@" ;;
  game-audio|capture|analysis) if [ -e .git ]; then route_mac "$@"; fi ;;
esac

case "$mode" in
  storage)
    shift
    exec python3 -B dm/tools/workspace_storage.py "$@" ;;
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
    if [ -e .git ]; then route_mac "$@"; fi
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
    storage_check "$DM_ROOT/run/audio" audio
    mkdir -p "$DM_ROOT/run/audio"
    out=$(mktemp -d "$DM_ROOT/run/audio/capture.XXXXXX")
    echo "Private audio run $out"
    "$py" dm/tools/scenario.py run dm/verify/bench/town_loop.scn --backend cli --front --redo 0 --out "$out" \
      --env 'DM_AUDIO=1 DM_AUDIO_DUMP={run}/input.pcm DM_AUDIO_OUT_DUMP={run}/output.pcm'
    "$py" dm/tools/audio_qc.py "$out/output.pcm" --min-seconds 1 | tee "$out/qc.txt"
    exit ;;
  ci|quick|tools|mac|native|audio|bench) ;;
  *) echo "Usage: $0 bootstrap|doctor|storage|quick|ci|tools|mac|native|audio|bench|analysis|game-audio|capture|mac-{status,build,verify,check,enter,menus,repair,qa,bench,play}"; exit 2 ;;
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
  scripts=(dm/verify/{dev,fork_gate,premerge}.sh dm/tools/re/re.sh dm/tools/{release_mac,launcher_app,extract_game,product}.sh
           dm/verify/bench/graphics_stress.sh dm/ios/tools/scenario_launch.sh)
  for f in "${scripts[@]}"; do bash -n "$f"; done
  shellcheck -S warning "${scripts[@]}"
fi
case "$mode" in
  tools|ci)
    failed=0
    for t in dm/tools/test_*.py dm/tools/re/test_*.py dm/verify/test_*.py dm/verify/touchcases/test_*.py dm/ios/tests/test_overlay_contract.py; do
      run_check "${t//\//-}" timeout 300 python3 "$t" || failed=1
    done
    exit "$failed" ;;
  bench)
    for t in dm/tools/test_{bench,bench_why,boothist,picture,shown,graphics_stress}.py; do run_check "$(basename "$t")" python3 "$t"; done
    python3 dm/tools/scenario.py check dm/verify/bench/*.scn ;;
  mac|native)
    storage_check "$PWD" build
    if [ "$mode" = native ]; then run_check ios timeout 180 make -C dm/ios/tests -j4 synthetic; fi
    run_check launcher timeout 300 swift test --package-path dm/launcher --filter CoreTests
    grep 'skipped\.' "$logs/launcher.log" || true
    run_check formats-build make -C dm/gfx/tex/tests t_fmt_mtl
    run_check formats timeout 60 dm/gfx/tex/tests/t_fmt_mtl
    run_check host timeout 300 make -C dm/host dmhost
    gfx=(t_nvn t_builtin t_deswz_gpu t_pace t_timestamp t_presproj t_fgpace t_adaptive_pace)
    validated=(t_pso_warm t_rt_geometry t_gpu_lost)
    run_check gfx-build timeout 300 make -C dm/gfx/tests -j4 "${gfx[@]}" "${validated[@]}" t_framerec
    for test in "${gfx[@]}"; do run_check "$test" timeout 90 "dm/gfx/tests/$test"; done
    for test in "${validated[@]}"; do run_check "$test" timeout 90 env MTL_DEBUG_LAYER=1 "dm/gfx/tests/$test"; done
    for case_name in late early gpu io drop; do
      run_check "t_framerec-$case_name" timeout 90 env MTL_DEBUG_LAYER=1 dm/gfx/tests/t_framerec "$case_name"
    done
    for t in dm/gfx/tests/test_*.py; do run_check "$(basename "$t")" timeout 90 python3 "$t"; done
    for test in t_loader_weak t_events t_padmap t_map_guard t_aim_cone t_ctl t_oe \
                t_screen_mac t_picrec t_picios t_video t_video_phone; do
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
