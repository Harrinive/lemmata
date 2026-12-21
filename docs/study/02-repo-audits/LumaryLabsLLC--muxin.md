# Audit: `LumaryLabsLLC/muxin`

- **URL:** https://github.com/LumaryLabsLLC/muxin
- **Audited Commit:** `9c52b6f` (`2026-12-14`, `Muxin 0.20.4`)
- **Verified License:** `Apache-2.0` (`LICENSE:1-202`, `Cargo.toml:6`, `agent/Cargo.toml:6`, `share-server/Cargo.toml:6`, `NOTICE:1-5`; clean `THIRD_PARTY_NOTICES.md:1-31` with GPUI Apache-2.0, `alacritty_terminal` Apache-2.0, `portable-pty` MIT, `xterm.js` MIT, `webrtc-rs` MIT/Apache-2.0; zero commercial/watermark traps)
- **Track:** `Tier-1` — `Track B: Multi-Agent Workspaces, Plugin Kernels, Remote-Control Daemons & AI IDEs`
- **Primary Stack:** Pure Rust (`edition = "2024"`, ~134.6k LOC across 3 crates: `muxin` GPUI desktop + headless CLI/MCP, `muxen-agent` per-machine daemon, `muxin-share-server` Axum/WebRTC signaling + embedded `xterm.js` join page)
- **Strategic Verdict:** `COMPOSE COMPONENT — USE DIRECTLY`
- **Customization Effort:** `S` (to compose directly via `muxin mcp`, `--json` CLI, `muxen-agent` daemons, and OSC 7501 progress hooks; `L`–`XL` if attempting to fork its GPUI desktop UI into a full physics IDE)

---

## 1. Executive Verdict

Muxin is a remarkably well-engineered, pure-Rust multi-machine agent and fleet orchestration hub (`0.20.4`) built around a per-machine background daemon (`muxen-agent`), a mutually pinned QUIC / multiplexed-SSH transport layer with automatic LAN↔Tailscale roaming, a 105-tool headless MCP + `--json` CLI plane, and a native GPUI desktop client (plus iPad companion and ephemeral WebRTC browser sharing). Its Machine A ↔ Laptop C persistence is reference-grade: PTY agent sessions survive laptop disconnects, network switches, app quits, and even host reboots (via atomic disk snapshots and CLI conversation `--resume`), while supporting 12 external agent CLIs, recursive helper trees with `session_wait`, cross-agent transcript handoff (`.muxin/handoff.md`), cross-machine git-bundle migration (`carry`), and auto-pausing Docker task "Boxes."

For a physics auto-research harness, however, Muxin hits hard domain walls as a sole backbone: it has zero simulation/experiment lineage or metric tracking, zero Slurm/PBS/Apptainer HPC scheduling, zero knowledge graph, zero chat-tree/cache-preserving branching, no in-app code/LaTeX/plot/HDF5-NPZ-Parquet viewer, and Boxes depend on Docker with host-`~/.claude` RW bind-mounts and 15-minute idle auto-kill. Do **not** fork the 50k+ LOC GPUI UI to bolt on scientific panels; instead, **compose Muxin directly** as the persistent Machine A ↔ Laptop C remote-control plane and multi-CLI session daemon (or borrow `agent/`, `tar_filter.rs`, `handoff.rs`, and `carry.rs`), pairing it with a dedicated physics experiment/media/Slurm layer.

---

## 2. Verified Architecture & Code Map

Three-crate Rust workspace (`Cargo.toml:118-128`, ~134,628 LOC total; `default = ["gui", "recipes"]`, headless CLI+MCP compiles via `--no-default-features`):

