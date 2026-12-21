# Swap Playbook: `shell` — `hotic/acpira` → `deepseek-ai/deepseek-harness`

> **Capability:** `shell` · **Config Key:** `lemmata.yaml` → `adapters.shell: deepseek-harness`  
> **Source Audits:** [`hotic/acpira`](../../docs/study/02-repo-audits/hotic--acpira.md) (`f0ed7d8`, MIT) → [`deepseek-ai/deepseek-harness`](../../docs/study/02-repo-audits/deepseek-ai--deepseek-harness.md) (`9e7a0955`, MIT)  
> **Optional Companion:** [`omdsh-dev/DSH-better-sidebar`](../../docs/study/02-repo-audits/omdsh-dev--DSH-better-sidebar.md) (MIT) + MIT side-chat plugins (`sluminositys/dsh-nested-followups`, `ChenRuoT/dsh-sidebar-qa`, `NoName4Me/dsh-sidechat`, `chenxiachan/thoughtdag`)

---

## 1. When to Trigger This Swap

Execute this swap if **any** of the following occurs:

- `hotic/acpira` becomes `archived`, `license_changed`, or `stale` (> 90 days without commits) in `upstream/UPSTREAM_DASHBOARD.md`.
- You prefer direct API keys as your main loop driver in exchange for DeepSeek Harness's pure TypeScript/React Cordis plugin kernel, native **zero-copy SQLite Segment Tree KV-cache-preserving forks** (`v3.sql`), and native **OS-level sandboxing** (`bwrap`/Landlock/Seatbelt).
- Acpira's compacted-JSON fork replay or Unix PID-only kill becomes a blocker for heavy recursive side-chat workflows.

**Known trade-offs to accept before swapping:**
- External CLIs (`claude`, `codex`, custom ACP) run in DeepSeek Harness as **one-shot subagents** (`capabilities = NO_START_CAPABILITIES` in `subagent-claude-code`), not top-level interactive chats.
- `apps/desktop` (Electron 44) is single-window; for multi-monitor layouts, open multiple browser windows connected to the headless `dsh web` daemon.

---

## 2. Boundary & Blast Radius

| Surface | Impact | Notes |
|---|---|---|
| **MCP Servers** (`lemmata-mcp`, plus domain `lemmata-*-mcp`) | **Zero code change** | Register the exact same `.venv/bin/lemmata-mcp` stdio command in DeepSeek Harness's `mcp-manager` config. |
| **Physics State** (`conventions.yaml`, `knowledge/claims/*.md`, `knowledge/events.jsonl`, `BACKTRACKS.md`, `.research/`, `contracts/`, `paper/*.tex`) | **Zero migration** | All canonical project truth lives in plain Git-tracked files and SQLite/HDF5 stores outside the shell. |
| **Safety Hooks** (`hooks/guard_gitignored_binaries.py`) | **Config re-wire only** | Bind via `packages/experimental/hooks-claude-code` or a Cordis `tools/pre-execute` plugin listener. |
| **Shell Plugin** (`plugins/lemmata`) | **Adapter port required** | Translate the Acpira Schema-1 manifest (`plugin.json` + Python ndjson `runtime.py` + `@acpira/plugin-ui`) into DeepSeek Harness Cordis Host+Client packages (`dsh plugin add` + `cordis.patch.yml`). |
| **IDE Authoring** (VS Code + `vscode-extension/` + `vscode-h5web` + `h5grove` + `marimo-lsp` + `LaTeX Workshop`) | **Minimal change** | Connect via DeepSeek Harness `ui-open-in-app` or Remote-SSH instead of the Acpira VS Code extension. |

---

## 3. Step-by-Step Migration Checklist

### Step 1 — Install Stock `deepseek-harness` (Zero Core Fork)
```bash
# Install Node >= 24.22 / pnpm 11 or single-exe Python wheel on your always-on host (Linux server or laptop)
npm install -g @deepseek-ai/dsh
dsh --version
```
Verify that optional non-permissive plugins (`@deepseek-ai/libreoffice-kit*` MPL-2.0, `@anthropic-ai/claude-agent-sdk*`) are **excluded** from your profile in `cordis.patch.yml`.

### Step 2 — Register Unmodified Harness-Neutral MCP Servers
Point DeepSeek Harness's `mcp-manager` at `lemmata-mcp` (or individual domain servers):
- `lemmata-mcp`
- `lemmata-runs-mcp`, `lemmata-verify-mcp`, `lemmata-gc-mcp`, `lemmata-hpc-mcp`, `lemmata-kg-mcp`

### Step 3 — Preserve Audited Safety Guards (CRITICAL)
DeepSeek Harness's experimental `packages/experimental/worktree/src/removal.ts:111-138` **skips gitignored files** before calling `git worktree remove` (same class of data-loss bug as `claude-code#117682`). Before enabling worktrees:
1. Wire `hooks/guard_gitignored_binaries.py` into `packages/experimental/hooks-claude-code` **and** a fail-closed Cordis `tools/pre-execute` listener blocking recursive deletes and `git worktree remove` whenever `*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, or `*.jld2` exist.
2. Do not rely on `packages/experimental/client-ui-sidechat`'s prompt-only read-only policy — install `sluminositys/dsh-nested-followups` or `NoName4Me/dsh-sidechat` enforcing `ctx.tools.restrict()` at execution time.

### Step 4 — Port UI Surfaces via Cordis Slots (Zero Core Fork)
Map `plugins/lemmata` surfaces to DeepSeek Harness extension registries:

| Acpira Surface (`plugins/lemmata`) | DeepSeek Harness Cordis Seam |
|---|---|
| `guard_hook.py` (`permission` / `beforeEdit` hook) | `tools/pre-execute` waterfall listener (`packages/core/tools/src/pipeline.ts`) |
| `ui/compute_panel.tsx` (`panel.tab` + `slurm-poll`) | `ctx.jobs` provider + `ctx.sidebarRightTabs` (`priority: 'extension'`) |
| `ui/knowledge_panel.tsx` (`panel.tab` + `message.actions`) | `ctx.sidebarRightTabs` + `conversation.chat.selection-actions` |

Install the custom bundle with `dsh plugin add <pkg>` and pin your profile in `cordis.patch.yml`.

### Step 5 — Switch `lemmata.yaml` & Launch Headless Daemon
1. Set `adapters.shell: deepseek-harness` in each active project's `lemmata.yaml`.
2. Start the headless daemon on your always-on host:
   ```bash
   dsh web --host 127.0.0.1 --port 7420
   ```
   Access from your laptop via Tailscale or SSH port-forwarding + QR/owner-approved pairing cookies.

---

## 4. Verification & Rollback

**Verification checklist:**
- [ ] All 5 `lemmata-*-mcp` servers respond inside a DSH session (`list_runs`, `verify_contract`, `plan_cleanup`, `list_claims`).
- [ ] Attempt `rm -rf` or `git worktree remove` in a scratch directory containing a gitignored `test.h5` — verify `tools/pre-execute` blocks it fail-closed.
- [ ] Fork a session mid-turn and verify KV-cache prefix continuity (`v3.sql` zero-copy segment created).
- [ ] Run `uv run pytest -m unit` and `uv run lemmata doctor`.

**Instant Rollback:**
Because zero physics state was migrated and `hotic/acpira` plugins remain untouched in `plugins/`, rolling back takes < 2 minutes:
1. Revert `adapters.shell: acpira` in `lemmata.yaml`.
2. Stop `dsh web` and restart `acpira serve --service --gateway`.
3. Run `uv run lemmata install-plugins` to restore Acpira plugins.
