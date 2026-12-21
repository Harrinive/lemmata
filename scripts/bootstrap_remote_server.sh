#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ] || [ -z "${1:-}" ]; then
  echo "Usage: bash scripts/bootstrap_remote_server.sh <ssh-host-alias>" >&2
  echo "Example: bash scripts/bootstrap_remote_server.sh my-lab-server" >&2
  exit 2
fi

HOST="$1"
case "$HOST" in
  -*)
    echo "ERROR: SSH host alias must not start with '-': '$HOST'" >&2
    exit 2
    ;;
esac

echo "==> Checking SSH reachability for ${HOST} (single non-interactive attempt)"
ssh -o BatchMode=yes -o ConnectTimeout=8 -- "$HOST" 'uname -a && nproc && free -h | head -n 2'

cat <<EOF

Next steps on ${HOST} (Linux server, driven declaratively by stack.yaml):
  1. Ensure \`uv\` and Node/npm (with a user-writable prefix such as \`~/.local\`) are installed:
       curl -LsSf https://astral.sh/uv/install.sh | sh
       source "\$HOME/.local/bin/env"
       export PATH="\$HOME/.local/bin:\$PATH"
  2. Clone or copy this lemmata repo to ${HOST}, then preview and run:
       uv run lemmata setup --role server --dry-run
       uv run lemmata setup --role server
     (Installs workspace tools, srunx, sillon, marimo, ACP adapters, and lemmata; skips GUI apps.)
  3. Connect from Acpira Desktop -> Settings -> Connections -> Add SSH host.
     (Acpira pushes its headless binary over SSH stdin; no remote build needed.)
  4. Enable user lingering so background sessions survive logout:
       loginctl enable-linger "\$USER"
  5. Optional: tunnel remote h5grove or \`lemmata view\` over SSH from your laptop:
       ssh -N -L 8888:127.0.0.1:8888 -L 8765:127.0.0.1:8765 -- ${HOST}
EOF