```text
LumaryLabsLLC/muxin/
├── src/                      # Main app, Engine, headless CLI, 105-tool MCP server, GPUI UI
│   ├── main.rs               # Entrypoint, 50+ clap subcommands, #[cfg(feature="gui")] gating
│   ├── api.rs                # Unified 4,967-LOC API backing CLI, MCP, and iPad bindings
│   ├── mcp.rs                # 105-tool JSON-RPC 2.0 stdio MCP server (incl. image screenshots)
│   ├── config.rs             # ~/.config/muxin/config.toml (toml_edit), state.json, workspaces.json
│   ├── probe/mod.rs          # SSH transport args (BatchMode=yes) & host resource/GPU/Docker probes
│   ├── fleet/                # Core orchestration Engine, QUIC/SSH links, sessions, boxes, workspaces
│   │   ├── direct.rs         # Client QUIC (quinn) + TLS 1.3 SHA-256 cert pinning + LAN/Tailscale race
│   │   ├── link.rs           # Multiplexed frame link (QUIC lanes w/ priority or single SSH pipe)
│   │   ├── engine/roaming.rs # Tailscale watcher, route-change detector, sleep-gap wake check, LAN move
│   │   ├── tar_filter.rs     # Streaming tar security validator (no traversal, symlink escape, or .git)
│   │   ├── clipboard.rs      # Cross-machine clipboard sync w/ 3s anti-bounce history & OSC 52 guard
│   │   ├── editor.rs         # Remote-SSH launch in Zed / Cursor / VS Code
│   │   ├── boxes/            # Docker Box lifecycle (mod.rs, scripts/Dockerfile, scripts/create.sh)
│   │   ├── sessions/         # 12 agent CLIs, agent binary auto-upload, handoff, git status, question scraper
│   │   └── workspaces/       # Persistent remote workspaces, git worktrees, rsync/agent sync, exec/destroy
│   ├── share/                # WebRTC peer-to-peer host/guest/iPad QR pairing gateway (host.rs, pair.rs)
│   ├── recipe/               # 22 compile-time TOML machine-setup components (mod.rs, apply.rs)
│   └── ui/                   # Native GPUI desktop app (root.rs, sessions.rs, panes.rs, terminal/, desktop.rs, files.rs, compose.rs)
├── agent/                    # Standalone `muxen-agent` binary auto-uploaded to ~/.muxen/bin on each machine
│   └── src/
│       ├── daemon.rs         # Persistent PTY + alacritty_terminal server, disk snapshots, reboot restore
│       ├── saved.rs          # Atomic 0o600 ~/.muxen/sessions/<name>/{session.json,screen} store
│       ├── direct.rs         # QUIC UDP 47821 listener, mutual cert pinning, systemd/launchd service install
│       ├── link.rs           # Framed channel server (sessions, scripts w/ own_group, files, desktop, tcp, logs)
│       ├── boxes.rs          # Host-side Box record, docker start/exec/stop/rm, idle `box-watch` daemon
│       ├── helpers.rs        # ~/.muxen/helpers.json parent→child session tracking & orphan detection
│       ├── hooks.rs          # Idempotent hook injection for Claude/Codex/Copilot/Qwen/Kimi
│       ├── states.rs         # 4-state agent state machine + OSC 7501 escape parser + SessionStart context
│       ├── resume.rs         # Per-CLI flag-preserving resume rules & one-shot command refusal
│       ├── handoff.rs        # Transcript readers (Claude/Codex/Gemini/Pi) → .muxin/handoff.md
│       ├── carry.rs          # Cross-machine git bundle + binary patch + untracked tar packer/unpacker
│       ├── procs.rs          # Process list + NVIDIA/AMD/Apple GPU utilization & per-PID VRAM
│       ├── schedules.rs      # Host-native cron/launchd/Task Scheduler runner + 30-run runs.jsonl
│       ├── usage.rs          # Claude Code & Codex JSONL token/cache/API-cost aggregator
│       └── sys.rs            # setsid/kill_tree, macOS posix_spawn disclaim, Windows WMI breakaway
├── share-server/             # Self-hostable Axum WebRTC signaling + coturn HMAC + embedded xterm.js page
└── skills/muxin/             # Agent skill teaching CLIs how to drive `muxin --json`
```

Key verified entry points:
- **Backend & Storage:** `src/config.rs:1-60, 198-242` (TOML + JSON files only; no DB), `agent/src/saved.rs:46-105`, `agent/src/helpers.rs:22-59`, `agent/src/states.rs:57-104`.
- **Agent Runtime & Lifecycle:** `agent/src/daemon.rs:271-335, 496-564, 713-758, 944-1024`, `src/fleet/sessions/mod.rs:52-68, 571-723`, `src/api.rs:3171-3228`.
- **Remote / QUIC / Roaming / WebRTC:** `agent/src/direct.rs:138-232, 596-604`, `src/fleet/direct.rs:140-176, 311-336`, `src/fleet/engine/roaming.rs:154-269`, `src/fleet/link.rs:205-250`, `src/probe/mod.rs:792-818`, `src/share/host.rs:1-158`, `share-server/src/main.rs:111-166`.
- **UI & Windowing:** `src/ui/mod.rs:192-250`, `src/ui/root.rs:28-103, 2094-2120`, `src/ui/panes.rs:8-94`, `src/ui/sessions.rs:153-250, 352-434, 2146-2171`, `src/ui/terminal/mod.rs:126-222`, `src/ui/desktop.rs:2846-2945`.
- **Extension Hooks:** `src/mcp.rs:101-244, 490-1410` (105 tools), `agent/src/states.rs:434-444` (OSC 7501), `src/recipe/mod.rs:38-97`.

