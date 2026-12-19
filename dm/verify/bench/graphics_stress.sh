#!/bin/bash
# Run and score one isolated foreground lighting test. Never build, sign or install an app here.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
backend=${1:-}
rounds=${2:-1}
fail() { printf '【红】 %s\n' "$*" >&2; exit 1; }
[[ $rounds =~ ^([1-9]|[1-7][0-9]|80)$ ]] || fail "Choose 1 to 80 rounds per area."
export DM_ROOT="${DM_ROOT:-$HOME/dm-work}"
case "$backend" in
    mac-app)
        [[ $# -le 3 ]] || fail "Use mac-app [rounds [WIDTHxHEIGHT]]."
        if [[ $# -eq 3 ]]; then
            [[ $3 =~ ^([1-9][0-9]{2,3})x([1-9][0-9]{2,3})$ ]] &&
                (( BASH_REMATCH[1] >= 1280 && BASH_REMATCH[1] <= 7680 &&
                   BASH_REMATCH[2] >= 720 && BASH_REMATCH[2] <= 4320 )) ||
                fail "Use a display size between 1280x720 and 7680x4320."
        fi
        export DM_MAC_APP="${DM_MAC_APP:-$DM_ROOT/out/macapp_test/D2R Metal.app}"
        [[ -d $DM_MAC_APP/Contents/MacOS ]] || fail "Prepare the isolated Mac test app first."
        ;;
    device)
        [[ $# -eq 3 && -n $3 ]] || fail "Use device <rounds> <private QA bundle ID>."
        # shellcheck source=../../ios/tools/local_env.sh
        source dm/ios/tools/local_env.sh
        local_env_need DM_BUNDLE_ID DM_DEVICE
        [[ $DM_BUNDLE_ID == "$3" ]] || fail "The configured device app differs from the requested QA bundle."
        export SCN_FRESH_QA_ID="$3"
        local_env_udid || fail "Connect and unlock the QA phone over USB."
        export DM_BUNDLE_ID DM_DEVICE DM_IOS_UDID
        export DM_DEVLOCK_DIR="$DM_ROOT/run/ios/device.lock" DM_DEVLOCK_CLASS=measure
        export DM_DEVLOCK_MAX_S=$((360 + 65 * rounds))
        ;;
    *) fail "Use mac-app [rounds] or device <rounds> <private QA bundle ID>." ;;
esac
dm/verify/dev.sh storage --root "$DM_ROOT" --gib 1
parent="$DM_ROOT/run/graphics.noindex"
mkdir -p "$parent"
out=$(mktemp -d "$parent/stress-XXXXXXXX")
echo "Private graphics evidence in $out"
scn=dm/verify/bench/graphics_stress.scn
if (( rounds > 1 )); then
    scn=$out/graphics_soak.scn
    python3 dm/tools/graphics_stress.py soak --rounds "$rounds" >"$scn"
fi
trace='DM_LINK_TRACE={run}/pace DM_NVN_TSV={run}/nvn.tsv DM_NVN_TSV_CALLS=0'
if [[ $backend == mac-app && $# -eq 3 ]]; then
    # Exercise both the recommendation and the cost of the final drawable.
    # The physical monitor's refresh rate and system settings stay unchanged.
    trace+=" DM_TEST_SCREEN_PX=$3 DM_TEST_DRAWABLE_PX=$3"
fi
if [[ $backend == device ]]; then
    # Pin the profile just checked, avoiding a second local.env lookup at launch.
    export DM_LOCAL_ENV="$out/selected.env"
    : >"$DM_LOCAL_ENV"
    # shellcheck source=../../ios/tools/devlock.sh
    source dm/ios/tools/devlock.sh
    devlock_acquire "Graphics stress"
    trap devlock_release EXIT
    token=${out##*/}
    trace="DM_LINK_TRACE=$token-pace DM_NVN_TSV=$token-nvn.tsv DM_NVN_TSV_CALLS=0"
fi
scenario_rc=0
python3 dm/tools/scenario.py run "$scn" --backend "$backend" --front --redo 0 --out "$out" --env "$trace" || scenario_rc=$?
if [[ $backend == device && -s $out/port.log ]]; then
    # Pull diagnostic evidence before releasing the phone, even after the
    # guard stopped a run. Never give an interrupted session a passing score.
    copy_rc=0
    for file in pace.shown nvn.tsv; do
        xcrun devicectl device copy from --device "$DM_DEVICE" --timeout 60 \
            --domain-type appDataContainer --domain-identifier "$DM_BUNDLE_ID" \
            --source "Documents/$token-$file" --destination "$out/$file" >"$out/$file.copy.log" 2>&1 ||
            { printf '【红】 Could not retrieve %s. This run is unjudged.\n' "$file" >&2; copy_rc=3; }
    done
    devlock_release
    trap - EXIT
    if (( scenario_rc != 0 || copy_rc != 0 )); then
        python3 dm/tools/graphics_stress.py thermal "$out" >"$out/thermal.json" || :
        if (( scenario_rc == 0 )); then exit "$copy_rc"; fi
    fi
fi
if (( scenario_rc != 0 )); then exit "$scenario_rc"; fi
rc=0
python3 dm/tools/graphics_stress.py report "$out" >"$out/stress.json" || rc=$?
if [[ $rc == 0 || $rc == 1 ]] && [[ -s $out/stress.json ]]; then
    python3 - "$out/stress.json" <<'PY'
import json
import sys

with open(sys.argv[1]) as stream:
    result = json.load(stream)
print(f"{result['screen']} over {result['steady_seconds']} s of steady play")
for area, stats in result["areas"].items():
    print(f"{area}   slowest window {stats['min_real_fps']:.2f} real / {stats['min_fps']:.2f} shown fps"
          f"   late {stats['late']}   discarded {stats['discarded']}   max GPU p95 {stats['max_gpu_p95_ms']} ms")
PY
fi
exit "$rc"
