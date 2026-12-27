# Installing Lemmata With a Coding Agent

This runbook is written for coding agents (Antigravity, Claude Code, Cursor, Codex, OpenCode, or Acpira) installing Lemmata on a user's machine with minimal human involvement.

## Execution rules for the agent

1. **Run non-interactively.** Do not pause to ask about defaults unless the user asked for a specific profile or an OS installer explicitly requires elevation.
2. **Choose the lightest profile that matches the user's request:**
   - Default (already using Antigravity, Claude Code, Cursor, Codex, or OpenCode): `core` + MCP auto-registration (`--client auto`) + optional VS Code extension if VS Code is installed.
   - Full workbench (user asked for Acpira + VS Code + full stack): `full` + Acpira installation.
3. **Never hardcode personal paths or fabricate tokens.**
4. **End with a concise summary** listing what was installed, the `lemmata doctor` result, and only the unavoidable human clicks (usually 1 to 2 clicks: reload session, confirm Acpira plugin card, or trust the VS Code workspace).

---

## Step 1. Ensure `uv` and Git are available

Check `uv` and `git`:

```bash
command -v git
command -v uv
```

If `uv` is missing:

- **macOS / Linux:**
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  ```
- **Windows (PowerShell):**
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

---

## Step 2. Install `lemmata` and `lemmata-mcp`

Install the latest published PyPI release (currently `0.4.0`) as a global `uv` tool (no `git clone` required):

```bash
uv tool install --upgrade lemmata
```

To install unreleased `main` features and maintenance behavior documented in this guide (or to fall back when PyPI is unreachable), install from GitHub (or use `uv sync` from a local checkout):

```bash
uv tool install --upgrade git+https://github.com/Harrinive/lemmata.git
```

Verify the executables are on `PATH`:

```bash
lemmata --help
command -v lemmata-mcp
```

---

## Step 3. Wire `lemmata-mcp` into the user's agent app

Run automatic client detection and registration:

```bash
lemmata mcp-install --client auto --json
```

- If the user named a specific app, pass `--client claude`, `--client antigravity`, `--client cursor`, `--client codex`, `--client opencode`, or `--client acpira`.
- For Claude Code, Cursor, Codex, or OpenCode project-scoped wiring, pass `--scope project --project <path>`.
- Do **not** overwrite unrelated servers in the client config; `lemmata mcp-install` merges non-destructively.

---

## Step 4. Optional: Install the VS Code Visual Workbench

Check whether VS Code (`code`) is installed:

```bash
command -v code || test -x "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
```

- If the user explicitly asked to install VS Code and it is missing:
  - **macOS (Homebrew):** `brew install --cask visual-studio-code`
  - **Linux (Debian/Ubuntu):** install via official Microsoft `.deb` or `snap install --classic code` (only if sudo/snap is available without blocking)
  - **Windows:** `winget install -e --id Microsoft.VisualStudioCode`
- Once `code` is available, install the Lemmata VS Code extension (resolves a versioned GitHub Release `.vsix` or local build automatically):
  ```bash
  lemmata install-vscode-extension --json
  ```
- The installer also registers Python for all Lemmata workspaces on this machine. For an existing research folder, open the folder containing `lemmata.yaml` and verify that the Knowledge Map and Compute Matrix load. Skip project initialization and `uv sync` when the goal is to view saved results.
- To also install the companion physics VS Code extensions (`hotic.acpira`, `h5web.vscode-h5web`, `marimo-team.vscode-marimo`, `james-yu.latex-workshop`, `mblode.zotero`):
  ```bash
  lemmata setup --profile vscode --json
  ```
- If VS Code is not installed or the extension cannot be installed yet, the user can still use the full Visual Workbench in any browser via `lemmata view <project-dir>`.

---

## Step 5. Optional: Full Acpira Desktop + plugin stack

Only run this step if the user asked for the full Acpira + VS Code setup (or already has Acpira installed):

- **Apple Silicon macOS (if `/Applications/Acpira.app` is missing):**
  Download the pinned Acpira release (`v2.2.4`) from `https://github.com/hotic/acpira/releases` (or clone Lemmata and run `bash scripts/install_mac.sh`).