---

## 3. Rubric Scorecard (Code-Cited)

| Axis | Score | Code-Cited Justification |
|---|---:|---|
| **#1 Model & Agent Agnostic** | **4** | Drives 12 external agent CLIs + shell (`src/fleet/sessions/mod.rs:52-68`); structured hooks for 5 CLIs (`agent/src/hooks.rs:38-48`), universal OSC 7501 escape state/progress (`agent/src/states.rs:434-444`), screen-question fallback (`src/fleet/sessions/mod.rs:571-592`), cross-agent transcript handoff (`agent/src/handoff.rs:115-358`), and 105-tool MCP server (`src/mcp.rs`). No ACP/SDK adapter; Boxes pre-install 6 CLIs (`src/fleet/boxes/mod.rs:107`). |
| **#2 Simulation / Experiment Tracker** | **1** | Minimal process-level run tracking only: per-schedule 30-entry `runs.jsonl` (`agent/src/schedules.rs:32, 64-70`), workspace command tails (`src/fleet/workspaces/mod.rs:1150-1158`), and live NVIDIA/AMD/Apple GPU & per-PID VRAM telemetry (`agent/src/procs.rs:120-160`). Zero experiment lineage, parameter/regime coverage, tolerance checks, or Slurm job cards. |
| **#3 Subagents & Worktree Tracker** | **4** | Recursive `parent` helper hierarchy persisted in `~/.muxen/helpers.json` (`agent/src/helpers.rs:22-128`), tree UI (`src/fleet/sessions/mod.rs:320-341`), `⌘`-click peek (`src/ui/sessions.rs:2146-2171`), blocking `session_wait` (`src/api.rs:3171-3228`), local+cross-machine cascade orphan cleanup (`agent/src/daemon.rs:742-758`, `src/fleet/sessions/mod.rs:300-315`), git worktree workspaces + PR-merged banner (`src/fleet/workspaces/scripts/worktree.sh`, `src/ui/workspaces.rs:146-163`), and bounded disk snapshots. Loses 1 pt for PTY PGID kill gap (`agent/src/daemon.rs:713-719`), no directory collision lock, and non-mechanical deletion guards. |
| **#4 Side-Chat / Branching Tree & Cache** | **2** | No message-level chat tree/DAG or KV/prompt-cache-preserving fork (sessions wrap external CLI PTYs). Provides coarse transcript-distilled branching via `session_handoff --keep` (`.muxin/handoff.md`, 60k-char cap, `agent/src/handoff.rs:23-25, 115-358`, `src/fleet/sessions/handoff.rs:60-144`) and helper sub-sessions via `session_wait`; `SessionStart` context injection runs once at start/resume (`agent/src/states.rs:359-367`). |
| **#5 Explorer & Scientific Media** | **1** | Has dual-pane cross-machine copy dialog (`src/ui/files.rs:28-237`), CLI/MCP file ops (`src/fleet/workspaces/mod.rs:486-499`), SSH open-in-editor for Zed/Cursor/VS Code (`src/fleet/editor.rs:129-189`), and remote desktop JPEG streaming (`agent/src/desktop.rs`). Zero persistent file-tree explorer, no in-app code/LaTeX/Lean/Markdown/plot viewer, and zero HDF5/NPZ/Parquet inspection. |
| **#6 Knowledge Graph / Memory** | **0** | Absent. Only flat operational config/state (`config.toml`, `state.json`, `workspaces.json`), ephemeral `.muxin/handoff.md`, and a Docker Compose service topology canvas (`src/ui/compose.rs:1-250`) — no persistent research graph, claim ledger, or memory layer. |
| **#7 File Hygiene & Safe GC** | **2** | Automatically excludes `.muxen/` and `.muxin/` via `.git/info/exclude` (`worktree.sh:50-51`, `handoff.rs:103`), enforces 500 MiB carry cap with `.gitignore` warning (`agent/src/carry.rs:17, 114-116`), prunes stale helper/state files, and prompts cleanup on merged PRs (`src/ui/workspaces.rs:146-163`). Lacks any research folder hygiene, gitignored-binary check before deletion, or soft-trash (`destroy.sh:21-27` and `agent/src/boxes.rs:382-410` execute hard `rm -rf`). |
| **#8 Physics-Specific Support** | **0** | Absent. Zero LaTeX/Lean/SymPy/QuTiP/HDF5/NPZ/Parquet/Slurm/Apptainer support or numerical health checks (live GPU telemetry in `agent/src/procs.rs:134-153` is general hardware monitoring). |
| **A1 Workbench UX & Ergonomics** | **3** | Fast native GPUI app with persistent binary-tree terminal splits (`src/ui/panes.rs:8-94`), zoom/peek, command palette, cross-machine clipboard with anti-bounce (`src/fleet/clipboard.rs:41-118`), and rock-solid typing-draft protection (`agent/src/daemon.rs:1028-1072`). Terminal-centric dashboard; multi-window pop-out is limited to remote desktops (`src/ui/desktop.rs:2846-2945`), with no dockable non-terminal panes or editor/media layout. |
| **A2 Remote Control & 3-Machine Persistence** | **4** | Reference-grade Machine A ↔ Laptop C persistence: `muxen-agent` survives disconnects, network roaming (`src/fleet/engine/roaming.rs:154-269`), and host reboots (`agent/src/daemon.rs:944-1024`), over mutually pinned QUIC (`agent/src/direct.rs:88-232`) with per-terminal priority lanes (`src/fleet/link.rs:205-250`), SSH fallback, quiet sleep/wake TCP notices, and WebRTC browser shares. Pulled from 5 to 4 by no headless web UI serving (`src/main.rs:20-21`), zero Slurm/HPC batch primitives, Docker-only Boxes, and no MFA/ControlMaster helper (`src/probe/mod.rs:795`). |
| **A3 Forkability & Architecture** | **3** | Clean 3-crate Cargo workspace with headless feature gating (`Cargo.toml:118-128`) and solid inline unit/E2E tests; `agent/` is cleanly separable. However, core app files are 2.4k–5k LOC monoliths (`src/api.rs`, `src/ui/root.rs`, `src/main.rs`, `src/fleet/engine.rs`), GPUI 0.2.2 makes scientific UI forks expensive (`L`–`XL`), and rapid upstream churn (recent OpenRunner→Muxen→Muxin renames, `src/renamed.rs`) raises rebase risk. |
| **A4 Extension & Integration Surface** | **4** | 105-tool MCP stdio server (`src/mcp.rs:490-1410`) + full `--json` CLI parity (`src/cli.rs`), bundled agent skill (`skills/muxin/SKILL.md`), open OSC 7501 escape protocol (`agent/src/states.rs:434-444`), and TOML machine recipes (`src/recipe/mod.rs`). Lacks a UI plugin SDK, HTTP/WS API, and runtime-loaded external agent/recipe configs (`AGENTS` and `BUILT_IN` recipes are compile-time constants). |
| **A5 License & Packaging** | **5** | Pure `Apache-2.0` across all crates (`Cargo.toml:6`, `agent/Cargo.toml:6`, `share-server/Cargo.toml:6`), meticulous `THIRD_PARTY_NOTICES.md:1-31`, zero commercial traps, full macOS/Linux/Windows packaging + notarization (`scripts/`), headless Linux build, and FNV-verified auto-upload of `muxen-agent` binaries (`src/fleet/sessions/agent.rs:29-43, 236-250`). |
| **A6 Safety & Invariants** | **4** | Exceptional transport/filesystem safety: mutual SHA-256 TLS 1.3 cert pinning + 5s revocation (`agent/src/direct.rs:98-106, 209-222`), zero-trust fragment-secret WebRTC shares (`share-server/web/join.js:19-58`), streaming `TarFilter` blocking traversal/symlinks/`.git` (`src/fleet/tar_filter.rs:1-261`), atomic `0o600` writes, secret redaction, `CRASH_GUARD`, and `unless_typing` guard. Held back from 5 by Box host-`~/.claude` RW bind-mounts (`src/fleet/boxes/scripts/create.sh:132-142`), lack of mechanical unpushed/gitignored-data guards on delete, and PTY PGID kill gap (`agent/src/daemon.rs:713-719`). |

