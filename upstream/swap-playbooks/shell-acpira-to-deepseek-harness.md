# Swap playbook: `shell` (`hotic/acpira` to `deepseek-ai/deepseek-harness`)

> **Capability:** `shell` · **Config Key:** `lemmata/config.yaml` (`adapters.shell: deepseek-harness`)  
> **Source Audits:** [`hotic/acpira`](../../docs/study/02-repo-audits/hotic--acpira.md) (`f0ed7d8`, MIT) to [`deepseek-ai/deepseek-harness`](../../docs/study/02-repo-audits/deepseek-ai--deepseek-harness.md) (`9e7a0955`, MIT)  
> **Optional Companion:** [`omdsh-dev/DSH-better-sidebar`](../../docs/study/02-repo-audits/omdsh-dev--DSH-better-sidebar.md) (MIT) and MIT side-chat plugins (`sluminositys/dsh-nested-followups`, `ChenRuoT/dsh-sidebar-qa`, `NoName4Me/dsh-sidechat`, `chenxiachan/thoughtdag`)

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
| **MCP server** (`lemmata-mcp`) | **Zero code change** | Register the same `lemmata-mcp` stdio command in DeepSeek Harness `mcp-manager` config (9 local tools plus auto-gated `cluster_jobs`; batch recovery runs through `lemmata kg recover`). |
| **Physics state** (`lemmata/`, `.lemmata/`, `runs/`, `paper/*.tex`) | **Zero migration** | All canonical project truth (`lemmata/config.yaml`, `lemmata/conventions.yaml`, `lemmata/BACKTRACKS.md`, `lemmata/claims/*.md`, `lemmata/runs.jsonl`, `lemmata/figures.jsonl`, `lemmata/receipts/*.json`, `lemmata/views/*.yaml`, `lemmata/contracts/`) and local state (`.lemmata/events.jsonl`, `.lemmata/runs.sqlite`, `.lemmata/kg.sqlite`) live outside the shell. |
| **Safety hooks** (`lemmata hook`) | **Config re-wire only** | Bind `lemmata hook before-edit`, `lemmata hook after-turn`, and `lemmata hook guard-binaries` (from packaged `lemmata_core.hooks`) via `packages/experimental/hooks-claude-code` or a Cordis `tools/pre-execute` plugin listener. |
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

### Step 2 — Register Unmodified Harness-Neutral MCP Server
Point DeepSeek Harness's `mcp-manager` at the unified stdio server `lemmata-mcp` with `LEMMATA_PROJECT_ROOT` set to the project directory.

### Step 3. Preserve audited safety guards
DeepSeek Harness's experimental `packages/experimental/worktree/src/removal.ts:111-138` **skips gitignored files** before calling `git worktree remove` (same class of data-loss bug as `claude-code#117682`). Before enabling worktrees:
1. Wire `lemmata hook guard-binaries` (from `lemmata_core.hooks.guard_binaries`) into `packages/experimental/hooks-claude-code` **and** a fail-closed Cordis `tools/pre-execute` listener blocking recursive deletes and `git worktree remove` whenever `*.h5`, `*.hdf5`, `*.npz`, `*.zarr`, `*.ckpt`, or `*.jld2` exist.
2. Do not rely on `packages/experimental/client-ui-sidechat` prompt-only read-only policy. Install `sluminositys/dsh-nested-followups` or `NoName4Me/dsh-sidechat` enforcing `ctx.tools.restrict()` at execution time.

### Step 4. Port UI views via Cordis slots
Map `plugins/lemmata` integration points to DeepSeek Harness extension registries:

| Acpira component (`plugins/lemmata`) | DeepSeek Harness Cordis seam |
|---|---|
| `run_hook.py` and `guard_hook.py` (`beforeEdit`, `afterTurn`, `permission` hooks) | `tools/pre-execute` waterfall listener (`packages/core/tools/src/pipeline.ts`) |
| `ui/compute_panel.tsx` (`panel.tab` and `slurm-poll`) | `ctx.jobs` provider and `ctx.sidebarRightTabs` (`priority: 'extension'`) |
| `ui/knowledge_panel.tsx` (`panel.tab` and `message.actions`) | `ctx.sidebarRightTabs` and `conversation.chat.selection-actions` |

Install the custom bundle with `dsh plugin add <pkg>` and pin your profile in `cordis.patch.yml`.

### Step 5. Switch `lemmata/config.yaml` and launch headless daemon
1. Set `adapters.shell: deepseek-harness` in each active project's `lemmata/config.yaml`.
2. Start the headless daemon on your always-on host:
   ```bash
   dsh web --host 127.0.0.1 --port 7420
   ```
   Access from your laptop via Tailscale or SSH port-forwarding with QR or owner-approved pairing cookies.

---

## 4. Verification and rollback

**Verification checklist:**
- [ ] `lemmata-mcp` responds inside a DSH session (`verify_physics`, `safe_cleanup`, `query_knowledge`, `inspect_studies`).
- [ ] Attempt `rm -rf` or `git worktree remove` in a scratch directory containing a gitignored `test.h5`. Verify `tools/pre-execute` blocks it fail-closed.
- [ ] Fork a session mid-turn and verify KV-cache prefix continuity (`v3.sql` zero-copy segment created).
- [ ] Run `uv run pytest -m unit` and `uv run lemmata doctor`.

**Instant rollback:**
Because zero physics state was migrated and `hotic/acpira` plugins remain untouched in `plugins/`, rolling back takes under 2 minutes:
1. Revert `adapters.shell: acpira` in `lemmata/config.yaml`.
2. Stop `dsh web` and restart `acpira serve --service --gateway`.
3. Run `uv run lemmata install-plugins` to restore Acpira plugins.
