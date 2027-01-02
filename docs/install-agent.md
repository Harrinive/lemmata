# Installing Lemmata With a Coding Agent

This runbook is written for coding agents (Antigravity, Claude Code, Cursor, Codex, OpenCode, or Acpira) installing Lemmata on a user's machine with minimal human involvement.

## Execution rules for the agent

1. **Run non-interactively.** Do not pause to ask about defaults unless the user asked for a specific profile or an OS installer explicitly requires elevation.
2. **Choose the lightest profile that matches the user's request.**
   - Default (already using Antigravity, Claude Code, Cursor, Codex, or OpenCode) uses `core`, MCP auto-registration (`--client auto`), and the VS Code extension when VS Code is installed.
   - Full workbench (user asked for Acpira + VS Code + full stack) uses `full` plus Acpira Desktop installation.
3. **Never hardcode personal paths or fabricate tokens.**
4. **End with a concise summary.** List what was installed, the `lemmata doctor` result, and only the unavoidable human clicks (usually 1 to 2 clicks to reload the session, confirm the Acpira plugin card, or trust the VS Code workspace).

---

## Step 1. Ensure `uv` and Git are available

Check `uv` and `git`:

```bash
command -v git
command -v uv
```

If `uv` is missing, install it for the user's platform.

- **macOS / Linux.**
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  ```
- **Windows (PowerShell).**
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

---

## Step 2. Install `lemmata` and `lemmata-mcp`

Install the latest published PyPI release (currently `0.9.0`) as a global `uv` tool (no `git clone` required):

```bash
uv tool install --upgrade lemmata
```

To install unreleased `main` features and maintenance behavior documented in this guide (or to fall back when PyPI is unreachable), install from GitHub or use `uv sync` from a local checkout:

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
- For **Acpira** and **Antigravity**, `lemmata mcp-install` also installs the native Lemmata plugin (physics rules, skills, and automatic safety/curation hooks). For **Claude Code**, **Cursor**, **Codex**, and **OpenCode**, it registers the `lemmata-mcp` tools non-destructively (without modifying user-owned `AGENTS.md` or `.agents/hooks.json`).
- For Claude Code, Cursor, Codex, or OpenCode project-scoped wiring, pass `--scope project --project <path>`.
- Do **not** overwrite unrelated servers in the client config; `lemmata mcp-install` merges non-destructively.

---

## Step 4. Optional VS Code Lemmata Workbench

Check whether VS Code (`code`) is installed:

```bash
command -v code || test -x "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
```

- If the user explicitly asked to install VS Code and it is missing, install it with the OS package manager (`brew install --cask visual-studio-code` on macOS, the official Microsoft `.deb` or `snap install --classic code` on Debian/Ubuntu when elevation is available without blocking, or `winget install -e --id Microsoft.VisualStudioCode` on Windows).
- Once `code` is available, install the Lemmata VS Code extension (resolves a versioned GitHub Release `.vsix` or local build automatically):
  ```bash
  lemmata install-vscode-extension --json
  ```
- The installer verifies bridge imports in isolated mode (`-I`) and writes the shared per-user Python interpreter path atomically to `~/.local/share/lemmata/vscode-python`. For an existing research folder, open the folder containing `lemmata/config.yaml` and verify that **Knowledge Map** and **Compute & Data** load. Skip project initialization and `uv sync` when the goal is only to view saved results.
- **Interpreter override (`lemmata.pythonPath`).** If the user sets `lemmata.pythonPath` in VS Code user or workspace settings, the extension tries that interpreter first before falling back to `~/.local/share/lemmata/vscode-python` and the Lemmata `uv` tool. Clear `lemmata.pythonPath` to return to the shared per-user installation.
- To also install the companion physics VS Code extensions (`hotic.acpira`, `h5web.vscode-h5web`, `marimo-team.vscode-marimo`, `james-yu.latex-workshop`, `mblode.zotero`):
  ```bash
  lemmata setup --profile vscode --json
  ```
- If VS Code is not installed or the extension cannot be installed yet, the user can still use the full Lemmata Workbench in any browser via `lemmata view <project-dir>`.

---

## Step 5. Optional full Acpira Desktop and plugin stack

Only run this step if the user asked for the full Acpira + VS Code setup or already has Acpira installed.

- **Apple Silicon macOS (if `/Applications/Acpira.app` is missing).** Download the pinned Acpira release (`v2.2.4`) from `https://github.com/hotic/acpira/releases` or clone Lemmata and run `bash scripts/install_mac.sh`.
- **Intel macOS / Linux.** Download the matching archive from `https://github.com/hotic/acpira/releases`.
- **Install the Lemmata Acpira plugin and stack tools (works directly from the `uv tool` install).**
  ```bash
  lemmata setup --profile full --client auto --json
  ```
  If `npm` is not installed and the user does not need ACP adapters, install just the Acpira plugin instead:
  ```bash
  lemmata install-plugins --prune
  ```

---

## Step 6. Optional physics workspace initialization

If the user asked to create or initialize a physics project directory:

```bash
lemmata init <target-dir>
cd <target-dir> && uv sync
```