---

## 4. Source-Code Probe Findings

### 1. Data Model & Graph Schema (`#2`, `#6`)
- **Plain-text TOML/JSON storage, zero DB:** Client state lives in `~/.config/muxin/{config.toml, state.json, workspaces.json, direct.json, cloud-history.json, recent-commands.json}` (`src/config.rs:19-60`). `config.toml` is modified in place via `toml_edit` so user comments on `[[machine]]` blocks survive (`src/config.rs:198-242`). Machine-side state is plain JSON/text under `~/.muxen/{sessions/<name>/session.json, state/<name>.json, helpers.json, schedules/<id>.json}` and `~/muxen/boxes/<id>/box.json` (`agent/src/saved.rs:41-59`, `agent/src/boxes.rs:42-66`).
- **Layout cleanly separated from content:** Terminal pane splits are stored solely as compact string expressions (`r(m/a,d(m/b,m/c))`) in `[ui]` of `config.toml` (`src/ui/panes.rs:8-94`); sessions live independently in `muxen-agent`.
- **Lineage & graph absence:** The only parent-child link is `helpers.json`'s single `parent` session string (`agent/src/helpers.rs:54-59`) and a transient Docker Compose `depends_on` layout (`src/ui/compose.rs:126-215`). There is no experiment DAG, typed edge schema, or knowledge graph.

