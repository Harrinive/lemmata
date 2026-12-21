#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARCH="$(uname -m)"
if [ "$ARCH" != "arm64" ]; then
  echo "ERROR: scripts/install_mac.sh downloads the Apple Silicon (aarch64) Acpira build; detected '$ARCH'." >&2
  echo "       For Intel macOS or Linux, download Acpira from https://github.com/hotic/acpira/releases" >&2
  echo "       and then run: uv run lemmata setup --role laptop" >&2
  exit 1
fi

ACPIRA_TAG="${ACPIRA_TAG:-v2.2.4}"
ACPIRA_DMG="Acpira_${ACPIRA_TAG#v}_aarch64.dmg"
RELEASE_BASE="https://github.com/hotic/acpira/releases/download/${ACPIRA_TAG}"

if [ ! -d "/Applications/Acpira.app" ] || [ "${FORCE_ACPIRA_REINSTALL:-0}" = "1" ]; then
  echo "==> Downloading and verifying Acpira ${ACPIRA_TAG}"
  TMPDIR_DL="$(mktemp -d)"
  MOUNT_PT="/Volumes/AcpiraInstall"
  cleanup_dmg() {
    if [ -d "$MOUNT_PT" ]; then
      hdiutil detach "$MOUNT_PT" -quiet 2>/dev/null || hdiutil detach "$MOUNT_PT" -force -quiet 2>/dev/null || true
    fi
    rm -rf "$TMPDIR_DL"
  }
  trap cleanup_dmg EXIT

  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh release download "$ACPIRA_TAG" --repo hotic/acpira \
      -p "$ACPIRA_DMG" -p "SHA256SUMS" -D "$TMPDIR_DL" --clobber
  else
    curl -fsSL "${RELEASE_BASE}/${ACPIRA_DMG}" -o "$TMPDIR_DL/$ACPIRA_DMG"
    curl -fsSL "${RELEASE_BASE}/SHA256SUMS" -o "$TMPDIR_DL/SHA256SUMS"
  fi

  (cd "$TMPDIR_DL" && shasum -a 256 -c <(grep "$ACPIRA_DMG" SHA256SUMS))
  hdiutil attach "$TMPDIR_DL/$ACPIRA_DMG" -mountpoint "$MOUNT_PT" -nobrowse -readonly

  STAGED_APP="/Applications/Acpira.app.new"
  rm -rf "$STAGED_APP"
  cp -R "$MOUNT_PT/Acpira.app" "$STAGED_APP"
  rm -rf /Applications/Acpira.app
  mv "$STAGED_APP" /Applications/Acpira.app

  hdiutil detach "$MOUNT_PT" -quiet || hdiutil detach "$MOUNT_PT" -force -quiet
fi

mkdir -p "$HOME/.local/bin"
if [ -x "/Applications/Acpira.app/Contents/MacOS/acpira-engine" ]; then
  ln -sf /Applications/Acpira.app/Contents/MacOS/acpira-engine "$HOME/.local/bin/acpira"
  echo "    acpira engine version: $("$HOME/.local/bin/acpira" --version)"
fi

echo "==> Running declarative lemmata setup --role laptop (driven by stack.yaml)"
(cd "$REPO_ROOT" && uv run lemmata setup --role laptop)

echo "==> Done. Run 'uv run lemmata status' to verify your setup."
