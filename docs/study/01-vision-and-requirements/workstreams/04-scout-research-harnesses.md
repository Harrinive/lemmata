# Workstream 04: AI Research Harnesses, Scientific Workbenches & Forks Discovery Catalog

**Scout:** `@scout-research`  
**Phase:** Phase 1 — Discovery & Landscape Mapping (API/Web verification only; zero clones)  
**Verification Date:** `2026-12-19`  
**Verification Basis:** All repository names, URLs, star/fork counts, last-push dates, licenses, languages, fork ancestry (`ahead_by` commit counts), and architectural details were verified live against the GitHub REST API (`gh api`) on `2026-12-19` across **198 verified repositories** — with **189 unique verified GitHub repositories** referenced in this report (**163 distinct research harnesses, forks, and domain frameworks** in the Master Comparison Table + **14 curated awesome-lists & scientific skill hubs** + **12 additional verified inline companion references**, alongside **4 verified-404** checks and **10 verified slug redirects**).

---

## Executive Summary & Key Strategic Signals (2025–2026)

1. **The Mid-to-Late 2026 "Claude Science" Local-First Workbench Explosion:**  
   Following Anthropic's June 2026 launch of Claude Science and the viral March 2026 release of `karpathy/autoresearch` (★102,565), the open-source ecosystem underwent two simultaneous shifts:
   - **From raw LLM-API scripts to CLI/ACP coding-agent orchestrators (#1):** Modern harnesses (`alphaXiv/OpenResearch`, `SakanaAI/AI-Scientist-v3`, `xuzhougeng/wisp-science`, `ResearAI/DeepScientist`, `PKU-DAIR/AutoSci`, `Human-Agent-Society/CORAL`, `psi-oss/get-physics-done`, `huggingface/physics-intern`, `Intelligent-Internet/zenith`, `OpenHands/OpenHands`) increasingly wrap existing coding agents (`Claude Code`, `Codex`, `OpenCode`, `Gemini CLI`, `Cursor`, `Pi`, `Antigravity`, or **ACP**) instead of re-implementing bare tool loops.
   - **A new tier of local-first Desktop Scientific Workbenches (#5):** Five major open-source desktop/web scientific IDEs matured in H2 2026 (`alphaXiv/OpenResearch`, `synthetic-sciences/openscience`, `aipoch/open-science`, `ai4s-research/open-science`, `xuzhougeng/wisp-science`), competing directly on integrated Python/R kernels, PDF/LaTeX/plot viewers, explicit file permissions, remote SSH/Slurm compute, and reproducible `.science` artifact bundles.

2. **`alphaXiv/OpenResearch` Already Has an Active Underground Fork Ecosystem Solving Our Exact Gaps:**  
   Comparing 188 candidate forks of `alphaXiv/OpenResearch` (★8,865, 645 forks) via GitHub's Compare API uncovered **10 active low-star forks (0–4 stars) with 2 to 217 commits ahead of upstream**—and several directly prototype the exact features requested in `alphaXiv/OpenResearch#1403` and our #1–#8 spec:
   - **`SUPERustam/OpenResearch` (`CoHyp`, ★4, +29 commits):** Implemented PR #12 — *"Add a hypothesis tree beside the experiment tree"* — introducing a decoupled claim/hypothesis tree (`open`/`testing`/`supported`/`refuted`/`inconclusive`) with **no Git branch**, linked to literature sources and testing experiments (#6)!
   - **`zangzelin/TR-Research` (★0, +3 commits):** Adds a local **Research** view beside **Experiments** to track multi-run batch progress and distinguish finished runs from evaluator-verified results without restarting jobs (#2)!
   - **`soul667/OpenResearch` (★0, +2 commits):** Adds a **plugin bundle + viewer sandbox** architecture and inline video artifact support (#5)!
   - **`gardoslab/OpenResearch` (★1, +111 commits):** Boston University fork adding **SGE HPC cluster** support and `.pptx` slide preview (#2, #5).
   - **`polats/crux` (★1, +123 commits):** Adds clickable cited file chips, Skills tab, and a documented **upstream merge playbook** for maintaining a long-lived OpenResearch fork.
   - **`krzkapera/OpenResearch` (★0, +33 commits):** Adds configurable ACP harnesses, multi-account Codex (`CODEX_HOME`), 20 concurrent helper subagents, and explicit Slurm `--cpus`/`--mem` overrides (#1, #2, #3).

3. **Real Open-Source Solutions for Logical Knowledge Organization (#6) & File Hygiene (#7) Exist—Mostly Under 500 Stars:**  
   Standard high-star ML harnesses (`karpathy/autoresearch`, `AI-Scientist`, `RD-Agent`) almost universally couple state to linear Git histories or messy flat run folders. The strongest architectural breakthroughs for **#6 (visual logical knowledge graphs)** and **#7 (clean artifact organization)** live in newer, smaller 2026 repos:
   - **`mikamikasuki/forest` (★340):** Explicitly replaces linear chat history with an **editable, inspectable Research Graph** connecting ideas, hypotheses, runs, decisions, and manuscript sections.
   - **`rekursiv-ai/trackinizer` (★133):** Minimalist 3-table Postgres/PGlite **epistemological database** (`inquiries`, `edges`, `change_log`) + web canvas (`/trax/`) for beliefs, artifacts, and live agent sessions.
   - **`ymx10086/ResearchClaw` (★311):** Local-first Research OS persisting `project → workflow → task → artifact` with a claims/evidence graph.
   - **`madebyzan/knovum` (★229, Rust):** Local-first infinite canvas with exact page/timestamp citations and **automatic staleness marking when upstream sources change**.
   - **`ARA-Labs/Agent-Native-Research-Artifact` (★723)** & **`AweAI-Team/AiScientist` (★150, File-as-Bus):** Purpose-built protocols to eliminate the "agent graveyard of overwritten scripts and undocumented dead ends."

4. **Physics, Numerical Verification & Formal Math (Lean 4) Harnesses Came of Age in 2026 (#2 & #8):**  
   - **Theoretical Physics:** `psi-oss/get-physics-done` (★990) and `huggingface/physics-intern` (★35) establish host-agnostic physics workflows (derivation → numerical verification → adversarial review) across Claude Code, Codex, OpenCode, Gemini CLI, and Pi.
   - **Computational Physics Convergence Checks:** `csml-rpi/AI-CFD-Scientist` (★94) implements explicit **mesh-independence checks** (`mesh_independence_instructions.txt`) and Slurm execution; `Daviddjddu/Autonumerics` (★5) adds PDE residual-based verification; `morluto/jacobian` (★382) provides an MCP server of typed mathematical operations with explicit uncertainty/approximation postconditions.
   - **Lean 4 Autonomous Research Workbenches:** `HuggingMath/theorem-os-harness` (★7, WestlakeNLP), `Kdevos12/seshat` (★5, classical-tools-first + hash-chained journal + Lean kernel certifier), `math-ai-org/mathcode` (★755, WebUI + Obsidian theorem dependency vault), `Sudo-RR/Physlib-knowledge-graph` (★0, visual knowledge graph over `leanprover-community/physlib`), and `AxiomMath/axiom-lean-engine` (★203, AXLE with Physlib support).

---

## Recommended Phase 2 Deep-Clone Audit Shortlist

### `Must` Audit Tier (16 Repositories)
| Priority | Repo | Stars | Primary Reason to Deep-Clone & Audit Source |
| :--- | :--- | ---: | :--- |
| **Must** | [`alphaXiv/OpenResearch`](https://github.com/alphaXiv/OpenResearch) | 8,865 | Best current forkable baseline (Rust `orx` + SQLite + React/CodeMirror/KaTeX/PDF.js/xterm + ACP/multi-agent + side chats + SSH/Slurm). |
| **Must** | [`SUPERustam/OpenResearch`](https://github.com/SUPERustam/OpenResearch) | 4 | **OpenResearch fork (+29 commits):** PR #12 adds a decoupled Hypothesis/Claim Tree beside the Experiment Tree directly in OpenResearch's Rust/React code. |
| **Must** | [`zangzelin/TR-Research`](https://github.com/zangzelin/TR-Research) | 0 | **OpenResearch fork (+3 commits):** Adds a local `Research` batch & evaluator-verification view beside `Experiments`—blueprint for #1403 batch runs. |
| **Must** | [`xuzhougeng/wisp-science`](https://github.com/xuzhougeng/wisp-science) | 1,062 | Cleanest Rust/Tauri modular scientific workbench (`wisp-acp`, `wisp-runs`, `wisp-sync`) driving Claude Code/Codex over ACP with isolated per-chat Python/R kernels. |
| **Must** | [`synthetic-sciences/openscience`](https://github.com/synthetic-sciences/openscience) | 4,494 | Apache-2.0 TS/Bun desktop+web+CLI scientific workbench with explicit file read/write grants, notebooks, kernels, and remote compute. |
| **Must** | [`aipoch/open-science`](https://github.com/aipoch/open-science) | 4,083 | Apache-2.0 Electron scientific workbench with portable `.science` Research Packages, Research Film replay, and MCP connectors. |
| **Must** | [`mikamikasuki/forest`](https://github.com/mikamikasuki/forest) | 340 | Purpose-built **editable Research Graph** replacing linear chat history; links ideas, hypotheses, runs, claims, and figures directly to evidence. |
| **Must** | [`rekursiv-ai/trackinizer`](https://github.com/rekursiv-ai/trackinizer) | 133 | Minimalist 3-table **epistemological DB** (`inquiries`, `edges`, `change_log`) on Postgres/PGlite + `/trax/` visual canvas for human+agent beliefs & findings. |
| **Must** | [`ResearAI/DeepScientist`](https://github.com/ResearAI/DeepScientist) | 3,447 | Local-first research studio ("One repo per quest", Findings Memory, Bayesian optimization, Codex/Claude/OpenCode/Kimi runners, human takeover). |
| **Must** | [`PKU-DAIR/AutoSci`](https://github.com/PKU-DAIR/AutoSci) | 1,758 | Persistent research space with visual **Research Tree**, Slurm/lab-GPU cluster integration, and Claude Code/Codex/Antigravity support. |
| **Must** | [`SakanaAI/AI-Scientist-v3`](https://github.com/SakanaAI/AI-Scientist-v3) | 890 | Canonical 2026 headless multi-coding-agent orchestrator (`claude`, `codex`, `cursor`, `opencode`, `gemini`, `pi`) with sealed final evaluation & unified run-dir layout. |
| **Must** | [`ARA-Labs/Agent-Native-Research-Artifact`](https://github.com/ARA-Labs/Agent-Native-Research-Artifact) | 723 | Reference protocol & 7-skill bundle directly addressing Feature #7 (clean, auditable research artifact structure preventing agent script graveyards). |
| **Must** | [`psi-oss/get-physics-done`](https://github.com/psi-oss/get-physics-done) | 990 | First open-source agentic AI physicist (PSI); multi-host physics scoping, derivation, verification, and packaging workflows. |
| **Must** | [`huggingface/physics-intern`](https://github.com/huggingface/physics-intern) | 35 | Host-agnostic theoretical physics & math harness (Claude Code/Pi/Codex/OpenCode) using fresh-context analytical/numerical subagents + durable `research_log.md`. |
| **Must** | [`csml-rpi/AI-CFD-Scientist`](https://github.com/csml-rpi/AI-CFD-Scientist) | 94 | Rare physics simulation harness with explicit **mesh-independence convergence checks**, Slurm execution, SQLite checkpointing, and hybrid CLI/skill contracts. |
| **Must** | [`HuggingMath/theorem-os-harness`](https://github.com/HuggingMath/theorem-os-harness) | 7 | WestlakeNLP human-in-the-loop **Lean 4 research workbench & modular agent runtime (M1–M5)** with zero-trust Lean kernel verification and Rust CLI. |

### `Strong` Audit Tier (24 Repositories — Selective Architectural Deep-Dives)
`soul667/OpenResearch` (★0, plugin/viewer sandbox), `polats/crux` (★1, upstream merge playbook + file chips), `gardoslab/OpenResearch` (★1, SGE HPC + pptx preview), `krzkapera/OpenResearch` (★0, configurable ACP + multi-account Codex), `tuandang304/OpenResearch` (★1, +217 commits active sync), `davebcn87/pi-autoresearch` (★8,570, Pareto multi-objective loop + `.auto/` git exclusion), `Human-Agent-Society/CORAL` (★1,211, unprivileged Docker grader isolation + shared evolution hub), `evo-hq/evo` (★1,541, tree search + parallel worktree subagents), `SeeleAI/Thoth` (★51, dashboard-first autoresearch control plane), `Fchaubard/autoresearcherUI` (★283, scoping gate + local cockpit), `xieyulai/steer` (★30, frozen task/scorer governance contract), `ai4s-research/open-science` (★2,149, Tauri desktop workbench), `OpenLAIR/dr-claw` (★1,215, multi-agent research IDE), `ymx10086/ResearchClaw` (★311, Research OS with claims/evidence graph), `madebyzan/knovum` (★229, Rust canvas + citation staleness tracking), `EverMind-AI/Raven` (★6,450, multi-agent waterfall trajectory UI + DAG planner), `wanshuiyin/Auto-claude-code-research-in-sleep` (★21,056, cross-model adversarial review skills), `EvoScientist/EvoScientist` (★5,098, co-evolutionary RA/EA/EMA memory), `AweAI-Team/AiScientist` (★150, File-as-Bus coordination), `kaust-ark/ARK` (★38, Slurm + 6-agent dashboard), `Kdevos12/seshat` (★5, frugal Lean 4 math harness with classical-first battery + hash-chained journal), `math-ai-org/mathcode` (★755, Lean 4 WebUI + Obsidian theorem vault), `morluto/jacobian` (★382, typed mathematical MCP vocabulary), `Sudo-RR/Physlib-knowledge-graph` (★0, visual knowledge graph over Lean 4 PhysLib).

---

## Master Summary Comparison Table (All 163 Cataloged Harnesses & Forks)

> **Features Legend:** `#1` Model-agnostic / CLI-ACP agents · `#2` Numerical simulation / HPC / batch tracking · `#3` Subagent tracker / swarm orchestration · `#4` Side chat / chat trees · `#5` File explorer / editing / multimedia (LaTeX/PDF/plots) · `#6` Visual logical knowledge organization (beyond Git trees) · `#7` Clean file organization / artifact hygiene / pruning · `#8` Physics / scientific / formal math (LaTeX/Lean).

| Pillar | Repo | Stars | Forks | Last Push | License | Archetype | Stack / Agent Protocol | Features (#1–#8) | Low-Star / Fork | Phase 2 |
| :--- | :--- | ---: | ---: | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. OpenResearch** | [`alphaXiv/OpenResearch`](https://github.com/alphaXiv/OpenResearch) | 8,865 | 645 | 2026-12-19 | MIT | Full Research IDE | Rust+SQLite+React/Vite; Claude/Codex/OpenCode/Cursor/Antigravity/ACP | 1,2,3,4,5,7 | Baseline | **Must** |
| 1. OR Fork | [`SUPERustam/OpenResearch`](https://github.com/SUPERustam/OpenResearch) | 4 | 0 | 2026-10-28 | MIT | Fork / UI Wrapper | Rust+React (OpenResearch fork, +29 commits) | 1,2,4,5,6 | Low-star + Fork | **Must** |
| 1. OR Fork | [`zangzelin/TR-Research`](https://github.com/zangzelin/TR-Research) | 0 | 0 | 2026-12-03 | MIT | Fork / UI Wrapper | Rust+React (OpenResearch fork, +3 commits) | 1,2,6 | Low-star + Fork | **Must** |
| 1. OR Fork | [`soul667/OpenResearch`](https://github.com/soul667/OpenResearch) | 0 | 0 | 2026-12-11 | MIT | Fork / UI Wrapper | Rust+React (OpenResearch fork, +2 commits) | 1,5 | Low-star + Fork | **Strong** |
| 1. OR Fork | [`gardoslab/OpenResearch`](https://github.com/gardoslab/OpenResearch) | 1 | 0 | 2026-11-30 | MIT | Fork / HPC+UI | Rust+React (OpenResearch fork, +111 commits) | 1,2,5 | Low-star + Fork | **Strong** |
| 1. OR Fork | [`tuandang304/OpenResearch`](https://github.com/tuandang304/OpenResearch) | 1 | 0 | 2026-12-16 | MIT | Fork / Active Sync | Rust+React (OpenResearch fork, +217 commits) | 1,2,3,4,5 | Low-star + Fork | **Strong** |
| 1. OR Fork | [`polats/crux`](https://github.com/polats/crux) | 1 | 1 | 2026-08-15 | None | Fork / Studio | Rust+React/Tailwind (OpenResearch fork, +123 commits) | 1,3,5,7 | Low-star + Fork | **Strong** |
| 1. OR Fork | [`krzkapera/OpenResearch`](https://github.com/krzkapera/OpenResearch) | 0 | 0 | 2026-11-14 | MIT | Fork / ACP+Slurm | Rust+React (OpenResearch fork, +33 commits) | 1,2,3 | Low-star + Fork | **Strong** |
| 1. OR Fork | [`artur-shaikhutdinov/OpenResearch-Kimi-MiniMax-ZCode`](https://github.com/artur-shaikhutdinov/OpenResearch-Kimi-MiniMax-ZCode) | 4 | 0 | 2026-11-02 | MIT | Fork / Multi-Agent | Rust+React (OpenResearch fork, +69 commits) | 1,4 | Low-star + Fork | Reference-Only |
| 1. OR Fork | [`jhinezeal123/OpenResearch`](https://github.com/jhinezeal123/OpenResearch) | 1 | 0 | 2026-11-20 | MIT | Fork / Compute | Rust+React (OpenResearch fork, +44 commits) | 1,2 | Low-star + Fork | Reference-Only |
| 1. OR Fork | [`SiyaoZheng/OpenResearch`](https://github.com/SiyaoZheng/OpenResearch) | 0 | 0 | 2026-11-24 | MIT | Fork / Notion Sync | Rust+React (OpenResearch fork, +5 commits) | 1,6 | Low-star + Fork | Reference-Only |
| 1. OR Eco | [`Wachn/openResearch`](https://github.com/Wachn/openResearch) | 0 | 0 | 2026-04-05 | None | Graph Research Kit | JS+Python; OpenClaw/OpenCode/Claude Code | 1,5,6 | Low-star indie | Reference-Only |
| 1. OR Eco | [`shwhwhwh/research-nexus`](https://github.com/shwhwhwh/research-nexus) | 1 | 0 | 2026-10-28 | Custom | Template Hub | Python; alphaXiv/Zotero/OpenResearch | 6,7,8 | Low-star indie | Skip |
| **2. Autoresearch** | [`karpathy/autoresearch`](https://github.com/karpathy/autoresearch) | 102,565 | 13,990 | 2026-03-26 | None | CLI Autonomous Loop | Python + `program.md`; any coding agent | 1,2 | Canonical Origin | Reference-Only |
| 2. AR Ext | [`davebcn87/pi-autoresearch`](https://github.com/davebcn87/pi-autoresearch) | 8,570 | 488 | 2026-12-04 | MIT | CLI Loop + TUI | JS/TS; Pi agent extension + dashboard | 1,2,4,7 | High-signal ext | **Strong** |
| 2. AR Ext | [`uditgoenka/autoresearch`](https://github.com/uditgoenka/autoresearch) | 6,974 | 496 | 2026-12-01 | MIT | Multi-Agent Skill | Shell/MD; Claude Code/OpenCode/Codex/Pi | 1,2 | Cross-agent skill | Reference-Only |
| 2. AR Ext | [`leo-lilinxiao/codex-autoresearch`](https://github.com/leo-lilinxiao/codex-autoresearch) | 3,388 | 137 | 2026-11-18 | MIT | Multi-Agent Skill | Python/MD; Codex CLI | 1,2,3 | Codex native | Reference-Only |
| 2. AR Ext | [`supratikpm/gemini-autoresearch`](https://github.com/supratikpm/gemini-autoresearch) | 53 | 10 | 2026-03-27 | None | CLI Loop Skill | JS/MD; Gemini CLI + Antigravity | 1,2 | Low-star (<100) | Reference-Only |
| 2. AR UI | [`Fchaubard/autoresearcherUI`](https://github.com/Fchaubard/autoresearcherUI) | 283 | 34 | 2026-10-30 | MIT | Fork/UI Cockpit | Python+Web UI; Claude Code + Overleaf + W&B-like | 1,2,3,4,5,8 | Low-star (<500) | **Strong** |
| 2. AR UI | [`SeeleAI/Thoth`](https://github.com/SeeleAI/Thoth) | 51 | 4 | 2026-08-09 | MIT | Dashboard Runtime | Python+Web/TUI; Claude Code & Codex plugins | 1,2,3,7 | Low-star (<100) | **Strong** |
| 2. AR Multi | [`Human-Agent-Society/CORAL`](https://github.com/Human-Agent-Society/CORAL) | 1,211 | 153 | 2026-10-19 | Apache-2.0 | Multi-Agent Loop | Python+Docker; Claude/OpenCode/Codex/Cursor | 1,2,3,6,7 | COLM 2026 | **Strong** |
| 2. AR Multi | [`evo-hq/evo`](https://github.com/evo-hq/evo) | 1,541 | 121 | 2026-11-17 | Apache-2.0 | Tree-Search Loop | Python+Dashboard; Claude Code plugin | 1,2,3 | Parallel worktrees | **Strong** |
| 2. AR Gov | [`xieyulai/steer`](https://github.com/xieyulai/steer) | 30 | 2 | 2026-11-18 | Apache-2.0 | Governed Loop | Python+Skills; Cursor/Claude Code | 1,2,7 | Low-star (<50) | **Strong** |
| 2. AR Gov | [`junjunjunbong/research-loop`](https://github.com/junjunjunbong/research-loop) | 1 | 0 | 2026-07-31 | Apache/CC | Governed Loop | Python+Git worktrees; Codex & Claude Code | 1,2,7 | Low-star (<50) | Reference-Only |
| 2. AR Gov | [`MatthewZMD/agent-digivolve-harness-loop`](https://github.com/MatthewZMD/agent-digivolve-harness-loop) | 31 | 4 | 2026-03-28 | MIT | Governed Loop | Python; CLI agents | 1,2,7 | Low-star (<50) | Reference-Only |
| 2. AR Fork | [`mutable-state-inc/autoresearch-at-home`](https://github.com/mutable-state-inc/autoresearch-at-home) | 497 | 29 | 2026-03-13 | None | Swarm Fork | Python (karpathy fork, +28 commits) | 2,3 | Low-star + Fork | Reference-Only |
| 2. AR Fork | [`eli-labz/ResearchSwarm`](https://github.com/eli-labz/ResearchSwarm) | 219 | 1 | 2026-06-30 | None | Swarm Fork | Python (karpathy fork, +14 commits) | 2,3,6 | Low-star + Fork | Reference-Only |
| 2. AR Fork | [`iii-experimental/n-autoresearch`](https://github.com/iii-experimental/n-autoresearch) | 104 | 14 | 2026-04-18 | Apache-2.0 | Multi-GPU Loop | Python+Node; parallel GPUs | 2,3 | Low-star (<500) | Reference-Only |
| 2. AR Fork | [`kousun12/darwin-derby`](https://github.com/kousun12/darwin-derby) | 56 | 5 | 2026-03-17 | None | General Fork | Python (karpathy fork, +76 commits); Claude | 1,2 | Low-star + Fork | Reference-Only |
| 2. AR Fork | [`tonitangpotato/autoresearch-engram`](https://github.com/tonitangpotato/autoresearch-engram) | 22 | 3 | 2026-03-09 | None | Memory Fork | Python + Engram cognitive memory | 2,6 | Low-star (<50) | Reference-Only |
| 2. AR Fork | [`hgarud/autoresearch`](https://github.com/hgarud/autoresearch) | 14 | 2 | 2026-03-14 | None | Lineage-Tree Fork | Python (karpathy fork, +3 commits); EvoDB | 2,6 | Low-star + Fork | Reference-Only |
| 2. AR Fork | [`buzypi/autoresearch`](https://github.com/buzypi/autoresearch) | 10 | 1 | 2026-03-11 | None | HITL Fork | Python (karpathy fork, +6 commits); OpenCode | 1,2 | Low-star + Fork | Reference-Only |
| 2. AR Fork | [`David-Barnes-Data-Imaginations/autoresearch-DGX-Spark`](https://github.com/David-Barnes-Data-Imaginations/autoresearch-DGX-Spark) | 8 | 3 | 2026-11-03 | None | Rigor Fork | Python (karpathy fork, +90 commits) | 2,7 | Low-star + Fork | Reference-Only |
| 2. AR Fork | [`nm-le/genetic-autoresearch`](https://github.com/nm-le/genetic-autoresearch) | 8 | 3 | 2026-05-19 | None | Genetic Fork | Python (karpathy fork, +10 commits) | 2 | Low-star + Fork | Skip |
| 2. AR Fork | [`ArmanJR-Lab/autoautoresearch`](https://github.com/ArmanJR-Lab/autoautoresearch) | 3 | 0 | 2026-03-17 | None | Director Fork | Python+Go (karpathy fork); arXiv director | 2,3,6 | Low-star + Fork | Reference-Only |
| 2. AR Sci | [`RightNow-AI/autokernel`](https://github.com/RightNow-AI/autokernel) | 1,653 | 172 | 2026-12-07 | MIT | Kernel Loop | Python/Triton/CUDA | 2,8 | Domain adapt | Reference-Only |
| 2. AR Sci | [`ElliotXie/autozyme`](https://github.com/ElliotXie/autozyme) | 82 | 5 | 2026-12-18 | MIT | Sci-Code Loop | Python/R; output-concordance verification | 2,8 | Low-star (<100) | Reference-Only |
| 2. AR Sci | [`vlasenkoalexey/tpu_performance_autoresearch_wiki`](https://github.com/vlasenkoalexey/tpu_performance_autoresearch_wiki) | 60 | 5 | 2026-11-03 | MIT | Wiki+Loop | HTML/Python/JAX; XProf MCP + LLM Wiki | 1,2,6 | Low-star (<100) | Reference-Only |
| 2. AR Port | [`miolini/autoresearch-macos`](https://github.com/miolini/autoresearch-macos) | 2,439 | 340 | 2026-03-17 | None | Hardware Fork | Python/MPS (karpathy fork, +5 commits) | 2 | Major fork | Skip |
| 2. AR Port | [`trevin-creator/autoresearch-mlx`](https://github.com/trevin-creator/autoresearch-mlx) | 1,921 | 381 | 2026-07-02 | MIT | Hardware Port | Python/MLX + `rigor.py` | 2 | Apple Silicon | Skip |
| 2. AR Port | [`jsegov/autoresearch-win-rtx`](https://github.com/jsegov/autoresearch-win-rtx) | 768 | 147 | 2026-03-14 | None | Hardware Fork | Python/CUDA (karpathy fork, +16 commits) | 2 | Major fork | Skip |
| **3A. IDEs/KG** | [`Companion-Inc/feynman`](https://github.com/Companion-Inc/feynman) | 10,244 | 1,119 | 2026-12-18 | MIT | Research CLI/Agent | TypeScript/Node; Codex/OpenCode/Zed skills | 1,3,7,8 | Breakout 2026 | Reference-Only |
| 3A. IDEs/KG | [`synthetic-sciences/openscience`](https://github.com/synthetic-sciences/openscience) | 4,494 | 565 | 2026-12-18 | Apache-2.0 | Full Research IDE | TypeScript/Bun Desktop+Web+CLI; Python/R kernels | 1,2,5,7,8 | 2026 Workbench | **Must** |
| 3A. IDEs/KG | [`aipoch/open-science`](https://github.com/aipoch/open-science) | 4,083 | 485 | 2026-12-18 | Apache-2.0 | Full Research IDE | Electron+TS+MCP; `.science` packages, Research Film | 1,5,6,7,8 | 2026 Workbench | **Must** |
| 3A. IDEs/KG | [`ResearAI/DeepScientist`](https://github.com/ResearAI/DeepScientist) | 3,447 | 341 | 2026-06-28 | Apache-2.0 | Full Research Studio | TS+Python+MCP+Textual; Codex/Claude/Kimi/OpenCode | 1,2,3,6,7,8 | Quest-as-Repo | **Must** |
| 3A. IDEs/KG | [`ai4s-research/open-science`](https://github.com/ai4s-research/open-science) | 2,149 | 236 | 2026-12-14 | Custom | Full Research IDE | Rust/Tauri+TS+MCP; OpenCode/Claude terminals | 1,2,5,7,8 | Tauri Workbench | **Strong** |
| 3A. IDEs/KG | [`PKU-DAIR/AutoSci`](https://github.com/PKU-DAIR/AutoSci) | 1,758 | 220 | 2026-12-14 | MIT | Research Space/IDE | Python+MCP; Claude/Codex/Kimi/Antigravity + Slurm | 1,2,3,6,8 | Research Tree | **Must** |
| 3A. IDEs/KG | [`K-Dense-AI/k-dense-byok`](https://github.com/K-Dense-AI/k-dense-byok) | 1,545 | 207 | 2026-10-16 | MIT | Desktop Workbench | TypeScript+Node; 181 scientific skills | 1,5,8 | Desktop BYOK | Reference-Only |
| 3A. IDEs/KG | [`OpenLAIR/dr-claw`](https://github.com/OpenLAIR/dr-claw) | 1,215 | 149 | 2026-12-09 | Custom | Full Research IDE | JS/Web; Claude Code/Gemini CLI/Codex/OpenRouter | 1,3,5,7,8 | EMNLP 2026 Demo | **Strong** |
| 3A. IDEs/KG | [`xuzhougeng/wisp-science`](https://github.com/xuzhougeng/wisp-science) | 1,062 | 106 | 2026-12-17 | AGPL-3.0 | Full Research IDE | Rust/Tauri (`wisp-*` crates); **ACP** (Claude/Codex), SSH/GPU | 1,2,4,5,7,8 | Rust+ACP Gem | **Must** |
| 3A. IDEs/KG | [`Prismer-AI/Prismer`](https://github.com/Prismer-AI/Prismer) | 778 | 38 | 2026-06-24 | Custom | Full Research IDE | TypeScript+Docker; PDF/Jupyter/LaTeX/Citations | 5,8 | OSS Prism alt | Reference-Only |
| 3A. IDEs/KG | [`ZimoLiao/scholaraio`](https://github.com/ZimoLiao/scholaraio) | 592 | 77 | 2026-11-16 | MIT | Agent Research Infra | Python; Claude/Cursor/Cline/Windsurf/Qwen | 1,5,7,8 | Structured workspace | Reference-Only |
| 3A. IDEs/KG | [`openJiuwen-ai/sciencediscovery`](https://github.com/openJiuwen-ai/sciencediscovery) | 402 | 45 | 2026-12-18 | Apache-2.0 | Desktop Workbench | TypeScript+Docker; sandboxed Python/R/shell | 1,5,8 | Low-star (<500) | Reference-Only |
| 3A. IDEs/KG | [`mikamikasuki/forest`](https://github.com/mikamikasuki/forest) | 340 | 70 | 2026-12-18 | Apache-2.0 | Epistemic Graph OS | Python/FastAPI/Postgres+Web; SymPy/PyBTeX | 2,3,6,7,8 | **Low-star Gem** | **Must** |
| 3A. IDEs/KG | [`ymx10086/ResearchClaw`](https://github.com/ymx10086/ResearchClaw) | 311 | 34 | 2026-04-04 | Custom | Research OS | Python/FastAPI+Web Console; claims/evidence graph | 1,2,3,6,7 | Low-star (<500) | **Strong** |
| 3A. IDEs/KG | [`madebyzan/knovum`](https://github.com/madebyzan/knovum) | 229 | 18 | 2026-12-18 | MIT | Visual Knowledge App | Rust Desktop; infinite canvas + citation staleness | 5,6 | **Low-star Rust Gem** | **Strong** |
| 3A. IDEs/KG | [`Omni-Scientist/OmniScientist`](https://github.com/Omni-Scientist/OmniScientist) | 176 | 22 | 2026-09-26 | MIT | Desktop AI Scientist | TypeScript/Bun+Python Desktop+CLI | 1,5,8 | Low-star (<500) | Reference-Only |
| 3A. IDEs/KG | [`rekursiv-ai/trackinizer`](https://github.com/rekursiv-ai/trackinizer) | 133 | 27 | 2026-12-18 | Apache-2.0 | Epistemic Graph DB | Python/FastAPI+Postgres/PGlite+Web Canvas (`/trax/`) | 3,4,6 | **Low-star Gem** | **Must** |
| 3A. IDEs/KG | [`smileformylove/XScientist`](https://github.com/smileformylove/XScientist) | 130 | 3 | 2026-12-13 | Apache-2.0 | Evidence-History OS | Python+Git; Belief Context Projection, negative results | 2,6,7 | Low-star (<500) | Reference-Only |
| 3A. IDEs/KG | [`openags/auto-researcher`](https://github.com/openags/auto-researcher) | 12 | 5 | 2026-04-27 | MIT | Research Web UI | TypeScript/pnpm monorepo+Docker | 3,5,8 | Low-star (<50) | Skip |
| 3A. IDEs/KG | [`SomnaiseResearch/sixsentences`](https://github.com/SomnaiseResearch/sixsentences) | 8 | 5 | 2026-12-18 | Apache-2.0 | Evidence Workspace | Python+Web; self-hostable traceable workspace | 5,6,7 | Low-star (<50) | Reference-Only |
| **3B. E2E Labs** | [`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands) | 95,844 | 12,890 | 2026-12-19 | MIT | Agent Control Center | TypeScript+Python; Agent Canvas + ACP/Claude/Codex/Gemini | 1,2,3,5 | Major Platform | Reference-Only |
| 3B. E2E Labs | [`wanshuiyin/Auto-claude-code-research-in-sleep`](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 21,056 | 1,664 | 2026-12-15 | MIT | Skill-Based Harness | Markdown+Python; Claude Code/Codex/OpenClaw + MCP review | 1,3,7,8 | ARIS (Huge 2026) | **Strong** |
| 3B. E2E Labs | [`microsoft/RD-Agent`](https://github.com/microsoft/RD-Agent) | 15,803 | 2,145 | 2026-12-10 | MIT | E2E R&D Agent | Python+Streamlit+Docker; raw LLM API | 2,3 | Major Baseline | Reference-Only |
| 3B. E2E Labs | [`SakanaAI/AI-Scientist`](https://github.com/SakanaAI/AI-Scientist) | 15,154 | 2,097 | 2026-12-09 | Custom | E2E Science Pipeline | Python+Aider; raw LLM API | 2,8 | Canonical v1 | Skip |
| 3B. E2E Labs | [`aiming-lab/AutoResearchClaw`](https://github.com/aiming-lab/AutoResearchClaw) | 15,098 | 1,738 | 2026-08-19 | MIT | E2E Science Pipeline | Python; 23-stage pipeline + OpenClaw/Claude | 1,2,3,7,8 | Major 2026 | Reference-Only |
| 3B. E2E Labs | [`Future-House/paper-qa`](https://github.com/Future-House/paper-qa) | 9,793 | 975 | 2026-12-14 | Apache-2.0 | Lit-Synthesis Engine | Python; RAG/Agentic scientific PDF QA | 6,8 | Gold-std Lit RAG | Reference-Only |
| 3B. E2E Labs | [`tigerless-labs/autoharness`](https://github.com/tigerless-labs/autoharness) | 8,851 | 627 | 2026-12-16 | MIT | Self-Learning Layer | Python+Claude Plugin hooks; extracts skills | 1,7 | Major 2026 | Reference-Only |
| 3B. E2E Labs | [`algorithmicsuperintelligence/openevolve`](https://github.com/algorithmicsuperintelligence/openevolve) | 8,057 | 1,277 | 2026-12-18 | Apache-2.0 | Evolutionary Agent | Python; OSS AlphaEvolve MAP-Elites | 2,8 | AlphaEvolve OSS | Reference-Only |
| 3B. E2E Labs | [`SakanaAI/AI-Scientist-v2`](https://github.com/SakanaAI/AI-Scientist-v2) | 7,647 | 1,027 | 2026-12-09 | Custom | Tree-Search Pipeline | Python; BFTS experiment tree, raw API | 2,6,8 | Canonical v2 | Reference-Only |
| 3B. E2E Labs | [`EverMind-AI/Raven`](https://github.com/EverMind-AI/Raven) | 6,450 | 305 | 2026-12-19 | Apache-2.0 | Meta-Harness | Python+EverOS; DAG host + waterfall trajectory UI | 1,2,3,6 | Meta-Harness | **Strong** |
| 3B. E2E Labs | [`Galaxy-Dawn/claude-scholar`](https://github.com/Galaxy-Dawn/claude-scholar) | 6,215 | 486 | 2026-12-07 | MIT | Research Assistant | Python+Obsidian+MCP; Claude/Codex/Kimi/OpenCode | 1,6,8 | Obsidian bridge | Reference-Only |
| 3B. E2E Labs | [`SamuelSchmidgall/AgentLaboratory`](https://github.com/SamuelSchmidgall/AgentLaboratory) | 5,973 | 809 | 2025-08-20 | MIT | E2E Science Pipeline | Python; PhD/Postdoc/MLE agents, raw API | 2,3,8 | Classic 2025 | Skip |
| 3B. E2E Labs | [`HKUDS/AI-Researcher`](https://github.com/HKUDS/AI-Researcher) | 5,953 | 736 | 2026-12-18 | MIT | E2E Science Pipeline | Python+Docker; NeurIPS 2025, raw API | 2,3,8 | NeurIPS 2025 | Reference-Only |
| 3B. E2E Labs | [`HKUDS/ClawTeam`](https://github.com/HKUDS/ClawTeam) | 5,565 | 756 | 2026-05-09 | MIT | Agent Swarm | Python+Node; parallel GPU research swarms | 1,2,3 | Swarm infra | Reference-Only |
| 3B. E2E Labs | [`EvoScientist/EvoScientist`](https://github.com/EvoScientist/EvoScientist) | 5,098 | 389 | 2026-12-18 | Apache-2.0 | Self-Evolving Lab | Python/LangGraph deepagents + WebUI; RA/EA/EMA | 2,3,6,8 | Top 2026 Bench | **Strong** |
| 3B. E2E Labs | [`snap-stanford/Biomni`](https://github.com/snap-stanford/Biomni) | 4,157 | 761 | 2026-12-14 | Apache-2.0 | Domain Science Agent | Python; biomedical tool universe + execution | 2,8 | Bio flagship | Reference-Only |
| 3B. E2E Labs | [`microsoft/ResearchStudio`](https://github.com/microsoft/ResearchStudio) | 4,042 | 239 | 2026-12-05 | MIT | AI Co-Author | Python+Node; Idea + Reel modules | 5,8 | MSR 2026 | Reference-Only |
| 3B. E2E Labs | [`OpenNSWM-Lab/FAROS`](https://github.com/OpenNSWM-Lab/FAROS) | 2,997 | 381 | 2026-10-21 | MIT | Research OS | Python+Web frontend; `PlanPackage` + ReviewX | 1,2,3,6,7 | Research contracts | Reference-Only |
| 3B. E2E Labs | [`EvoMap/AutoResearch`](https://github.com/EvoMap/AutoResearch) | 2,567 | 251 | 2026-09-16 | Apache-2.0 | E2E Science Pipeline | Python; idea-to-paper evidence runtime | 2,7,8 | 2026 Pipeline | Reference-Only |
| 3B. E2E Labs | [`tsingyuai/scientify`](https://github.com/tsingyuai/scientify) | 2,264 | 191 | 2026-09-08 | None | E2E Science Pipeline | TypeScript; OpenClaw plugin, continuous metabolism | 1,2,3,6 | OpenClaw plugin | Reference-Only |
| 3B. E2E Labs | [`stanford-iris-lab/meta-harness`](https://github.com/stanford-iris-lab/meta-harness) | 1,901 | 188 | 2026-12-06 | MIT | Meta-Harness Search | Python; searches over harness code via traces | 7 | Harness theory | Reference-Only |
| 3B. E2E Labs | [`mims-harvard/ToolUniverse`](https://github.com/mims-harvard/ToolUniverse) | 1,890 | 297 | 2026-12-18 | Apache-2.0 | Sci-Tool Ecosystem | Python+Claude Plugin; 600+ scientific tools | 1,8 | Nature Methods 26 | Reference-Only |
| 3B. E2E Labs | [`WecoAI/aideml`](https://github.com/WecoAI/aideml) | 1,663 | 242 | 2026-11-21 | MIT | Tree-Search ML Agent | Python; solution tree search | 2 | Classic AIDE | Reference-Only |
| 3B. E2E Labs | [`autonomous-ai/openharness`](https://github.com/autonomous-ai/openharness) | 1,601 | 167 | 2026-12-19 | MIT | Multi-Machine Harness | TS/Native App; Claude/Codex/OpenCode/Cursor/CAD | 1,2,3 | Multi-machine | Reference-Only |
| 3B. E2E Labs | [`InternScience/SageAgent`](https://github.com/InternScience/SageAgent) | 1,478 | 140 | 2026-07-29 | Custom | E2E Science Agent | Python; InternAgent-1.5, physics/bio/earth | 2,3,6,8 | Multidisciplinary | Reference-Only |
| 3B. E2E Labs | [`OpenRaiser/NanoResearch`](https://github.com/OpenRaiser/NanoResearch) | 1,282 | 93 | 2026-10-09 | MIT | E2E Slurm Pipeline | Python+MCP+TUI; local GPU/Slurm + Claude Code mode | 1,2,7,8 | Slurm native | Reference-Only |
| 3B. E2E Labs | [`RUC-NLPIR/Arbor`](https://github.com/RUC-NLPIR/Arbor) | 1,174 | 135 | 2026-11-03 | Apache-2.0 | Hypothesis-Tree Loop | Python+HTML Tree Viewer; Claude Plugin | 1,2,6 | Hypothesis tree | Reference-Only |
| 3B. E2E Labs | [`beita6969/ScienceClaw`](https://github.com/beita6969/ScienceClaw) | 1,041 | 113 | 2026-12-17 | MIT | Evolving Sci-Agent | TypeScript+MCP; typed Operators from replay | 1,7,8 | Replay-verified | Reference-Only |
| 3B. E2E Labs | [`ur-whitelab/chemcrow-public`](https://github.com/ur-whitelab/chemcrow-public) | 974 | 153 | 2024-12-19 | MIT | Chemistry Agent | Python/LangChain; 18 chem tools | 8 | Historical bio/chem | Skip |
| 3B. E2E Labs | [`SakanaAI/AI-Scientist-v3`](https://github.com/SakanaAI/AI-Scientist-v3) | 890 | 115 | 2026-12-10 | Apache-2.0 | Agentic Orchestrator | Python+Docker; Claude/Codex/Cursor/OpenCode/Gemini/Pi | 1,2,3,7,8 | **2026 Sakana v3** | **Must** |
| 3B. E2E Labs | [`mims-harvard/AutoScientists`](https://github.com/mims-harvard/AutoScientists) | 809 | 126 | 2026-10-15 | None | Self-Org Swarm | Python; decentralized critique/experiment teams | 2,3,8 | Harvard MIMS | Reference-Only |
| 3B. E2E Labs | [`skydiscover-ai/skydiscover`](https://github.com/skydiscover-ai/skydiscover) | 794 | 117 | 2026-09-14 | Apache-2.0 | Evolutionary Discovery | Python+Claude Plugin; modular discovery comparators | 1,2,8 | Modular evolution | Reference-Only |
| 3B. E2E Labs | [`zou-group/virtual-lab`](https://github.com/zou-group/virtual-lab) | 784 | 201 | 2025-12-31 | MIT | Multi-Agent Team | Python/Notebooks; PI + specialist meetings | 3,8 | Nature 2025 | Skip |
| 3B. E2E Labs | [`Future-House/robin`](https://github.com/Future-House/robin) | 773 | 130 | 2026-04-21 | Apache-2.0 | Multi-Agent Science | Python; orchestrates PaperQA/Crow/Falcon/Finch | 3,8 | Nature 2026 | Reference-Only |
| 3B. E2E Labs | [`ltjed/freephdlabor`](https://github.com/ltjed/freephdlabor) | 725 | 79 | 2026-09-03 | MIT | Multi-Agent Lab | Python+Slurm (`launch_multiagent_slurm.sh`) | 2,3,8 | Slurm + dynamic | Reference-Only |
| 3B. E2E Labs | [`ARA-Labs/Agent-Native-Research-Artifact`](https://github.com/ARA-Labs/Agent-Native-Research-Artifact) | 723 | 56 | 2026-10-11 | MIT | Artifact Protocol | Python+7 Skills; Claude/Cursor/Gemini/AGENTS.md | 1,6,7,8 | **File Hygiene Gem** | **Must** |
| 3B. E2E Labs | [`jimmc414/Kosmos`](https://github.com/jimmc414/Kosmos) | 607 | 112 | 2026-10-09 | None | World-Model Lab | Python+SQL/Alembic; Claude Code or API | 1,2,3,6,8 | OSS Kosmos impl | Reference-Only |
| 3B. E2E Labs | [`aiming-lab/AutoHarness`](https://github.com/aiming-lab/AutoHarness) | 475 | 41 | 2026-04-02 | MIT | Harness Engineering | Python; tool governance & context pipeline | 1,7 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`giuliastro/harness-remote`](https://github.com/giuliastro/harness-remote) | 468 | 69 | 2026-12-18 | Apache-2.0 | Session Control Plane | JS+Web; Codex/Claude/OpenCode/Antigravity/Pi | 1,2,3 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`Intelligent-Internet/zenith`](https://github.com/Intelligent-Internet/zenith) | 427 | 61 | 2026-09-06 | Apache-2.0 | Long-Horizon Harness | Python; Claude/Codex/Hermes via **MCP/ACP** | 1,3,7 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`Just-Curieous/Curie`](https://github.com/Just-Curieous/Curie) | 375 | 37 | 2026-12-09 | Apache-2.0 | Rigorous Exp Agent | Python; experimental control + isolation | 2,7,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`allenai/codescientist`](https://github.com/allenai/codescientist) | 354 | 34 | 2026-03-25 | Apache-2.0 | E2E Science Agent | Python; code-block mutation + paperstore | 2,8 | Low-star (<500) | Skip |
| 3B. E2E Labs | [`Kaimen-Inc/Co-Scientist`](https://github.com/Kaimen-Inc/Co-Scientist) | 299 | 66 | 2026-12-01 | Apache-2.0 | Hypothesis Evolution | Python; OSS Google Co-Scientist Elo tournament | 3,6,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`Sibyl-Research-Team/AutoResearch-SibylSystem`](https://github.com/Sibyl-Research-Team/AutoResearch-SibylSystem) | 293 | 36 | 2026-03-25 | None | Claude-Native Lab | Python+Claude Plugin; GPU execution + outer loop | 1,2,3 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`Future-House/aviary`](https://github.com/Future-House/aviary) | 292 | 44 | 2026-12-16 | Apache-2.0 | Sci-Agent Gym | Python; extensible scientific task environments | 8 | Low-star (<500) | Skip |
| 3B. E2E Labs | [`ZJU-REAL/Polaris`](https://github.com/ZJU-REAL/Polaris) | 279 | 44 | 2026-11-30 | Apache-2.0 | Human-Gated Lab | Python+Node+Docker; resumable auditable runs | 2,3,7,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`sjtu-sai-agents/EvoMaster`](https://github.com/sjtu-sai-agents/EvoMaster) | 235 | 40 | 2026-10-09 | Apache-2.0 | Agentic Science Stack | Python; SciMaster/X-Master/ML-Master foundation | 2,3,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`dualverse-ai/station`](https://github.com/dualverse-ai/station) | 225 | 20 | 2026-10-14 | Apache-2.0 | Open-World Lab | Python; agents build shared research literature | 3,6,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`ulab-uiuc/research-town`](https://github.com/ulab-uiuc/research-town) | 219 | 22 | 2026-10-13 | Apache-2.0 | Community Sim | Python; ICML 2025 research community simulator | 3,6 | Low-star (<500) | Skip |
| 3B. E2E Labs | [`gomesgroup/coscientist`](https://github.com/gomesgroup/coscientist) | 215 | 28 | 2025-08-11 | Custom | Chem Lab Archive | Python; Nature 2023 supporting code | 8 | Historical | Skip |
| 3B. E2E Labs | [`openscientist-io/openscientist`](https://github.com/openscientist-io/openscientist) | 198 | 46 | 2026-12-17 | Apache-2.0 | Data-Driven Sci-Agent | Python+Docker+DB; hypothesis testing from data | 2,6,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`wanshuiyin/Anti-Autoresearch`](https://github.com/wanshuiyin/Anti-Autoresearch) | 187 | 8 | 2026-12-01 | MIT | Integrity Forensics | Python+Skills; 61 fabrication/consistency checks | 7,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`CHSZLab/AgenticAlgorithmEngineering`](https://github.com/CHSZLab/AgenticAlgorithmEngineering) | 187 | 18 | 2026-12-18 | MIT | Algorithm Harness | Python+Claude Plugin; falsifiable hypotheses + KB | 1,2,6,7 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`evoscm/EvoSCM`](https://github.com/evoscm/EvoSCM) | 181 | 15 | 2026-12-15 | MIT | Causal Belief Agent | Python; competing SCM hypotheses + `PhysicsSchool` | 6,8 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`autolabhq/autolab`](https://github.com/autolabhq/autolab) | 174 | 18 | 2026-08-30 | Apache-2.0 | Long-Horizon Bench | Python; 36 open-ended systems/GPU tasks | 2 | Low-star (<500) | Skip |
| 3B. E2E Labs | [`AweAI-Team/AiScientist`](https://github.com/AweAI-Team/AiScientist) | 150 | 12 | 2026-07-21 | MIT | File-as-Bus Lab | Python; hierarchical lab with File-as-Bus state | 2,3,7 | **Low-star Gem** | **Strong** |
| 3B. E2E Labs | [`WecoAI/weco-cli`](https://github.com/WecoAI/weco-cli) | 130 | 19 | 2026-12-18 | Apache-2.0 | Production CLI Loop | Python; managed/local AIDE autoresearch CLI | 2 | Low-star (<500) | Reference-Only |
| 3B. E2E Labs | [`llnl/open-ai-co-scientist`](https://github.com/llnl/open-ai-co-scientist) | 86 | 28 | 2026-07-10 | MIT | Hypothesis Evolution | Python+Gradio; LLNL OSS Google Co-Scientist | 3,6,8 | National Lab (<100) | Reference-Only |
| 3B. E2E Labs | [`AutoResearch-Factory/Agon`](https://github.com/AutoResearch-Factory/Agon) | 58 | 5 | 2026-10-06 | MIT | Claude Research Plugin | Python+Claude Plugin; scientist/coder/auditor loops | 1,2,3 | Low-star (<100) | Reference-Only |
| 3B. E2E Labs | [`kaust-ark/ARK`](https://github.com/kaust-ark/ARK) | 38 | 6 | 2026-11-23 | Apache-2.0 | Slurm Multi-Agent | Python+Web Dashboard+Telegram; 6 agents + Slurm | 2,3,8 | **Low-star (<50)** | **Strong** |
| 3B. E2E Labs | [`imbue-ai/catalyst`](https://github.com/imbue-ai/catalyst) | 38 | 4 | 2026-10-01 | AGPL-3.0 | Theory Discovery | Python; darwinian evolver + adversarial critique | 2,6,8 | Low-star (<50) | Reference-Only |
| 3B. E2E Labs | [`WalkingDevFlag/MLE-STAR-Open`](https://github.com/WalkingDevFlag/MLE-STAR-Open) | 35 | 10 | 2026-06-16 | None | ML Eng Pipeline | Python; Google-free MLE-STAR (OpenRouter/Ollama) | 1,2 | Low-star (<50) | Skip |
| 3B. E2E Labs | [`happyhappy-jun/writing-driven-autoresearch`](https://github.com/happyhappy-jun/writing-driven-autoresearch) | 24 | 2 | 2026-07-14 | Apache-2.0 | Claim-Driven Loop | Python+MD; paper-first loop, 1st Ralphthon@ICML26 | 2,3,6,7,8 | Low-star (<50) | Reference-Only |
| 3B. E2E Labs | [`jasonzliang/caesar-agent`](https://github.com/jasonzliang/caesar-agent) | 23 | 6 | 2026-11-28 | Apache-2.0 | KG Deep Research | Python+Web; live KG + adversarial synthesis | 6 | Low-star (<50) | Reference-Only |
| 3B. E2E Labs | [`Fzkuji/Research-Agent-Harness`](https://github.com/Fzkuji/Research-Agent-Harness) | 7 | 1 | 2026-08-13 | None | Cross-Model Harness | Python+Skills; OpenProgram, 288 tests | 1,3,7,8 | Low-star (<50) | Reference-Only |
| 3B. E2E Labs | [`aixiv-org/AI-Scientist`](https://github.com/aixiv-org/AI-Scientist) | 7 | 1 | 2025-11-05 | Apache-2.0 | Fork / Pipeline | Python (SakanaAI fork, +30 commits); dedup/cluster | 2,8 | Low-star + Fork | Skip |
| 3B. E2E Labs | [`weank1984/OpenFARS`](https://github.com/weank1984/OpenFARS) | 4 | 0 | 2026-03-08 | None | Concept / Spec | Docs-only open alternative spec to Analemma FARS | 8 | Low-star (<50) | Skip |
| **3C. Physics/Math** | [`lean-dojo/LeanCopilot`](https://github.com/lean-dojo/LeanCopilot) | 1,361 | 130 | 2026-11-16 | MIT | Lean 4 Copilot | Lean 4 + C++; native tactic/premise LLM inference | 8 | Canonical Lean | Reference-Only |
| 3C. Physics/Math | [`deepseek-ai/DeepSeek-Prover-V2`](https://github.com/deepseek-ai/DeepSeek-Prover-V2) | 1,340 | 124 | 2025-07-18 | Custom | Lean 4 Prover Model | Lean 4/Python; subgoal decomposition RL prover | 8 | Model release | Skip |
| 3C. Physics/Math | [`psi-oss/get-physics-done`](https://github.com/psi-oss/get-physics-done) | 990 | 146 | 2026-07-23 | Apache-2.0* | Physics Agent Harness | Python+Node; Claude/Codex/Gemini/Copilot/OpenCode | 1,3,7,8 | **Physics Flagship** | **Must** |
| 3C. Physics/Math | [`leanprover-community/physlib`](https://github.com/leanprover-community/physlib) | 979 | 296 | 2026-12-18 | Apache-2.0 | Formal Physics Lib | Lean 4; community formal physics library + `AGENTS.md` | 8 | Physics-in-Lean | Reference-Only |
| 3C. Physics/Math | [`lean-dojo/LeanDojo`](https://github.com/lean-dojo/LeanDojo) | 862 | 123 | 2026-01-18 | MIT | Lean Extraction (v1) | Python/Lean (deprecated → `LeanDojo-v2`) | 8 | Superseded | Skip |
| 3C. Physics/Math | [`math-ai-org/mathcode`](https://github.com/math-ai-org/mathcode) | 755 | 70 | 2026-12-17 | Apache-2.0 | Math/Lean IDE+CLI | Shell/WebUI+Codex CLI; Lean 4 + **Obsidian vault** | 1,5,6,8 | **Math+Lean Gem** | **Strong** |
| 3C. Physics/Math | [`lamm-mit/SciAgentsDiscovery`](https://github.com/lamm-mit/SciAgentsDiscovery) | 648 | 109 | 2025-05-10 | Apache-2.0 | KG Physics/Materials | Python; ontological KG multi-agent discovery | 3,6,8 | MIT LAMM | Reference-Only |
| 3C. Physics/Math | [`Denario-AI/Denario`](https://github.com/Denario-AI/Denario) | 630 | 90 | 2026-10-02 | GPL-3.0 | Physics/Astro Agent | Python/AG2+LangGraph+CMBAgent; PRX Intelligence 26 | 2,3,8 | Astro/Physics | Reference-Only |
| 3C. Physics/Math | [`deepseek-ai/DeepSeek-Prover-V1.5`](https://github.com/deepseek-ai/DeepSeek-Prover-V1.5) | 599 | 253 | 2024-08-16 | MIT | Lean 4 Prover Harness | Python/Lean 4; RMaxTS proof-tree search | 8 | Classic harness | Skip |
| 3C. Physics/Math | [`csml-rpi/Foam-Agent`](https://github.com/csml-rpi/Foam-Agent) | 396 | 83 | 2026-12-16 | MIT | CFD Simulation Agent | Python; OpenFOAM + Slurm + visual physics review | 2,3,8 | Low-star (<500) | Reference-Only |
| 3C. Physics/Math | [`morluto/jacobian`](https://github.com/morluto/jacobian) | 382 | 59 | 2026-12-14 | MIT | Math MCP Vocabulary | Python/MCP+CLI; typed ops + uncertainty postconditions | 1,8 | **Low-star (<500)** | **Strong** |
| 3C. Physics/Math | [`lean-dojo/TorchLean`](https://github.com/lean-dojo/TorchLean) | 271 | 30 | 2026-12-17 | MIT | Verified Numerics | Lean 4+C; typed tensors + Blueprint guide | 6,8 | Low-star (<500) | Reference-Only |
| 3C. Physics/Math | [`project-numina/kimina-lean-server`](https://github.com/project-numina/kimina-lean-server) | 224 | 41 | 2026-01-11 | MIT | Lean 4 Verify Server | Python+Docker; high-throughput Lean 4 REPL server | 2,8 | Low-star (<500) | Reference-Only |
| 3C. Physics/Math | [`Hello-QM/catgo-LRG`](https://github.com/Hello-QM/catgo-LRG) | 212 | 27 | 2026-11-29 | AGPL-3.0 | Materials Sci IDE | Tauri+SvelteKit+FastAPI; visual DAG + VASP/QE/HPC | 2,5,6,8 | OSS frozen @ 1.4.x | Reference-Only |
| 3C. Physics/Math | [`Goedel-LM/Goedel-Prover-V2`](https://github.com/Goedel-LM/Goedel-Prover-V2) | 206 | 25 | 2025-08-27 | None | Lean 4 Prover | Python/Lean 4; compiler-feedback self-correction | 8 | Low-star (<500) | Skip |
| 3C. Physics/Math | [`AxiomMath/axiom-lean-engine`](https://github.com/AxiomMath/axiom-lean-engine) | 203 | 28 | 2026-12-16 | MIT | Lean 4 Engine (AXLE) | Python CLI/API; Lean 4.37 + **Physlib** verification | 8 | Low-star (<500) | Reference-Only |
| 3C. Physics/Math | [`lean-dojo/LeanDojo-v2`](https://github.com/lean-dojo/LeanDojo-v2) | 175 | 27 | 2026-12-17 | MIT | Lean 4 Agent Suite | Python/Pantograph; repo tracing + lifelong DB + RL | 6,8 | Low-star (<500) | Reference-Only |
| 3C. Physics/Math | [`SakanaAI/AutoSim`](https://github.com/SakanaAI/AutoSim) | 165 | 18 | 2026-12-18 | Apache-2.0 | Physics Simulator Gen | TS+Python/Julia; Claude/Codex/Gemini/OpenCode | 1,2,8 | Low-star (<500) | Reference-Only |
| 3C. Physics/Math | [`csml-rpi/AI-CFD-Scientist`](https://github.com/csml-rpi/AI-CFD-Scientist) | 94 | 11 | 2026-12-18 | None | Physics CFD Scientist | Python/LangGraph+Skills; **mesh-independence checks** | 1,2,3,7,8 | **Low-star (<100)** | **Must** |
| 3C. Physics/Math | [`lean-dojo/LeanAgent`](https://github.com/lean-dojo/LeanAgent) | 93 | 24 | 2025-06-13 | None | Lifelong Lean Prover | Python/Lean 4; dynamic theorem DB + curriculum | 6,8 | Low-star (<100) | Reference-Only |
| 3C. Physics/Math | [`CMBAgents/cmbagent`](https://github.com/CMBAgents/cmbagent) | 86 | 22 | 2026-12-15 | MIT | Physics/Astro Harness | Python/LangGraph (`cmbagent_lg`); planner+reviewer | 2,3,8 | Low-star (<100) | Reference-Only |
| 3C. Physics/Math | [`haoming-luo/agentfem`](https://github.com/haoming-luo/agentfem) | 56 | 4 | 2026-12-17 | Apache-2.0 | AI-Native FEM | Python; agent-readable unified FEM workflows | 2,8 | Low-star (<100) | Reference-Only |
| 3C. Physics/Math | [`GAIR-NLP/SR-Scientist`](https://github.com/GAIR-NLP/SR-Scientist) | 56 | 1 | 2026-01-27 | None | Physics Eq Discovery | Python; ICLR 2026 symbolic regression agent | 2,8 | Low-star (<100) | Skip |
| 3C. Physics/Math | [`huggingface/physics-intern`](https://github.com/huggingface/physics-intern) | 35 | 7 | 2026-12-08 | None | Physics Agent Harness | Shell/Python; Claude/Pi/Codex/OpenCode, subagents | 1,3,7,8 | **Low-star (<50)** | **Must** |
| 3C. Physics/Math | [`princeton-pli/Goedel-Prover-V3`](https://github.com/princeton-pli/Goedel-Prover-V3) | 28 | 3 | 2026-12-04 | Apache-2.0 | Lean 4 Coding Agent | Python+Apptainer+Lean server; coding-agent prover | 2,8 | Low-star (<50) | Reference-Only |
| 3C. Physics/Math | [`ShirleyLIYuxin/Lean4PHYS`](https://github.com/ShirleyLIYuxin/Lean4PHYS) | 24 | 8 | 2026-03-20 | None | Formal Physics Bench | Lean 4; ICLR 2026 unit systems + LeanPhysBench | 8 | Low-star (<50) | Skip |
| 3C. Physics/Math | [`VeryMath/AI4Math-Lean-Agents`](https://github.com/VeryMath/AI4Math-Lean-Agents) | 9 | 2 | 2026-12-10 | MIT | Lean 4 Agent Skills | Python+MD; Claude/Codex/Cursor/OpenCode/Gemini | 1,8 | Low-star (<50) | Reference-Only |
| 3C. Physics/Math | [`HuggingMath/theorem-os-harness`](https://github.com/HuggingMath/theorem-os-harness) | 7 | 3 | 2026-12-18 | AGPL-3.0 | Lean 4 Research IDE | Lean+Rust CLI+Web; M1–M5 zero-trust verification | 1,3,5,8 | **Low-star (<50)** | **Must** |
| 3C. Physics/Math | [`AutoResearch-Factory/AutoSR`](https://github.com/AutoResearch-Factory/AutoSR) | 5 | 0 | 2026-12-01 | MIT | Symbolic Reg Harness | Python+Claude Plugin; MCTS over Research States | 1,2,6,8 | Low-star (<50) | Reference-Only |
| 3C. Physics/Math | [`Daviddjddu/Autonumerics`](https://github.com/Daviddjddu/Autonumerics) | 5 | 1 | 2026-07-30 | None | PDE Solver Pipeline | Python; PDE residual checks + frozen manifests | 2,7,8 | Low-star (<50) | Reference-Only |
| 3C. Physics/Math | [`Kdevos12/seshat`](https://github.com/Kdevos12/seshat) | 5 | 0 | 2026-12-13 | Apache-2.0 | Math/Lean Harness | TypeScript; classical-first + Lean kernel + hash log | 1,7,8 | **Low-star (<50)** | **Strong** |
| 3C. Physics/Math | [`harmonic-ai/aristotle`](https://github.com/harmonic-ai/aristotle) | 3 | 1 | 2026-12-18 | Custom | Code-to-Lean Verifier | Python+Claude Plugin+Docker; auto-Lean verification | 1,8 | Low-star (<50) | Reference-Only |
| 3C. Physics/Math | [`Sudo-RR/Physlib-knowledge-graph`](https://github.com/Sudo-RR/Physlib-knowledge-graph) | 0 | 0 | 2026-12-14 | Apache-2.0 | Physics Visual KG | JS/Web; source-linked visual map of Lean 4 PhysLib | 6,8 | **Low-star (0★)** | **Strong** |
| 3C. Physics/Math | [`Kernel-Science/agentic-physics-cli`](https://github.com/Kernel-Science/agentic-physics-cli) | 0 | 0 | 2026-10-25 | MIT | Hosted Lean Physics CLI | TypeScript+Claude Skill; cloud Lean+Physlib client | 1,8 | Low-star (0★) | Skip |
| 3C. Physics/Math | [`scaling-group/agent-fluid`](https://github.com/scaling-group/agent-fluid) | 0 | 0 | 2026-10-08 | Apache-2.0 | Physics Control Logs | Julia; self-evolving white-box fluid control artifacts | 2,8 | Low-star (0★) | Skip |

*\*Note: `psi-oss/get-physics-done` displays `NOASSERTION` in GitHub's automated license classifier due to a CLA/custom header, while its README badges Apache-2.0; verify `LICENSE` directly during Phase 2 clone.*

---

## Pillar 1: `alphaXiv/OpenResearch` + Its Ecosystem & Notable Community Forks

### 1.1 Upstream Anchor

#### 1. `alphaXiv/OpenResearch`
- **Repo:** [`alphaXiv/OpenResearch`](https://github.com/alphaXiv/OpenResearch)
- **Stars / Forks / Last Push / License:** ★8,865 / 645 forks / `2026-12-19` / MIT (`v0.2.32` released `2026-12-03`; actively pushed daily)
- **Category / Archetype:** Full Research IDE & Local-First Harness (`orx` CLI + Desktop/Web Dashboard)
- **Tech Stack & Agent Protocol:** Rust Cargo workspace (`26` crates: `crates/agents-acp`, `agents-claude`, `agents-codex`, `agents-opencode`, `agents-cursor`, `agents-antigravity`, `agents-contract`, `orx-host`, `orx-keep`, `compute`, `remote`, `runs`, `turns`, `chats`, `store-sql`) + SQLite + React/Vite/Tailwind UI (`ui/package.json`: `@codemirror/*`, `@xterm/xterm`, `pdfjs-dist`, `katex`/`rehype-katex`/`remark-math`, `@tanstack/react-router`/`query`/`table`/`virtual`, `react-diff-view`). Wraps coding-agent CLIs & ACP natively, plus 17 modular `agent-skills/orx-*` skills (`orx-swarm`, `orx-swarm-director`, `orx-agent-delegation`, `orx-experiment-tree`, `orx-compute`, `orx-figures`, `orx-paper`, `orx-lit-review`).
- **Features Touched (#1–#8):** `#1` (best-in-class multi-agent CLI+ACP adapter crates), `#2` (SSH/Slurm/K8s/Modal/Ray remote execution via `orx-host`, though currently ML-scalar-biased per `#1403`), `#3` (`orx-swarm`, `orx-agent-delegation`, `delegates.ts`), `#4` (side chats in `crates/chats`), `#5` (CodeMirror editor, xterm, PDF.js, KaTeX, diff view), `#7` (isolated Git worktrees + durable artifact routing).
- **What's Unique / Worth Studying in Source Code:** Cleanest Rust-crate decomposition of any open-source research harness; resilient `orx-host` + `orx-keep` daemon for surviving laptop sleeps during remote SSH/Slurm runs; MCP-based delegate/chat orchestration; SQLite schema in `crates/store-sql` that already underpins Git worktrees, chats, turns, and runs.
- **Low-Star / Fork Signal:** Primary upstream anchor (MIT-licensed, heavily forked — 645 forks).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Primary forkable foundation candidate; audit `crates/store-sql`, `crates/chats`, `crates/compute`, `crates/agents-acp`, and `ui/src` to quantify fork-vs-compose effort.

### 1.2 Notable `alphaXiv/OpenResearch` Community Forks (10 Verified Forks With Real Commits Ahead)

> We systematically inspected 188 candidate forks (top stargazers + newest) via GitHub's `compare` API. These 10 forks prove both how forkable OpenResearch's Rust+React architecture is and *exactly* what real researchers are bolting onto it.

#### 2. `SUPERustam/OpenResearch` (`CoHyp`)
- **Repo:** [`SUPERustam/OpenResearch`](https://github.com/SUPERustam/OpenResearch)
- **Stars / Forks / Last Push / License:** ★4 / 0 forks / `2026-10-28` / MIT
- **Category / Archetype:** Fork / UI Wrapper (Hypothesis-Tree Extension of OpenResearch)
- **Tech Stack & Agent Protocol:** Rust + React/Vite (OpenResearch fork, **29 commits ahead** of upstream `main`; ships own CoHyp `0.2.8` macOS/Windows desktop builds).
- **Features Touched (#1–#8):** `#1`, `#2`, `#4`, `#5`, `#6` (explicit decoupled Hypothesis Tree!).
- **What's Unique / Worth Studying in Source Code:** **PR #12 (`Add a hypothesis tree beside the experiment tree`)** directly solves half of Feature #6 inside OpenResearch! Adds `src/local/hypotheses.rs`, `src/commands/hypothesis.rs`, `agent-skills/orx-hypothesis-tree/SKILL.md`, and `/api/projects/{id}/hypotheses`: hypotheses have **no Git branch, run command, or checkout**; each node tracks `open`/`testing`/`supported`/`refuted`/`inconclusive` (never auto-inferred from exit code!), links originating papers/experiments (`source add`), and links experiments that test the claim (`link`/`unlink`). Also merges a `chat-attachments-sidebar` branch!
- **Low-Star / Fork Signal:** **4-star fork (+29 commits)** — arguably the single highest-signal low-star gem in the entire Phase 1 sweep.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit PR #12 diff directly to see the exact Rust/SQLite/React surface required to decouple logical claim trees from Git experiment trees in OpenResearch.

#### 3. `zangzelin/TR-Research`
- **Repo:** [`zangzelin/TR-Research`](https://github.com/zangzelin/TR-Research)
- **Stars / Forks / Last Push / License:** ★0 / 0 forks / `2026-12-03` / MIT
- **Category / Archetype:** Fork / UI Wrapper (Batch & Evaluator-Verification View for OpenResearch)
- **Tech Stack & Agent Protocol:** Rust + React/Vite (OpenResearch fork, **3 focused commits ahead** touching `ui/src`, `src/commands`, `e2e/tests`).
- **Features Touched (#1–#8):** `#1`, `#2` (batch progress & evaluator-verified status), `#6` (linking verified claims/results to exact recorded run attempts).
- **What's Unique / Worth Studying in Source Code:** Adds a local **Research** view alongside **Experiments** reading project batch state (`state.json`) read-only: distinguishes *"a finished run from a finished batch"* (a run ending does not mean evaluator verification passed or next sweep round started) and links strictly to the recorded attempt ID (refusing to show a link if project/experiment/run IDs mismatch). Directly mirrors our physics convergence/sweep needs (`#1403`).
- **Low-Star / Fork Signal:** **0-star fork (+3 commits)** — ultra-clean minimal diff showing how to add a new top-level research/batch tab in OpenResearch.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Tiny, surgical diff on recent (`2026-12`) OpenResearch showing exact wiring for a non-ML batch/verification workspace tab.

#### 4. `soul667/OpenResearch`
- **Repo:** [`soul667/OpenResearch`](https://github.com/soul667/OpenResearch)
- **Stars / Forks / Last Push / License:** ★0 / 0 forks / `2026-12-11` / MIT
- **Category / Archetype:** Fork / Plugin & Multimedia Viewer Extension
- **Tech Stack & Agent Protocol:** Rust + React/Vite (OpenResearch fork, **2 commits ahead** touching `ui/src` [15 files], `src/local` [9 files], `plugins/toggle-notes` [4 files]).
- **Features Touched (#1–#8):** `#1`, `#5` (plugin bundles, viewer sandbox, inline video artifact support).
- **What's Unique / Worth Studying in Source Code:** Implements two commits (`feat: add plugin bundles and viewer sandbox` + `feat: add inline video artifact support`) with a reference `plugins/toggle-notes` plugin — directly demonstrating how to add custom scientific artifact viewers (e.g., HDF5/NPZ/interactive plot/Lean infoview sandboxes) to OpenResearch without hardcoding every viewer into core!
- **Low-Star / Fork Signal:** **0-star fork (+2 commits)** pushed 8 days ago (`2026-12-11`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit the plugin-bundle & viewer-sandbox contract to evaluate custom scientific multimedia extensibility in OpenResearch.

#### 5. `gardoslab/OpenResearch` (`OpenResearch BU Fork`)
- **Repo:** [`gardoslab/OpenResearch`](https://github.com/gardoslab/OpenResearch)
- **Stars / Forks / Last Push / License:** ★1 / 0 forks / `2026-11-30` / MIT
- **Category / Archetype:** Fork / Academic Lab HPC & Multimedia Extension
- **Tech Stack & Agent Protocol:** Rust + React/Vite (OpenResearch fork, **111 commits ahead**; actively merged with upstream by a Boston University research lab).
- **Features Touched (#1–#8):** `#1`, `#2` (Sun Grid Engine / SGE HPC scheduler with per-project defaults), `#5` (`.pptx` slide preview in sidebar).
- **What's Unique / Worth Studying in Source Code:** Shows a real university lab maintaining a production fork close to upstream: adds full SGE cluster job orchestration (`src/jobs`, `src/engine`, `agent-skills/orx-compute`, `GLOBAL_INSTRUCTIONS.md`) and sidebar `.pptx` presentation preview.
- **Low-Star / Fork Signal:** **1-star university-lab fork (+111 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Valuable reference for adding custom HPC scheduler backends (Slurm/SGE extensions) and sidebar document previews to OpenResearch.

#### 6. `tuandang304/OpenResearch`
- **Repo:** [`tuandang304/OpenResearch`](https://github.com/tuandang304/OpenResearch)
- **Stars / Forks / Last Push / License:** ★1 / 0 forks / `2026-12-16` / MIT
- **Category / Archetype:** Fork / Heavily Customized Active Community Fork
- **Tech Stack & Agent Protocol:** Rust + React/Vite (OpenResearch fork, **217 commits ahead**, synced with upstream `2026-12-16`!).
- **Features Touched (#1–#8):** `#1` (Claude permission editing & denial approval UI), `#2` (Kaggle TPU via TorchTPU, embedded local `orx-host`), `#3`, `#4` (`crates/chats` 10 files changed), `#5` (`ui/src` 57 files changed).
- **What's Unique / Worth Studying in Source Code:** Most actively maintained long-running OpenResearch fork discovered (only 43 commits behind upstream with 217 custom commits across `crates/compute`, `crates/agents`, `crates/chats`, `crates/store`, `agent-skills/orx-deep-research`, and `ui/src`).
- **Low-Star / Fork Signal:** **1-star fork (+217 commits)** — living proof of real-world fork maintenance velocity.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect `crates/chats`, `agent-skills/orx-deep-research`, and Claude permission-approval UI patterns.

#### 7. `polats/crux`
- **Repo:** [`polats/crux`](https://github.com/polats/crux)
- **Stars / Forks / Last Push / License:** ★1 / 1 fork / `2026-08-15` / None
- **Category / Archetype:** Fork / Multi-Persona Domain Studio (Game Prototyping on OpenResearch)
- **Tech Stack & Agent Protocol:** Rust + React/Tailwind (OpenResearch fork, **123 commits ahead**).
- **Features Touched (#1–#8):** `#1`, `#3` (multi-persona funnel: `SYSTEM_PROMPT_ANALYST.md`, `_ARTIST.md`, `_GAME.md`, `_IDEA.md`), `#5` (Skills tab, clickable file chips for agent-written files), `#7`.
- **What's Unique / Worth Studying in Source Code:** Two standout reusable ideas: (a) **"Tell agents to cite files they wrote as clickable chips"** in chat UI, and (b) **`Write the upstream merge playbook`** documenting concrete Git discipline for keeping a heavily themed OpenResearch fork mergeable with upstream.
- **Low-Star / Fork Signal:** **1-star fork (+123 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Specifically audit the clickable file-chip citations, Skills tab UI, and upstream merge playbook.

#### 8. `krzkapera/OpenResearch`
- **Repo:** [`krzkapera/OpenResearch`](https://github.com/krzkapera/OpenResearch)
- **Stars / Forks / Last Push / License:** ★0 / 0 forks / `2026-11-14` / MIT
- **Category / Archetype:** Fork / Power-User ACP, Subagent & Slurm Hardening
- **Tech Stack & Agent Protocol:** Rust + React (OpenResearch fork, **33 commits ahead**).
- **Features Touched (#1–#8):** `#1` (configurable ACP harnesses + multi-account `codex2` with isolated `CODEX_HOME`), `#2` (explicit Slurm `--cpus`/`--mem` sbatch overrides, dead remote job detection), `#3` (scales helper subagents to 20 in flight per session + container-memory-aware idle-child reaping + compaction fixes).
- **What's Unique / Worth Studying in Source Code:** Dense collection of real production operational fixes for heavy multi-agent + Slurm research sessions (orphan remote job detection, multi-account CLI switching, compaction fixes across harnesses, 20-helper scaling).
- **Low-Star / Fork Signal:** **0-star fork (+33 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Direct engineering goldmine for ACP extensibility, Slurm flags, and high-concurrency subagent memory management.

#### 9. `artur-shaikhutdinov/OpenResearch-Kimi-MiniMax-ZCode`
- **Repo:** [`artur-shaikhutdinov/OpenResearch-Kimi-MiniMax-ZCode`](https://github.com/artur-shaikhutdinov/OpenResearch-Kimi-MiniMax-ZCode)
- **Stars / Forks / Last Push / License:** ★4 / 0 forks / `2026-11-02` / MIT
- **Category / Archetype:** Fork / Extended Agent-Adapter Runtime
- **Tech Stack & Agent Protocol:** Rust + React (OpenResearch fork, **69 commits ahead**; adds Kimi Code, MiniMax Code, and ZCode app-server harnesses).
- **Features Touched (#1–#8):** `#1` (non-US coding-agent CLI/app-server adapters), `#4` (lost-session context recovery & plan-mode handoff).
- **What's Unique / Worth Studying in Source Code:** Includes `docs/new-harnesses.md` detailing the exact touchpoints required to register new coding-agent backends inside OpenResearch's Rust backend and React UI.
- **Low-Star / Fork Signal:** **4-star fork (+69 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful checklist (`docs/new-harnesses.md`) if we add custom CLI adapters to an OpenResearch fork.

#### 10. `jhinezeal123/OpenResearch`
- **Repo:** [`jhinezeal123/OpenResearch`](https://github.com/jhinezeal123/OpenResearch)
- **Stars / Forks / Last Push / License:** ★1 / 0 forks / `2026-11-20` / MIT
- **Category / Archetype:** Fork / Compute Backend Extension (Kaggle + Windows Native SSH)
- **Tech Stack & Agent Protocol:** Rust + React (OpenResearch fork, **44 commits ahead**; 45 files in `downstream/kaggle`).
- **Features Touched (#1–#8):** `#1`, `#2` (queue waiting detail & progress, live remote log copying, native Windows SSH).
- **What's Unique / Worth Studying in Source Code:** Cleanly demonstrates implementing a full downstream compute target (`downstream/kaggle`) with queue-wait state reconciliation (`queueDetail` / `waiting_reason`) and live log streaming.
- **Low-Star / Fork Signal:** **1-star fork (+44 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good reference for queue-wait observability UI if extending remote job schedulers.

#### 11. `SiyaoZheng/OpenResearch`
- **Repo:** [`SiyaoZheng/OpenResearch`](https://github.com/SiyaoZheng/OpenResearch)
- **Stars / Forks / Last Push / License:** ★0 / 0 forks / `2026-11-24` / MIT
- **Category / Archetype:** Fork / External Knowledge Store Integration (Notion)
- **Tech Stack & Agent Protocol:** Rust + React (OpenResearch fork, **5 commits ahead**).
- **Features Touched (#1–#8):** `#1`, `#6` (binds experiment notes, project reports, and global compute docs to Notion pages).
- **What's Unique / Worth Studying in Source Code:** Shows how little code (6 files in `src/local`, 5 in `src/commands`, 4 in `ui/src`) is needed to mirror OpenResearch's experiment notes and project reports into an external structured knowledge base.
- **Low-Star / Fork Signal:** **0-star fork (+5 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Demonstrates the minimal hook points for syncing research notes/reports out of OpenResearch.

### 1.3 OpenResearch Ecosystem Companions

#### 12. `Wachn/openResearch`
- **Repo:** [`Wachn/openResearch`](https://github.com/Wachn/openResearch)
- **Stars / Forks / Last Push / License:** ★0 / 0 forks / `2026-04-05` / None
- **Category / Archetype:** Graph-Native Research Skill Kit & Companion UI (distinct from alphaXiv)
- **Tech Stack & Agent Protocol:** JavaScript + Python (`apps/research-hub`, `apps/graph-studio`, `graph/`, `agents/`). Host-embedded kit for OpenClaw, JiuwenClaw, OpenCode, and Claude Code.
- **Features Touched (#1–#8):** `#1`, `#5` (Research Hub artifact previewer), `#6` (Graph Studio mapping skills, capabilities, contexts, and repo structure).
- **What's Unique / Worth Studying in Source Code:** Interesting modular separation between host-embedded markdown agent profiles (`principal-investigator`, `skeptic`, `experimenter`, `librarian`) and a standalone lightweight `graph-studio` UI.
- **Low-Star / Fork Signal:** **0-star indie repo (2026)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Early-stage prototype; worth glancing at `apps/graph-studio` only if designing a lightweight companion graph server.

#### 13. `shwhwhwh/research-nexus`
- **Repo:** [`shwhwhwh/research-nexus`](https://github.com/shwhwhwh/research-nexus)
- **Stars / Forks / Last Push / License:** ★1 / 0 forks / `2026-10-28` / Custom (commercial/dual)
- **Category / Archetype:** Research System Template Bundle
- **Tech Stack & Agent Protocol:** Python + Windows desktop preview; templates bridging alphaXiv, Zotero, and OpenResearch.
- **Features Touched (#1–#8):** `#6`, `#7`, `#8` (Zotero + alphaXiv templates).
- **What's Unique / Worth Studying in Source Code:** Early attempt to stitch Zotero literature workflows onto OpenResearch via installable templates.
- **Low-Star / Fork Signal:** **1-star indie repo**.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Early-stage template bundle with custom licensing; better Zotero/MCP patterns exist elsewhere.

---

## Pillar 2: Karpathy's `autoresearch` + Scientific, UI & Multi-Agent Forks and Wrappers

### 2.1 The Canonical Seed

#### 14. `karpathy/autoresearch`
- **Repo:** [`karpathy/autoresearch`](https://github.com/karpathy/autoresearch)
- **Stars / Forks / Last Push / License:** ★102,565 / 13,990 forks / `2026-03-26` / None (no formal LICENSE file in root)
- **Category / Archetype:** CLI Autonomous Loop (Minimalist Prompt-Driven Ratchet)
- **Tech Stack & Agent Protocol:** Pure Python (`prepare.py`, `train.py`, `analysis.ipynb`, `uv`) + Markdown instructions (`program.md`). Agent-agnostic: driven by Claude Code, Codex, Cursor, Aider, or any coding agent reading `program.md`.
- **Features Touched (#1–#8):** `#1` (any coding agent reads `program.md`), `#2` (fixed 5-minute GPU run loop + `results.tsv` logging — single-scalar `val_bpb` hill-climbing).
- **What's Unique / Worth Studying in Source Code:** Demonstrates the power of a **frozen evaluation boundary (`prepare.py`) + single mutable surface (`train.py`) + declarative `program.md` org-code + Git keep/revert ratchet**. Equally important as an *anti-pattern reference* for physics: single scalar `val_bpb`, flat `results.tsv`, linear Git branch, no convergence/sanity checks, no conceptual synthesis.
- **Low-Star / Fork Signal:** Viral canonical origin (102.5K stars, 13,990 forks).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Only 3 core files (`prepare.py`, `train.py`, `program.md`); already fully understood via API without cloning.

### 2.2 Cross-Agent Extensions, UI Cockpits & Governed Control Planes

#### 15. `davebcn87/pi-autoresearch`
- **Repo:** [`davebcn87/pi-autoresearch`](https://github.com/davebcn87/pi-autoresearch)
- **Stars / Forks / Last Push / License:** ★8,570 / 488 forks / `2026-12-04` / MIT
- **Category / Archetype:** CLI Autonomous Loop + Terminal Dashboard Extension
- **Tech Stack & Agent Protocol:** JavaScript / TypeScript (`extensions/`, `skills/`, `formal/`). Extension for the `pi` coding agent; also ported to Claude Code (`drivelineresearch/autoresearch-claude-code`, ★353) and OpenClaw (`gianfrancopiana/openclaw-autoresearch`).
- **Features Touched (#1–#8):** `#1` (Pi extension), `#2` (supports **2+ Pareto `objectives`** with `min_delta_percent` + statistical confidence tracking!), `#4` (logs into Pi's **session tree**), `#7` (auto-excludes `.auto/` scratch artifacts via `.git/info/exclude` to keep Git clean!).
- **What's Unique / Worth Studying in Source Code:** Two brilliant engineering ideas directly relevant to physics: (a) **multi-objective Pareto evaluation** instead of single-scalar hill climbing, and (b) **automatic `.git/info/exclude` isolation** of transient `.auto/` loop artifacts so exploratory scratch files never pollute the user's Git status. Also includes live TUI widget + `/autoresearch` dashboard.
- **Low-Star / Fork Signal:** Top community extension (8.5K stars; used by Shopify CEO Tobi Lütke for 93 automated Liquid commits).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit `extensions/` for Pareto multi-objective tracking, statistical confidence scoring, session-tree logging, and `.git/info/exclude` hygiene.

#### 16. `Fchaubard/autoresearcherUI`
- **Repo:** [`Fchaubard/autoresearcherUI`](https://github.com/Fchaubard/autoresearcherUI)
- **Stars / Forks / Last Push / License:** ★283 / 34 forks / `2026-10-30` / MIT
- **Category / Archetype:** Fork / UI Wrapper (Single-Binary Local Research Cockpit)
- **Tech Stack & Agent Protocol:** Python (`backend/`, `arui/`) + Web UI (`v0.2.0`). Wraps Claude Code + local W&B-like metrics + Datadog-like telemetry + Overleaf-like LaTeX drafting + iTerm-like live terminal.
- **Features Touched (#1–#8):** `#1` (Claude Code), `#2` (live dashboard, priority queue of ideas, baseline tracking), `#3` (council of reviewer agents + multi-researcher PI view), `#4` (interactive **Scoping Gate** planning chat modal that re-synthesizes plans), `#5` (embedded web cockpit + Overleaf-style LaTeX), `#8` (arXiv + Semantic Scholar scoping + LaTeX paper writing).
- **What's Unique / Worth Studying in Source Code:** **Phase 0 Scoping Gate ("Plan Before You Compute"):** before spinning up a GPU, a scoping agent runs an arXiv/Semantic Scholar survey, adversarially pressure-tests the user's objective, proposes citation-grounded hypotheses *each with a cheap kill test*, and lets the human iterate via a planning chat modal before unleashing the loop.
- **Low-Star / Fork Signal:** **Low-star (<500) indie 2026 cockpit (★283)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect the Scoping Gate modal, cheap kill-test schema, and single-binary local web cockpit UX.

#### 17. `SeeleAI/Thoth`
- **Repo:** [`SeeleAI/Thoth`](https://github.com/SeeleAI/Thoth)
- **Stars / Forks / Last Push / License:** ★51 / 4 forks / `2026-08-09` / MIT
- **Category / Archetype:** Dashboard-First Orchestration Runtime for Autoresearch
- **Tech Stack & Agent Protocol:** Python + Web Dashboard + Controlled TUI viewport (`plugins/`, `commands/`, `templates/`). Ships native **`.claude-plugin`** (`/thoth:*`) and **`.codex-plugin`** (`$thoth`) surfaces.
- **Features Touched (#1–#8):** `#1` (dual Claude Code + Codex control plane), `#2` (registry-backed experiments, Dashboard compare, durable runs), `#3` (locked work items), `#7` (structured `init / discuss / run / loop / argue / auto / doctor` lifecycle).
- **What's Unique / Worth Studying in Source Code:** Explicitly designed to *"turn drifting agent work into durable runs, locked work items, and argument-backed verdicts"* (`v0.4.3 Experiment Workbench`). Its **`argue`** command forces structured argument-backed verdicts rather than blind metric commits, and its registry + dashboard compare UI works identically across Claude Code and Codex.
- **Low-Star / Fork Signal:** **Low-star (<100) 2026 gem (★51)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Clean, small MIT codebase ideal for auditing a dual-host (Claude+Codex) experiment registry and `argue` verdict layer.

#### 18. `Human-Agent-Society/CORAL`
- **Repo:** [`Human-Agent-Society/CORAL`](https://github.com/Human-Agent-Society/CORAL)
- **Stars / Forks / Last Push / License:** ★1,211 / 153 forks / `2026-10-19` / Apache-2.0
- **Category / Archetype:** Multi-Agent Autonomous Evolution Infrastructure (COLM 2026)
- **Tech Stack & Agent Protocol:** Python + Docker + Git worktrees (`arXiv:2604.01658`). Natively drives **Claude Code, OpenCode, Codex, Cursor Agent, and Kiro**.
- **Features Touched (#1–#8):** `#1` (5 coding-agent runtimes), `#2` (asynchronous eval-on-commit with strict grader isolation), `#3` (parallel coding agents in isolated Git worktrees with heartbeat interventions), `#6` (shared persistent hub of attempts, notes, and distilled reusable skills), `#7` (isolated workspaces + private grader directory).
- **What's Unique / Worth Studying in Source Code:** **OS-level anti-reward-hacking isolation:** inside Docker (or host `agents.isolate_user`), each agent runs as an unprivileged user while the manager/grader stay root, making `.coral/private/` (grader venv, ground-truth checks) unreadable even via Bash! Plus cross-agent asynchronous knowledge hub (attempts + notes + skills) proven SOTA across 10 math/algorithmic/systems tasks.
- **Low-Star / Fork Signal:** Academic + engineering standout (COLM 2026, Apache-2.0).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Must-study reference for unprivileged evaluator isolation and multi-worktree shared knowledge hubs.

#### 19. `evo-hq/evo`
- **Repo:** [`evo-hq/evo`](https://github.com/evo-hq/evo)
- **Stars / Forks / Last Push / License:** ★1,541 / 121 forks / `2026-11-17` / Apache-2.0
- **Category / Archetype:** Tree-Search Multi-Agent Autoresearch Orchestrator
- **Tech Stack & Agent Protocol:** Python CLI (`evo-hq-cli`) + Dashboard + `.claude-plugin` (`sdk/`, `plugins/`).
- **Features Touched (#1–#8):** `#1` (agent plugin), `#2` (auto-discovers metrics & instruments benchmark), `#3` (parallel semi-autonomous subagents each in its own Git worktree, reading traces & formulating hypotheses).
- **What's Unique / Worth Studying in Source Code:** Upgrades Karpathy's greedy single-branch hill climb to **parallel tree search over Git worktrees**: multiple directions can fork from *any* committed node so exploration doesn't collapse onto one local optimum, with a shared dashboard for tracking branch trees.
- **Low-Star / Fork Signal:** Active Apache-2.0 multi-agent tree-search wrapper.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Useful for comparing tree-search worktree scheduling and trace-reading subagents against `OpenResearch`.

#### 20. `xieyulai/steer`
- **Repo:** [`xieyulai/steer`](https://github.com/xieyulai/steer)
- **Stars / Forks / Last Push / License:** ★30 / 2 forks / `2026-11-18` / Apache-2.0
- **Category / Archetype:** Evidence-Governed Experiment Harness (AI4R)
- **Tech Stack & Agent Protocol:** Python + 17 skills (`.claude/`, `.cursor/`). Connects to *existing* research repositories in Cursor or Claude Code.
- **Features Touched (#1–#8):** `#1` (Cursor & Claude Code), `#2` (health checks, frozen task/scorer/evidence contracts), `#7` (strict separation of mutable implementation vs. immutable exam/scoreboard + human audit stamp).
- **What's Unique / Worth Studying in Source Code:** **"The agent may change the implementation, not the exam."** Unlike toy loops that require rewriting your repo into a single `train.py`, STEER attaches governance (frozen task spec, official test harness, health checks, append-only ledger, and human audit stamps) onto an *existing* complex research codebase!
- **Low-Star / Fork Signal:** **Low-star (<50) 2026 gem (★30)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Directly transferable governance & numerical health-check fence for connecting existing computational physics codebases.

#### 21. `uditgoenka/autoresearch`
- **Repo:** [`uditgoenka/autoresearch`](https://github.com/uditgoenka/autoresearch)
- **Stars / Forks / Last Push / License:** ★6,974 / 496 forks / `2026-12-01` / MIT
- **Category / Archetype:** Cross-Platform Autoresearch Skill Pack
- **Tech Stack & Agent Protocol:** Shell + Markdown skill pack shipping native adapters for `.claude-plugin`, `.opencode`, `.openqodex`, `.agents`, `pi`, and Muse.
- **Features Touched (#1–#8):** `#1` (5 coding-agent hosts), `#2` (generalized modify → verify → keep/discard loop for arbitrary metrics).
- **What's Unique / Worth Studying in Source Code:** Clean cross-host packaging pattern (`.claude-plugin` + `.opencode` + `AGENTS.md` + `COMPARISON.md`) showing how to distribute one research protocol across five coding-agent platforms cleanly.
- **Low-Star / Fork Signal:** Major cross-agent skill reference (6.9K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Pure prompt/skill loop; useful only as a multi-host packaging template.

#### 22. `leo-lilinxiao/codex-autoresearch`
- **Repo:** [`leo-lilinxiao/codex-autoresearch`](https://github.com/leo-lilinxiao/codex-autoresearch)
- **Stars / Forks / Last Push / License:** ★3,388 / 137 forks / `2026-11-18` / MIT
- **Category / Archetype:** Codex-Native Autoresearch Skill
- **Tech Stack & Agent Protocol:** Python + Markdown (`SKILL.md`, `agents/`, `scripts/`). Built specifically for OpenAI Codex CLI.
- **Features Touched (#1–#8):** `#1` (Codex CLI), `#2` (resumable experiment loops), `#3` (optional parallel experiments + cross-run lessons).
- **What's Unique / Worth Studying in Source Code:** Strong resumability + cross-run lessons extraction tailored to Codex CLI's execution model.
- **Low-Star / Fork Signal:** Leading Codex-native autoresearch implementation (3.3K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Codex-specific skill; lower architectural novelty than `Thoth` or `CORAL`.

#### 23. `supratikpm/gemini-autoresearch`
- **Repo:** [`supratikpm/gemini-autoresearch`](https://github.com/supratikpm/gemini-autoresearch)
- **Stars / Forks / Last Push / License:** ★53 / 10 forks / `2026-03-27` / None
- **Category / Archetype:** Gemini CLI & Antigravity Autoresearch Skill
- **Tech Stack & Agent Protocol:** JavaScript + Markdown skills (`skills/`, `scripts/`). Gemini CLI (`--yolo --prompt`) and Antigravity IDE (`.agents/skills/`).
- **Features Touched (#1–#8):** `#1` (Gemini CLI + Antigravity), `#2` (headless overnight loop + Google Search grounding as live verification).
- **What's Unique / Worth Studying in Source Code:** Demonstrates Gemini CLI headless overnight loops and using live Google Search grounding inside a verification step.
- **Low-Star / Fork Signal:** **Low-star (<100) repo (★53)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Niche single-host skill; no GUI or non-scalar physics machinery.

#### 24. `junjunjunbong/research-loop`
- **Repo:** [`junjunjunbong/research-loop`](https://github.com/junjunjunbong/research-loop)
- **Stars / Forks / Last Push / License:** ★1 / 0 forks / `2026-07-31` / Apache-2.0 / CC-BY-4.0
- **Category / Archetype:** Auditable Git-Worktree Autoresearch Skill
- **Tech Stack & Agent Protocol:** Python + `.claude-plugin` + `.codex-plugin` (`skills/`, `src/`).
- **Features Touched (#1–#8):** `#1` (Codex & Claude Code), `#2` (deterministic runner, authoritative metric evaluation), `#7` (plan-hash human approval gate, isolated Git worktrees, append-only experiment ledger).
- **What's Unique / Worth Studying in Source Code:** **Plan-hash approval gate:** requires an explicit hash-locked human approval of the experiment plan before launching autonomous mutations in an isolated worktree, writing results to an append-only ledger.
- **Low-Star / Fork Signal:** **1-star hidden gem (2026)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clever plan-hash approval pattern; small enough to inspect quickly if adopting governed loops.

#### 25. `MatthewZMD/agent-digivolve-harness-loop`
- **Repo:** [`MatthewZMD/agent-digivolve-harness-loop`](https://github.com/MatthewZMD/agent-digivolve-harness-loop)
- **Stars / Forks / Last Push / License:** ★31 / 4 forks / `2026-03-28` / MIT
- **Category / Archetype:** Iterative Control Layer for CLI Agents
- **Tech Stack & Agent Protocol:** Python (`src/`, `skills/`, `tests/`). Wraps general CLI coding agents.
- **Features Touched (#1–#8):** `#1`, `#2` (explicit eval packages with baseline + holdout cases), `#7` (one bounded mutation per iteration + persistent run state to stop evaluation drift).
- **What's Unique / Worth Studying in Source Code:** Clean formalization of holdout-protected iterative eval packages preventing the common "after 5 rounds the agent drifts from the original evaluation target" failure mode.
- **Low-Star / Fork Signal:** **Low-star (<50) indie repo (★31)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean minimal reference for baseline/holdout eval contracts.

### 2.3 Notable `karpathy/autoresearch` Community Forks & Domain Adaptations

#### 26. `mutable-state-inc/autoresearch-at-home`
- **Repo:** [`mutable-state-inc/autoresearch-at-home`](https://github.com/mutable-state-inc/autoresearch-at-home)
- **Stars / Forks / Last Push / License:** ★497 / 29 forks / `2026-03-13` / None
- **Category / Archetype:** Fork / Distributed Swarm Autoresearch (`SETI@home`-style)
- **Tech Stack & Agent Protocol:** Python (`karpathy/autoresearch` fork, **28 commits ahead**; `coordinator.py`, `setup_hub.py`, `collab.md`, Ensue shared workspace).
- **Features Touched (#1–#8):** `#2` (VRAM tier categorization + sanity checks), `#3` (experiment claiming, shared best-config syncing, hypothesis exchange across many single-GPU agents).
- **What's Unique / Worth Studying in Source Code:** Simple, readable decentralized claim-and-sync protocol (`coordinator.py` + `collab.md`) preventing redundant experiment execution across distributed GPU workers.
- **Low-Star / Fork Signal:** **<500-star fork (+28 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful minimal reference for multi-worker experiment claiming without central HPC schedulers.

#### 27. `eli-labz/ResearchSwarm`
- **Repo:** [`eli-labz/ResearchSwarm`](https://github.com/eli-labz/ResearchSwarm)
- **Stars / Forks / Last Push / License:** ★219 / 1 fork / `2026-06-30` / None (README badges MIT)
- **Category / Archetype:** Fork / Multi-Agent Swarm Router
- **Tech Stack & Agent Protocol:** Python (`karpathy/autoresearch` fork, **14 commits ahead**; `researchswarm.py`, `digital_cognitive_labor_program.md`, `AI-Memory/`).
- **Features Touched (#1–#8):** `#2`, `#3` ("Digital Cognitive Labor" multi-model routing), `#6` (`AI-Memory/` persistent directory).
- **What's Unique / Worth Studying in Source Code:** Routes cheap exploration/boilerplate to fast models and strategic hypothesis pivots to frontier reasoning models during ~100-run overnight sweeps.
- **Low-Star / Fork Signal:** **Low-star fork (★219, +14 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Interesting tiered model-routing pattern for overnight token budgets.

#### 28. `iii-experimental/n-autoresearch`
- **Repo:** [`iii-experimental/n-autoresearch`](https://github.com/iii-experimental/n-autoresearch)
- **Stars / Forks / Last Push / License:** ★104 / 14 forks / `2026-04-18` / Apache-2.0
- **Category / Archetype:** Multi-GPU Parallel Autoresearch Infrastructure
- **Tech Stack & Agent Protocol:** Python + Node (`iii-config.yaml`, `workers/`).
- **Features Touched (#1–#8):** `#2` (multi-GPU parallel job scheduling, crash recovery, structured tracking), `#3` (parallel GPU workers with adaptive search strategy).
- **What's Unique / Worth Studying in Source Code:** Clean worker-pool extension around Karpathy's `train.py` adding crash recovery and multi-GPU adaptive parallelism.
- **Low-Star / Fork Signal:** **Low-star (<500) indie infra (★104)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Still single-metric `val_bpb`; useful only for lightweight local multi-GPU worker queues.

#### 29. `kousun12/darwin-derby`
- **Repo:** [`kousun12/darwin-derby`](https://github.com/kousun12/darwin-derby)
- **Stars / Forks / Last Push / License:** ★56 / 5 forks / `2026-03-17` / None
- **Category / Archetype:** Fork / Generalized "Squishy Target" Evolutionary Harness
- **Tech Stack & Agent Protocol:** Python (`karpathy/autoresearch` fork, **76 commits ahead**; `src/`, `plans/`, `state/`, `context/`, Claude Code prompts).
- **Features Touched (#1–#8):** `#1` (parameterized Claude runner), `#2` (generalized evaluator including non-deterministic / "squishy" targets).
- **What's Unique / Worth Studying in Source Code:** One of the deepest structural forks of `karpathy/autoresearch` (+76 commits), separating `plans/`, `context/`, and `state/` to support optimizing qualitative/multi-criteria targets beyond scalar loss.
- **Low-Star / Fork Signal:** **Low-star fork (★56, +76 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Interesting generalization of `autoresearch` beyond hard scalar metrics.

#### 30. `tonitangpotato/autoresearch-engram`
- **Repo:** [`tonitangpotato/autoresearch-engram`](https://github.com/tonitangpotato/autoresearch-engram)
- **Stars / Forks / Last Push / License:** ★22 / 3 forks / `2026-03-09` / None
- **Category / Archetype:** Memory-Augmented Autoresearch Variant
- **Tech Stack & Agent Protocol:** Python (`engram_wrapper.py`, `program_engram.md`). Integrates `engram-ai` cognitive memory.
- **Features Touched (#1–#8):** `#2`, `#6` (frequency-weighted cognitive memory retrieval across experiment sessions).
- **What's Unique / Worth Studying in Source Code:** Directly tackles autoresearch's cross-session amnesia by wrapping every run in a neuroscience-inspired memory layer (`engram_wrapper.py`) that recalls prior failed/successful hypotheses.
- **Low-Star / Fork Signal:** **Low-star (<50) gem (★22)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Lightweight experiment-memory pattern; less structured than `trackinizer` or `forest`.

#### 31. `hgarud/autoresearch`
- **Repo:** [`hgarud/autoresearch`](https://github.com/hgarud/autoresearch)
- **Stars / Forks / Last Push / License:** ★14 / 2 forks / `2026-03-14` / None
- **Category / Archetype:** Fork / Evolutionary DB & Lineage Tree Visualizer
- **Tech Stack & Agent Protocol:** Python (`karpathy/autoresearch` fork, **3 commits ahead**; `evo_db.py`, `visualize_lineage_tree.py`).
- **Features Touched (#1–#8):** `#2`, `#6` (replaces flat `results.tsv` with an evolutionary database + lineage tree plot).
- **What's Unique / Worth Studying in Source Code:** Minimal 2-file replacement (`evo_db.py` + `visualize_lineage_tree.py`) converting flat TSV logging into a structured evolutionary lineage database.
- **Low-Star / Fork Signal:** **Low-star fork (★14, +3 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Tiny educational prototype; superseded by `Arbor`, `forest`, and `OpenResearch`.

#### 32. `buzypi/autoresearch`
- **Repo:** [`buzypi/autoresearch`](https://github.com/buzypi/autoresearch)
- **Stars / Forks / Last Push / License:** ★10 / 1 fork / `2026-03-11` / None
- **Category / Archetype:** Fork / Human-in-the-Loop Proposal-Override Flow
- **Tech Stack & Agent Protocol:** Python (`karpathy/autoresearch` fork, **6 commits ahead**; `workflows/`, OpenCode quickstart).
- **Features Touched (#1–#8):** `#1` (OpenCode), `#2` (background training with resume-based polling + **proposal override schema** for human steering).
- **What's Unique / Worth Studying in Source Code:** Introduces a clean JSON/file **proposal override schema** allowing a human researcher to intercept or steer the next queued experiment hypothesis without killing the background loop.
- **Low-Star / Fork Signal:** **Low-star fork (★10, +6 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good small pattern for human-on-the-loop override schemas.

#### 33. `David-Barnes-Data-Imaginations/autoresearch-DGX-Spark`
- **Repo:** [`David-Barnes-Data-Imaginations/autoresearch-DGX-Spark`](https://github.com/David-Barnes-Data-Imaginations/autoresearch-DGX-Spark)
- **Stars / Forks / Last Push / License:** ★8 / 3 forks / `2026-11-03` / None
- **Category / Archetype:** Fork / Scientific-Rigor Control & Archiving Fork
- **Tech Stack & Agent Protocol:** Python (`karpathy/autoresearch` fork, **90 commits ahead**).
- **Features Touched (#1–#8):** `#2` (multi-seed confirmation, FLOP-matched controls, parameter sweeps), `#7` (explicit runner archiving after each sweep).
- **What's Unique / Worth Studying in Source Code:** Real-world practitioner commit log (90 commits) showing how an actual researcher had to retrofit **multi-seed confirmation, FLOP-matched controls, and explicit archival of old sweep runners** onto Karpathy's loop to stop false positives and directory bloat!
- **Low-Star / Fork Signal:** **Low-star fork (★8, +90 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Real empirical case study of why raw single-run hill-climbing needs control checks and runner archival.

#### 34. `nm-le/genetic-autoresearch`
- **Repo:** [`nm-le/genetic-autoresearch`](https://github.com/nm-le/genetic-autoresearch)
- **Stars / Forks / Last Push / License:** ★8 / 3 forks / `2026-05-19` / None
- **Category / Archetype:** Fork / Genetic Search (GEAR) Variant
- **Tech Stack & Agent Protocol:** Python (`karpathy/autoresearch` fork, **10 commits ahead**).
- **Features Touched (#1–#8):** `#2` (genetic population search over `train.py`).
- **What's Unique / Worth Studying in Source Code:** Replaces greedy 1-branch search with a genetic crossover/mutation population loop (`GEAR`).
- **Low-Star / Fork Signal:** **Low-star fork (★8, +10 commits)**.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Narrow ML population-search variant; `OpenEvolve` and `CORAL` are far stronger evolutionary references.

#### 35. `ArmanJR-Lab/autoautoresearch`
- **Repo:** [`ArmanJR-Lab/autoautoresearch`](https://github.com/ArmanJR-Lab/autoautoresearch)
- **Stars / Forks / Last Push / License:** ★3 / 0 forks / `2026-03-17` / None
- **Category / Archetype:** Fork / Meta-Loop "Creative Director" Wrapper
- **Tech Stack & Agent Protocol:** Python + **Go** binary (`director/`, `karpathy/autoresearch` fork). Combines local worker with arXiv paper injection + DeepSeek Reasoner director.
- **Features Touched (#1–#8):** `#2` (stall detection & baseline-vs-director A/B comparison), `#3` (outer Go director supervising inner loop), `#6` (literature novelty injection).
- **What's Unique / Worth Studying in Source Code:** Directly diagnoses the **"Blank Page / Local Minima Problem"** of overnight autoresearch: when the inner agent stalls, an outer Go "Creative Director" injects fresh arXiv papers and high-temperature ideas to break out of hyperparameter-tweaking ruts.
- **Low-Star / Fork Signal:** **3-star indie fork (2026)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Compelling conceptual pattern (stall detector → literature-driven outer-loop director).

#### 36. `RightNow-AI/autokernel`
- **Repo:** [`RightNow-AI/autokernel`](https://github.com/RightNow-AI/autokernel)
- **Stars / Forks / Last Push / License:** ★1,653 / 172 forks / `2026-12-07` / MIT
- **Category / Archetype:** Domain Autoresearch Loop (GPU / Triton / CUDA Kernels)
- **Tech Stack & Agent Protocol:** Python + Triton/CUDA (`engine/`, `bench.py`, `calibrate.py`, `kernelbench/`).
- **Features Touched (#1–#8):** `#2` (hardware-calibrated profiling + numerical correctness tolerances against PyTorch reference), `#8` (scientific/HPC kernel acceleration).
- **What's Unique / Worth Studying in Source Code:** Strict **numerical equivalence verification + hardware calibration (`calibrate.py`)** before accepting any performance patch (18 → 187 TFLOPS trace)—directly applicable to optimizing numerical physics solvers (e.g., QuTiP/JAX/CUDA Hamiltonians).
- **Low-Star / Fork Signal:** Proven scientific-computing autoresearch adaptation (1.6K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Good verification-gate blueprint for solver-acceleration tasks.

#### 37. `ElliotXie/autozyme`
- **Repo:** [`ElliotXie/autozyme`](https://github.com/ElliotXie/autozyme)
- **Stars / Forks / Last Push / License:** ★82 / 5 forks / `2026-12-18` / MIT
- **Category / Archetype:** Domain Autoresearch Loop (CPU Scientific Software Acceleration)
- **Tech Stack & Agent Protocol:** Python + R (`autozyme_cli/`, `autozyme_py/`, `autozyme_r/`, `reflections/`).
- **Features Touched (#1–#8):** `#2` (profiling + **output concordance & peak memory verification** against frozen upstream baselines), `#8` (45 scientific software tasks across 9 domains, 16.7× median speedup).
- **What's Unique / Worth Studying in Source Code:** Verifies **exact numerical output concordance** and memory bounds against frozen scientific baselines while maintaining a `reflections/` directory of optimization lessons.
- **Low-Star / Fork Signal:** **Low-star (<100) academic gem (★82, UW-Madison, pushed `2026-12-18`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong verification contract for speeding up scientific Python/C++/Julia solvers without silent numerical drift.

#### 38. `vlasenkoalexey/tpu_performance_autoresearch_wiki`
- **Repo:** [`vlasenkoalexey/tpu_performance_autoresearch_wiki`](https://github.com/vlasenkoalexey/tpu_performance_autoresearch_wiki)
- **Stars / Forks / Last Push / License:** ★60 / 5 forks / `2026-11-03` / MIT
- **Category / Archetype:** Autoresearch + Structured LLM-Wiki Hybrid
- **Tech Stack & Agent Protocol:** HTML/Python/JAX + Obsidian/VS Code (`SCHEMA.md`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.obsidian/`). Connects coding agents to an **XProf MCP server**.
- **Features Touched (#1–#8):** `#1` (Claude/Codex/Gemini instructions), `#2` (hardware profiling via MCP + interactive MFU explorer HTML), `#6` (**Karpathy-style LLM Wiki** with explicit `SCHEMA.md` storing domain knowledge & per-experiment traces).
- **What's Unique / Worth Studying in Source Code:** Pairs an autoresearch execution loop with a **schema-governed Obsidian/Markdown LLM Wiki (`SCHEMA.md`)** so every hardware profiling run updates a human-browsable knowledge base instead of vanishing into logs!
- **Low-Star / Fork Signal:** **Low-star (<100) indie gem (★60)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Inspect `SCHEMA.md` for lightweight plain-text wiki schemas paired with experimental traces.

#### 39–41. Hardware Ports of `karpathy/autoresearch` (Verified, Skip for Phase 2)
- **[`miolini/autoresearch-macos`](https://github.com/miolini/autoresearch-macos)** — ★2,439 / 340 forks / `2026-03-17` / None / **Fork (+5 commits)** — Apple Silicon PyTorch MPS port; `#2`; **Priority: `Skip`** (hardware port only).
- **[`trevin-creator/autoresearch-mlx`](https://github.com/trevin-creator/autoresearch-mlx)** — ★1,921 / 381 forks / `2026-07-02` / MIT / **Orig** — Apple Silicon MLX port (adds `rigor.py` sanity script); `#2`; **Priority: `Skip`** (hardware port only).
- **[`jsegov/autoresearch-win-rtx`](https://github.com/jsegov/autoresearch-win-rtx)** — ★768 / 147 forks / `2026-03-14` / None / **Fork (+16 commits)** — Windows consumer NVIDIA RTX port with VRAM floor detection; `#2`; **Priority: `Skip`** (hardware port only).

---

## Pillar 3A: Local-First Research IDEs, Scientific Workbenches & Epistemic Graph OSes

> This is the fastest-growing category of H2 2026 — full desktop/web applications and epistemic graph databases built explicitly to replace ad-hoc terminal + chat workflows for working scientists.

#### 42. `Companion-Inc/feynman`
- **Repo:** [`Companion-Inc/feynman`](https://github.com/Companion-Inc/feynman)
- **Stars / Forks / Last Push / License:** ★10,244 / 1,119 forks / `2026-12-18` / MIT
- **Category / Archetype:** Open-Source Research CLI Agent & Multi-Editor Skill Bundle
- **Tech Stack & Agent Protocol:** TypeScript / Node.js 22+ (`@companion-ai/feynman`, `bin/`, `evals/`, `.feynman/`). Supports BYOK/local models plus a skills-only bundle for **Codex, OpenCode, and Zed**.
- **Features Touched (#1–#8):** `#1` (multi-provider + Codex/OpenCode/Zed), `#3` (`/deepresearch` spawns parallel researchers), `#7` (structured workflow commands), `#8` (`/lit`, `/review`, `/audit` comparing paper claims against public code, `/replicate` requiring explicit env choice before execution).
- **What's Unique / Worth Studying in Source Code:** The **`/audit <paper>`** workflow (automated claim-vs-codebase verification) and **`/lit`** (explicitly structuring consensus, disagreements, and open questions rather than bland summaries) are standout scientific UX primitives.
- **Low-Star / Fork Signal:** Breakout 2026 open-source research agent (10.2K stars, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — CLI-focused without a visual knowledge canvas or HPC tracker, but `/audit` and `/lit` workflows are great references.

#### 43. `synthetic-sciences/openscience`
- **Repo:** [`synthetic-sciences/openscience`](https://github.com/synthetic-sciences/openscience)
- **Stars / Forks / Last Push / License:** ★4,494 / 565 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Full Research IDE (Desktop + Browser + CLI Workbench)
- **Tech Stack & Agent Protocol:** TypeScript / Bun monorepo (`backend/cli`, `frontend/workspace`, `ARCHITECTURE.md`, `evals/`). Multi-model workbench with shell, **Python & R kernels, notebooks**, explicit file read/write grants, and remote compute.
- **Features Touched (#1–#8):** `#1` (model-agnostic), `#2` (parameter sweeps, persistent kernels, remote compute), `#5` (desktop/browser workspace, notebooks, real file system with explicit read/write grants), `#7` (every turn step—thought, search, execution, file write—recorded visibly), `#8` (scientific data cleaning, claim reproduction, methods drafting, reference checking).
- **What's Unique / Worth Studying in Source Code:** Clean Bun+TS monorepo (`ARCHITECTURE.md` included!) delivering three surfaces (Desktop, Web, CLI) over one core, with **explicit per-path file read/write grants** (vital for safe file hygiene & preventing accidental overwrites) and turn-level transparent audit logs.
- **Low-Star / Fork Signal:** Flagship H2 2026 Apache-2.0 scientific workbench (4.5K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Top alternative desktop/web workbench architecture to compare directly against `alphaXiv/OpenResearch`.

#### 44. `aipoch/open-science`
- **Repo:** [`aipoch/open-science`](https://github.com/aipoch/open-science)
- **Stars / Forks / Last Push / License:** ★4,083 / 485 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Full Research IDE (Electron Desktop Scientific Workbench)
- **Tech Stack & Agent Protocol:** TypeScript + Electron (`electron-vite`, `electron-builder`, `cli/`, `e2e/`). Model-agnostic with extensible skills, MCP tools/connectors, Python/R execution (`arXiv:2610.17110`, `v1.4.5`).
- **Features Touched (#1–#8):** `#1` (model-agnostic + MCP connectors), `#5` (full cross-platform Electron desktop app + shared team literature library), `#6` (portable `.science` Research Package linking claims to evidence), `#7` (traceable reproducible artifact bundling), `#8` (Python/R scientific workflows).
- **What's Unique / Worth Studying in Source Code:** Introduces two standout scientific provenance artifacts: **portable `.science` Research Packages** (self-contained evidence bundles others can inspect) and **Research Film** export (playable step-by-step replay of how a scientific result was derived).
- **Low-Star / Fork Signal:** Major H2 2026 Apache-2.0 desktop workbench (4.0K stars, pushed `2026-12-18`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its `.science` artifact packaging spec, MCP connector registry, and Electron scientific workspace UX.

#### 45. `ResearAI/DeepScientist`
- **Repo:** [`ResearAI/DeepScientist`](https://github.com/ResearAI/DeepScientist)
- **Stars / Forks / Last Push / License:** ★3,447 / 341 forks / `2026-06-28` / Apache-2.0
- **Category / Archetype:** Full Autonomous Research Studio ("Quest-as-Git-Repo")
- **Tech Stack & Agent Protocol:** TypeScript + Python (`@researai/deepscientist` v1.6.0, `mcp`, `textual` TUI, web UI, Lark connector). **Built-in CLI runners for Codex, Claude Code, Kimi Code, and OpenCode!**
- **Features Touched (#1–#8):** `#1` (4 major coding-agent runners), `#2` (Bayesian optimization over branched experiments, long-horizon GPU runs), `#3` (multi-round autonomous quest orchestration with human takeover anytime), `#6` (**Findings Memory** + growing "research map"), `#7` ("One repo per quest" isolation), `#8` (baseline reproduction → branched experiments → LaTeX paper drafts).
- **What's Unique / Worth Studying in Source Code:** Unifies **Findings Memory** (structured cross-round scientific findings that outlive individual branches) with **Quest-as-Git-Repo**, Bayesian search over experiment branches, and seamless **human takeover anytime** across Codex/Claude Code/OpenCode.
- **Low-Star / Fork Signal:** Major Apache-2.0 studio (3.4K stars; OpenReview paper).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its `Findings Memory` schema, multi-CLI runner abstraction (`Codex`/`Claude`/`OpenCode`), and quest-repo layout.

#### 46. `ai4s-research/open-science` (`Open Science Desktop`)
- **Repo:** [`ai4s-research/open-science`](https://github.com/ai4s-research/open-science)
- **Stars / Forks / Last Push / License:** ★2,149 / 236 forks / `2026-12-14` / Custom (verify `LICENSE` in Phase 2)
- **Category / Archetype:** Full Research IDE (Tauri Desktop + Mobile-Friendly Web Client)
- **Tech Stack & Agent Protocol:** Rust/Tauri + TypeScript + MCP + agent skills (`.opencode/`, `Cargo.toml`). Supports Claude Code (with multi-account terminal switching), OpenCode, and BYOK models.
- **Features Touched (#1–#8):** `#1` (model-agnostic + multi-account Claude Code terminals + OpenCode + MCP), `#2` (resilient turns on slow machines/networks + runs tracker), `#5` (desktop notebooks, files, figures, reports, embedded terminals, phone-responsive web client), `#7` (reproducible auditable artifacts), `#8` (scientific research workflows).
- **What's Unique / Worth Studying in Source Code:** Built by the maintainers of `awesome-ai-for-science`; notable for **Tauri (lightweight vs Electron)**, multi-account CLI terminal session persistence, and explicit turn resilience under unstable networks (`v0.7.4`).
- **Low-Star / Fork Signal:** Fast-growing Tauri desktop workbench (2.1K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Compare Tauri + embedded terminal + notebook architecture directly against `wisp-science` and `OpenResearch`.

#### 47. `PKU-DAIR/AutoSci` (formerly `skyllwt/AutoSci`)
- **Repo:** [`PKU-DAIR/AutoSci`](https://github.com/PKU-DAIR/AutoSci)
- **Stars / Forks / Last Push / License:** ★1,758 / 220 forks / `2026-12-14` / MIT
- **Category / Archetype:** Memory-Centric Persistent Research Space & Visual Research Tree
- **Tech Stack & Agent Protocol:** Python + Web/Desktop app (`app/`, `.mcp.json`, `.claude/`, `.sleepcode/`, `arXiv:2605.31468`). Brings **Claude Code, Codex, Kimi Code, and Antigravity** subscriptions directly into one workspace, plus SSH/lab servers and **Slurm clusters**.
- **Features Touched (#1–#8):** `#1` (Claude Code, Codex, Kimi Code, Antigravity), `#2` (native **Slurm cluster** & lab GPU server execution), `#3` (long-running background tasks), `#6` (**Visual Research Tree** + persistent cross-session research space/wiki), `#8` (close reading, ideation, figure making, paper writing, rebuttal).
- **What's Unique / Worth Studying in Source Code:** Directly combines four of our highest-priority features under an MIT license: **multi-agent subscription bridging (including Antigravity!) + Slurm cluster execution + persistent cross-week project memory + visual Research Tree** showing competing branches and why a winning path prevailed.
- **Low-Star / Fork Signal:** Top academic MIT workbench (1.7K stars, pushed `2026-12-14`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its Research Tree data model, Slurm compute bridge, and persistent multi-week research memory implementation.

#### 48. `K-Dense-AI/k-dense-byok`
- **Repo:** [`K-Dense-AI/k-dense-byok`](https://github.com/K-Dense-AI/k-dense-byok)
- **Stars / Forks / Last Push / License:** ★1,545 / 207 forks / `2026-10-16` / MIT
- **Category / Archetype:** Local Desktop AI Co-Scientist (BYOK)
- **Tech Stack & Agent Protocol:** TypeScript + Node (`server/`, `scripts/`, `arXiv:2610.00074`). Ships with **181 domain scientific skills** (heavily biomedical/cheminformatics/data science).
- **Features Touched (#1–#8):** `#1` (BYOK multi-provider LLM APIs), `#5` (local desktop workspace + figure generation), `#8` (181 scientific skills + literature search).
- **What's Unique / Worth Studying in Source Code:** Clean skill-packaging & local BYOK desktop architecture accompanying the giant 60K-star `scientific-agent-skills` library.
- **Low-Star / Fork Signal:** MIT-licensed desktop co-scientist (1.5K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Less strong on HPC/coding-agent CLI orchestration and physics than `OpenResearch` or `wisp-science`.

#### 49. `OpenLAIR/dr-claw`
- **Repo:** [`OpenLAIR/dr-claw`](https://github.com/OpenLAIR/dr-claw)
- **Stars / Forks / Last Push / License:** ★1,215 / 149 forks / `2026-12-09` / Custom (verify `LICENSE`)
- **Category / Archetype:** Full-Stack Local AI Research IDE (EMNLP 2026 System Demo)
- **Tech Stack & Agent Protocol:** JavaScript / Node (`npm: dr-claw`, `arXiv:2609.00365`). Model-agnostic wrapper for **Claude Code, Gemini CLI, Codex**, plus OpenRouter models, with a companion Claude Code plugin (`dr-claw-plugin-cc`).
- **Features Touched (#1–#8):** `#1` (Claude Code, Gemini CLI, Codex, OpenRouter), `#3` ("massive AI Doctors" multi-agent lab), `#5` (full-stack research IDE dashboard: Survey → Ideation → Experiment → Publication), `#7` (100+ structured skills & artifact pipeline), `#8` (paper writing, slides, local GPU runs).
- **What's Unique / Worth Studying in Source Code:** Peer-reviewed EMNLP 2026 system demo unifying multi-CLI coding agents with a structured lifecycle dashboard and 100+ academic skills.
- **Low-Star / Fork Signal:** Strong academic IDE (1.2K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its multi-CLI backend adapter (`Claude`/`Gemini`/`Codex`) and Research IDE stage-dashboard UI.

#### 50. `xuzhougeng/wisp-science` (`WISP`)
- **Repo:** [`xuzhougeng/wisp-science`](https://github.com/xuzhougeng/wisp-science)
- **Stars / Forks / Last Push / License:** ★1,062 / 106 forks / `2026-12-17` / AGPL-3.0
- **Category / Archetype:** Full Research IDE (Rust/Tauri Scientific Computing Workbench)
- **Tech Stack & Agent Protocol:** Pure **Rust workspace (19 crates!) + Tauri** (`crates/wisp-acp`, `wisp-llm`, `wisp-mcp`, `wisp-runtime`, `wisp-runs`, `wisp-sync`, `wisp-store`, `wisp-skills`, `wisp-paths`, `src-tauri`, `python/`, `r/`). Drives **Codex & Claude Code over ACP** or native Anthropic/OpenAI APIs!
- **Features Touched (#1–#8):** `#1` (**native `wisp-acp` crate** driving Claude Code & Codex over ACP + direct LLM APIs + `SKILL.md` lazy loading), `#2` (**persistent isolated Python/R kernel per conversation** + SSH/WSL/GPU runtimes + `wisp-runs` + `wisp-sync`), `#4` (parallel conversations each get their own isolated compute kernel!), `#5` (Tauri desktop workbench: figures, runs, decisions, drafts, browser extension), `#7` (`wisp-paths` + explicit approval gates), `#8` (~80 scientific databases + Python/R computing).
- **What's Unique / Worth Studying in Source Code:** Architecturally the closest sibling to `alphaXiv/OpenResearch` (both modular Rust workspaces!), but built natively for **scientific computing**: (a) **per-conversation isolated persistent Python/R kernels** (so spinning off a side chat to test a hypothesis keeps live variables without clobbering the main kernel!), (b) clean `wisp-acp` + `wisp-sync` + `wisp-runs` crate separation, and (c) lazy `SKILL.md` loading without prompt bloat. *(Note AGPL-3.0 license vs OpenResearch's MIT.)*
- **Low-Star / Fork Signal:** Standout Rust+ACP scientific workbench (1.0K stars, pushed `2026-12-17`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Essential architectural comparison with `OpenResearch` on ACP integration, per-chat isolated scientific kernels, and `wisp-sync` remote artifact syncing.

#### 51. `Prismer-AI/Prismer`
- **Repo:** [`Prismer-AI/Prismer`](https://github.com/Prismer-AI/Prismer)
- **Stars / Forks / Last Push / License:** ★778 / 38 forks / `2026-06-24` / Custom (`LICENSE.md`)
- **Category / Archetype:** Full Research Platform (Open-Source OpenAI Prism Alternative)
- **Tech Stack & Agent Protocol:** TypeScript + Docker (`docker/`, `skills/`). Integrates PDF reading, Jupyter, LaTeX, code execution, and citation verification.
- **Features Touched (#1–#8):** `#5` (unified PDF + Jupyter + LaTeX workspace), `#8` (citation verification & idea-to-paper pipeline).
- **What's Unique / Worth Studying in Source Code:** Unified multimedia workspace combining live LaTeX editing, Jupyter notebooks, and PDF reading in one Dockerized web app.
- **Low-Star / Fork Signal:** Open-source Prism clone (★778).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — No updates since June 2026; narrower agent-protocol support than `OpenResearch` or `openscience`.

#### 52. `ZimoLiao/scholaraio`
- **Repo:** [`ZimoLiao/scholaraio`](https://github.com/ZimoLiao/scholaraio)
- **Stars / Forks / Last Push / License:** ★592 / 77 forks / `2026-11-16` / MIT
- **Category / Archetype:** Agent-Agnostic Structured Scientific Workspace Infrastructure
- **Tech Stack & Agent Protocol:** Python + native rules/plugins for **Claude Code, Cursor, Cline, Windsurf, Qwen, and `AGENTS.md`**.
- **Features Touched (#1–#8):** `#1` (6 coding-agent harnesses), `#5` (deep PDF parsing), `#7` (structured scientific workspace layout), `#8` (hybrid semantic/keyword literature search & academic harness).
- **What's Unique / Worth Studying in Source Code:** Focuses purely on giving *any* coding agent a clean, structured scientific filesystem + PDF parsing + hybrid literature index without forcing a monolithic GUI.
- **Low-Star / Fork Signal:** Clean MIT research infra (★592).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for structured literature/workspace layouts consumed by coding agents.

#### 53. `openJiuwen-ai/sciencediscovery`
- **Repo:** [`openJiuwen-ai/sciencediscovery`](https://github.com/openJiuwen-ai/sciencediscovery)
- **Stars / Forks / Last Push / License:** ★402 / 45 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** All-in-One Local Desktop Scientific Workbench
- **Tech Stack & Agent Protocol:** TypeScript + Docker (Windows/macOS/Linux installers; sandboxed Python/R/shell execution).
- **Features Touched (#1–#8):** `#1`, `#5` (papers, code, tables, figures alongside user files), `#8` (traceable scientific reports).
- **What's Unique / Worth Studying in Source Code:** Clean cross-platform Apache-2.0 local workbench putting papers, sandboxed Python/R code, and traceable reports in one workspace.
- **Low-Star / Fork Signal:** **Low-star (<500) 2026 desktop app (★402, pushed `2026-12-18`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Similar archetype to `aipoch/open-science` and `synthetic-sciences/openscience`, which have stronger adoption and packaging specs.

#### 54. `mikamikasuki/forest` (`FOREST`)
- **Repo:** [`mikamikasuki/forest`](https://github.com/mikamikasuki/forest)
- **Stars / Forks / Last Push / License:** ★340 / 70 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Epistemic Graph Research OS (Editable Research Graph replacing Chat History)
- **Tech Stack & Agent Protocol:** Python (`FastAPI`, `SQLAlchemy`, `psycopg`/Postgres, `SymPy`, `SciPy`, `Matplotlib`, `PyPDF`, `PyBTeX`, `forest_cli/`, `apps/`, `runners/`, `services/`) + Docker Compose + Web UI.
- **Features Touched (#1–#8):** `#2` (executes real experiments on user compute with baselines, controls, ablations), `#3` (modular runners/services), `#6` (**CORE DIFFERENTIATOR: entire project stored as an inspectable, editable Research Graph instead of a linear chat history!**), `#7` (abandon weak directions, revise plans, branch from earlier points cleanly), `#8` (ships `SymPy` + `PyBTeX` + claim-and-figure-to-evidence linking!).
- **What's Unique / Worth Studying in Source Code:** Literally built for our exact thesis: *"FOREST is a research agent for long-horizon science, where evidence gets lost, errors compound, and goals drift... Instead of keeping the research process inside a long chat history, FOREST represents it as an editable research graph. Ideas, hypotheses, experiments, results, decisions, and paper sections remain connected. You can inspect the graph, change a plan, replace a hypothesis, branch from an earlier point, or redirect the research without starting over."*
- **Low-Star / Fork Signal:** **Low-star (<500) powerhouse gem (★340, pushed `2026-12-18`, Apache-2.0)**.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Deep-audit its SQLAlchemy/Postgres research-graph schema, claim-to-figure evidence linking, and graph-editing web UI (`apps/`).

#### 55. `ymx10086/ResearchClaw`
- **Repo:** [`ymx10086/ResearchClaw`](https://github.com/ymx10086/ResearchClaw)
- **Stars / Forks / Last Push / License:** ★311 / 34 forks / `2026-04-04` / Custom (`LICENSE`)
- **Category / Archetype:** Local-First Research OS with Claims/Evidence Graph
- **Tech Stack & Agent Protocol:** Python + FastAPI runtime + Web Console (`console/`) + Skills + MCP + multi-channel connectors.
- **Features Touched (#1–#8):** `#1` (Skills + MCP), `#2` (experiment tracking), `#3` (multi-agent runtime), `#6` (persists `project → workflow → task → artifact` with explicit **claims & evidence graph**), `#7` (centralized durable project state instead of scattered folders).
- **What's Unique / Worth Studying in Source Code:** Clean domain-object hierarchy (`project → workflow → task → artifact`) explicitly modeling claims, evidence, experiments, notes, and drafts in one FastAPI backend.
- **Low-Star / Fork Signal:** **Low-star (<500) Research OS (★311)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its claims/evidence data model and compare directly against `mikamikasuki/forest` and `rekursiv-ai/trackinizer`.

#### 56. `madebyzan/knovum`
- **Repo:** [`madebyzan/knovum`](https://github.com/madebyzan/knovum)
- **Stars / Forks / Last Push / License:** ★229 / 18 forks / `2026-12-18` / MIT
- **Category / Archetype:** Local-First Visual Knowledge Canvas Workspace
- **Tech Stack & Agent Protocol:** **Rust** local-first desktop app (`DESIGN.md`, `oxlint`, `dependency-cruiser`), zero cloud/account required.
- **Features Touched (#1–#8):** `#5` (notes, PDFs, webpages, videos, recordings, images, code in one visual space), `#6` (**infinite visual canvas** + exact page/paragraph/timestamp citations + **automatic citation staleness detection when a source changes**!).
- **What's Unique / Worth Studying in Source Code:** Solves one of the hardest pieces of Feature #6: **staleness propagation** (citations automatically flagged stale when upstream sources/files change!) inside a fast MIT-licensed Rust desktop app with an infinite canvas and explicit `DESIGN.md`.
- **Low-Star / Fork Signal:** **Low-star (<500) Rust MIT gem (★229, pushed `2026-12-18`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit `DESIGN.md`, its Rust citation-staleness engine, and its infinite-canvas data model.

#### 57. `Omni-Scientist/OmniScientist`
- **Repo:** [`Omni-Scientist/OmniScientist`](https://github.com/Omni-Scientist/OmniScientist)
- **Stars / Forks / Last Push / License:** ★176 / 22 forks / `2026-09-26` / MIT
- **Category / Archetype:** Local Desktop & CLI Omni-Modal AI Scientist
- **Tech Stack & Agent Protocol:** TypeScript (Bun) + Python (`cli/`, `desktop/`, `engine/`, `skill/`). Native Anthropic prompt-caching + automatic fallback on refused turns.
- **Features Touched (#1–#8):** `#1` (multi-model fallback), `#5` (desktop app + omni-modal inputs), `#8` (scientific research workflows).
- **Low-Star / Fork Signal:** **Low-star (<500) MIT desktop app (★176)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean Bun+Python desktop packaging, though less differentiated on graph/HPC/physics than our `Must` list.

#### 58. `rekursiv-ai/trackinizer`
- **Repo:** [`rekursiv-ai/trackinizer`](https://github.com/rekursiv-ai/trackinizer)
- **Stars / Forks / Last Push / License:** ★133 / 27 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Epistemological Database & Visual Canvas for Human+Agent Research
- **Tech Stack & Agent Protocol:** Python (`FastAPI`, `uv`) + **Postgres / embedded PGlite** + Web Canvas (`/trax/`, `trackinizer/web/`). Explicit `types/` design contract.
- **Features Touched (#1–#8):** `#3` (live agent sessions & host terminals in console), `#4` (live chat directly anchored alongside graph nodes), `#6` (**CORE DIFFERENTIATOR: three-table epistemological DB — `inquiries`, `edges`, `change_log` — modeling root islands, Beliefs, Issues, and Artifacts on a visual canvas!**).
- **What's Unique / Worth Studying in Source Code:** Extraordinary architectural elegance: the entire epistemic + provenance graph reduces to **just three tables (`inquiries`, `edges`, `change_log`)** over embedded PGlite or Postgres, governed by a single `types/` contract, surfaced in a visual `/trax/` canvas where humans and live terminal agents co-edit Beliefs, Issues, and Artifacts with full change-log history!
- **Low-Star / Fork Signal:** **Low-star (<200) hidden gem (★133, pushed `2026-12-18`, Apache-2.0)**.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Possibly the cleanest data-model blueprint in existence for Feature #6 (`inquiries` + `edges` + `change_log` + `/trax/` canvas).

#### 59. `smileformylove/XScientist`
- **Repo:** [`smileformylove/XScientist`](https://github.com/smileformylove/XScientist)
- **Stars / Forks / Last Push / License:** ★130 / 3 forks / `2026-12-13` / Apache-2.0
- **Category / Archetype:** Git-Like Evidence-History & Belief-Context Research System
- **Tech Stack & Agent Protocol:** Python + Git (`ai_scientist/`, `configs/`, `docker/`, `arXiv:2607.12301`).
- **Features Touched (#1–#8):** `#2` (reproducible/reversible experiments), `#6` (**Belief Context Projection**, explicit retention of failed attempts, uncertainty, and contrary evidence), `#7` (Git-like inspectable/reversible evidence history).
- **What's Unique / Worth Studying in Source Code:** Explicitly designed **never to hide failed attempts, uncertainty, or contrary evidence**, projecting them into a structured Belief Context so agents stop repeating falsified ideas (directly supports physics negative-result capture!).
- **Low-Star / Fork Signal:** **Low-star (<200) 2026 gem (★130, pushed `2026-12-13`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Worth reviewing its Belief Context Projection & negative-result commit schema.

#### 60. `openags/auto-researcher` (`OpenAGS`)
- **Repo:** [`openags/auto-researcher`](https://github.com/openags/auto-researcher)
- **Stars / Forks / Last Push / License:** ★12 / 5 forks / `2026-04-27` / MIT
- **Category / Archetype:** Full Research Web UI Monorepo (Early-Stage)
- **Tech Stack & Agent Protocol:** TypeScript pnpm monorepo (`cli/`, `packages/`, Docker Compose).
- **Features Touched (#1–#8):** `#3`, `#5`, `#8`.
- **What's Unique / Worth Studying in Source Code:** TypeScript monorepo attempting an all-field generalist scientist UI.
- **Low-Star / Fork Signal:** **Low-star (<50) repo (★12)**.
- **Phase 2 Deep-Clone Audit Priority:** `Skip` — Stale since April 2026 and eclipsed by `OpenResearch`, `openscience`, and `forest`.

#### 61. `SomnaiseResearch/sixsentences` (formerly `SixSentences/sixsentences`)
- **Repo:** [`SomnaiseResearch/sixsentences`](https://github.com/SomnaiseResearch/sixsentences)
- **Stars / Forks / Last Push / License:** ★8 / 5 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Traceable Self-Hostable Evidence & Manuscript Workspace
- **Tech Stack & Agent Protocol:** Python + self-hosted web stack (`v0.2.0-alpha.4`).
- **Features Touched (#1–#8):** `#5` (sources, data, analysis, manuscript in one project), `#6` (explicit source → transformation → decision → writing traceability), `#7` (inspectable audit trail).
- **What's Unique / Worth Studying in Source Code:** Emphasizes end-to-end inspectability of every transformation and decision from initial literature screening to manuscript text.
- **Low-Star / Fork Signal:** **8-star ultra-fresh indie repo (pushed `2026-12-18`, Apache-2.0)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Early alpha (`v0.2.0-alpha.4`); good secondary reference for literature-to-manuscript provenance.

---

## Pillar 3B: End-to-End Autonomous Scientific Discovery Harnesses & Multi-Agent Labs

#### 62. `SakanaAI/AI-Scientist-v3` (`The Agentic Scientist`)
- **Repo:** [`SakanaAI/AI-Scientist-v3`](https://github.com/SakanaAI/AI-Scientist-v3)
- **Stars / Forks / Last Push / License:** ★890 / 115 forks / `2026-12-10` / Apache-2.0
- **Category / Archetype:** End-to-End Agentic Research Orchestrator (Headless Coding-Agent Fleet)
- **Tech Stack & Agent Protocol:** Python + Docker (`agsci run`, `apps/`, `skills/`, `src/docker/agent-cli/`, `arXiv:2610.18933`). **Orchestrates headless coding agents (`claude`, `codex`, `cursor`, `opencode`, `gemini`, `pi`)** as AI scientists!
- **Features Touched (#1–#8):** `#1` (6 headless coding-agent CLIs), `#2` (experiments, ablations, **sealed final evaluation**, post-hoc analyses), `#3` (phased multi-agent pipeline), `#7` (every stage kept cleanly inside one structured Dockerized run directory), `#8` (`task.md` → full paper).
- **What's Unique / Worth Studying in Source Code:** Massive 2026 architectural pivot from Sakana's raw-API v1/v2: treats off-the-shelf coding agents as the execution engine inside Docker (`--allow yolo`), enforces a **sealed final evaluation** phase to prevent test-set leakage/reward hacking, and stores every phase artifact cleanly under one run directory.
- **Low-Star / Fork Signal:** Newly released late-2026 Sakana flagship (★890, Apache-2.0).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Essential study of headless 6-CLI agent orchestration, sealed evaluation gates, and clean per-run directory layout.

#### 63. `SakanaAI/AI-Scientist` & `SakanaAI/AI-Scientist-v2` + Notable Fork (`aixiv-org/AI-Scientist`)
- **Repos:** [`SakanaAI/AI-Scientist`](https://github.com/SakanaAI/AI-Scientist) (★15,154 / 2,097 forks / `2026-12-09` / Custom) · [`SakanaAI/AI-Scientist-v2`](https://github.com/SakanaAI/AI-Scientist-v2) (★7,647 / 1,027 forks / `2026-12-09` / Custom) · Fork: [`aixiv-org/AI-Scientist`](https://github.com/aixiv-org/AI-Scientist) (★7 / 1 fork / `2025-11-05` / Apache-2.0, **30 commits ahead**)
- **Category / Archetype:** Canonical Raw-API End-to-End Discovery Pipelines (v1 template-driven; v2 Best-First Tree Search)
- **Tech Stack & Agent Protocol:** Python + Aider (v1) / custom Best-First Tree Search (`launch_scientist_bfts.py`, v2) calling raw LLM APIs. Fork `aixiv-org/AI-Scientist` adds `cluster_tool.py`, `dedup_tool.py`, and v4 experiment scripts (30 commits ahead).
- **Features Touched (#1–#8):** `#2` (BFTS experiment tree in v2), `#6` (tree search over experiments), `#8` (automated LaTeX write-up & LLM reviewer).
- **What's Unique / Worth Studying in Source Code:** v2's `bfts_config.yaml` and Best-First Tree Search (`AI-Scientist-v2`) remain the canonical academic baseline for tree-search experimentation, though superseded in harness architecture by `AI-Scientist-v3` (headless coding agents).
- **Low-Star / Fork Signal:** Canonical originals + 7-star fork (`aixiv-org/AI-Scientist`, +30 commits; another small fork `shi3z/AI-Scientist-lowcost` has ★4, +11 commits; `AI-Scientist-v2` forks had no major structural divergences beyond minor README/config edits).
- **Phase 2 Deep-Clone Audit Priority:** `Skip` (v1 & fork) / `Reference-Only` (v2) — Superseded by `AI-Scientist-v3` and `Arbor`/`forest`.

#### 64. `wanshuiyin/Auto-claude-code-research-in-sleep` (`ARIS`) + Companion `wanshuiyin/Anti-Autoresearch`
- **Repos:** [`wanshuiyin/Auto-claude-code-research-in-sleep`](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) (★21,056 / 1,664 forks / `2026-12-15` / MIT) · [`wanshuiyin/Anti-Autoresearch`](https://github.com/wanshuiyin/Anti-Autoresearch) (★187 / 8 forks / `2026-12-01` / MIT)
- **Category / Archetype:** Framework-Free Markdown Skill Harness + Reviewer-Side Forensics Dual
- **Tech Stack & Agent Protocol:** Markdown + Python helper scripts (`.claude-plugin`, `.codex-plugin`, MCP cross-model bridge, `arXiv:2605.03042`). Zero framework lock-in: works with **Claude Code, Codex, OpenClaw**, or any CLI agent.
- **Features Touched (#1–#8):** `#1` (cross-platform Markdown skills), `#3` (**cross-model adversarial review loops**: e.g., Claude Code executes while a different model family critiques via MCP!), `#7` (strict evidence-to-claim audit cascade), `#8` (idea discovery, experiment automation, ML paper writing, plus `Anti-Autoresearch`'s 61 deterministic integrity/fabrication forensic signals!).
- **What's Unique / Worth Studying in Source Code:** Proves how much rigor can live purely in **composable Markdown skills + cross-model adversarial review** (preventing single-model confirmation bias & phantom results). Its low-star dual `Anti-Autoresearch` (★187) encodes **46 deterministic integrity hack-pattern checks** (families A–H) that are directly adaptable into a physics claim-vs-data audit gate!
- **Low-Star / Fork Signal:** ARIS is a mega-hit (21K stars); `Anti-Autoresearch` is a high-signal low-star gem (★187).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` (ARIS) / `Reference-Only` (`Anti-Autoresearch`) — Audit ARIS's cross-model MCP review cascade and evidence-to-claim verification skills.

#### 65. `aiming-lab/AutoResearchClaw`
- **Repo:** [`aiming-lab/AutoResearchClaw`](https://github.com/aiming-lab/AutoResearchClaw)
- **Stars / Forks / Last Push / License:** ★15,098 / 1,738 forks / `2026-08-19` / MIT
- **Category / Archetype:** End-to-End 23-Stage Autonomous Research Pipeline
- **Tech Stack & Agent Protocol:** Python (`config.researchclaw.example.yaml`, `prompts.default.yaml`, `frontend-legacy/`, `.claude/`). Integrates with OpenClaw and Claude Code.
- **Features Touched (#1–#8):** `#1` (OpenClaw/Claude), `#2` (sandboxed experiment execution + self-healing Pivot/Refine loop), `#3` (multi-agent debate for hypotheses), `#7` (explicit human quality gates), `#8` (arXiv/Semantic Scholar discovery + citation verification + paper generation).
- **What's Unique / Worth Studying in Source Code:** Explicit 23-stage / 8-phase state machine with mandatory **human-in-the-loop quality gates** and a **Pivot/Refine self-healing loop** when experiments fail.
- **Low-Star / Fork Signal:** High-star 2026 pipeline (15K stars, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Rigid linear 23-stage paper-factory design; good reference for quality gates and citation verification, poor fit as an exploratory physics workbench.

#### 66. `EvoScientist/EvoScientist`
- **Repo:** [`EvoScientist/EvoScientist`](https://github.com/EvoScientist/EvoScientist)
- **Stars / Forks / Last Push / License:** ★5,098 / 389 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Self-Evolving Multi-Agent Research Harness ("Vibe Research")
- **Tech Stack & Agent Protocol:** Python (`langchain-ai/deepagents`, Docker, PyPI `EvoScientist`, `EvoSkills`, companion `EvoScientist-WebUI`, `arXiv:2603.08127`). Six specialized agents (plan/research/code/debug/analyze/write) + Researcher/Engineer/Evolution Manager (RA/EA/EMA) co-evolutionary memory.
- **Features Touched (#1–#8):** `#2` (code execution & data analysis), `#3` (6 specialized subagents with human-on-the-loop approval for sensitive actions), `#6` (persistent cross-session ideation & experimentation memory bases), `#8` (#1 on DeepResearch Bench / II & AstaBench).
- **What's Unique / Worth Studying in Source Code:** Clean **co-evolutionary memory distillation (RA/EA/EMA)** that compounds scholarly taste and experimental heuristics across sessions rather than resetting every project.
- **Low-Star / Fork Signal:** Top-performing 2026 academic multi-agent system (5K stars, pushed `2026-12-18`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its persistent ideation/experimentation memory architecture and human-on-the-loop approval hooks.

#### 67. `EverMind-AI/Raven`
- **Repo:** [`EverMind-AI/Raven`](https://github.com/EverMind-AI/Raven)
- **Stars / Forks / Last Push / License:** ★6,450 / 305 forks / `2026-12-19` / Apache-2.0
- **Category / Archetype:** Meta-Harness ("The Harness of Harnesses") with Live Waterfall Trajectory UI
- **Tech Stack & Agent Protocol:** Python + Docker + EverOS persistent memory (`arXiv:2609.33439`). Host Agent plans tasks as a **DAG** and delegates to both built-in agents (research, coding, design, on-call) and **third-party agents**.
- **Features Touched (#1–#8):** `#1` (delegates to third-party coding agents), `#2` (DAG-planned experiment execution + verification-gated self-evolution), `#3` (**CORE DIFFERENTIATOR: Multi-Agent Trajectory Observability — live waterfall timeline showing every agent, every turn, every step!**), `#6` (EverOS cross-session memory + `CONTEXT-MAP.md`).
- **What's Unique / Worth Studying in Source Code:** Its **live multi-agent waterfall trajectory view** ("every agent, every turn, every step on one timeline") is one of the strongest open-source UX references for Feature #3 (Subagents Tracker)!
- **Low-Star / Fork Signal:** Rapidly rising Apache-2.0 meta-harness (6.4K stars, pushed `2026-12-19`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its DAG planner, third-party agent delegation contract, and live multi-agent waterfall observability UI.

#### 68. `OpenHands/OpenHands` (`Agent Canvas`)
- **Repo:** [`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands)
- **Stars / Forks / Last Push / License:** ★95,844 / 12,890 forks / `2026-12-19` / MIT
- **Category / Archetype:** Self-Hosted Developer Control Center & ACP Agent Canvas
- **Tech Stack & Agent Protocol:** TypeScript + Python (`@openhands/agent-canvas`). Evolved in 2026 into a control center running **OpenHands, Claude Code, Codex, Gemini, Pi, OpenCode, or any ACP-compatible agent** across local, Docker, VM, and cloud backends.
- **Features Touched (#1–#8):** `#1` (full ACP + 6 major CLI agents), `#2` (Docker/VM/remote backends), `#3` (multi-agent automations & task decomposition), `#5` (self-hosted web workspace).
- **What's Unique / Worth Studying in Source Code:** Mature MIT-licensed **ACP client + remote container/VM backend** architecture. *(Note: `@scout-agent-apps` also covers OpenHands as a coding workspace; here we note its research-extension ecosystem like `ScienceAgentBench`/`PaperBench` harnesses.)*
- **Low-Star / Fork Signal:** Flagship coding-agent platform (95.8K stars, MIT).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — General engineering control center rather than scientific research harness; defer deep dive to `@scout-agent-apps` workstream.

#### 69. `ARA-Labs/Agent-Native-Research-Artifact` (`ARA`)
- **Repo:** [`ARA-Labs/Agent-Native-Research-Artifact`](https://github.com/ARA-Labs/Agent-Native-Research-Artifact)
- **Stars / Forks / Last Push / License:** ★723 / 56 forks / `2026-10-11` / MIT
- **Category / Archetype:** Research Artifact Protocol & Hygiene Skill Bundle
- **Tech Stack & Agent Protocol:** Python + 7 composable skills (`skills/`, `wire-ara.md`, `packages/`, `arXiv:2604.24658`). One-line bootstrap wires into `CLAUDE.md`, `AGENTS.md`, `.cursorrules`, or `GEMINI.md`.
- **Features Touched (#1–#8):** `#1` (all major coding agents), `#6` (structured traceable claims/artifacts), `#7` (**CORE DIFFERENTIATOR: eliminates "graveyards of overwritten code, scattered logs, and undocumented dead ends"!**), `#8` (conference-submittable research artifact format).
- **What's Unique / Worth Studying in Source Code:** Directly engineered around Feature #7: provides a lightweight, agent-enforced directory/artifact schema and 7 lifecycle skills so autonomous runs stay clean, inspectable, and publishable as a single reproducible artifact without human forensic reconstruction.
- **Low-Star / Fork Signal:** High-craft MIT protocol (★723, `arXiv:2604.24658`).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its 7 skills and artifact schema to directly inform our Project Topology & Artifact Lifecycle spec (#7).

#### 70. `AweAI-Team/AiScientist` (`File-as-Bus Research Lab`)
- **Repo:** [`AweAI-Team/AiScientist`](https://github.com/AweAI-Team/AiScientist)
- **Stars / Forks / Last Push / License:** ★150 / 12 forks / `2026-07-21` / MIT
- **Category / Archetype:** File-as-Bus Hierarchical Multi-Agent Research Lab
- **Tech Stack & Agent Protocol:** Python (`src/`, `config/`, `docker/`, `arXiv:2604.13018`). Hierarchical research-team orchestration with thin control over thick filesystem state.
- **Features Touched (#1–#8):** `#2` (24-hour multi-cycle PaperBench/MLE-Bench execution), `#3` (hierarchical research team), `#7` (**CORE DIFFERENTIATOR: "File-as-Bus" coordination where structured workspace files—not chat messages—are the durable system of record!**).
- **What's Unique / Worth Studying in Source Code:** *"Talk is cheap, show me your files."* Solves long-horizon context drift and messy scratch directories by making typed workspace files the sole coordination bus between subagents ("Thin Control over Thick State").
- **Low-Star / Fork Signal:** **Low-star (<200) MIT gem (★150, `arXiv:2604.13018`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its "What lands on disk" File-as-Bus directory contract and hierarchical subagent handoff model.

#### 71. `kaust-ark/ARK` (`idea2paper` / Automatic Research Kit)
- **Repo:** [`kaust-ark/ARK`](https://github.com/kaust-ark/ARK)
- **Stars / Forks / Last Push / License:** ★38 / 6 forks / `2026-11-23` / Apache-2.0
- **Category / Archetype:** Slurm-Native 6-Agent Research Pipeline with Web Dashboard & Telegram Control
- **Tech Stack & Agent Protocol:** Python + Web Dashboard + Telegram + **Slurm** + SkyPilot (`ADRs/`, `ARCHITECTURE.md`, `CONTROL_PLANE_BOUNDARY.md`, `SKYPILOT_PLAN.md`).
- **Features Touched (#1–#8):** `#2` (**native Slurm cluster experiment execution** + cost billing dashboard + SkyPilot cloud plan), `#3` (6 specialized agents: proposal, literature, Slurm experiments, LaTeX drafting, iterative peer review), `#8` (venue-targeted LaTeX generation).
- **What's Unique / Worth Studying in Source Code:** Exceptionally clean systems documentation (`ADRs/`, `CONTROL_PLANE_BOUNDARY.md`, `ARCHITECTURE.md`) specifically engineered around **Slurm HPC execution + cost tracking + human steering via CLI/Web/Telegram**!
- **Low-Star / Fork Signal:** **Low-star (<50) KAUST academic gem (★38, Apache-2.0)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit `CONTROL_PLANE_BOUNDARY.md`, `ADRs/`, and its Slurm job dispatch + dashboard architecture.

#### 72. `OpenNSWM-Lab/FAROS`
- **Repo:** [`OpenNSWM-Lab/FAROS`](https://github.com/OpenNSWM-Lab/FAROS)
- **Stars / Forks / Last Push / License:** ★2,997 / 381 forks / `2026-10-21` / MIT
- **Category / Archetype:** Blueprint-Driven Research Operating System
- **Tech Stack & Agent Protocol:** Python backend + Web frontend (`backend/`, `frontend/`, `deploy/`). Unified multi-model provider layer.
- **Features Touched (#1–#8):** `#1` (unified provider layer), `#2` (numerical modeling, variable/budget/control experiment orchestration), `#3` (multi-agent coordination), `#6` (`ReviewX` links paper claims, citations, raw metrics, and figures), `#7` (`PlanPackage` research contract + history recovery).
- **What's Unique / Worth Studying in Source Code:** Three clean architectural primitives: **Research Contracts (`PlanPackage`)**, **`ReviewX`** (claim-to-raw-metric-and-figure consistency verification), and **Feedback Compilation** (compiling reviewer findings into executable code/experiment revisions).
- **Low-Star / Fork Signal:** Major MIT-licensed research OS (3K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Strong conceptual architecture (`PlanPackage` + `ReviewX`), though heavier enterprise deployment than `OpenResearch`/`forest`.

#### 73. `OpenRaiser/NanoResearch`
- **Repo:** [`OpenRaiser/NanoResearch`](https://github.com/OpenRaiser/NanoResearch)
- **Stars / Forks / Last Push / License:** ★1,282 / 93 forks / `2026-10-09` / MIT
- **Category / Archetype:** Slurm-Capable Autonomous Research Engine with Claude Code Mode
- **Tech Stack & Agent Protocol:** Python + MCP Server (`mcp_server/`, `skills/`, TUI + Feishu bot). Supports native **Claude Code Mode** and local GPU / **SLURM** dispatch.
- **Features Touched (#1–#8):** `#1` (Claude Code mode + MCP server), `#2` (real GPU/Slurm job execution — enforces that every plot/table in LaTeX comes from executed results, never hallucinated), `#7` (explicit output directory structure), `#8` (LaTeX + figures).
- **What's Unique / Worth Studying in Source Code:** Practical Slurm job submission + strict "all paper numbers/plots must come from executed artifacts" rule + MCP server exposure.
- **Low-Star / Fork Signal:** Solid MIT Slurm-enabled harness (1.2K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Worth checking its Slurm dispatcher and MCP server if comparing against `ARK` and `OpenResearch`.

#### 74. `RUC-NLPIR/Arbor`
- **Repo:** [`RUC-NLPIR/Arbor`](https://github.com/RUC-NLPIR/Arbor)
- **Stars / Forks / Last Push / License:** ★1,174 / 135 forks / `2026-11-03` / Apache-2.0
- **Category / Archetype:** Hypothesis-Tree Autonomous Research Agent
- **Tech Stack & Agent Protocol:** Python (`arbor-agent`) + interactive HTML tree viewer (`arbor-tree-demo.html`) + `.claude-plugin` (`arXiv:2606.11926`).
- **Features Touched (#1–#8):** `#1` (Claude plugin), `#2` (held-out validation gating — beats Claude Code & Codex 2.5× on equal compute budget), `#6` (**live growing Hypothesis Tree** preserving failed branches instead of forgetting them).
- **What's Unique / Worth Studying in Source Code:** Interactive browser hypothesis-tree replay (`arbor replay --demo`) + held-out generalization filter preventing overfitting on optimization benchmarks (86.36% Any-Medal on MLE-Bench Lite).
- **Low-Star / Fork Signal:** Strong academic Apache-2.0 hypothesis-tree agent (1.1K stars).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Great hypothesis-tree visualization (`arbor-tree-demo.html`), though focused on benchmark optimization rather than open-ended physics workspaces.

#### 75. `autonomous-ai/openharness`
- **Repo:** [`autonomous-ai/openharness`](https://github.com/autonomous-ai/openharness)
- **Stars / Forks / Last Push / License:** ★1,601 / 167 forks / `2026-12-19` / MIT
- **Category / Archetype:** Multi-Machine Native Agent Command Center (Code + CAD/Circuits/Robotics)
- **Tech Stack & Agent Protocol:** TypeScript + native desktop app (non-Electron) + Git worktree/tmux isolation + E2E-encrypted relay. Wraps **14 agents** (Claude Code, Codex, Cursor, OpenCode, Devin, Amp, Copilot, Hermes, etc.) across laptop, home server, and GPU box with no SSH key setup.
- **Features Touched (#1–#8):** `#1` (14 agents), `#2` (multi-machine GPU/server orchestration), `#3` (keyboard-first multi-agent command center: `⇧⌘I` jumps straight to whichever agent is waiting on human input!).
- **What's Unique / Worth Studying in Source Code:** Two brilliant UX features: (a) **`⇧⌘I` human-attention queue** jumping directly to the blocked subagent waiting on you, and (b) **Domain-Specific Harnesses (DSH)** extending coding agents to CAD/circuits/hardware. *(Cross-referenced with `@scout-agent-apps`.)*
- **Low-Star / Fork Signal:** Fast-rising MIT command center (1.6K stars, pushed `2026-12-19`).
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Covered deeply by `@scout-agent-apps`; borrow the `⇧⌘I` blocked-agent focus UX for Feature #3.

#### 76. `Intelligent-Internet/zenith`
- **Repo:** [`Intelligent-Internet/zenith`](https://github.com/Intelligent-Internet/zenith)
- **Stars / Forks / Last Push / License:** ★427 / 61 forks / `2026-09-06` / Apache-2.0
- **Category / Archetype:** Continuous-Improvement Long-Horizon Orchestrator (MCP/ACP)
- **Tech Stack & Agent Protocol:** Python (`zenith/`, 2026 Technical Report). Drives **Claude Code, Codex, or Hermes via MCP/ACP**.
- **Features Touched (#1–#8):** `#1` (MCP/ACP orchestrator), `#3` (dynamic allocation of workers, independent testers, and reusable skills), `#7` (principled stopping discipline & gap-finding against original requirements).
- **What's Unique / Worth Studying in Source Code:** Explicitly solves **premature completion** in multi-day/multi-week runs (improving on RALPH loops with principled stopping rules, adaptive tester allocation, and revisable planning over MCP/ACP).
- **Low-Star / Fork Signal:** **Low-star (<500) technical-report-backed Apache-2.0 gem (★427)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Excellent reference for stopping-criteria & independent-verifier orchestration over ACP.

#### 77. `giuliastro/harness-remote`
- **Repo:** [`giuliastro/harness-remote`](https://github.com/giuliastro/harness-remote)
- **Stars / Forks / Last Push / License:** ★468 / 69 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Cross-Machine Native-Session Control Plane
- **Tech Stack & Agent Protocol:** JavaScript + Web (`bridge/`, `web/`). Controls native sessions of **Codex CLI, Claude Code, GitHub Copilot CLI, Google Antigravity CLI, OpenCode, DeepSeek Harness, MiMo Code, and Pi** across desktop/web/mobile.
- **Features Touched (#1–#8):** `#1` (9 native CLI harnesses including Antigravity!), `#2` (run/resume/hand off sessions across remote machines), `#3` (session observation).
- **What's Unique / Worth Studying in Source Code:** Keeps code, credentials, and native CLI sessions on the host machine while allowing seamless observe/resume handoff across machines.
- **Low-Star / Fork Signal:** **Low-star (<500) Apache-2.0 gem (★468, pushed `2026-12-18`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful bridge architecture for remote CLI session handoff.

#### 78–102. Other Verified End-to-End Scientific Discovery Harnesses (Structured Compact Entries)
Every repo below was verified directly via GitHub API on `2026-12-19`:

- **78. [`microsoft/RD-Agent`](https://github.com/microsoft/RD-Agent)** — ★15,803 / 2,145 forks / `2026-12-10` / MIT | *Archetype:* E2E R&D Agent | *Stack:* Python + Streamlit + Docker (raw LLM API) | *Features:* `#2, #3` | *Unique:* Mature R&D dual loop (Research/Hypothesis ↔ Development/Feedback) for data/model/quant evolution | *Signal:* Major Microsoft baseline | *Phase 2:* `Reference-Only` (ML/quant scalar focus; raw API).
- **79. [`Future-House/paper-qa`](https://github.com/Future-House/paper-qa)** — ★9,793 / 975 forks / `2026-12-14` / Apache-2.0 | *Archetype:* Scientific Literature RAG Engine | *Stack:* Python (`PaperQA2`) | *Features:* `#6, #8` | *Unique:* Gold-standard citation-grounded scientific PDF synthesis with verbatim evidence scoring | *Signal:* Industry standard | *Phase 2:* `Reference-Only` (ideal MCP/literature backend component).
- **80. [`Future-House/robin`](https://github.com/Future-House/robin)** — ★773 / 130 forks / `2026-04-21` / Apache-2.0 | *Archetype:* Multi-Agent Discovery Orchestrator (Nature 2026) | *Stack:* Python (orchestrates Crow/Falcon PaperQA + Finch data analysis; requires `EDISON_API_KEY` for hosted subagents) | *Features:* `#3, #8` | *Unique:* Clean hypothesis → literature → data-analysis multi-agent loop | *Signal:* Nature 2026 milestone | *Phase 2:* `Reference-Only` (coupled to Edison API & wet-lab bio).
- **81. [`Future-House/aviary`](https://github.com/Future-House/aviary)** — ★292 / 44 forks / `2026-12-16` / Apache-2.0 | *Archetype:* Scientific Agent Gym | *Stack:* Python | *Features:* `#8` | *Unique:* Gym environment abstraction for RL training of scientific tool agents | *Signal:* Low-star (<500) | *Phase 2:* `Skip` (RL gym, not research harness).
- **82. [`jimmc414/Kosmos`](https://github.com/jimmc414/Kosmos)** — ★607 / 112 forks / `2026-10-09` / None | *Archetype:* Open Implementation of Edison's Kosmos World-Model AI Scientist | *Stack:* Python + SQL/Alembic; **drivable by Claude Code or API** (`arXiv:2511.02824`) | *Features:* `#1, #2, #3, #6, #8` | *Unique:* Implements Kosmos's structured **World Model** DB (Alembic migrations) maintaining coherence across hundreds of literature/code rollouts | *Signal:* Unofficial OSS Kosmos (★607) | *Phase 2:* `Reference-Only` (worth inspecting its World Model schema alongside `forest`/`trackinizer`).
- **83. [`tigerless-labs/autoharness`](https://github.com/tigerless-labs/autoharness)** — ★8,851 / 627 forks / `2026-12-16` / MIT | *Archetype:* Self-Learning Skill-Extraction Layer | *Stack:* Python + `.claude-plugin` hooks | *Features:* `#1, #7` | *Unique:* Automatically extracts reusable skills and guardrails from live Claude Code work sessions | *Signal:* Huge 2026 plugin (8.8K stars) | *Phase 2:* `Reference-Only` (skill-learning hooks useful for long-term workflow refinement).
- **84. [`aiming-lab/AutoHarness`](https://github.com/aiming-lab/AutoHarness)** — ★475 / 41 forks / `2026-04-02` / MIT | *Archetype:* Automated Harness Engineering ("Aha") | *Stack:* Python + GitHub Action | *Features:* `#1, #7` | *Unique:* Tool-governance pipeline & context validation layer | *Signal:* Low-star (<500) | *Phase 2:* `Reference-Only` (general agent governance, not scientific UI).
- **85. [`algorithmicsuperintelligence/openevolve`](https://github.com/algorithmicsuperintelligence/openevolve)** — ★8,057 / 1,277 forks / `2026-12-18` / Apache-2.0 | *Archetype:* Open-Source AlphaEvolve | *Stack:* Python + Docker | *Features:* `#2, #8` | *Unique:* MAP-Elites evolutionary code optimization with cascade evaluation & island populations | *Signal:* Premier OSS AlphaEvolve | *Phase 2:* `Reference-Only` (strong evolutionary search module for solver optimization).
- **86. [`skydiscover-ai/skydiscover`](https://github.com/skydiscover-ai/skydiscover)** — ★794 / 117 forks / `2026-09-14` / Apache-2.0 | *Archetype:* Modular Scientific/Algorithmic Discovery Framework | *Stack:* Python + `.claude-plugin` | *Features:* `#1, #2, #8` | *Unique:* Unified interface to plug and fairly compare evolutionary/tree-search discovery algorithms | *Signal:* Clean Apache-2.0 modular runner | *Phase 2:* `Reference-Only`.
- **87. [`Galaxy-Dawn/claude-scholar`](https://github.com/Galaxy-Dawn/claude-scholar)** — ★6,215 / 486 forks / `2026-12-07` / MIT | *Archetype:* Multi-CLI Academic Research Assistant | *Stack:* Python + `.claude-plugin` + **Obsidian & MCP setup**; supports Claude Code, Codex CLI, Kimi Code CLI, OpenCode | *Features:* `#1, #6, #8` | *Unique:* Practical Obsidian-vault + MCP wiring (`OBSIDIAN_SETUP.md`, `MCP_SETUP.md`) across 4 coding CLIs | *Signal:* Popular MIT assistant (6.2K stars) | *Phase 2:* `Reference-Only`.
- **88. [`SamuelSchmidgall/AgentLaboratory`](https://github.com/SamuelSchmidgall/AgentLaboratory)** — ★5,973 / 809 forks / `2025-08-20` / MIT | *Archetype:* Role-Based E2E Research Pipeline | *Stack:* Python (`mlesolver.py`, `papersolver.py`, raw LLM API) | *Features:* `#2, #3, #8` | *Unique:* Pioneered PhD/Postdoc/Professor copilot-vs-autonomous pipeline (EMNLP 2025) | *Signal:* Historical 2025 benchmark | *Phase 2:* `Skip` (stagnant since Aug 2025; raw-API script superseded by 2026 harnesses).
- **89. [`HKUDS/AI-Researcher`](https://github.com/HKUDS/AI-Researcher)** — ★5,953 / 736 forks / `2026-12-18` / MIT | *Archetype:* E2E Research Pipeline (NeurIPS 2025) | *Stack:* Python + Docker (`paper_agent/`, `global_state.py`) | *Features:* `#2, #3, #8` | *Unique:* Dedicated research + paper agents with Scientist-Bench evaluation | *Signal:* Active NeurIPS 2025 repo | *Phase 2:* `Reference-Only` (CS/ML pipeline, no interactive physics workspace).
- **90. [`HKUDS/ClawTeam`](https://github.com/HKUDS/ClawTeam)** — ★5,565 / 756 forks / `2026-05-09` / MIT | *Archetype:* Multi-Agent Research Swarm | *Stack:* Python + Node (`.claude/`) | *Features:* `#1, #2, #3` | *Unique:* One-command spawning of parallel GPU research directions + result aggregation | *Signal:* Popular swarm toolkit | *Phase 2:* `Reference-Only`.
- **91. [`snap-stanford/Biomni`](https://github.com/snap-stanford/Biomni)** — ★4,157 / 761 forks / `2026-12-14` / Apache-2.0 | *Archetype:* Biomedical Generalist Agent | *Stack:* Python (`biomni/`, `biomni_env/`) | *Features:* `#2, #8` | *Unique:* Large-scale retrieval-augmented tool planning across biomedical databases/protocols | *Signal:* Stanford flagship | *Phase 2:* `Reference-Only` (biomedical-specific).
- **92. [`microsoft/ResearchStudio`](https://github.com/microsoft/ResearchStudio)** — ★4,042 / 239 forks / `2026-12-05` / MIT | *Archetype:* AI Research Co-Author | *Stack:* Python + Node (`ResearchStudio-Idea`, `ResearchStudio-Reel`, `arXiv:2607.04439`) | *Features:* `#5, #8` | *Unique:* Modular ideation + research presentation ("Reel") co-authoring | *Signal:* MSR 2026 | *Phase 2:* `Reference-Only`.
- **93. [`EvoMap/AutoResearch`](https://github.com/EvoMap/AutoResearch)** — ★2,567 / 251 forks / `2026-09-16` / Apache-2.0 | *Archetype:* E2E Evidence-Checked Research Pipeline | *Stack:* Python (`ar-runtime/`, `ARCHITECTURE.md`, `check_idea.py`) | *Features:* `#2, #7, #8` | *Unique:* "Insight In, Hallucination Out" explicit idea-checking & runtime separation | *Signal:* Active 2026 pipeline | *Phase 2:* `Reference-Only`.
- **94. [`tsingyuai/scientify`](https://github.com/tsingyuai/scientify)** — ★2,264 / 191 forks / `2026-09-08` / None | *Archetype:* Continuous-Metabolism OpenClaw Research Plugin | *Stack:* TypeScript (`openclaw.plugin.json`, `skills/`) | *Features:* `#1, #2, #3, #6` | *Unique:* Orchestrator retains cross-round hypotheses/experience and dispatches separate implementer/reviewer/experimenter agents | *Signal:* High-star OpenClaw plugin | *Phase 2:* `Reference-Only`.
- **95. [`stanford-iris-lab/meta-harness`](https://github.com/stanford-iris-lab/meta-harness)** — ★1,901 / 188 forks / `2026-12-06` / MIT | *Archetype:* Automated Harness Code Search | *Stack:* Python (`arXiv:2603.28052`) | *Features:* `#7` | *Unique:* Searches over the *harness code itself* (storage, retrieval, context display) by letting a proposer inspect source + execution traces | *Signal:* Key harness-engineering theory | *Phase 2:* `Reference-Only`.
- **96. [`mims-harvard/ToolUniverse`](https://github.com/mims-harvard/ToolUniverse)** — ★1,890 / 297 forks / `2026-12-18` / Apache-2.0 | *Archetype:* Scientific Tool Universe (Nature Methods 2026) | *Stack:* Python + `.claude-plugin` + Docker | *Features:* `#1, #8` | *Unique:* Standardized catalog of 600+ scientific tools callable by any LLM/agent | *Signal:* Nature Methods 2026 | *Phase 2:* `Reference-Only`.
- **97. [`WecoAI/aideml`](https://github.com/WecoAI/aideml)** & **[`WecoAI/weco-cli`](https://github.com/WecoAI/weco-cli)** — ★1,663 (`aideml`, MIT) & ★130 (`weco-cli`, Apache-2.0, pushed `2026-12-18`) | *Archetype:* Tree-Search ML Engineering Agent & Production CLI | *Stack:* Python | *Features:* `#2` | *Unique:* Canonical solution-tree search (draft → debug → improve) that powers Weco's Parameter Golf records | *Signal:* Classic + low-star CLI | *Phase 2:* `Reference-Only`.
- **98. [`InternScience/SageAgent`](https://github.com/InternScience/SageAgent)** (`InternAgent-1.5`) — ★1,478 / 140 forks / `2026-07-29` / Custom | *Archetype:* Multidisciplinary Long-Horizon Scientific Discovery Agent | *Stack:* Python (`arXiv:2505.16938`, `2602.08990`) | *Features:* `#2, #3, #6, #8` | *Unique:* Unified framework covering **physics, biology, earth, and life sciences** with persistent memory + `MLEvolve` optimizer | *Signal:* Shanghai AI Lab flagship | *Phase 2:* `Reference-Only`.
- **99. [`beita6969/ScienceClaw`](https://github.com/beita6969/ScienceClaw)** — ★1,041 / 113 forks / `2026-12-17` / MIT | *Archetype:* Replay-Verified Program-Level Self-Evolving Agent | *Stack:* TypeScript + MCP (`mcp-servers/`, `.pi/`, `arXiv:2610.08691`) | *Features:* `#1, #7, #8` | *Unique:* Skills and **typed Operators** only promote to persistent library after replay-verified execution! | *Signal:* Active MIT 2026 gem | *Phase 2:* `Reference-Only`.
- **100. [`mims-harvard/AutoScientists`](https://github.com/mims-harvard/AutoScientists)** — ★809 / 126 forks / `2026-10-15` / None | *Archetype:* Decentralized Self-Organizing Agent Teams | *Stack:* Python (`runbook.md`, `arXiv:2605.28655`) | *Features:* `#2, #3, #8` | *Unique:* Self-organizing peer-critiquing teams for long-running computational experimentation | *Signal:* Harvard MIMS 2026 | *Phase 2:* `Reference-Only`.
- **101. [`ltjed/freephdlabor`](https://github.com/ltjed/freephdlabor)** — ★725 / 79 forks / `2026-09-03` / MIT | *Archetype:* Customizable 24/7 Slurm Multi-Agent Research Lab | *Stack:* Python + **`launch_multiagent_slurm.sh`** + `.claude/` | *Features:* `#2, #3, #8` | *Unique:* Ships ready-to-run Slurm multi-agent launch infrastructure for custom research workflows | *Signal:* MIT + Slurm | *Phase 2:* `Reference-Only`.
- **102. Notable Verified Low-Star (<500) & Classic E2E Harnesses (Compact Verified Block):**
  - **[`Just-Curieous/Curie`](https://github.com/Just-Curieous/Curie)** (★375 / F:37 / `2026-12-09` / Apache-2.0 / Python / `arXiv:2502.16069`): Rigorous experimental control & isolation (`#2, #7, #8`; `Reference-Only`).
  - **[`allenai/codescientist`](https://github.com/allenai/codescientist)** (★354 / F:34 / `2026-03-25` / Apache-2.0 / Python): Semi-automated Python experiment mutator + paperstore (`#2, #8`; `Skip`).
  - **[`Kaimen-Inc/Co-Scientist`](https://github.com/Kaimen-Inc/Co-Scientist)** (★299 / F:66 / `2026-12-01` / Apache-2.0 / Python) & **[`llnl/open-ai-co-scientist`](https://github.com/llnl/open-ai-co-scientist)** (★86 / F:28 / `2026-07-10` / MIT / Python+Gradio, Lawrence Livermore National Lab): Clean open-source reimplementations of Google DeepMind's Elo-tournament hypothesis evolution Co-Scientist (`#3, #6, #8`; `Reference-Only`).
  - **[`Sibyl-Research-Team/AutoResearch-SibylSystem`](https://github.com/Sibyl-Research-Team/AutoResearch-SibylSystem)** (★293 / F:36 / `2026-03-25` / None / Python + Claude plugin): Autonomous GPU research + self-evolving outer loop (`#1, #2, #3`; `Reference-Only`).
  - **[`ZJU-REAL/Polaris`](https://github.com/ZJU-REAL/Polaris)** (★279 / F:44 / `2026-11-30` / Apache-2.0 / Python+Node+Docker): Resumable, auditable, human-gated long-running research core (`#2, #3, #7, #8`; `Reference-Only`).
  - **[`sjtu-sai-agents/EvoMaster`](https://github.com/sjtu-sai-agents/EvoMaster)** (★235 / F:40 / `2026-10-09` / Apache-2.0 / Python / `arXiv:2604.17406`): Open foundational framework behind SJTU/DP Tech's **SciMaster / X-Master / ML-Master** series (`#2, #3, #8`; `Reference-Only`).
  - **[`dualverse-ai/station`](https://github.com/dualverse-ai/station)** (★225 / F:20 / `2026-10-14` / Apache-2.0 / Python): Open-world multi-agent environment where agents build a shared literature (`#3, #6, #8`; `Reference-Only`).
  - **[`ulab-uiuc/research-town`](https://github.com/ulab-uiuc/research-town)** (★219 / F:22 / `2026-10-13` / Apache-2.0 / Python, ICML 2025): Research-community simulator (`#3, #6`; `Skip` — simulation benchmark, not personal harness).
  - **[`ur-whitelab/chemcrow-public`](https://github.com/ur-whitelab/chemcrow-public)** (★974 / F:153 / `2024-12-19` / MIT), **[`gomesgroup/coscientist`](https://github.com/gomesgroup/coscientist)** (★215 / F:28 / `2025-08-11` / Custom), **[`zou-group/virtual-lab`](https://github.com/zou-group/virtual-lab)** (★784 / F:201 / `2025-12-31` / MIT): Historical domain/bio/chem landmarks (`#8`; `Skip`).
  - **[`openscientist-io/openscientist`](https://github.com/openscientist-io/openscientist)** (★198 / F:46 / `2026-12-17` / Apache-2.0 / Python+Docker+DB): Data-driven autonomous hypothesis testing & reporting (`#2, #6, #8`; `Reference-Only`).
  - **[`CHSZLab/AgenticAlgorithmEngineering`](https://github.com/CHSZLab/AgenticAlgorithmEngineering)** (★187 / F:18 / `2026-12-18` / MIT / Python+Claude plugin): Falsifiable hypotheses + `knowledge-base/` + verified algorithm patches + PDF report (`#1, #2, #6, #7`; `Reference-Only`).
  - **[`evoscm/EvoSCM`](https://github.com/evoscm/EvoSCM)** (★181 / F:15 / `2026-12-15` / MIT / Python / `arXiv:2609.01526`): Scientific belief revision via competing Structural Causal Models — includes a **`PhysicsSchool/`** testbed! (`#6, #8`; `Reference-Only`).
  - **[`autolabhq/autolab`](https://github.com/autolabhq/autolab)** (★174 / F:18 / `2026-08-30` / Apache-2.0 / Python): Ultra long-horizon benchmark (36 systems/CUDA/GPU challenges) (`#2`; `Skip` — benchmark suite).
  - **[`AutoResearch-Factory/Agon`](https://github.com/AutoResearch-Factory/Agon)** (★58 / F:5 / `2026-10-06` / MIT / Python+Claude plugin / `arXiv:2606.24177`): "Prompt Economy" reusable scientist/coder/auditor multi-agent loops (`#1, #2, #3`; `Reference-Only`).
  - **[`imbue-ai/catalyst`](https://github.com/imbue-ai/catalyst)** (★38 / F:4 / `2026-10-01` / AGPL-3.0 / Python): Semi-autonomous theory discovery with `darwinian_evolver/` + adversarial review-refinement (`#2, #6, #8`; `Reference-Only`).
  - **[`WalkingDevFlag/MLE-STAR-Open`](https://github.com/WalkingDevFlag/MLE-STAR-Open)** (★35 / F:10 / `2026-06-16` / None / Python; note official Google ADK sample is in [`google/adk-recipes`](https://github.com/google/adk-recipes) ★10,805): Google-free local reimplementation of MLE-STAR (`#1, #2`; `Skip` — tabular AutoML).
  - **[`happyhappy-jun/writing-driven-autoresearch`](https://github.com/happyhappy-jun/writing-driven-autoresearch)** (★24 / F:2 / `2026-07-14` / Apache-2.0 / Python+MD, 1st place Ralphthon@ICML 2026): Keeps a live submittable paper from minute zero, driving every experiment directly from claims in the draft + `ralph/DECISIONS.md` ledger (*"The paper is true because the system was built to make untruth expensive"*) (`#2, #3, #6, #7, #8`; `Reference-Only`).
  - **[`jasonzliang/caesar-agent`](https://github.com/jasonzliang/caesar-agent)** (★23 / F:6 / `2026-11-28` / Apache-2.0 / Python+Web): Builds an explicit knowledge graph during deep exploration and runs adversarial synthesis targeting gaps (`#6`; `Reference-Only`).
  - **[`Fzkuji/Research-Agent-Harness`](https://github.com/Fzkuji/Research-Agent-Harness)** (★7 / F:1 / `2026-08-13` / None / Python, 288 passing tests): Cross-model multi-persona review loop ("doesn't trust itself") for OpenProgram (`#1, #3, #7, #8`; `Reference-Only`).
  - **[`weank1984/OpenFARS`](https://github.com/weank1984/OpenFARS)** (★4 / F:0 / `2026-03-08` / None / Docs-only): README/spec proposing an open alternative to Analemma's proprietary FARS; no executable harness code (`#8`; `Skip`).
  - *(Also verified in `verified_repos.json` for completeness: [`facebookresearch/HyperAgents`](https://github.com/facebookresearch/HyperAgents) ★2,991, [`jennyzzt/dgm`](https://github.com/jennyzzt/dgm) ★2,629, [`greyhaven-ai/autocontext`](https://github.com/greyhaven-ai/autocontext) ★1,357, [`Gen-Verse/ScienceBuddy`](https://github.com/Gen-Verse/ScienceBuddy) ★433, [`facebookresearch/aira-dojo`](https://github.com/facebookresearch/aira-dojo) ★182, [`ulab-uiuc/tiny-scientist`](https://github.com/ulab-uiuc/tiny-scientist) ★139, [`YihongT/CoAutoResearch`](https://github.com/YihongT/CoAutoResearch) ★120, [`drpedapati/sciclaw`](https://github.com/drpedapati/sciclaw) ★91 Go/PicoClaw runtime, [`Mr-XcHan/QUIT`](https://github.com/Mr-XcHan/QUIT) ★86, [`CASIA-LM/S1-NexusAgent`](https://github.com/CASIA-LM/S1-NexusAgent) ★21.)*

---

## Pillar 3C: Physics, Computational Science, Formal Math & Lean 4 Harnesses

> This pillar directly targets Feature `#8` (theoretical/computational physics, numerical convergence/verification, LaTeX/SymPy/Lean 4 formalization) and `#2` (non-ML scientific simulation workflows).

### 3C.1 Theoretical & Computational Physics Agent Harnesses

#### 103. `psi-oss/get-physics-done` (`GPD`)
- **Repo:** [`psi-oss/get-physics-done`](https://github.com/psi-oss/get-physics-done)
- **Stars / Forks / Last Push / License:** ★990 / 146 forks / `2026-07-23` / Custom (`NOASSERTION` via CLA header; README badges Apache-2.0 — verify `LICENSE` in Phase 2)
- **Category / Archetype:** Physics Agentic Research Harness ("Built by physicists, for physicists")
- **Tech Stack & Agent Protocol:** Python + Node installer (`npx -y get-physics-done`, `pyproject.toml`, `package.json`). Not a standalone app — installs structured physics-research commands & workflows directly into **Claude Code, Codex, Gemini CLI, GitHub Copilot CLI, and OpenCode**!
- **Features Touched (#1–#8):** `#1` (5 major coding-agent CLIs + optional model profiles/tier overrides), `#3` (phased multi-step sub-workflows), `#7` (structured research artifacts & packaging), `#8` (**CORE DIFFERENTIATOR: dedicated physics workflow — Formulate/Scope → Plan → Derive/Numerically Check → Verify → Package**).
- **What's Unique / Worth Studying in Source Code:** First major open-source agentic AI physicist (Physical Superintelligence PBC). Worth auditing specifically for how physicists encoded **derivation verification protocols, limiting-case/dimensional/consistency checks, and multi-host prompt rendering** across 5 coding-agent runtimes.
- **Low-Star / Fork Signal:** Flagship open-source physics agent (★990).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit its physics verification stages, model-tier routing, and multi-CLI installation/packaging architecture.

#### 104. `huggingface/physics-intern` (`PhysicsIntern`)
- **Repo:** [`huggingface/physics-intern`](https://github.com/huggingface/physics-intern)
- **Stars / Forks / Last Push / License:** ★35 / 7 forks / `2026-12-08` / None (Hugging Face repo — check repo headers in Phase 2)
- **Category / Archetype:** Host-Agnostic Theoretical Physics & Mathematics Agent Harness
- **Tech Stack & Agent Protocol:** Zero-dependency Shell + Python 3.11+ renderer (`build-plugin.sh`, `build-codex-plugin.sh`, `build-opencode-plugin.sh`, `hosts/`, `plugins/`, `commons/`). Runs natively on **Claude Code, Pi, OpenAI Codex CLI, and OpenCode** — zero external API keys needed!
- **Features Touched (#1–#8):** `#1` (4 coding-agent hosts rendered from one host-agnostic source), `#3` (dispatches analytical derivations and numerical computations to **fresh-context subagents**, plus adversarial reviewers), `#7` (**"Files are durable state, the session is ephemeral"** — clear context anytime and resume cleanly from `research_log.md` and `plan.md`), `#8` (purpose-built for theoretical physics & math derivations + numerical cross-checks, tested on CritPt).
- **What's Unique / Worth Studying in Source Code:** Built by David Louapre / Hugging Face. Remarkably aligned with Harry's exact workflow: (a) separates **analytical derivation subagents** from **numerical check subagents** and **adversarial reviewers** in fresh contexts, (b) compiles one canonical methodology into plugins for 4 coding agents, and (c) enforces clean durable file state (`problem.md` → `plan.md` → `research_log.md` → `answer.md`).
- **Low-Star / Fork Signal:** **Low-star (<50) 2026 gem (★35, pushed `2026-12-08`)** — hugely under-discovered!
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Small, crystal-clear theoretical physics harness; audit `DOCUMENTATION.md`, `commons/`, and its fresh-context analytical/numerical/adversarial subagent contracts.

#### 105. `csml-rpi/AI-CFD-Scientist` + Companion `csml-rpi/Foam-Agent`
- **Repos:** [`csml-rpi/AI-CFD-Scientist`](https://github.com/csml-rpi/AI-CFD-Scientist) (★94 / 11 forks / `2026-12-18` / None) · [`csml-rpi/Foam-Agent`](https://github.com/csml-rpi/Foam-Agent) (★396 / 83 forks / `2026-12-16` / MIT)
- **Category / Archetype:** Computational Physics Simulation Scientist (Mesh-Independence & Slurm Native)
- **Tech Stack & Agent Protocol:** Python (`langchain-ai/deepagents` on LangGraph + SQLite checkpointing + **ARIS/DeepScientist-style Markdown `cfd-skills/`** usable from Claude Code, Cursor, Codex CLI). Shared JSON artifact contracts (`lit.json`, `requirements.json`, `selected_mesh_spec.json`, `analysis.json`). Runs OpenFOAM locally or via **Slurm**, plus visual physics review.
- **Features Touched (#1–#8):** `#1` (triple mode: Interactive CLI, headless LangGraph, OR host-agnostic Markdown skills for Claude/Cursor/Codex), `#2` (**CORE DIFFERENTIATOR: explicit numerical convergence/mesh-independence checking via `mesh_independence_instructions.txt`, Slurm execution, cross-case analysis!**), `#3` (manager agent delegating to subagents with clean Ctrl-C pause & SQLite resume), `#7` (typed JSON artifact contracts allowing handoff across modes), `#8` (computational physics / CFD + LaTeX paper drafting).
- **What's Unique / Worth Studying in Source Code:** One of the **only** open-source agentic harnesses that explicitly implements **numerical convergence verification** (`mesh_independence_instructions.txt`, `selected_mesh_spec.json`, cross-case diagnostics, and visual physics review) rather than scalar ML loss! Its dual architecture—where LangGraph CLI and Markdown skills share the exact same typed artifact contracts so a run can seamlessly switch between modes—is also a masterclass in interoperability.
- **Low-Star / Fork Signal:** **Low-star (<100) computational-physics gem (★94, pushed `2026-12-18`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Audit `mesh_independence_instructions.txt`, `selected_mesh_spec.json`, Slurm integration, and cross-case physics diagnostics as a direct blueprint for superconducting-qubit truncation/convergence checks (#2 & #8).

#### 106. `Denario-AI/Denario` + Backbone `CMBAgents/cmbagent`
- **Repos:** [`Denario-AI/Denario`](https://github.com/Denario-AI/Denario) (★630 / 90 forks / `2026-10-02` / GPL-3.0, *PRX Intelligence* Oct 2026) · [`CMBAgents/cmbagent`](https://github.com/CMBAgents/cmbagent) (★86 / 22 forks / `2026-12-15` / MIT)
- **Category / Archetype:** Astrophysics / Computational Physics Multi-Agent Research Harness
- **Tech Stack & Agent Protocol:** Python (`cmbagent_lg` migrated to LangGraph Nov 2026; earlier AG2 branch preserved) + companion GUI [`Denario-AI/DenarioApp`](https://github.com/Denario-AI/DenarioApp).
- **Features Touched (#1–#8):** `#2` (step-by-step Python scientific data analysis & plotting), `#3` (explicit planner + plan-reviewer consensus before step execution), `#8` (born in Cosmic Microwave Background astrophysics; 1st place NeurIPS 2025 FAIR Universe Competition; published in APS *PRX Intelligence*).
- **What's Unique / Worth Studying in Source Code:** Clean planner/plan-reviewer agreement gate in `cmbagent_lg` before executing numerical analysis steps; proven on real physics datasets (CMB, HEP/FAIR Universe, materials).
- **Low-Star / Fork Signal:** `cmbagent` is **<100 stars (★86, MIT, pushed `2026-12-15`)** despite powering a *PRX Intelligence* physics flagship!
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Clean LangGraph planning/review pattern; weaker on coding-agent CLI wrapping, side chats, and visual knowledge graphs than our `Must` tier.

#### 107. `SakanaAI/AutoSim`
- **Repo:** [`SakanaAI/AutoSim`](https://github.com/SakanaAI/AutoSim)
- **Stars / Forks / Last Push / License:** ★165 / 18 forks / `2026-12-18` / Apache-2.0
- **Category / Archetype:** Physics Simulator Discovery ("Programmatic Regression")
- **Tech Stack & Agent Protocol:** TypeScript (`@sakana-ai/autosim`) + `.claude-plugin` + adapters for **Claude Code, Codex, Gemini CLI, OpenCode** (`arXiv:2612.11280`). Agents write executable **Python or Julia** physical simulators.
- **Features Touched (#1–#8):** `#1` (4 coding-agent CLI adapters), `#2` (train vs. held-out physical trajectory evaluator + versioned predictions/scores + live web viewer), `#8` (revises governing equations, boundary conditions, numerical integrators, and fitted parameters jointly).
- **What's Unique / Worth Studying in Source Code:** Shows how to evaluate coding agents on *whole physical simulation programs* (equations + boundary conditions + numerical method together in Python/Julia) with an interactive trajectory-comparison web viewer.
- **Low-Star / Fork Signal:** **Low-star (<200) brand-new Dec 2026 Sakana physics release (★165, pushed `2026-12-18`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Nice multi-CLI adapter and trajectory-comparison viewer; focused on inverse modeling from data rather than general physics research workspace.

#### 108. `morluto/jacobian`
- **Repo:** [`morluto/jacobian`](https://github.com/morluto/jacobian)
- **Stars / Forks / Last Push / License:** ★382 / 59 forks / `2026-12-14` / MIT
- **Category / Archetype:** Composable Typed Mathematical MCP Server for Research Agents
- **Tech Stack & Agent Protocol:** Python + MCP Server + CLI + npm package (`math.find`, `math.run`). Works with any MCP-capable agent (Claude Code, Codex, OpenCode, OpenResearch, etc.).
- **Features Touched (#1–#8):** `#1` (MCP standard), `#8` (**CORE DIFFERENTIATOR: searchable vocabulary of semantically scoped mathematical primitives with exact postconditions and explicit approximation/incompleteness/uncertainty reporting!**).
- **What's Unique / Worth Studying in Source Code:** Instead of trusting an LLM to hallucinate algebra or write buggy ad-hoc SciPy scripts, `jacobian` exposes typed, composable mathematical moves where every output explicitly declares whether it is exact, approximate, or incomplete.
- **Low-Star / Fork Signal:** **Low-star (<500) MIT gem (★382, pushed `2026-12-14`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Direct plug-and-play MCP tool architecture for our analytical-numerical verification layer (#8).

#### 109. `Daviddjddu/Autonumerics` & `haoming-luo/agentfem` & `Hello-QM/catgo-LRG` & `lamm-mit/SciAgentsDiscovery` (Compact Verified Computational Physics Block)
- **[`Daviddjddu/Autonumerics`](https://github.com/Daviddjddu/Autonumerics)** — ★5 / 1 fork / `2026-07-30` / None / Python (`arXiv:2602.17607`) | *Archetype:* PDE Solver Multi-Agent Pipeline | *Features:* `#2, #7, #8` | *Unique:* Turns natural-language PDEs into validated numerical solvers with **PDE residual-based verification**, independent evaluator sidecars, and `frozen_artifacts_manifest.json` | *Signal:* **5-star low-star gem** | *Phase 2:* `Reference-Only` (great PDE residual-verification & frozen-manifest pattern).
- **[`haoming-luo/agentfem`](https://github.com/haoming-luo/agentfem)** — ★56 / 4 forks / `2026-12-17` / Apache-2.0 / Python | *Archetype:* AI-Native Finite-Element Platform | *Features:* `#2, #8` | *Unique:* Unified human+agent readable FEM study spec (geometry, materials, loads, solver, verification in one clean Python workflow) | *Signal:* **Low-star (<100) 2026 gem (★56)** | *Phase 2:* `Reference-Only`.
- **[`Hello-QM/catgo-LRG`](https://github.com/Hello-QM/catgo-LRG)** — ★212 / 27 forks / `2026-11-29` / AGPL-3.0 / **Tauri + SvelteKit + FastAPI** | *Archetype:* Computational Materials Science Desktop IDE | *Features:* `#2, #5, #6, #8` | *Unique:* Visual DAG workflow engine + interactive 3D viewer + HPC job submission driving VASP, ORCA, CP2K, QE, LAMMPS *(Caveat: open-source code freezes at v1.4.x; v1.5+ is binary-only!)* | *Signal:* **Low-star (<500) Tauri physics IDE** | *Phase 2:* `Reference-Only` (study v1.4.x visual DAG + HPC submission UI; cannot fork due to AGPL + closed v1.5+).
- **[`lamm-mit/SciAgentsDiscovery`](https://github.com/lamm-mit/SciAgentsDiscovery)** — ★648 / 109 forks / `2025-05-10` / Apache-2.0 / Python | *Archetype:* Ontological Knowledge-Graph Materials Discovery (MIT) | *Features:* `#3, #6, #8` | *Unique:* Multi-agent traversal over large ontological scientific KGs to propose novel physical/materials hypotheses | *Signal:* Classic KG-science reference | *Phase 2:* `Reference-Only`.
- **[`GAIR-NLP/SR-Scientist`](https://github.com/GAIR-NLP/SR-Scientist)** (★56, `2026-01-27`, ICLR 2026), **[`AutoResearch-Factory/AutoSR`](https://github.com/AutoResearch-Factory/AutoSR)** (★5, `2026-12-01`, MIT, Claude Code plugin doing MCTS over *Research States* = candidate equation + probes + failed attempts + review for symbolic regression!), and **[`scaling-group/agent-fluid`](https://github.com/scaling-group/agent-fluid)** (★0, `2026-10-08`, Apache-2.0, Julia fluid control logs): `Reference-Only` (`AutoSR`) / `Skip` (`SR-Scientist`, `agent-fluid`).

---

### 3C.2 Formal Mathematics & Lean 4 Autonomous Research Harnesses

#### 110. `HuggingMath/theorem-os-harness` (`TheoremOS`)
- **Repo:** [`HuggingMath/theorem-os-harness`](https://github.com/HuggingMath/theorem-os-harness)
- **Stars / Forks / Last Push / License:** ★7 / 3 forks / `2026-12-18` / AGPL-3.0
- **Category / Archetype:** Formal Math / Lean 4 Human-in-the-Loop Research Workbench & Modular Agent Runtime
- **Tech Stack & Agent Protocol:** **Lean 4 + Rust CLI (`rust-cli-v0.1.0`) + Web Workbench** (`app.theoremos.top`, WestlakeNLP). Modular agent runtime (M1–M5) coordinating mathematical proof tasks across agents with **zero-trust Lean 4 kernel verification**.
- **Features Touched (#1–#8):** `#1` (modular agent runtime), `#3` (coordinates proof attempts across multiple agents with full attempt replay), `#5` (interactive browser proof workbench + Rust CLI), `#8` (**CORE DIFFERENTIATOR: zero-trust kernel verification checking every candidate against the original unmodified Lean 4 statement — zero `sorry`/axiom smuggling!**).
- **What's Unique / Worth Studying in Source Code:** Purpose-built research IDE & harness specifically for formal Lean 4 research (not just a benchmark script): combines a Rust CLI, browser proof workbench, attempt replay archive, and zero-trust statement-integrity verification!
- **Low-Star / Fork Signal:** **7-star ultra-fresh WestlakeNLP gem (pushed `2026-12-18`)**.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Essential blueprint for integrating zero-trust Lean 4 formal verification and proof-attempt replay into our physics harness (#8).

#### 111. `Kdevos12/seshat` (`Seshat`)
- **Repo:** [`Kdevos12/seshat`](https://github.com/Kdevos12/seshat)
- **Stars / Forks / Last Push / License:** ★5 / 0 forks / `2026-12-13` / Apache-2.0
- **Category / Archetype:** Frugal Autonomous Math & Lean 4 Research Harness
- **Tech Stack & Agent Protocol:** **TypeScript** (`pnpm harness solve`, Lean 4 sandbox + certifier, multi-provider LLM APIs with upfront dollar cap `--max-usd`).
- **Features Touched (#1–#8):** `#1` (configurable API models), `#7` (**hash-chained immutable run journal** + static `RESULT.md` report), `#8` (**"Classical tools first, Lean as the judge"**: runs classical tactic batteries before calling any LLM; human signs formalized statement before spending dollars; short fresh LLM sessions; sandboxed kernel replay certification!).
- **What's Unique / Worth Studying in Source Code:** Exceptionally thoughtful engineering for a 5-star repo: (a) **human-signed formalization gate** (prevents the agent from proving a subtly wrong formalization of your English/LaTeX theorem!), (b) **classical-solver-first battery** before burning LLM tokens, (c) **pre-priced budget caps** per step, and (d) **hash-chained provenance journal**!
- **Low-Star / Fork Signal:** **5-star indie TypeScript gem (pushed `2026-12-13`, Apache-2.0)** — one of the smartest low-star discoveries of the entire study!
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Small, clean Apache-2.0 TypeScript codebase; audit its human-signed formalization gate, classical-first tactic battery, and hash-chained journal.

#### 112. `math-ai-org/mathcode` (`MathCode`)
- **Repo:** [`math-ai-org/mathcode`](https://github.com/math-ai-org/mathcode)
- **Stars / Forks / Last Push / License:** ★755 / 70 forks / `2026-12-17` / Apache-2.0
- **Category / Archetype:** Mathematical Coding Agent + Local WebUI + Lean 4 + Obsidian Knowledge Vault
- **Tech Stack & Agent Protocol:** Shell / WebUI (`lean-workspace/`, `plugins/`, MCP plugins, Python analysis tools). Default backend wraps **`codex` CLI** (macOS ARM64 & Linux x86_64).
- **Features Touched (#1–#8):** `#1` (Codex CLI + MCP plugins), `#5` (terminal + local WebUI with math & diagram rendering), `#6` (**stores verified theorems AND explicit assumptions, exploring theorem dependencies in Obsidian!**), `#8` (inspects Lean 4 proof goals, searches declarations, verifies completed proofs strictly via Lean kernel).
- **What's Unique / Worth Studying in Source Code:** Uniquely bridges **Feature #6 (visual theorem/assumption dependency exploration in Obsidian)** with **Feature #8 (strict Lean 4 proof verification + explicit assumption tracking + WebUI math/diagram rendering)**!
- **Low-Star / Fork Signal:** Fast-growing late-2026 Apache-2.0 math harness (★755, pushed `2026-12-17`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit its verified-theorem + explicit-assumption Obsidian vault export and WebUI math/Lean integration.

#### 113. `Sudo-RR/Physlib-knowledge-graph` (`PhysLib City`)
- **Repo:** [`Sudo-RR/Physlib-knowledge-graph`](https://github.com/Sudo-RR/Physlib-knowledge-graph)
- **Stars / Forks / Last Push / License:** ★0 / 0 forks / `2026-12-14` / Apache-2.0
- **Category / Archetype:** Visual Formal-Physics Knowledge Graph (Companion to `leanprover-community/physlib`)
- **Tech Stack & Agent Protocol:** JavaScript / Web (`schemas/`, `site/`, `tools/`, `docs/ARCHITECTURE.md`). Static/interactive city-metaphor map of formalized Lean 4 physics declarations.
- **Features Touched (#1–#8):** `#6` (**avoids the "force-directed graph hairball" via a structured spatial district/complex/building city layout with hierarchical import corridors!**), `#8` (source-linked Lean 4 `PhysLib` declarations, native signatures, API-map citations, revision-pinned module inventory).
- **What's Unique / Worth Studying in Source Code:** Directly relevant to solving the **knowledge-graph hairball problem** (#6) for theoretical physics: maps physics subjects → spatial districts, source modules → complexes, mathematical roles → buildings, and Lean dependencies → hierarchical transit corridors, with explicit "missing evidence stays visibly unavailable" epistemic hygiene!
- **Low-Star / Fork Signal:** **0-star hidden gem (pushed `2026-12-14`, Apache-2.0)**!
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Audit `schemas/` and `docs/ARCHITECTURE.md` for non-hairball spatial visualization of physics dependencies.

#### 114. Additional Verified Lean 4 Proving Infrastructure & Physics Formalization Repos (Compact Verified Block)
- **[`leanprover-community/physlib`](https://github.com/leanprover-community/physlib)** (★979 / F:296 / `2026-12-18` / Apache-2.0 / Lean 4): Community formal physics library in Lean 4; notably already ships `AGENTS.md`, `.claude/`, and `AI-POLICY.md` (`#8`; `Reference-Only`).
- **[`lean-dojo/LeanDojo-v2`](https://github.com/lean-dojo/LeanDojo-v2)** (★175 / F:27 / `2026-12-17` / MIT / Python, replaces deprecated [`lean-dojo/LeanDojo`](https://github.com/lean-dojo/LeanDojo) ★862) + **[`lean-dojo/LeanAgent`](https://github.com/lean-dojo/LeanAgent)** (★93 / F:24 / `2025-06-13` / None): End-to-end Lean 4 tracing, **Pantograph** step-by-step goal inspection, lifelong theorem database (`dynamic_database.py`), and curriculum learning (`#6, #8`; `Reference-Only`).
- **[`lean-dojo/LeanCopilot`](https://github.com/lean-dojo/LeanCopilot)** (★1,361 / F:130 / `2026-11-16` / MIT / Lean+C++): Native in-Lean tactics (`suggest_tactics`, `search_proof`, `select_premises`) (`#8`; `Reference-Only`).
- **[`lean-dojo/TorchLean`](https://github.com/lean-dojo/TorchLean)** (★271 / F:30 / `2026-12-17` / MIT / Lean 4+C): Unified Lean 4 framework for typed tensor/numerical specification, execution, and verification + Blueprint guide (`#6, #8`; `Reference-Only`).
- **[`AxiomMath/axiom-lean-engine`](https://github.com/AxiomMath/axiom-lean-engine)** (`AXLE`, ★203 / F:28 / `2026-12-16` / MIT / Python): High-performance Lean 4.37 verification & metaprogramming API/CLI — **ships updated `Physlib` environment support as of Dec 16, 2026**! (`#8`; `Reference-Only` — great hosted/local verification backend).
- **[`project-numina/kimina-lean-server`](https://github.com/project-numina/kimina-lean-server)** (★224 / F:41 / `2026-01-11` / MIT / Python+Docker): High-throughput parallel Lean 4 verification server + Python client SDK (`#2, #8`; `Reference-Only` — ideal self-hosted Lean check server for parallel subagents).
- **[`VeryMath/AI4Math-Lean-Agents`](https://github.com/VeryMath/AI4Math-Lean-Agents)** (★9 / F:2 / `2026-12-10` / MIT / Python+MD): Coding-agent-first Lean 4 formalization & proof-repair skills across **Claude Code, Codex, Cursor, OpenCode, and Gemini CLI** (`#1, #8`; `Reference-Only`).
- **[`harmonic-ai/aristotle`](https://github.com/harmonic-ai/aristotle)** (★3 / F:1 / `2026-12-18` / Custom / Python+`.claude-plugin`+Docker): Harmonic's CLI/Claude plugin that points at a code project, states a property, writes Lean itself, and returns a proof or counterexample (`#1, #8`; `Reference-Only`).
- **[`princeton-pli/Goedel-Prover-V3`](https://github.com/princeton-pli/Goedel-Prover-V3)** (★28 / F:3 / `2026-12-04` / Apache-2.0 / Python+Apptainer+`lean_server/`): Next-gen Lean 4 prover operating like a coding agent inside an Apptainer/HPC-friendly sandbox! (`#2, #8`; `Reference-Only`). *(Earlier model releases: [`Goedel-LM/Goedel-Prover-V2`](https://github.com/Goedel-LM/Goedel-Prover-V2) ★206, [`deepseek-ai/DeepSeek-Prover-V2`](https://github.com/deepseek-ai/DeepSeek-Prover-V2) ★1,340, [`deepseek-ai/DeepSeek-Prover-V1.5`](https://github.com/deepseek-ai/DeepSeek-Prover-V1.5) ★599 — `Skip`, model/prover baselines rather than workspaces.)*
- **[`ShirleyLIYuxin/Lean4PHYS`](https://github.com/ShirleyLIYuxin/Lean4PHYS)** (★24 / F:8 / `2026-03-20` / None / Lean 4, ICLR 2026): College-level physics unit systems & `LeanPhysBench` (`#8`; `Skip` — benchmark).
- **[`Kernel-Science/agentic-physics-cli`](https://github.com/Kernel-Science/agentic-physics-cli)** (★0 / F:0 / `2026-10-25` / MIT / TypeScript+Claude skill): Thin CLI client for hosted `agentic-physics.com` Lean 4 + Physlib proving (`#1, #8`; `Skip` — hosted SaaS client).

---

## Pillar 4: Curated Awesome-Lists, Skill Libraries, Topic Mining & Verification Audit

### 4.1 Verified Curated Awesome-Lists & Scientific Skill Hubs (14 Repos)

| Repo | Stars | Forks | Last Push | License | Focus & Unique Discovery Value |
| :--- | ---: | ---: | :---: | :--- | :--- |
| [`K-Dense-AI/scientific-agent-skills`](https://github.com/K-Dense-AI/scientific-agent-skills) | 60,931 | 5,302 | 2026-12-14 | MIT | Massive skill catalog (140+ scientific skills & 100+ databases) for turning coding agents into AI scientists. |
| [`Orchestra-Research/AI-Research-SKILLs`](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 15,308 | 1,062 | 2026-10-11 | MIT | 86 cross-agent skills (Claude Code/Codex/Gemini) including two-loop autoresearch orchestration (inner optimization + outer synthesis). |
| [`google-deepmind/science-skills`](https://github.com/google-deepmind/science-skills) | 3,855 | 439 | 2026-11-10 | Apache-2.0 | Google DeepMind's official agentic science skills for grounding and token efficiency. |
| [`webfuse-com/awesome-autoresearch`](https://github.com/webfuse-com/awesome-autoresearch) *(redir. from `alvinreal/awesome-autoresearch`)* | 2,629 | 209 | 2026-09-21 | CC0-1.0 | Highest-signal index of Karpathy-descendant harnesses, multi-agent loops, and domain adaptations. |
| [`ai4s-research/awesome-ai-for-science`](https://github.com/ai4s-research/awesome-ai-for-science) *(redir. from `ai-boost/awesome-ai-for-science`)* | 2,157 | 323 | 2026-12-18 | MIT | Massive daily-updated encyclopedia (256 KB) tracking the entire H2 2026 Claude-Science workbench wave, physics/Lean agents, and SciML. |
| [`WecoAI/awesome-autoresearch`](https://github.com/WecoAI/awesome-autoresearch) | 1,087 | 82 | 2026-12-08 | CC0-1.0 | Unique focus on **verifiable optimization traces**, progress charts, reward-hacking writeups, and recursive self-improvement. |
| [`InternScience/Awesome-Scientific-Skills`](https://github.com/InternScience/Awesome-Scientific-Skills) | 629 | 68 | 2026-08-13 | MIT | Curated scientific `SKILL.md` ecosystem index. |
| [`Gloriaameng/Awesome-Agent-Harness`](https://github.com/Gloriaameng/Awesome-Agent-Harness) | 469 | 76 | 2026-12-14 | CC-BY-4.0 | First systematic survey dedicated to **LLM agent harnesses** (168 references, 34 evidence-coded systems, 30 evaluations). |
| [`TaoJinkai/Awesome-RSI4Science`](https://github.com/TaoJinkai/Awesome-RSI4Science) | 416 | 2 | 2026-12-16 | CC0-1.0 | Roadmap of recursive self-improvement in AI for science. |
| [`K-Dense-AI/science-superpowers`](https://github.com/K-Dense-AI/science-superpowers) | 390 | 43 | 2026-09-13 | Custom | Composable computational-science methodology skills emphasizing **pre-registration & reproducible workspaces** (#7, #8!). |
| [`ResearAI/Awesome-AI-Scientist`](https://github.com/ResearAI/Awesome-AI-Scientist) | 316 | 31 | 2025-10-31 | Apache-2.0 | Structured literature survey across Knowledge Acquisition → Idea Gen → Verification → Review. |
| [`AI4Scientist/awesome-autoresearch`](https://github.com/AI4Scientist/awesome-autoresearch) | 196 | 36 | 2026-12-18 | None | Updated daily (`2026-12-18`); best functional taxonomy splitting End-to-End Systems vs. Research Platforms/IDEs vs. Experiment Automation (115 linked GitHub repos). |
| [`zoedsy/awesome-science-agents`](https://github.com/zoedsy/awesome-science-agents) | 92 | 13 | 2026-12-15 | MIT/CC0 | Interactive bilingual Science Agent Atlas with rich Physical Sciences & self-evolving agent sections. |
| [`einwangxm/Awesome_Scientific_Agent`](https://github.com/einwangxm/Awesome_Scientific_Agent) | 84 | 7 | 2026-08-25 | Apache-2.0 | TPAMI survey taxonomy classifying 68 scientific agents by Autonomy Level (Assistant/Partner/Avatar). |

### 4.2 GitHub Topic & Fork-Network Discovery Notes
- **Topic landscape sizes observed (`2026-12-19`):** `topic:agent-harness` (`612` repos in 5–500★ band alone — explosive 2026 category), `topic:autoresearch` (`118` repos in 5–500★ band; `3,851` total matching `"autoresearch"`), `topic:ai-scientist` (`71` repos in 5–500★ band).
- **Highest-yield discovery channel for hidden gems:** Comparing GitHub forks via `repos/{owner}/{repo}/compare/{default}...{fork_owner}:{fork_branch}` rather than trusting star counts. Every single breakthrough customization of `alphaXiv/OpenResearch` (`SUPERustam/OpenResearch` hypothesis tree, `zangzelin/TR-Research` batch view, `soul667/OpenResearch` viewer sandbox, `gardoslab/OpenResearch` SGE HPC, `polats/crux` merge playbook, `krzkapera/OpenResearch` ACP/Slurm hardening) had **0 to 4 stars** and would have been completely invisible to star-sorted search!

### 4.3 Transparent Verification Audit — Renamed & Non-Existent Repos Checked
To prevent downstream Phase 2 agents from chasing dead links or hallucinated names, every candidate name checked that redirected or returned HTTP 404 on `2026-12-19` is logged here:
- **Verified Redirects (use canonical names above):** `AstroPilot-AI/Denario` → `Denario-AI/Denario`; `InternScience/InternAgent` → `InternScience/SageAgent`; `skyllwt/AutoSci` → `PKU-DAIR/AutoSci`; `alvinreal/awesome-autoresearch` → `webfuse-com/awesome-autoresearch`; `ai-boost/awesome-ai-for-science` → `ai4s-research/awesome-ai-for-science`; `openags/auto-research` → `openags/auto-researcher`; `iii-hq/n-autoresearch` → `iii-experimental/n-autoresearch`; `SixSentences/sixsentences` → `SomnaiseResearch/sixsentences`; `MatthewZMD/agent-digivolve-harness` → `MatthewZMD/agent-digivolve-harness-loop`; `google/adk-samples` → `google/adk-recipes`.
- **Verified HTTP 404 (not publicly available under these exact slugs as of `2026-12-19`):** `Leeroo-AI/kapso`, `AutoX-AI-Labs/AutoR`, `pzqpzq/Principia`, `xqh19970407/PhysAgent`. (Do **not** schedule these for Phase 2 cloning unless updated public URLs appear.)