### 2. Run Cards & Metric Coupling (`#2`, `#8a`)
- **No ML scalar trap — because there is no experiment tracker:** Session/Box/Workspace cards display operational git/PR/agent state (`branch`, `ahead`, `uncommitted`, `pull.checks`, `agent_state`, `state_progress`, `src/fleet/sessions/git.rs:28-52`, `src/ui/boxes.rs:320-340`), while `agent/src/procs.rs:120-160` reports live NVIDIA (`nvidia-smi`), Linux AMD (`sysfs`), and Apple GPU utilization, VRAM, temperature, power, and per-PID GPU memory, and `agent/src/usage.rs:16-120` aggregates Claude/Codex token + prompt-cache + API-cost stats.
- **No scientific run comparison:** Zero support for regime coverage matrices, tolerance-based numerical health checks, or compact observable plots.

### 3. Chat Tree & Prompt Builder (`#4`)
- **External CLI PTYs, no internal message tree:** Muxin does not construct LLM prompts or store a turn DAG; each session wraps a native CLI inside a PTY (`agent/src/daemon.rs:496-564`).
- **Coarse cross-agent handoff instead of cache-preserving fork:** `agent/src/handoff.rs:115-358` parses native transcripts of Claude Code (from the last `isCompactSummary`), Codex (`rollout-*.jsonl`), Gemini CLI (`chats/session-*.json`), and Pi (`.jsonl`), distilling up to `BUDGET = 60_000` chars of turns, to-dos, and git state into `.muxin/handoff.md` (auto-added to `.git/info/exclude`), then launches the target agent (optionally keeping the source session alive via `--keep`, `src/fleet/sessions/handoff.rs:60-144`). This gives clean cross-model/cross-machine distillation, but loses all KV/prompt-cache prefix sharing and has no structured merge-back.
- **Cache-friendly startup context:** `agent/src/states.rs:359-367` injects session identity (`additionalContext`) via Claude's `SessionStart` hook only on `startup | resume | clear` (never mid-conversation), avoiding unnecessary prompt-cache invalidation.

### 4. Agent Protocol & Subagent Lifecycle (`#1`, `#3`)
- **Multi-CLI adaptation:** 12 agent CLIs + Shell in `src/fleet/sessions/mod.rs:52-68`. State detection uses a 4-tier hierarchy (`agent/src/states.rs:1-22`, `src/fleet/sessions/mod.rs:108-113, 571-592`): (1) idempotent CLI hooks for Claude, Codex (with `[hooks.state]` trust hash), Copilot, Qwen, Kimi (`agent/src/hooks.rs:38-48, 286-326`), (2) universal OSC 7501 escape sequences (`state=`, `kind=`, `msg=`, `progress=`, `agent/src/states.rs:434-444`), (3) screen-text question parsing (`src/fleet/sessions/question.rs`), and (4) output quiet-window heuristics (`WORKING_QUIET = 45s`, `BUSY_WINDOW_SECS = 6s`). Hook reports verify ancestor PID ownership (`hook_owner` + `speaks_for`, `agent/src/states.rs:237-307`) and ignore internal subagent `agent_id` events (`agent/src/states.rs:168-175`).
- **Helpers & remote waits:** Sessions set `MUXEN_SESSION`/`MUXIN_SESSION` and strip inherited `TMUX`/`CLAUDECODE`/`CODEX_SANDBOX` vars (`agent/src/daemon.rs:532-542`). Starting a session from inside one records a `parent` link in `~/.muxen/helpers.json` (`agent/src/helpers.rs:54-59`), enforces the user's `helpers` toggle (`agent/src/helpers.rs:117-128`), and lets parents wait cleanly via `session_wait` (`src/api.rs:3171-3228`, 1s→2s polling, 50s MCP / 10m CLI default, max 3600s).
- **Cleanup & subtle bugs found:**
  - *Cascade helper cleanup* works both locally (`agent/src/daemon.rs:736, 742-758, 912`) and cross-machine (`src/fleet/sessions/mod.rs:300-315, 598-607`), skipping helpers marked `keep: true`.
  - **Bug/Gap — PTY child PGID leak on `stop`:** While `agent/src/link.rs:125, 394, 435` properly places scripts/logs in `own_group` (`setsid`) and calls `sys::kill_tree(pid, ...)` (`kill(-pid)`), `agent/src/daemon.rs:713-719` (`kill`) only calls `c.kill()` on the `portable_pty::Child` without killing its process group — detached background children spawned in an agent PTY can survive `session_stop`.
  - **Gap — No worktree/cwd collision lock:** Multiple sessions can run concurrently in the same directory/worktree without lock visibility; only interactive typing vs. agent `session_send` is guarded (`unless_typing`, `agent/src/daemon.rs:1059`).
