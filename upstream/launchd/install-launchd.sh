#!/usr/bin/env bash
# Install, preview, or uninstall the macOS LaunchAgent for lemmata Upstream Repo Radar.
# Does NOT run automatically unless explicitly invoked by the user.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
TEMPLATE="${SCRIPT_DIR}/com.lemmata.upstream-check.plist.tmpl"
LABEL="com.lemmata.upstream-check"
LAUNCH_AGENTS_DIR="${HOME}/Library/LaunchAgents"
TARGET_PLIST="${LAUNCH_AGENTS_DIR}/${LABEL}.plist"
LOG_DIR="${HOME}/Library/Logs/lemmata"

SCHEDULE="weekly"
DRY_RUN=0
UNINSTALL=0
RUN_NOW=0

usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Render and install the macOS LaunchAgent (${LABEL}) that periodically runs:
  uv run lemmata-upstream check --write-dashboard --json-out upstream/status.json

Options:
  --weekly       Run every Monday at 09:00 local time (default)
  --daily        Run every day at 09:00 local time
  --dry-run      Print rendered plist and validate with plutil without installing
  --run-now      Trigger one immediate run via launchctl kickstart after installing
  --uninstall    Unload and remove ${TARGET_PLIST}
  -h, --help     Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --weekly)
            SCHEDULE="weekly"
            shift
            ;;
        --daily)
            SCHEDULE="daily"
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --run-now)
            RUN_NOW=1
            shift
            ;;
        --uninstall)
            UNINSTALL=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

UID_NUM="$(id -u)"

if [[ "${UNINSTALL}" -eq 1 ]]; then
    launchctl bootout "gui/${UID_NUM}" "${TARGET_PLIST}" 2>/dev/null || \
        launchctl unload "${TARGET_PLIST}" 2>/dev/null || true
    if [[ -f "${TARGET_PLIST}" ]]; then
        rm -f "${TARGET_PLIST}"
        echo "Removed ${TARGET_PLIST}"
    else
        echo "LaunchAgent not installed at ${TARGET_PLIST}"
    fi
    exit 0
fi

if [[ ! -f "${TEMPLATE}" ]]; then
    echo "Error: template not found at ${TEMPLATE}" >&2
    exit 1
fi

UV_BIN="$(command -v uv || true)"
if [[ -z "${UV_BIN}" ]]; then
    echo "Error: 'uv' not found in PATH. Install uv first (https://docs.astral.sh/uv/)." >&2
    exit 1
fi

GH_BIN="$(command -v gh || true)"
PATH_PARTS=()
add_path_part() {
    local candidate="$1"
    [[ -z "${candidate}" ]] && return 0
    local existing
    for existing in "${PATH_PARTS[@]:-}"; do
        [[ "${existing}" == "${candidate}" ]] && return 0
    done
    PATH_PARTS+=("${candidate}")
}
add_path_part "$(dirname "${UV_BIN}")"
if [[ -n "${GH_BIN}" ]]; then
    add_path_part "$(dirname "${GH_BIN}")"
fi
add_path_part "/opt/homebrew/bin"
add_path_part "/usr/local/bin"
add_path_part "/usr/bin"
add_path_part "/bin"
ENV_PATH="$(IFS=:; echo "${PATH_PARTS[*]}")"

if [[ "${SCHEDULE}" == "daily" ]]; then
    SCHEDULE_BLOCK=$'        <key>Hour</key>\n        <integer>9</integer>\n        <key>Minute</key>\n        <integer>0</integer>'
else
    SCHEDULE_BLOCK=$'        <key>Weekday</key>\n        <integer>1</integer>\n        <key>Hour</key>\n        <integer>9</integer>\n        <key>Minute</key>\n        <integer>0</integer>'
fi

TMP_PLIST="$(mktemp "${TMPDIR:-/tmp}/${LABEL}.XXXXXX.plist")"
trap 'rm -f "${TMP_PLIST}"' EXIT

python3 - "${TEMPLATE}" "${TMP_PLIST}" "${REPO_ROOT}" "${UV_BIN}" "${ENV_PATH}" "${HOME}" "${LOG_DIR}" "${SCHEDULE_BLOCK}" <<'PY'
import sys
from pathlib import Path
from xml.sax.saxutils import escape

tmpl_path, out_path, repo_root, uv_bin, env_path, user_home, log_dir, schedule_block = sys.argv[1:]
content = Path(tmpl_path).read_text(encoding="utf-8")
replacements = {
    "__REPO_ROOT__": escape(repo_root),
    "__UV_BIN__": escape(uv_bin),
    "__ENV_PATH__": escape(env_path),
    "__USER_HOME__": escape(user_home),
    "__LOG_DIR__": escape(log_dir),
    "__SCHEDULE_BLOCK__": schedule_block,
}
for key, value in replacements.items():
    content = content.replace(key, value)
Path(out_path).write_text(content, encoding="utf-8")
PY

if command -v plutil >/dev/null 2>&1; then
    plutil -lint "${TMP_PLIST}" >/dev/null
fi

if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "# Dry run (${SCHEDULE}) — validated plist preview:"
    cat "${TMP_PLIST}"
    exit 0
fi

mkdir -p "${LAUNCH_AGENTS_DIR}" "${LOG_DIR}"
cp "${TMP_PLIST}" "${TARGET_PLIST}"
chmod 644 "${TARGET_PLIST}"

# Unload any previous definition before loading the updated plist
launchctl bootout "gui/${UID_NUM}" "${TARGET_PLIST}" 2>/dev/null || \
    launchctl unload "${TARGET_PLIST}" 2>/dev/null || true

if ! launchctl bootstrap "gui/${UID_NUM}" "${TARGET_PLIST}" 2>/dev/null; then
    launchctl load -w "${TARGET_PLIST}"
fi

echo "Installed and loaded ${LABEL} (${SCHEDULE}) -> ${TARGET_PLIST}"
echo "Logs: ${LOG_DIR}/upstream-check.{stdout,stderr}.log"

if [[ "${RUN_NOW}" -eq 1 ]]; then
    launchctl kickstart -k "gui/${UID_NUM}/${LABEL}"
    echo "Triggered immediate run for ${LABEL}."
fi
