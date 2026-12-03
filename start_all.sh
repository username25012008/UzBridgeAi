#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")" && pwd)
pbx="$root/asterisk"
start_service() {
    local unit=$1
    shift
    if ! systemctl --user is-active --quiet "$unit.service"; then
        systemctl --user reset-failed "$unit.service" 2>/dev/null || true
        systemd-run --user --collect --unit="$unit" "$@"
    fi
}

component=${1:-all}
case "$component" in
    all|portal|voice|asterisk) ;;
    *) echo "Usage: $0 [all|portal|voice|asterisk]" >&2; exit 2 ;;
esac

if [[ "$component" == all || "$component" == portal ]]; then
    start_service uzbridge-portal --property="WorkingDirectory=$root" \
        "$root/.venv/bin/python" "$root/start_portal.py"
fi
if [[ "$component" == all || "$component" == voice ]]; then
    start_service uzbridge-voice --property="WorkingDirectory=$root/voice" \
        --property="EnvironmentFile=$root/voice/.env" \
        "$root/voice/.venv/bin/python" -m uvicorn app:app --host 127.0.0.1 --port 8001
fi
if [[ "$component" == all || "$component" == asterisk ]]; then
    start_service uzbridge-asterisk --property="WorkingDirectory=$pbx" \
        --setenv="UZBRIDGE_AGI_CONFIG=$pbx/uzbridge.ini" \
        --setenv="LD_LIBRARY_PATH=$pbx/runtime/lib" \
        "$pbx/runtime/sbin/asterisk" -f -C "$pbx/asterisk.conf"
fi