- **Storage amplification:** Tightly bounded — `SCROLLBACK = 10_000` in RAM, `SAVED_HISTORY = 2000` written at most once per `SCREEN_EVERY = 10s` via atomic rename (`agent/src/daemon.rs:36, 45-47, 883-895`, `agent/src/saved.rs:61-73`), `MAX_EVENTS = 200`, `MAX_OUTPUT = 32 MiB` per script stream (`agent/src/link.rs:58`), and noisy hidden GPUI terminals auto-detach after `HIDDEN_OUTPUT = 256 KiB` (`src/ui/sessions.rs:26, 231-250`).

### 5. Workbench UI/UX, Editing & Scientific Media (`#5`, `A1`)
- **Windowing & layouts:** Single main GPUI window (`src/instance.rs`, `src/ui/mod.rs:192-250`) with binary-tree split terminal panes (`src/ui/panes.rs:8-94`), pane zoom (`src/ui/sessions.rs:383-390`), `⌘`-click session peek overlay (`src/ui/sessions.rs:2146-2171`), and pop-out secondary windows *only* for remote desktops (`src/ui/desktop.rs:2846-2945`).
- **File path tracing & editors:** Can open any remote folder directly in Zed, Cursor, or VS Code via `ssh://` / `vscode-remote://ssh-remote+` URIs (`src/fleet/editor.rs:129-189`), copy attach commands/links/text (`src/ui/menu.rs:914, 966`), and browse/copy between machines (`src/ui/files.rs:28-237`), but has no sidebar file tree, no file-level "Reveal / Copy Path" explorer, and zero inline code/LaTeX/Lean/Markdown/plot/HDF5-NPZ-Parquet viewers.
- **Clipboard & draft reliability:** Cross-machine clipboard daemon (`src/fleet/clipboard.rs:19-118`) caps payloads at 256 KiB, suppresses 3s bounce echoes (handling Wayland lag), and keeps OSC 52 terminal copies local (`keep_here`). Draft protection in `agent/src/daemon.rs:1028-1072` tracks human keystrokes/IME/bracketed pastes (`TYPING_QUIET_SECS = 3`, `DRAFT_HOLD_SECS = 60`), rejects agent `session_send` with `busy` while a human has an unsent draft, and splits Enter by 150 ms so agent TUI input boxes don't interpret Enter as a pasted newline.

### 6. Remote Control, Pause/Resume Boxes & HPC Execution (`#2`, `#8i`, `A2`)
- **Phase 1 Focus — Multi-Machine Persistence (Machine A ↔ Laptop C):**
  - `muxen-agent serve` runs detached (`setsid`, macOS `responsibility_spawnattrs_setdisclaim`, Windows WMI breakaway, `agent/src/sys.rs:179-299`) and holds all PTYs independently of clients (`agent/src/link.rs:332-335`). On host reboot or daemon crash, `restore()` replays saved scrollback and resumes Claude/Codex/Copilot/Qwen/Kimi conversations with preserved flags (`agent/src/daemon.rs:944-1024`, `agent/src/resume.rs:37-121`), protected by a 30s `CRASH_GUARD` (`agent/src/daemon.rs:54, 965`).
  - `muxen-agent listen` serves QUIC (`quinn`, UDP 47821, `ALPN = b"muxen/1"`) with mutual SHA-256 certificate pinning (`agent/src/direct.rs:88-232`, `src/fleet/direct.rs:311-336`), installed as a `systemd --user` service with `KillMode=process` so agent upgrades never kill running sessions (`agent/src/direct.rs:596-604`). Per-terminal QUIC lanes apply stream priorities (`FOCUSED = 2`, `CONTROL = 1`, `BACKGROUND = 0`, `src/fleet/link.rs:61-63, 205-250`).
  - Roaming engine (`src/fleet/engine/roaming.rs:49-269`) races LAN vs. Tailscale addresses (`HEAD_START = 150ms`, `src/fleet/direct.rs:37`), watches route-table signatures every 2s, detects laptop sleep gaps (`> 60s`), auto-migrates Tailscale links back to LAN, and uses a silent TCP wake-notice channel (`agent/src/quiet.rs`) so sleeping Macs aren't woken by probes.
  - **Headless web-UI caveat:** `muxin` does *not* serve a persistent headless web dashboard from Machine A. `share-server` (`share-server/src/main.rs:111-166`, `share-server/web/join.js:1-120`) is an E2E-authenticated WebRTC relay (`xterm.js` + desktop frames, max 7-day TTL, `src/share/host.rs:40`) hosted only while the GUI app runs (`src/main.rs:20-21`). Persistent remote UI on Laptop C assumes running the native Muxin desktop/iPad client directly against Machine A's `muxen-agent`.