`lemmata init` creates the tracked `lemmata/` directory, the gitignored `.lemmata/` directory, `pyproject.toml`, `.gitignore`, `runs/`, and `notebooks/`. It never creates or modifies user-owned `AGENTS.md`, `.agents/hooks.json`, or a vendored `hooks/` folder.

Add `--domain superconducting-qubits` or `--with-hpc` only when the user requests them.

---

## Step 7. Verify installation and report remaining human clicks

Run diagnostics:

```bash
lemmata doctor --json
```

Report back to the user with three concise items.

1. Installed components (`lemmata`, `lemmata-mcp`, configured MCP client config paths, and the VS Code extension or Acpira plugin if installed).
2. Any warnings from `lemmata doctor` that matter (ignore optional Zotero or SSH warnings unless requested).
3. The **human-only actions** that cannot be bypassed programmatically (typically 1 to 2 items).
   - **Reload or start a new session** in Antigravity, Claude Code, Cursor, Codex, or OpenCode so `lemmata-mcp` loads.
   - **Confirm plugin activation** on the Acpira card (if Acpira was configured).
   - **Trust the workspace** when opening the physics project in VS Code (if VS Code was configured).

---

## Operational reference

Keep these constraints in mind when troubleshooting client scopes, upgrades, workspace layouts, or diagnostics on `main`.

### MCP client scopes and project bindings

- Claude Code, Cursor, Codex, and OpenCode accept both `--scope user` and `--scope project`.
- Antigravity and Acpira accept only `--scope user`; requesting `project` returns an error before writing.
- Passing `--scope user --project <path>` binds `lemmata-mcp` globally to that workspace and reports it as a global binding. Acpira does not accept this binding; select its workspace in the host instead.

### Upgrade ownership and VSIX assets

- Wheel upgrades via `lemmata update` require the active interpreter and bundled module to match the `uv` tool directory and its Lemmata receipt. Unknown ownership (such as `pip` environments or unsupported receipt formats) stops before upgrading or modifying host integrations; upgrade with the original installer and rerun setup.
- Supported `uv` upgrades start the owned environment's Python in isolated mode (`-I`) to load the new implementation and manifest while retaining the selected profile, role, client, scope, and paths. A failed handoff reports the failure without executing stale integration code.
- Missing versioned `.vsix` assets fail explicitly instead of substituting an unversioned Marketplace extension. Live client activation and host launch-directory routing still require host-specific verification.

### Workspace paths, hooks, and conventions

- Tracked Lemmata project state lives under `lemmata/` (`lemmata/config.yaml`, `lemmata/conventions.yaml`, `lemmata/BACKTRACKS.md`, `lemmata/runs.jsonl`, `lemmata/figures.jsonl`, `lemmata/claims/*.md`, `lemmata/notes/*.md`, `lemmata/lenses/*.yaml`, `lemmata/receipts/*.json`, `lemmata/views/*.yaml`, and `lemmata/contracts/`).
- Disposable and machine-local state lives under gitignored `.lemmata/` (`runs.sqlite`, `kg.sqlite`, `events.jsonl`, `change_history.json`, `kg_curator_state.json`, `proposals/`, `receipts/`, `progress/`, `run-metrics/`, `run-stdout/`, `thumbs/`, `trash/`, advisory locks, and activity or session files).
- Workspaces use canonical runtime paths for `lemmata/` tracked files, `runs/`, `.lemmata/`, and `.lemmata/trash/`. Overrides of those `paths` fields in `lemmata/config.yaml` fail before the MCP server, browser, curator, or graph engine reads or writes research data, with no automatic migration.
- `paper_dir`, `notebooks_dir`, and `contracts_dir` (default `lemmata/contracts`) remain configurable publication and layout metadata. Per-verification `VerificationContract.conventions_file` and explicit curator conventions inputs remain supported.
- In Acpira, `plugins/lemmata/run_hook.py` enforces `beforeEdit` and `afterTurn` directly from packaged `lemmata_core.hooks`. In Antigravity, the installed plugin runs `agy_hooks.py` for safety guards, cold-start briefings, and Lab-Note/milestone curation. Outside those two plugins, agents can run `lemmata hook <before-prompt|before-edit|after-turn|guard-binaries|check-conventions>`, `lemmata track`, `lemmata note`, and `lemmata backtrack` from the CLI without vendoring `hooks/` into the workspace.

### Diagnostics, activity, and upstream checks

- Plugin checks separate installation integrity from activation state. Clean files with absent, unreadable, or invalid activation state emit a warning naming both facts; disabled and pending plugins also warn. Only an enabled plugin with a valid installation receives an `ok` check. Offline checks do not establish that a native host loaded the plugin.
- Expired activity observations remain visible with unknown liveness until the source reports a terminal state; a live local PID does not expire into completion.
- Upstream checks with failed commit, release, or license endpoints report an incomplete or unreachable observation while preserving individual endpoint errors (an HTTP 404 on the release endpoint means no release rather than a failed check). Unified `lemmata status` includes `upstream_offline`.
- Wheels bundle declared swap playbooks and the audit index. Custom upstream registries declare `swap_playbook_target` (`owner/repository`) beside `swap_playbook`; targets must match exactly (case-insensitive), and an explicit replacement request without a matching playbook reports that absence.
