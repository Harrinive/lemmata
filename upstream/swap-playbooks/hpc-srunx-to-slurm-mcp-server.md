# Swap playbook: `hpc_runner` (`ksterx/srunx` to `Charlie-Z-work/slurm-mcp-server`)

> **Capability:** `hpc_runner` · **Protocol:** `HpcRunnerAdapter` ([`protocols.py`](../../packages/lemmata-core/src/lemmata_core/protocols.py))  
> **Config Key:** `lemmata/config.yaml` (`adapters.hpc_runner: slurm-mcp-server`)  
> **Source Audits:** [`ksterx/srunx`](../../docs/study/02-repo-audits/ksterx--srunx.md) (`7919701`, Apache-2.0) to [`Charlie-Z-work/slurm-mcp-server`](../../docs/study/02-repo-audits/Charlie-Z-work--slurm-mcp-server.md) (`9ee0fe3`, MIT)

---

## 1. When to Trigger This Swap

Execute this swap if **any** of the following occurs:

- **Cluster MFA Policy Change (most common):** You move to or add an HPC cluster enforcing interactive **Duo / TOTP chained MFA** where Paramiko (`srunx`) cannot reuse an OpenSSH `ControlMaster` socket and risks `fail2ban` account lockouts.
- `ksterx/srunx` becomes `archived`, `license_changed`, or `stale` (> 120 days) in `upstream/UPSTREAM_DASHBOARD.md`.
- You want lightweight zero-SQLite JSON watch state with built-in step-level `MaxRSS` peak baselines (`sacct .batch/.extern`) and partition QoS limit hints (`scontrol` + `sacctmgr`).

---

## 2. Boundary & Blast Radius

Everything outside `packages/lemmata-hpc` depends strictly on `HpcRunnerAdapter` (`submit`, `status`, `cancel`, `plan_selective_pull`), `ClusterJobSpec`, `ClusterJobStatus`, and `ArtifactManifest`:

| Surface | Impact | Notes |
|---|---|---|
| `packages/lemmata-core` | **Zero change** | `HpcRunnerAdapter`, `ClusterJobSpec`, `ClusterJobStatus`, and `ArtifactManifest` are unchanged. |
| `packages/lemmata-runs`, `lemmata-verify`, `lemmata-gc`, `lemmata-kg` | **Zero change** | Downstream provenance, Run Cards, verification receipts, and cleanup roots stay identical. |
| `packages/lemmata-hpc` | **Adapter swap** | Implement `SlurmMcpRunnerAdapter` conforming to `HpcRunnerAdapter` (wrapping `slurm-mcp-server` or direct ControlMaster `ssh`/`sbatch`/`sacct`). |
| `plugins/lemmata` | **Config update** | Point MCP registration to `npx -y slurm-mcp-server` (or pinned local tarball) with MFA environment variables. |
| `~/.ssh/config` | **Add `ControlMaster`** | Enable persistent multiplexed socket for the target cluster alias (for example `my-cluster`). |

---

## 3. Step-by-Step Migration Checklist

### Step 1 — Configure MFA-Safe OpenSSH `ControlMaster`
Add `ControlMaster` settings under the cluster alias in `~/.ssh/config` (never commit hostnames or usernames to Git):
```sshconfig
Host my-cluster
    ControlMaster auto
    ControlPath ~/.ssh/cm-%r@%h:%p
    ControlPersist 12h
    ServerAliveInterval 60
    ServerAliveCountMax 3
```
Establish one authenticated master session per day before agents run:
```bash
ssh -MNf my-cluster
ssh -O check my-cluster   # Zero-network check; must exit 0
```