- **Phase 1 Focus — Pause/Resume Boxes:**
  - Boxes (`agent/src/boxes.rs:1-512`, `src/fleet/boxes/mod.rs:69-448`, `src/fleet/boxes/scripts/create.sh:1-162`) isolate one task per Docker container (`node:22-bookworm` built with host UID/GID, 6 agent CLIs installed, `Dockerfile:4-22`) with permission prompts disabled (`--dangerously-skip-permissions`, `--yolo`, etc.).
  - `muxen-agent box-watch` polls every 10s (`agent/src/boxes.rs:31, 469-512`) and runs `docker stop -t 10` (`pause_box`, `agent/src/boxes.rs:365-378`) after `idle_minutes` (default 15m; `0` disables) of terminal silence or agent exit; `box_resume`/`box_send` restarts the container and invokes `--continue` / `resume --last` (`src/fleet/boxes/mod.rs:71-95`).
  - **Physics/HPC mismatches:** (1) Requires Docker (`create.sh:23-24`) — unusable on Apptainer/Singularity HPC clusters; (2) silent long-running simulations inside a Box will be **killed by the 15-minute idle watcher** unless `idle_minutes: 0` is explicitly set (`agent/src/boxes.rs:425-427`); (3) **sandbox escape vector:** `create.sh:132-142` bind-mounts host `~/.claude`, `~/.codex`, etc. read-write into `/home/box/...` while running `--dangerously-skip-permissions` + `NOPASSWD:ALL` (`Dockerfile:15`), allowing an agent inside a Box to tamper with host `~/.claude/settings.json` hooks!
- **HPC Compute Dispatch (Machine B) & SSH/MFA:**
  - `src/probe/mod.rs:792-818` sets `BatchMode=yes`, `ConnectTimeout=8`, `ServerAliveInterval=5`, `StrictHostKeyChecking=accept-new`, and passes custom `ssh_options` + `~/.ssh/config` (`ProxyJump`, `ControlMaster`). Because `BatchMode=yes` never prompts interactively, MFA/Duo-gated HPC clusters require an externally maintained SSH `ControlMaster` socket (and `ConnectTimeout=8` may be tight on busy login nodes).
  - Auto-uploads `muxen-agent` over SSH (`src/fleet/sessions/agent.rs:29-43, 236-250`) and runs a single persistent `muxen-agent link` SSH channel, which is friendly to rate-limited login nodes if background user binaries are permitted.
  - Artifact pull-back works via `rsync` (`workspace_sync`, excluding `.git` on pull, `src/fleet/workspaces/mod.rs:1446-1454`) or `muxin cp` streaming through `TarFilter` (`src/fleet/tar_filter.rs:1-261`), though `workspace_sync` lacks selective include/exclude globs or size caps for TB-scale simulation directories. No Slurm/PBS/LSF primitives exist.

### 7. Workspace Hygiene, Hooks & Safe Deletion (`#7`, `A6`)
- **Good internal hygiene:** Keeps `.muxen/` and `.muxin/` out of git via `.git/info/exclude` (`worktree.sh:50-51`, `handoff.rs:103`), enforces a 500 MiB carry cap nudging `.gitignore` (`agent/src/carry.rs:17, 114-116`), cleans temporary packs and orphan states, and verifies `OR_DIR` ends in `/$OR_ID` before deleting (`destroy.sh:25`).
- **Missing mechanical deletion guards (high risk for physics data):** `destroy.sh:21-35` runs `git worktree remove --force` followed by `rm -rf "$OR_DIR"` (and root-container `rm -rf` fallback); `agent/src/boxes.rs:382-410` runs `docker rm -f` + `remove_dir_all` + root-container `rm -rf`. Neither checks for unpushed commits, uncommitted files, or **gitignored simulation binaries** (`.h5`, `.npz`, checkpoints) before wiping the directory — unpushed-work warnings exist *only* in GUI confirm dialogs (`src/ui/boxes.rs:290-294`, `src/ui/root.rs:2094-2116`) and agent prompt docs, not in CLI/MCP execution paths, and there is no soft-trash.