- **Intel macOS / Linux:**
  Download the matching archive from `https://github.com/hotic/acpira/releases`.
- **Install the Lemmata Acpira plugin and stack tools (works directly from the `uv tool` install):**
  ```bash
  lemmata setup --profile full --client auto --json
  ```
  If `npm` is not installed and the user does not need ACP adapters, install just the Acpira plugin instead:
  ```bash
  lemmata install-plugins --prune
  ```

---

## Step 6. Optional: Initialize a physics workspace

If the user asked to create or initialize a physics project directory:

```bash
lemmata init <target-dir>
cd <target-dir> && uv sync
```

Add `--domain superconducting-qubits` or `--with-hpc` only when the user requests them.

---

## Step 7. Verify installation and report remaining human clicks

Run diagnostics:

```bash
lemmata doctor --json
```

Report back to the user with:
1. Installed components (`lemmata`, `lemmata-mcp`, configured MCP client config paths, VS Code extension / Acpira plugin if installed).
2. Any warnings from `lemmata doctor` that matter (ignore optional Zotero or SSH warnings unless requested).
3. The **human-only actions** that cannot be bypassed programmatically (typically 1 to 2 items):
   - **Reload / start a new session** in Antigravity, Claude Code, Cursor, Codex, or OpenCode so `lemmata-mcp` loads.
   - **Confirm plugin activation** on the Acpira card (if Acpira was configured).
   - **Trust the workspace** when opening the physics project in VS Code (if VS Code was configured).

Development installer scope support: Claude Code, Cursor, Codex, and OpenCode
accept `user` and `project`. Antigravity and Acpira accept only `user`; requesting
`project` returns an error before writing. `--scope user --project PATH` binds the
MCP server globally to that workspace and is reported as a global binding.
Acpira does not accept this binding; select its workspace in the host instead.

Development workspace layouts use canonical runtime paths for conventions,
knowledge/claims, backtracks, events, runs, research state, and trash. Overrides
of those `paths` fields now fail before the MCP, browser, curator, or graph engine
reads/writes research data; no automatic migration rewrites existing workspaces.
`paper_dir`, `notebooks_dir`, and `contracts_dir` remain publication/layout metadata.

Development wheel updates require the active interpreter and bundled module to
match the uv tool directory and its Lemmata receipt. Unknown ownership (including
pip environments and unsupported receipt formats) stops before upgrades or host
integrations; use the original installer, then rerun setup. Supported uv upgrades
start the owned environment's Python in isolated mode to load the new implementation
and manifest for integrations, retaining the selected profile, role, client, scope,
and paths. A failed handoff is reported without running old integration code. Missing versioned VSIX assets fail explicitly; the
installer does not substitute an unversioned Marketplace extension. Live client
activation and host launch-directory routing still require host-specific checks.

Upstream checks with failed commit, release, or license endpoints report an
incomplete/unreachable observation, preserving individual endpoint errors. A
release endpoint's HTTP 404 means no release, rather than a failed check. Unified
status includes `upstream_offline`. Wheels include declared swap playbooks and the
audit index; an explicit target without a dedicated playbook reports that absence.

Plugin diagnostics distinguish installation integrity from activation state. Clean files with absent, unreadable, or invalid activation state produce a warning that names both facts. Disabled and pending plugins also warn. Only an enabled plugin with a valid installation receives an `ok` plugin check. These offline observations do not establish that a native host loaded the plugin.
Expired activity observations remain visible with unknown liveness until the
source reports a terminal state; a live local PID does not expire into completion.

Per-verification `VerificationContract.conventions_file` and explicit curator
conventions inputs remain supported; the runtime layout restriction applies to
global `lemmata.yaml` paths overrides.

Custom upstream registries declare `swap_playbook_target: owner/repository` beside
`swap_playbook`. The target must match exactly (case-insensitive); a playbook
without target metadata is not assigned to an explicit replacement request.