### Step 2 — Install & Pin `Charlie-Z-work/slurm-mcp-server`
```bash
# Node >= 18 required; verify exact pinned version (MIT, 2 deps: @modelcontextprotocol/sdk + zod)
npm install -g slurm-mcp-server@2.2.0
```
Configure environment variables for the MCP server (via `~/.config/lemmata/`):
- `HPC_HOSTS=my-cluster` (comma-separated aliases matching `~/.ssh/config`)
- `HPC_REQUIRE_MASTER=1` (enforces fail-local `-o ProxyCommand=false -o BatchMode=yes` so expired MFA NEVER triggers bastion `fail2ban` storms)
- `SLURM_DEFAULT_PARTITION=<partition>`
- `SLURM_DEFAULT_GPUS=0` (or cluster GPU count)

### Step 3 — Apply Audited Physics Hardening Guards (CRITICAL)
Our source audit of `Charlie-Z-work/slurm-mcp-server` (`index.mjs`) identified **4 concrete hazards** that `packages/lemmata-hpc` MUST enforce at the adapter boundary:

1. **Multi-node MPI & checkpoint `#SBATCH` flags:** Stock `slurm_submit` (`index.mjs:2110-2242`) omits `--nodes`, `--ntasks`, `--ntasks-per-node`, `--constraint`, `--qos`, `--signal`, and typed `--gres`. Always have `lemmata-hpc` render the full `#SBATCH` script from `ClusterJobSpec` (with `shlex.quote` on container arguments) and submit via `slurm_submit_file`, **after** explicitly running `resource_check` and `workdir_set` (which `slurm_submit_file` otherwise skips).
2. **Block `sync_files` with `delete: true`:** Stock `sync_files` (`index.mjs:2655-2698`) permits `delete: true` against bare `~` and lacks `--exclude`/`--include`/`--max-size`. Route **all** selective artifact pull-backs through `lemmata-hpc`'s `ArtifactManifest` rsync command (`--max-size=20M`, explicit `pull_globs` / `keep_remote_globs`, never `delete=True`, pulling into a dedicated run output folder outside synced source directories).
3. **Prevent GUI/daemon `pid-${ppid}` TTY collisions:** Under shared GUI/daemon parents (`index.mjs:125-130`), `windowTty` collapses to `pid-${process.ppid}` and collides on `~/.claude/hpc-pollers/pid-${ppid}.json` and `hpc-workdirs/`. Isolate per-project state by setting a unique per-session `HOME` wrapper or patching `SLURM_MCP_STATE_DIR` + unique session ID.
4. **Synchronous `execFileSync` blocking & stdio exit-with-client:** Remember that `slurm-mcp-server` stops polling when the stdio MCP client exits (`index.mjs:2944-2951`); on a 3-machine setup, keep the persistent daemon (`acpira serve` or `dsh web`) running on Machine A so completion watches survive laptop sleep, and note orphan watches are automatically adopted after 90 s on restart.

### Step 4. Switch `lemmata/config.yaml`
Update `adapters.hpc_runner` in project `lemmata/config.yaml`:
```yaml
adapters:
  hpc_runner: slurm-mcp-server
```

---

## 4. Verification and rollback

**Verification checklist:**
- [ ] Run `ssh -O check <cluster>` and confirm `ssh_status` reports master socket healthy.
- [ ] Close the master socket (`ssh -O exit <cluster>`) and trigger a poll. Confirm zero network MFA prompts fire and the fail-local guard trips cleanly.
- [ ] Submit a 1-minute CPU test job via `ClusterJobSpec` with `--nodes=1 --ntasks=2`, confirm `status()` returns `JobState.COMPLETED` with `max_rss_mb` parsed from `.batch`.
- [ ] Run `plan_selective_pull(manifest)` and confirm large `*checkpoint*.h5` files remain untouched on cluster scratch while plots and summaries under 20 MB pull locally.
- [ ] Run `uv run pytest tests/test_hpc.py -v` (or full `uv run pytest -m unit`).

**Instant rollback:**
1. Set `adapters.hpc_runner: srunx` in `lemmata/config.yaml`.
2. Restore `srunx` config in `templates/srunx_cluster.toml` and `plugins/lemmata`.
3. Any active Slurm job IDs remain queryable by `squeue` and `sacct` regardless of adapter.