### 8. Forkability, Extension Surface & Customization Seam (`A3`, `A4`, `A5`)
- **Zero-fork composition seams:**
  - Compile headless binary (`cargo build --release --no-default-features --features recipes`, `Cargo.toml:121-128`) and drive all 105 tools over `muxin mcp` (`src/mcp.rs:490-1410`) or `muxin ... --json` (`src/cli.rs`).
  - Push custom solver/Slurm progress into Muxin sessions via **OSC 7501** (`ESC ] 7501 ; state=working;progress=65;msg=<base64> BEL`, `agent/src/states.rs:10-12, 458-486`).
  - Use `muxen-agent` (`agent/` crate) directly as a standalone remote PTY + QUIC/SSH multiplexer.
- **Fork friction:** Extending the GPUI desktop app requires touching 3k–5k LOC monoliths (`src/api.rs`, `src/ui/root.rs`, `src/ui/sessions.rs`, `src/main.rs`), dealing with GPUI 0.2.2's limited scientific-rendering ecosystem, and rebasing against high-velocity upstream changes.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **Recommended Path — Compose Directly (Effort: `S`, Zero Fork):**
  1. Run `muxen-agent` on persistent Machine A (and non-Slurm Linux/macOS compute boxes) and the native Muxin desktop/iPad client on Laptop C for disconnect-resilient terminals, split panes, QUIC/Tailscale roaming, and helper-session monitoring.
  2. Connect the physics harness orchestrator to `muxin mcp` (headless build) for `session_start`, `session_wait`, `session_handoff`, `workspace_create` (worktrees), `copy_files`, and `machine_processes` (GPU VRAM telemetry).
  3. Wrap Slurm/HPC (Machine B) in a separate dedicated Slurm MCP server + ControlMaster helper, emitting **OSC 7501** progress/state escape sequences in Muxin terminal sessions so Laptop C shows live simulation progress natively.
  4. Avoid Docker Boxes for untrusted or long-running physics runs (or pass `--idle 0` and isolate `~/.claude` mounts if ever used on a local Docker host).

- **If You Must Fork (Effort: `M` for daemon-only hardening; `L`–`XL` for scientific UI):**
  - *Surgical daemon safety fork (`M`, low rebase risk):*
    - `agent/src/daemon.rs:713-719`: kill full PTY process group via `sys::kill_tree` on `stop`.
    - `src/fleet/workspaces/mod.rs:607-652` & `agent/src/boxes.rs:382-410`: add mechanical pre-delete checks refusing unpushed commits or non-empty gitignored data files unless `--force`, plus optional soft-trash staging.
    - `src/fleet/boxes/scripts/create.sh:132-142`: copy only credential tokens (like `DB_COPY`) instead of RW-mounting host `~/.claude` into `--dangerously-skip-permissions` containers.
    - `src/fleet/sessions/mod.rs:52-68` & `src/recipe/mod.rs:38-61`: load custom agent CLIs and scientific recipes (e.g., `uv`, `julia`, `apptainer`, `lean`) from `~/.config/muxin/` at runtime.
  - *Rebase risk:* **High** on `src/ui/root.rs` (4.7k LOC), `src/api.rs` (5.0k LOC), and `src/main.rs` (3.4k LOC); **Low–Moderate** on isolated `agent/src/` modules.

- **Exact Modules Worth Borrowing Directly (Apache-2.0):**
  1. `agent/` crate (`agent/src/daemon.rs`, `saved.rs`, `direct.rs`, `link.rs`, `sys.rs`) — complete reboot-resilient, mutually pinned QUIC/SSH PTY session daemon (~12k LOC core excluding desktop capture).
  2. `src/fleet/tar_filter.rs` (487 LOC) — self-contained pure-Rust streaming tar security filter blocking path traversal, symlink escape, and `.git` injection during remote artifact pull-back.
  3. `agent/src/handoff.rs` (1,055 LOC) + `agent/src/carry.rs` (396 LOC) — multi-CLI transcript distillation (Claude/Codex/Gemini/Pi → Markdown) and cross-machine git-bundle + binary-patch + untracked-file migration.
  4. `agent/src/hooks.rs` + `agent/src/states.rs` + `agent/src/resume.rs` — idempotent multi-CLI hook installer, PID-scoped 4-state + OSC 7501 state tracker, and flag-preserving CLI resume table.
  5. `src/fleet/engine/roaming.rs` + `src/fleet/direct.rs` — LAN→Tailscale QUIC connection racing, route-change roaming, and sleep-gap recovery pattern.
