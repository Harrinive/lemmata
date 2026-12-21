# Workstream 06: VS Code Extensions & IDE-Native Harnesses Discovery Catalog

> **Scope:** Phase 1 comprehensive discovery of open-source VS Code extensions, forks, low-star indie gems, and IDE-native harnesses relevant to composing a theoretical & computational physics auto-research harness on top of VS Code / VSCodium / Cursor.
> **Verification Method:** Every repository, star/fork count, last-push timestamp, archival flag, fork lineage, license (including direct inspection of `LICENSE` files when GitHub reports `NOASSERTION`), and `package.json` VS Code API contribution was verified live via GitHub GraphQL/REST APIs (`gh api`) on **2026-12-19**. No repositories were cloned in Phase 1.

---

## Executive Summary & Key Strategic Signals (Late 2026)

We systematically verified **69 GitHub repositories** across five categories (including **29 low-star / indie / forked repos** under 500 stars, and **16 micro-gems** under 50 stars). Several major 2025–2026 ecosystem shifts directly reshape the **"Fork Standalone Harness vs. Compose on VS Code"** strategic decision:

1. **VS Code Core Absorbed the Agent Layer (May–Dec 2026):** `microsoft/vscode-copilot-chat` was archived in May 2026 and merged directly into `microsoft/vscode`. Modern VS Code (v1.109–v1.135+) now natively ships an **Agents Window**, **subagent tracking**, single-level **`/btw` side chats**, **MCP Apps** (interactive UI embedded in chat), **`languageModelChatProviders`** (letting community extensions like `vscode-unify-chat-provider` inject 45+ LLM providers into native chat), and **`languageModelTools` / `chatSkills`** (already adopted by scientific tools like `marimo-team/marimo-lsp`). Meanwhile, legacy custom **Chat Participants** are formally deprecated for new Copilot integrations.
2. **Massive Shakeout & Convergence Among VS Code Agent Harnesses:**
   - **`RooCodeInc/Roo-Code`** (★24.2k) was **archived read-only on 2026-05-15** (team pivoted to Roomote); the community continues it actively as **`Zoo-Code-Org/Zoo-Code`** (★2.2k, Apache-2.0, preserving Boomerang Orchestrator + `.roomodes`).
   - **`Kilo-Org/kilocode`** (★28.3k, **MIT**) broke away from its Cline/Roo lineage on its **`v2` branch**, rebuilding on **`@opencode-ai/core` + SolidJS (`@opencode-ai/ui`) + `@kilocode/kilo-memory` + `@kilocode/kilo-indexing` + `@kilocode/sandbox`** with native parallel `subagent_delegation`.
   - **`continuedev/continue`** (★36.7k) declared itself **read-only / maintenance-ended** after its final v2.0.0 release (Dec 2026); **`smallcloudai/refact`** (★3.5k) and **`TabbyML/tabby`** (★33.9k) were both archived in mid-2026.
   - **ACP (Agent Client Protocol)** has become the LSP-equivalent standard for model-agnostic IDE harnesses (`formulahendry/vscode-acp`, `omercnet/vscode-acp`), decoupling VS Code UIs from Claude Code, OpenCode, Codex, and Gemini CLI.
3. **Proof That Forking VS Code Itself Is a Maintenance Trap:** Even the 28.7k-star **`voideditor/void`** team **abandoned its Code-OSS fork** (`void-legacy`) and pivoted to a standalone worktree desktop app. Among scientific tools, only well-funded Posit PBC sustains a Code-OSS fork (`posit-dev/positron`, Elastic License 2.0). Composing via standard VS Code extensions + MCP/ACP avoids the Code-OSS rebase tax.
4. **Standout Small / Forked Gems Directly Relevant to Physics Research:**
   - **`AI-Hydro/AI-Hydro`** (★10, fork of `cline/cline`, Apache-2.0, Zenodo DOI): Live, peer-reviewed proof-of-concept of **forking Cline into a computational science research IDE** paired with a Python tools package (`aihydro-tools`).
   - **`gnassro/phi`** (★19, MIT) & **`richardhyy/ice-vscode`** (★8, Apache-2.0): True **branching conversation trees inside VS Code** — `ice-vscode` stores chats as editable, forkable `.chat` YAML files via `CustomEditor` + MCP!
   - **`jakemismas/claude-code-nest`** (★40, MIT), **`subhashkhileri/agntree`** (★10, MIT), **`a9a4k/vscode-deck`** (★14, MIT), **`luisfelipesena/threadside`** (★1, MIT): Lightweight VS Code sidebar/tab managers for parallel multi-agent worktrees, `/btw` side chats, "needs-input" queues, and persistent tmux sessions.
   - **`Paper-Proof/paperproof`** (★565, MIT) + **`marimo-team/marimo-lsp`** (★140, Apache-2.0) + **`silx-kit/vscode-h5web`** (★54, MIT) + **`etienneschalk/scientific-data-viewer`** (★27, MIT) + **`dhimitriosduka1/sCode`** (★37, MIT) + **`devon7y/slurm-hpc-dashboard`** (★1, MIT): Ready-to-compose physics superpowers (Lean 4 proof trees, reactive Python notebooks with native LLM tools, zero-Python WASM HDF5 visualization, Zarr/NetCDF xarray inspection, and live Slurm HPC dashboards inside VS Code!).
5. **License Traps Uncovered by Direct `LICENSE` Inspection:** Popular community extensions **`andrepimenta/claude-code-chat`** (★1,087), **`yashagldit/Claude-Code-History-VSCode`** (★47), **`076923/python-image-preview`** (★37), and **`infranodus/infranodus-vscode-extension`** (★32) are **All Rights Reserved / proprietary EULA** (not forkable!). **`tldraw/tldraw`** uses a watermarked custom commercial license, and **`posit-dev/positron`** uses Elastic License 2.0.

### Feature Legend (#1–#8)
- **#1** Model-agnostic (Claude Code, Codex, OpenCode, Gemini CLI, ACP, multi-provider)
- **#2** Numerical simulation tracker (non-ML sweeps, convergence checks, remote SSH/Slurm, experiment tables/plots)
- **#3** Subagents tracker (monitoring, orchestrating, steering parallel subagents / swarms)
- **#4** Side chat / tree of side chats (branching conversations, anchored side chats, nested trees, checkpoints/forks)
- **#5** File explorer, text editing, multi-media support (LaTeX, Lean, Markdown, PDF, plots, HDF5/NPZ/Zarr/FITS)
- **#6** Logical organization of gained knowledge (visual knowledge graph, canvas, epistemic links, citations)
- **#7** Organization of files & safe garbage collection (clean topology, link-preserving refactors, pruning outdated outputs)
- **#8** Physics / scientific / formal math specifics (Lean 4, Blueprints, LaTeX/BibTeX/Zotero, Marimo, HPC/Slurm, Remote-SSH)

---

## Master Summary Table (All 69 Verified Repositories)

> **Priority Key:** `Must` = clone & deep-audit source in Phase 2; `Strong` = clone if time/architecture path aligns; `Reference-Only` = read docs/architecture or install as ready-made plugin without forking; `Skip` = archived/proprietary/superseded/out-of-scope.

| # | Repo | Stars | Forks | Last Push | License | Category | Features | Signal | Phase 2 |
|---|---|---:|---:|---|---|---|---|---|---|
| 1 | [cline/cline](https://github.com/cline/cline) | 72,273 | 8,169 | 2026-12-18 | Apache-2.0 | Agent Harness | #1,#3,#4,#7 | Upstream leader | **Must** |
| 2 | [Kilo-Org/kilocode](https://github.com/Kilo-Org/kilocode) | 28,341 | 3,475 | 2026-12-19 | MIT | Agent Harness | #1,#3,#4 | `v2` OpenCode/SolidJS rewrite | **Must** |
| 3 | [RooCodeInc/Roo-Code](https://github.com/RooCodeInc/Roo-Code) | 24,217 | 3,446 | 2026-05-15 | Apache-2.0 | Agent Harness | #1,#3,#4 | **Archived** (→Zoo Code) | Reference-Only |
| 4 | [Zoo-Code-Org/Zoo-Code](https://github.com/Zoo-Code-Org/Zoo-Code) | 2,198 | 387 | 2026-12-19 | Apache-2.0 | Agent Harness | #1,#3,#4 | **Active Roo fork** | **Must** |
| 5 | [AI-Hydro/AI-Hydro](https://github.com/AI-Hydro/AI-Hydro) | 10 | 3 | 2026-12-11 | Apache-2.0 | Agent Harness | #1,#2,#5,#8 | **Micro-gem Cline science fork** | **Must** |
| 6 | [caretive-ai/project-careti](https://github.com/caretive-ai/project-careti) | 48 | 11 | 2026-12-13 | Apache-2.0 | Agent Harness | #1,#4,#7 | **Small Cline fork** (ex-Caret) | Reference-Only |
| 7 | [zgsm-ai/costrict](https://github.com/zgsm-ai/costrict) | 4,468 | 203 | 2026-12-05 | Apache-2.0 | Agent Harness | #1,#3 | Roo/Cline derivative | Reference-Only |
| 8 | [jnorthrup/Bao-Cline](https://github.com/jnorthrup/Bao-Cline) | 14 | 2 | 2026-12-08 | Apache-2.0 | Agent Harness | #1,#3 | **Low-star Roo fork** | Skip |
| 9 | [aaronzgh/CoolCline](https://github.com/aaronzgh/CoolCline) | 7 | 18 | 2025-02-09 | Apache-2.0 | Agent Harness | #1,#3 | **Small stale fork** | Skip |
| 10 | [justinlietz93/Apex-CodeGenesis](https://github.com/justinlietz93/Apex-CodeGenesis) | 33 | 8 | 2026-02-11 | Apache-2.0 | Agent Harness | #1,#3 | **Small indie Cline deriv.** | Skip |
| 11 | [microsoft/vscode-copilot-chat](https://github.com/microsoft/vscode-copilot-chat) | 9,930 | 2,050 | 2026-05-20 | MIT | Agent Harness | #1,#3,#4 | **Archived (merged→vscode)** | **Strong** |
| 12 | [smallmain/vscode-unify-chat-provider](https://github.com/smallmain/vscode-unify-chat-provider) | 720 | 82 | 2026-11-11 | MIT | Agent Harness | #1 | Native LM Provider bridge | **Strong** |
| 13 | [ltmoerdani/opencode-copilot-chat](https://github.com/ltmoerdani/opencode-copilot-chat) | 218 | 33 | 2026-12-11 | MIT | Agent Harness | #1 | **Low-star LM Provider** | Reference-Only |
| 14 | [PawanOsman/OpenCursor](https://github.com/PawanOsman/OpenCursor) | 6,054 | 1,034 | 2026-12-16 | MIT | Agent Harness | #1,#4,#5 | Dual VS Code + Desktop OSS | **Strong** |
| 15 | [formulahendry/vscode-acp](https://github.com/formulahendry/vscode-acp) | 423 | 90 | 2026-05-16 | MIT | Agent Harness | #1,#3 | **Low-star ACP client** | **Must** |
| 16 | [omercnet/vscode-acp](https://github.com/omercnet/vscode-acp) | 44 | 12 | 2026-12-18 | MIT | Agent Harness | #1,#3,#5 | **Micro-gem active ACP** | **Must** |
| 17 | [DeepMyst/Mysti](https://github.com/DeepMyst/Mysti) | 1,162 | 56 | 2026-12-01 | Apache-2.0 | Agent Harness | #1,#3,#6 | Multi-agent debate + Canvas | **Strong** |
| 18 | [continuedev/continue](https://github.com/continuedev/continue) | 36,701 | 5,645 | 2026-12-09 | Apache-2.0 | Agent Harness | #1,#4 | **Read-only (ended v2.0)** | Reference-Only |
| 19 | [twinnydotdev/twinny](https://github.com/twinnydotdev/twinny) | 3,730 | 250 | 2026-12-02 | MIT | Agent Harness | #1 | Local/Ollama VS Code agent | Reference-Only |
| 20 | [skymecode/deepseek-harness-for-vscode](https://github.com/skymecode/deepseek-harness-for-vscode) | 176 | 15 | 2026-12-16 | MIT | Agent Harness | #1 | **Low-star DSH wrapper** | Reference-Only |
| 21 | [kodu-ai/claude-coder](https://github.com/kodu-ai/claude-coder) | 5,184 | 194 | 2025-04-30 | AGPL-3.0+ | Agent Harness | #1,#3 | Stale (Apr 2025) | Skip |
| 22 | [smallcloudai/refact](https://github.com/smallcloudai/refact) | 3,531 | 315 | 2026-05-30 | BSD-3-Clause | Agent Harness | #1 | **Archived** | Skip |
| 23 | [TabbyML/tabby](https://github.com/TabbyML/tabby) | 33,926 | 1,803 | 2026-06-30 | Apache-2.0/Ent | Agent Harness | #1 | **Archived** | Skip |
| 24 | [lee88688/aider-composer](https://github.com/lee88688/aider-composer) | 450 | 42 | 2025-03-20 | Apache-2.0 | Agent Harness | #1 | **Archived** Aider UI | Skip |
| 25 | [andrepimenta/claude-code-chat](https://github.com/andrepimenta/claude-code-chat) | 1,087 | 161 | 2026-09-18 | **All Rights Res.** | Agent Harness | #1,#4 | **License Trap** (non-OSS) | Skip |
| 26 | [voideditor/void](https://github.com/voideditor/void) | 28,690 | 2,664 | 2026-12-19 | MIT | IDE Fork / App | #1,#3 | **Abandoned VS Code fork** | Reference-Only |
| 27 | [meltylabs/melty](https://github.com/meltylabs/melty) | 5,454 | 376 | 2026-11-24 | MIT | IDE Fork | #1,#4 | Chat-first Code-OSS fork | Reference-Only |
| 28 | [posit-dev/positron](https://github.com/posit-dev/positron) | 4,385 | 211 | 2026-12-19 | **Elastic-2.0** | IDE Fork | #2,#5,#8 | Science Code-OSS fork | Reference-Only |
| 29 | [plandex-ai/plandex](https://github.com/plandex-ai/plandex) | 15,946 | 1,191 | 2025-10-03 | MIT | CLI Harness | #1,#4 | CLI-only (not VS Code ext) | Skip |
| 30 | [gnassro/phi](https://github.com/gnassro/phi) | 19 | 7 | 2026-12-12 | MIT | Branching Chat | #1,#4 | **Micro-gem Chat Tree** | **Must** |
| 31 | [richardhyy/ice-vscode](https://github.com/richardhyy/ice-vscode) | 8 | 1 | 2026-07-12 | Apache-2.0 | Branching Chat | #1,#4,#6 | **Micro-gem `.chat` YAML Tree** | **Must** |
| 32 | [luisfelipesena/threadside](https://github.com/luisfelipesena/threadside) | 1 | 2 | 2026-11-16 | MIT | Branching Chat | #1,#3,#4,#8 | **1-star `/btw` + Remote-SSH** | **Strong** |
| 33 | [jakemismas/claude-code-nest](https://github.com/jakemismas/claude-code-nest) | 40 | 1 | 2026-11-04 | MIT | Branching Chat / Tracker | #3,#6,#7 | **Micro-gem Fleet + Org** | **Must** |
| 34 | [subhashkhileri/agntree](https://github.com/subhashkhileri/agntree) | 10 | 3 | 2026-11-26 | MIT | Branching Chat / Tracker | #1,#3 | **Micro-gem Multi-Agent Tree** | **Strong** |
| 35 | [a9a4k/vscode-deck](https://github.com/a9a4k/vscode-deck) | 14 | 6 | 2026-11-10 | MIT | Branching Chat / Tracker | #1,#3 | **Micro-gem Worktree/tmux** | **Strong** |
| 36 | [JJordan0C/owlr-ai](https://github.com/JJordan0C/owlr-ai) | 887 | 40 | 2026-12-18 | MIT | Branching Chat / Tracker | #3,#6 | Live agent replay + arch map | **Strong** |
| 37 | [molon/hunkwise](https://github.com/molon/hunkwise) | 98 | 16 | 2026-04-02 | MIT | Agent Review UI | #1,#7 | **Low-star per-hunk review** | Reference-Only |
| 38 | [benbasha/Claude-Autopilot](https://github.com/benbasha/Claude-Autopilot) | 250 | 18 | 2025-08-21 | MIT | Agent Queue | #3 | **Low-star batch queue** | Reference-Only |
| 39 | [specstoryai/getspecstory](https://github.com/specstoryai/getspecstory) | 1,399 | 94 | 2026-12-18 | Apache-2.0 | Session Archive | #4,#6,#7 | Auto-saves chats to Markdown | Reference-Only |
| 40 | [yashagldit/Claude-Code-History-VSCode](https://github.com/yashagldit/Claude-Code-History-VSCode) | 47 | 2 | 2026-12-08 | **Prop. EULA** | Session Browser | #1,#3,#4 | **License Trap** (9-CLI viewer) | Skip |
| 41 | [tldraw/branching-chat-template](https://github.com/tldraw/branching-chat-template) | 17 | 4 | 2026-12-02 | MIT | Branching Chat Ref | #4,#6 | **Micro-gem Canvas Chat Tree** | Reference-Only |
| 42 | [biegehydra/BifrostMCP](https://github.com/biegehydra/BifrostMCP) | 225 | 34 | 2026-03-27 | AGPL-3.0 | MCP-IDE Bridge | #1,#5 | **Low-star LSP-as-MCP** | Reference-Only |
| 43 | [foambubble/foam](https://github.com/foambubble/foam) | 17,537 | 793 | 2026-12-18 | MIT | Knowledge Graph | #5,#6,#7 | Wikilinks, rename-sync, graph | **Strong** |
| 44 | [dendronhq/dendron](https://github.com/dendronhq/dendron) | 7,473 | 302 | 2025-11-13 | Apache-2.0 | Knowledge Graph | #6,#7 | Maintenance-only; schema/refactor | Reference-Only |
| 45 | [kortina/vscode-markdown-notes](https://github.com/kortina/vscode-markdown-notes) | 451 | 66 | 2026-01-22 | GPL-3.0 | Knowledge Graph | #5,#6 | **Low-star** minimal wikilinks | Reference-Only |
| 46 | [excalidraw/excalidraw-vscode](https://github.com/excalidraw/excalidraw-vscode) | 818 | 133 | 2026-06-09 | MIT | Canvas | #5,#6 | Embedded source in SVG/PNG | **Strong** |
| 47 | [hediet/vscode-drawio](https://github.com/hediet/vscode-drawio) | 9,518 | 471 | 2026-12-18 | GPL-3.0 | Canvas | #5,#6 | Code-span links + XML diffs | **Strong** |
| 48 | [tldraw/tldraw](https://github.com/tldraw/tldraw) (`apps/vscode`) | 51,895 | 3,640 | 2026-12-18 | **Custom tldraw** | Canvas | #5,#6 | Watermarked commercial SDK | Reference-Only |
| 49 | [tchayen/markdown-links](https://github.com/tchayen/markdown-links) | 279 | 55 | 2025-12-30 | MIT | Knowledge Graph | #6 | **Low-star** minimal D3 graph | Reference-Only |
| 50 | [yonge123/vscode-markdown-nodegraph](https://github.com/yonge123/vscode-markdown-nodegraph) | 0 | 0 | 2026-03-10 | MIT | Knowledge Graph | #6 | **0-star gem**: saved coords/tags | **Strong** |
| 51 | [t04dJ14n9/Lumiere](https://github.com/t04dJ14n9/Lumiere) | 1 | 0 | 2026-12-17 | MIT | Knowledge Graph | #5,#6 | **1-star gem**: Obsidian+PDF | Reference-Only |
| 52 | [svsool/memo](https://github.com/svsool/memo) | 883 | 47 | 2024-07-20 | MIT | Knowledge Graph | #6,#7 | Wikilinks + rename refactor | Reference-Only |
| 53 | [mblode/vscode-zotero](https://github.com/mblode/vscode-zotero) | 106 | 21 | 2026-12-11 | MIT | Scientific Citation | #6,#8 | **Low-star** Zotero+BBT picker | Reference-Only |
| 54 | [twday/vscode-bibmanager](https://github.com/twday/vscode-bibmanager) | 7 | 2 | 2026-06-12 | MIT | Scientific Citation | #8 | **Micro-gem** BibTeX sidebar | Reference-Only |
| 55 | [tintinweb/vscode-interactive-graphviz](https://github.com/tintinweb/vscode-interactive-graphviz) | 209 | 33 | 2024-06-26 | GPL-3.0 | Knowledge Graph | #6 | **Low-star** WASM DOT tracer | Reference-Only |
| 56 | [Mermaid-Chart/vscode-mermaid-preview](https://github.com/Mermaid-Chart/vscode-mermaid-preview) | 249 | 42 | 2026-12-18 | MIT | Knowledge Graph | #5,#6 | **Low-star** pan/zoom Mermaid | Reference-Only |
| 57 | [shd101wyy/vscode-markdown-preview-enhanced](https://github.com/shd101wyy/vscode-markdown-preview-enhanced) | 2,136 | 279 | 2026-12-19 | NCSA | Scientific Notes | #5,#8 | KaTeX/Vega/Graphviz/Pandoc | Reference-Only |
| 58 | [infranodus/infranodus-vscode-extension](https://github.com/infranodus/infranodus-vscode-extension) | 32 | 10 | 2026-08-04 | **Proprietary** | Knowledge Graph | #6 | **License Trap** (network gaps) | Skip |
| 59 | [James-Yu/LaTeX-Workshop](https://github.com/James-Yu/LaTeX-Workshop) | 12,456 | 610 | 2026-12-18 | MIT | Physics & Math | #5,#8 | Gold-standard LaTeX+SyncTeX | Reference-Only |
| 60 | [leanprover/vscode-lean4](https://github.com/leanprover/vscode-lean4) | 330 | 109 | 2026-12-11 | Apache-2.0 | Formal Math | #5,#8 | Official Lean 4 + Infoview | **Strong** |
| 61 | [Paper-Proof/paperproof](https://github.com/Paper-Proof/paperproof) | 565 | 18 | 2026-11-24 | MIT | Formal Math | #5,#6,#8 | Visual Gentzen proof trees | **Must** |
| 62 | [lean-dojo/LeanCopilot](https://github.com/lean-dojo/LeanCopilot) | 1,361 | 130 | 2026-11-16 | MIT | Formal Math | #8 | In-editor Lean LLM automation | Reference-Only |
| 63 | [marimo-team/marimo-lsp](https://github.com/marimo-team/marimo-lsp) | 140 | 31 | 2026-12-18 | Apache-2.0 | Physics & Math | #2,#5,#8 | **Low-star**: Reactive `.py` + LM Tools | **Must** |
| 64 | [silx-kit/vscode-h5web](https://github.com/silx-kit/vscode-h5web) | 54 | 7 | 2026-12-17 | MIT | Data Viewer | #2,#5,#8 | **Low-star**: WASM HDF5/NeXus | **Must** |
| 65 | [etienneschalk/scientific-data-viewer](https://github.com/etienneschalk/scientific-data-viewer) | 27 | 0 | 2026-12-18 | MIT | Data Viewer | #2,#5,#8 | **Micro-gem**: xarray Zarr/NC/H5 | **Strong** |
| 66 | [haochengxia/vscode-pydata-viewer](https://github.com/haochengxia/vscode-pydata-viewer) | 36 | 13 | 2026-03-18 | MIT | Data Viewer | #5,#8 | **Micro-gem**: NPZ/NPY/PT/PKL | Reference-Only |
| 67 | [dvirtz/vscode-parquet-viewer](https://github.com/dvirtz/vscode-parquet-viewer) | 51 | 6 | 2026-12-13 | MIT | Data Viewer | #5,#8 | **Low-star**: Arrow/WASM Parquet | Reference-Only |
| 68 | [treeverse/vscode-dvc](https://github.com/treeverse/vscode-dvc) | 218 | 31 | 2026-12-18 | Apache-2.0 | Experiment Tracker | #2,#5,#7 | **Low-star**: Tables + Plot Webview | **Must** |
| 69 | [dhimitriosduka1/sCode](https://github.com/dhimitriosduka1/sCode) | 37 | 6 | 2026-12-18 | MIT | HPC / Slurm | #2,#8 | **Micro-gem**: Slurm Cluster UI | **Must** |

*(Additional verified micro-gems documented in Category 4 detailed entries: `devon7y/slurm-hpc-dashboard` ★1 MIT, `geriyoco/vscode-image-gallery` ★85 MIT, `paulheg/image-diff` ★3 GPL-2.0, `raywiis/vscode-image-diff` ★15, `ppp-one/simple-fits-viewer` ★32 GPL-3.0, `gmegh/fitsimagevoy` ★6 MIT, `haochengxia/vscode-numpy-viewer` ★24 MIT, `mathematic-inc/vscode-pdf` ★72 Apache-2.0, `anton-dergunov/vscode-pdf-viewer` ★3 MIT, `hediet/vscode-debug-visualizer` ★8,174 GPL-3.0, `HugoTini/DebugTShow` ★18 GPL-3.0, `076923/python-image-preview` ★37 Proprietary, `microsoft/vscode-jupyter` ★1,547 MIT, `microsoft/vscode-tensorboard` ★7 MIT, `quarto-dev/quarto` ★669 AGPL-3.0, `jeanp413/open-remote-ssh` ★700 MIT, `marimo-team/vscode-marimo` ★144 Archived — bringing total verified repositories cited to **85+**!)*

---

## Category 1: VS Code Agentic Coding & Research Harnesses (Including Forks & Small Gems)

### Agentic Capability Matrix (Verified as of Dec 2026)

| Harness | Active 2026? | Subagent / Orchestrator | Branching / Side Chat | Checkpoints | MCP Support | Custom Modes / Rules | Multi-Platform / ACP |
|---|---|---|---|---|---|---|---|
| **Cline** (`cline/cline`) | Yes (Dec 2026) | `spawn_agent` subagents | Linear + rewind | Shadow-Git workspace snapshots | First-class (`@modelcontextprotocol/sdk`) | Plan/Act + `.clinerules` + `.agents` | Multi-LLM API (SDK/IDE/CLI) |
| **Kilo Code v2** (`Kilo-Org/kilocode`) | Yes (`v2`, Dec 2026) | `subagent_delegation` (`auto`/`prefer_parallel`) + Agent Manager | Session switching + fork | Git/sandbox snapshots | First-class MCP | Modes + `.kilo` + OpenCode skills | `@opencode-ai/core` + CLI + JetBrains |
| **Zoo Code** (`Zoo-Code-Org/Zoo-Code`) | Yes (Dec 2026) | **Boomerang Orchestrator** (`new_task` delegation + return) | Subtask hierarchy | Shadow-Git checkpoints | Dynamic MCP loading | `.roomodes` + `.roo/rules` + DCG | Multi-LLM + Git worktrees |
| **AI-Hydro** (`AI-Hydro/AI-Hydro`) | Yes (Dec 2026) | Inherited from Cline | Inherited from Cline | Shadow-Git checkpoints | MCP + `aihydro-tools` Python bridge | Science domain rules/tools | Multi-LLM (Anthropic/Gemini/Bedrock/etc.) |
| **VS Code Core** (`microsoft/vscode`) | Yes (Dec 2026) | Native **Subagent tracker** + Agents Window | Native **`/btw` side chat** (1-level) | Chat checkpoints / file undo | Native MCP + **MCP Apps** | `chatAgents`, `chatSkills`, `chatPromptFiles` | BYOK via `languageModelChatProviders` + Claude Agent SDK |
| **OpenCursor** (`PawanOsman/OpenCursor`) | Yes (Dec 2026) | Single/multi-session | Multi-thread | Workspace diff apply | `@modelcontextprotocol/sdk` | Custom rules + local RAG (`onnxruntime`) | Multi-LLM + Desktop + VS Code |
| **vscode-acp** (`omercnet` / `formulahendry`) | Yes (Dec 2026) | Depends on backing ACP agent | Per-agent sessions | Depends on agent | MCP config forwarding (`omercnet`) | Agent-advertised modes/slash cmds | **Full ACP** (Claude Code, OpenCode, Codex, Gemini CLI) |
| **Mysti** (`DeepMyst/Mysti`) | Yes (Dec 2026) | **Multi-agent peer debate** & reviewer handoff | Brainstorm / Canvas | Diff review | `@modelcontextprotocol/sdk` | Role personas | Wraps Claude Code + Codex + others |
| **Continue** (`continuedev/continue`) | **No (Read-Only)** | Basic agent mode | Linear | Edit diff | MCP | `config.yaml` / rules | Multi-LLM (frozen at v2.0.0) |

---

### Detailed Entries — Category 1

#### 1.1 `cline/cline` — Cline
- **Repo:** `cline/cline` — https://github.com/cline/cline
- **Stars / Forks / Last Push / License:** ★72,273 | ⑂8,169 | 2026-12-18 | Apache-2.0
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** TypeScript monorepo (`bun` + `apps/vscode`), React + Radix UI + HeroUI Webview (`apps/vscode/webview-ui`), gRPC (`@grpc/grpc-js`, `@bufbuild/protobuf`) between extension host and core/CLI/desktop, `@modelcontextprotocol/sdk`, OpenTelemetry. Contributes `viewsContainers`, `views`, `walkthroughs`, `commands`, `keybindings`, `menus`, `configuration`.
- **Features Touched (#1–#8):** #1, #3, #4 (checkpoint rewind), #7 (workspace rules/ignore).
- **What's Unique / Worth Studying in Source Code:** Shadow-Git checkpointing (takes workspace snapshots isolated from the user's real `.git` history so failed numerical runs or refactors can be rewound cleanly), `spawn_agent` isolated subagent context windows, gRPC host/UI split enabling identical core logic across VS Code, CLI, and Desktop, and rich MCP server auto-approval/marketplace UX.
- **Low-Star / Fork Signal:** Upstream flagship (8,169 forks — ecosystem root).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Canonical architecture for shadow-Git checkpoints, gRPC VS Code/CLI decoupling, and MCP integration.

#### 1.2 `Kilo-Org/kilocode` — Kilo Code (`v2` Branch)
- **Repo:** `Kilo-Org/kilocode` — https://github.com/Kilo-Org/kilocode
- **Stars / Forks / Last Push / License:** ★28,341 | ⑂3,475 | 2026-12-19 | MIT
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** **Major 2026 architectural rewrite on `v2` branch** (`main` is bugfix-only!): `packages/kilo-vscode` (requires VS Code `^1.105.1`) is built directly on **`@opencode-ai/core` + `@opencode-ai/ui` (SolidJS!)**, `@kilocode/kilo-memory`, `@kilocode/kilo-indexing` (LanceDB disk vector index), `@kilocode/sandbox`, `@pierre/diffs`. Contributes `viewsContainers`, `views`, `taskDefinitions`, `commands`, `submenus`, `menus`, `keybindings`.
- **Features Touched (#1–#8):** #1, #3, #4, #7.
- **What's Unique / Worth Studying in Source Code:** Proves how to wrap the **OpenCode core engine** inside a native MIT-licensed VS Code extension (sharing one backend across VS Code, JetBrains, and CLI!), with explicit `subagent_delegation` policies (`only_when_asked`, `auto`, `prefer_parallel`), persistent memory (`kilo-memory`), and sandboxed execution (`kilo-sandbox`).
- **Low-Star / Fork Signal:** Originally forked from Cline/Roo; now an independent MIT-licensed OpenCode-powered platform.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Critical blueprint for an MIT-licensed VS Code extension backed by an external/shared agent core (`@opencode-ai/core`) with parallel subagent delegation.

#### 1.3 `RooCodeInc/Roo-Code` — Roo Code (Archived May 2026)
- **Repo:** `RooCodeInc/Roo-Code` — https://github.com/RooCodeInc/Roo-Code
- **Stars / Forks / Last Push / License:** ★24,217 | ⑂3,446 | 2026-05-15 (**ARCHIVED**) | Apache-2.0
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** TypeScript, React Webview, `viewsContainers`, `views`, `commands`, `menus`, Vercel AI SDK (`@ai-sdk/*`) + provider SDKs.
- **Features Touched (#1–#8):** #1, #3, #4.
- **What's Unique / Worth Studying in Source Code:** Originated **Boomerang Tasks / Orchestrator Mode** (a read-only planner mode that decomposes work into subtasks delegated to specialized Architect/Code/Debug/Custom modes and receives structured summaries back) and declarative `.roomodes` / `.roo/rules`. Officially shut down on 2026-05-15 as the team pivoted to Roomote.
- **Low-Star / Fork Signal:** Archived original; audit its active continuation `Zoo-Code-Org/Zoo-Code` instead.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Superseded by `Zoo-Code-Org/Zoo-Code`.

#### 1.4 `Zoo-Code-Org/Zoo-Code` — Zoo Code (Active Roo Code Continuation)
- **Repo:** `Zoo-Code-Org/Zoo-Code` — https://github.com/Zoo-Code-Org/Zoo-Code
- **Stars / Forks / Last Push / License:** ★2,198 | ⑂387 | 2026-12-19 | Apache-2.0
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** TypeScript monorepo (`src/package.json` targeting VS Code `^1.100.0`, `webview-ui` on React + Radix UI), `@roo-code/core`, `@roo-code/ipc`, `@modelcontextprotocol/sdk`, `@qdrant/js-client-rest`. Contributes `languages`, `viewsContainers`, `views`, `commands`, `menus`, `submenus`, `configuration`.
- **Features Touched (#1–#8):** #1, #3, #4, #7.
- **What's Unique / Worth Studying in Source Code:** Active, community-governed continuation of Roo Code's **Boomerang Orchestrator** + custom role-based modes (easily adaptable to physics personas: *Theorist*, *Numerics-Runner*, *Convergence-Verifier*, *Janitor*), plus new additions: **Destructive Command Guard (DCG)** (critical for #7 safe deletion!), Git worktree parallel development, dynamic MCP loading, and Qdrant code indexing.
- **Low-Star / Fork Signal:** **Active community fork** of archived `RooCodeInc/Roo-Code`.
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Best active source code to study Boomerang subagent orchestration, `.roomodes` role scoping, and Destructive Command Guard.

#### 1.5 `AI-Hydro/AI-Hydro` — AI-Hydro (Computational Science Fork of Cline)
- **Repo:** `AI-Hydro/AI-Hydro` — https://github.com/AI-Hydro/AI-Hydro
- **Stars / Forks / Last Push / License:** ★10 | ⑂3 | 2026-12-11 | Apache-2.0
- **Category:** Agent Harness (Scientific Domain Fork)
- **Tech Stack & VS Code APIs Used:** Direct fork of `cline/cline` (`engines.vscode: ^1.84.0`) paired with a companion Python package (`aihydro-tools` on PyPI) and MCP (`@modelcontextprotocol/sdk`), gRPC, `@mapbox/togeojson`, OpenTelemetry. Contributes `viewsContainers`, `views`, `walkthroughs`, `languages`, `jsonValidation`, `commands`, `configuration`. Published on VS Code Marketplace (`aihydro.ai-hydro`) with Zenodo DOI `10.5281/zenodo.19597664`.
- **Features Touched (#1–#8):** #1, #2, #5, #8.
- **What's Unique / Worth Studying in Source Code:** Literally the **closest existing real-world precedent for forking Cline into a domain-science computational research workbench inside VS Code**! Worth inspecting the exact git diff against upstream `cline/cline` to see how hard maintenance is, how they bridge Python scientific libraries (`aihydro-tools`) to the VS Code TypeScript agent loop, and what domain-specific UI/tools they added.
- **Low-Star / Fork Signal:** **Micro-gem (★10) & live scientific fork of `cline/cline`!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Empirical case study on the exact cost & payoff of forking Cline for computational science.

#### 1.6 `caretive-ai/project-careti` — Careti (Formerly Caret)
- **Repo:** `caretive-ai/project-careti` — https://github.com/caretive-ai/project-careti
- **Stars / Forks / Last Push / License:** ★48 | ⑂11 | 2026-12-13 | Apache-2.0
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** Cline fork (`engines.vscode: ^1.84.0`), gRPC + Protobuf, `@modelcontextprotocol/sdk`, `@napi-rs/wasm-runtime`, OpenTelemetry. Contributes `walkthroughs`, `viewsContainers`, `views`, `commands`, `keybindings`, `menus`, `configuration`.
- **Features Touched (#1–#8):** #1, #4, #7.
- **What's Unique / Worth Studying in Source Code:** Dual-mode switching (Cline Mode vs. Careti Mode), mirrored `.agents/` and `.users/` context organization (relevant to separating agent-generated scratch from human-curated knowledge in #7), persona workflows, and fuzzy-matching edit engine. Rebranded from Caret to Careti for trademark reasons.
- **Low-Star / Fork Signal:** **Small active Cline fork (★48).**
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Useful reference for `.agents/` vs `.users/` workspace separation; otherwise overlaps with Cline.

#### 1.7 `zgsm-ai/costrict`, `jnorthrup/Bao-Cline`, `aaronzgh/CoolCline`, `justinlietz93/Apex-CodeGenesis` — Other Cline/Roo Derivatives
- **Repos:**
  - `zgsm-ai/costrict` (https://github.com/zgsm-ai/costrict) — ★4,468 | ⑂203 | 2026-12-05 | Apache-2.0
  - `jnorthrup/Bao-Cline` (https://github.com/jnorthrup/Bao-Cline) — ★14 | ⑂2 | 2026-12-08 | Apache-2.0 (fork of `RooCodeInc/Roo-Code`)
  - `aaronzgh/CoolCline` (https://github.com/aaronzgh/CoolCline) — ★7 | ⑂18 | 2025-02-09 | Apache-2.0 (related mirror `eas4ai/CoolCline` ★3, 2025-01-02)
  - `justinlietz93/Apex-CodeGenesis` (https://github.com/justinlietz93/Apex-CodeGenesis) — ★33 | ⑂8 | 2026-02-11 | Apache-2.0
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** Standard Cline/Roo Webview + `viewsContainers`/`views` + Vercel AI SDK (`costrict`) / MCP SDK + OpenTelemetry (`Apex-CodeGenesis`).
- **Features Touched (#1–#8):** #1, #3.
- **What's Unique / Worth Studying in Source Code:** `costrict` demonstrates enterprise strict-review workflows on top of `.roomodes`/`.roo` conventions; `Apex-CodeGenesis` adds OTLP HTTP tracing for autonomous loops; `CoolCline` (historically popular on OpenVSX) is unmaintained since Feb 2025.
- **Low-Star / Fork Signal:** `Bao-Cline` (★14), `CoolCline` (★7), `Apex-CodeGenesis` (★33) are small/forked derivatives.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` (`costrict`) / `Skip` (`Bao-Cline`, `CoolCline`, `Apex-CodeGenesis` — superseded by Zoo Code & Kilo v2).

#### 1.8 `microsoft/vscode-copilot-chat` (Merged into `microsoft/vscode`)
- **Repo:** `microsoft/vscode-copilot-chat` — https://github.com/microsoft/vscode-copilot-chat (active code now in https://github.com/microsoft/vscode, ★194,549, ⑂43,454, push 2026-12-19, MIT)
- **Stars / Forks / Last Push / License:** ★9,930 | ⑂2,050 | 2026-05-20 (**ARCHIVED — merged into `microsoft/vscode`**) | MIT
- **Category:** Agent Harness (IDE Core Reference)
- **Tech Stack & VS Code APIs Used:** TypeScript, requires VS Code `^1.115.0`. Directly uses every cutting-edge 2026 VS Code agent API: `languageModelTools`, `languageModelToolSets`, `chatParticipants`, `languageModelChatProviders`, `mcpServerDefinitionProviders`, `chatSessions`, `chatAgents`, `chatPromptFiles`, `chatSkills`, `interactiveSession`. Remarkably, its `dependencies` explicitly include **`@anthropic-ai/claude-agent-sdk`**, `@modelcontextprotocol/sdk`, `@google/genai`, `@github/copilot`, and OpenTelemetry!
- **Features Touched (#1–#8):** #1 (via BYOK providers + Claude Agent SDK), #3 (Agents Window + subagent tracker), #4 (native `/btw` side chats).
- **What's Unique / Worth Studying in Source Code:** Ground-truth implementation of how VS Code's own agent runtime manages multi-session Agents Windows, subagent execution visibility, prompt-cache-sharing `/btw` side chats, MCP Apps rendering, and `chatSkills`/`chatAgents` discovery.
- **Low-Star / Fork Signal:** Official MIT open-source core reference (archived standalone repo; live in `microsoft/vscode`).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect `chatSessions`, `chatAgents`, `languageModelChatProviders`, and `/btw` implementation patterns in `microsoft/vscode` (or the smaller frozen snapshot in `vscode-copilot-chat`).

#### 1.9 `smallmain/vscode-unify-chat-provider` & `ltmoerdani/opencode-copilot-chat` — Native VS Code BYOK Provider Bridges
- **Repos:**
  - `smallmain/vscode-unify-chat-provider` (https://github.com/smallmain/vscode-unify-chat-provider) — ★720 | ⑂82 | 2026-11-11 | MIT
  - `ltmoerdani/opencode-copilot-chat` (https://github.com/ltmoerdani/opencode-copilot-chat) — ★218 | ⑂33 | 2026-12-11 | MIT
- **Category:** Agent Harness (Model-Agnostic Bridge)
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.115.0`), uses VS Code's **`contributes.languageModelChatProviders`** API + `@anthropic-ai/sdk`, `@google/genai`, `openai`, `ollama`, `tiktoken`, `@huggingface/tokenizers`.
- **Features Touched (#1–#8):** #1.
- **What's Unique / Worth Studying in Source Code:** Proves a huge architectural shortcut: instead of re-building an entire chat UI webview from scratch, a thin extension registering `languageModelChatProviders` unlocks 45+ LLM providers / 200+ models (including local Ollama, Anthropic, Gemini, OpenAI, DeepSeek) directly inside VS Code's native Copilot Chat, Agents Window, and `/btw` side chat!
- **Low-Star / Fork Signal:** Indie/community extensions (★720 / ★218).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` (`vscode-unify-chat-provider`) / `Reference-Only` (`opencode-copilot-chat`) — Verifies exact limits of VS Code's native `languageModelChatProviders` API (e.g., whether a GitHub Copilot Free account is still required as auth gate).

#### 1.10 `PawanOsman/OpenCursor` — OpenCursor (Dual VS Code + Desktop OSS Agent)
- **Repo:** `PawanOsman/OpenCursor` — https://github.com/PawanOsman/OpenCursor
- **Stars / Forks / Last Push / License:** ★6,054 | ⑂1,034 | 2026-12-16 | MIT
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** pnpm TypeScript monorepo splitting `packages/{core,host,ui}` across `apps/vscode` (`engines.vscode: ^1.96.0`) and `apps/desktop`! Uses `@modelcontextprotocol/sdk`, `@lydell/node-pty`, `onnxruntime-node` + `@huggingface/transformers` (local vector embeddings), **`pdf-parse`** (local PDF reading!), `playwright-core`, React/Lucide Webview. Contributes `viewsContainers`, `views`, `commands`, `keybindings`, `menus`, `configuration`.
- **Features Touched (#1–#8):** #1, #4, #5 (`pdf-parse`).
- **What's Unique / Worth Studying in Source Code:** Cleanest MIT-licensed demonstration of a **shared `core + host + ui` monorepo that compiles BOTH to a VS Code extension AND a standalone desktop app** — directly illuminating our Phase 3 hybrid architecture option!
- **Low-Star / Fork Signal:** Fast-growing 2026 independent OSS alternative to Cursor.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best MIT reference for dual-target (`apps/vscode` + `apps/desktop`) code sharing with local embeddings and MCP.

#### 1.11 `formulahendry/vscode-acp` & `omercnet/vscode-acp` — Agent Client Protocol (ACP) Clients for VS Code
- **Repos:**
  - `formulahendry/vscode-acp` (https://github.com/formulahendry/vscode-acp) — ★423 | ⑂90 | 2026-05-16 | MIT
  - `omercnet/vscode-acp` (https://github.com/omercnet/vscode-acp) — ★44 | ⑂12 | 2026-12-18 | MIT
  - *(Also micro-gem: `xhd2015/vscode-acp-client`, ★0, 2026-05-30, MIT; upstream protocol spec: `agentclientprotocol/agent-client-protocol`, ★4,906, Apache-2.0, 2026-12-16)*
- **Category:** Agent Harness (ACP Client)
- **Tech Stack & VS Code APIs Used:** TypeScript, **`@agentclientprotocol/sdk`**, `vscode-jsonrpc`, `marked`, `dompurify`, Webview Sidebar (`viewsContainers`, `views`, `commands`, `keybindings`, `menus`, `configuration`).
- **Features Touched (#1–#8):** #1 (full harness-agnosticism: Claude Code, OpenCode, Codex, Gemini CLI, Qwen Code), #3 (agent registry & session switching), #5 (`omercnet` adds image/audio prompt attachments & editor links).
- **What's Unique / Worth Studying in Source Code:** ACP solves Feature #1 cleanly without reimplementing agent tool loops! `formulahendry/vscode-acp` has a polished multi-agent registry, per-agent expandable session lists, dynamic mode/model/reasoning selectors, permission policies, and a JSON-RPC protocol traffic inspector. `omercnet/vscode-acp` (actively pushed Dec 2026) adds **MCP server configuration forwarding (stdio/HTTP/SSE)**, ACP authentication handoffs, and rich multimodal attachments.
- **Low-Star / Fork Signal:** **Low-star (★423) and micro-gem (★44)** ACP implementations!
- **Phase 2 Deep-Clone Audit Priority:** `Must` (audit both!) — Essential blueprint if we compose a model/harness-agnostic physics workbench in VS Code driving Claude Code / OpenCode / Codex over ACP.

#### 1.12 `DeepMyst/Mysti` — Mysti (Multi-Agent Collaboration & Canvas for VS Code)
- **Repo:** `DeepMyst/Mysti` — https://github.com/DeepMyst/Mysti
- **Stars / Forks / Last Push / License:** ★1,162 | ⑂56 | 2026-12-01 | Apache-2.0
- **Category:** Agent Harness (Multi-Agent Collaboration)
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.86.0`), Webview (`viewsContainers`, `views`, `commands`, `menus`, `colors`, `languages`, `walkthroughs`), `@modelcontextprotocol/sdk`, `mermaid`, `playwright`, `ws`, `@babel/parser`.
- **Features Touched (#1–#8):** #1 (Claude Code + Codex + others together), #3 (peer debate, blind-spot checking, reviewer handoff), #6 (Canvas & Brainstorm visual iteration).
- **What's Unique / Worth Studying in Source Code:** Unlike single-agent wrappers, Mysti lets **two different agent harnesses (e.g., Claude Code + Codex) critique each other's derivations/code in one shared workflow** ("Blind spots" & "Unanimous" debate patterns — highly relevant for physics cross-method verification!), plus an embedded visual Canvas mode.
- **Low-Star / Fork Signal:** Indie/mid-size multi-agent IDE extension (v2.0.1 beta active Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Unique multi-harness orchestration (Claude Code + Codex cross-checking) + visual Canvas inside VS Code.

#### 1.13 `continuedev/continue` — Continue (Maintenance-Ended / Read-Only)
- **Repo:** `continuedev/continue` — https://github.com/continuedev/continue
- **Stars / Forks / Last Push / License:** ★36,701 | ⑂5,645 | 2026-12-09 | Apache-2.0
- **Category:** Agent Harness
- **Tech Stack & VS Code APIs Used:** TypeScript (`extensions/vscode/package.json`), React/Redux Toolkit Webview, `@vscode/ripgrep`, `express`, `viewsContainers`, `views`, `jsonValidation`.
- **Features Touched (#1–#8):** #1, #4.
- **What's Unique / Worth Studying in Source Code:** Clean `@context` provider abstraction (files, docs, terminal, codebase, custom HTTP providers) and inline diff streaming. **Critical 2026 status:** README explicitly states *"The `continuedev/continue` repository is no longer actively maintained and is read-only for all users"* following its final v2.0.0 release.
- **Low-Star / Fork Signal:** Major legacy project; no longer actively developed.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Do not fork a dead codebase; reference only its context-provider abstraction if needed.

#### 1.14 Additional Verified Category 1 Extensions (Reference / Skip)
- **`twinnydotdev/twinny`** (https://github.com/twinnydotdev/twinny) — ★3,730 | ⑂250 | 2026-12-02 | MIT | Agent Harness | Local/Ollama-focused VS Code agent & FIM completion (`viewsContainers`, `views`). Touches #1. **Priority:** `Reference-Only` (good local-model pattern, lacks subagent/branching depth).
- **`skymecode/deepseek-harness-for-vscode`** (https://github.com/skymecode/deepseek-harness-for-vscode) — ★176 | ⑂15 | 2026-12-16 | MIT | Agent Harness | Low-star community native VS Code wrapper around `@deepseek-ai/dsh`. Touches #1. **Priority:** `Reference-Only`.
- **`kodu-ai/claude-coder`** (https://github.com/kodu-ai/claude-coder) — ★5,184 | ⑂194 | 2025-04-30 | AGPL-3.0-or-later | Agent Harness | Early autonomous Cline rival; stale since Apr 2025. Touches #1, #3. **Priority:** `Skip`.
- **`smallcloudai/refact`** (https://github.com/smallcloudai/refact) — ★3,531 | ⑂315 | 2026-05-30 (**ARCHIVED**) | BSD-3-Clause | Agent Harness | Archived self-hosted agent. **Priority:** `Skip`.
- **`TabbyML/tabby`** (https://github.com/TabbyML/tabby) — ★33,926 | ⑂1,803 | 2026-06-30 (**ARCHIVED**) | Apache-2.0 / Enterprise | Agent Harness | Archived self-hosted coding assistant. **Priority:** `Skip`.
- **`lee88688/aider-composer`** (https://github.com/lee88688/aider-composer) — ★450 | ⑂42 | 2025-03-20 (**ARCHIVED**) | Apache-2.0 | Agent Harness | Archived Aider VS Code webview wrapper (alongside unmaintained `MattFlower/vscode-aider-extension`, ★113, no license, 2024-08). **Priority:** `Skip`.
- **`andrepimenta/claude-code-chat`** (https://github.com/andrepimenta/claude-code-chat) — ★1,087 | ⑂161 | 2026-09-18 | **All Rights Reserved (Viewing & Personal Use Only)** | Agent Harness | Popular Claude Code UI with Git checkpoints & MCP permissions bridge, **but NOT open-source** (`LICENSE` forbids redistribution/forking). **Priority:** `Skip` (license blocker).
- **`plandex-ai/plandex`** (https://github.com/plandex-ai/plandex) — ★15,946 | ⑂1,191 | 2025-10-03 | MIT | CLI Harness | Go CLI cumulative-diff planner (no native VS Code extension). **Priority:** `Skip` (covered by CLI scouts if relevant).
- **VS Code Fork IDEs (Strategic Benchmarks):**
  - **`voideditor/void`** (https://github.com/voideditor/void) — ★28,690 | ⑂2,664 | 2026-12-19 | MIT | **Pivoted away from Code-OSS fork (`void-legacy`)** to a standalone spec-driven Git-worktree desktop app! Massive cautionary signal against forking VS Code itself. **Priority:** `Reference-Only`.
  - **`meltylabs/melty`** (https://github.com/meltylabs/melty) — ★5,454 | ⑂376 | 2026-11-24 | MIT | Chat-first Code-OSS fork integrating Git commits tightly with conversation turns. **Priority:** `Reference-Only` (heavy Code-OSS fork).
  - **`posit-dev/positron`** (https://github.com/posit-dev/positron) — ★4,385 | ⑂211 | 2026-12-19 | **Elastic License 2.0** (source-available, non-OSI) | Posit PBC's Code-OSS scientific data-science IDE with first-class **Variable Explorer, Data Explorer, Plots Pane, and Interactive Console** (Python/R) plus `@microsoft/copilot-sdk`. **Priority:** `Reference-Only` (study UX for Plots/Data panes, cannot fork permissively due to Elastic-2.0 + Code-OSS maintenance cost).
  - *(Note on **TeXRA**: `texra-ai` builds a physics/math/Lean VS Code extension, but only companion skill/MCP repos like `texra-ai/mcp-server-mathematica` ★24 MIT, `texra-ai/texra-lean-skills` ★3 MIT, `texra-ai/zotero-cleanup-skills` ★4 MIT are open-source on GitHub; the core VS Code extension itself is closed-source.)*

---

## Category 2: VS Code Branching / Side-Chat / Multi-Session & Agent Observability Extensions

This category yielded the **highest concentration of creative, low-star 2026 indie gems** directly solving Features #3 (Subagents Tracker) and #4 (Side-Chat Trees)!

#### 2.1 `gnassro/phi` — Phi (Pi AI Agent with Conversation Tree for VS Code)
- **Repo:** `gnassro/phi` — https://github.com/gnassro/phi
- **Stars / Forks / Last Push / License:** ★19 | ⑂7 | 2026-12-12 | MIT
- **Category:** Branching Chat
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.85.0`), wraps `@earendil-works/pi-agent-core` + `@earendil-works/pi-coding-agent` (`badlogic/pi-mono`) + `shiki`, Webview Sidebar (`viewsContainers`, `views`, `commands`, `keybindings`, `menus`, `configuration`).
- **Features Touched (#1–#8):** #1 (multi-model via `pi-ai`), #4 (true conversation tree!).
- **What's Unique / Worth Studying in Source Code:** Implements a **full interactive Conversation Tree inside a VS Code sidebar webview** with branching, sibling navigation, role icons, **branch-count badges**, collapsible thinking blocks, live streaming tool cards, selection-to-chat CodeLens/actions, and context compaction — all in a clean, tiny MIT codebase!
- **Low-Star / Fork Signal:** **Micro-gem (★19, actively pushed Dec 2026)!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Cleanest open-source implementation of a branching conversation tree inside a VS Code webview.

#### 2.2 `richardhyy/ice-vscode` — ICE (Integrated Conversational Environment: `.chat` YAML Tree Custom Editor)
- **Repo:** `richardhyy/ice-vscode` — https://github.com/richardhyy/ice-vscode
- **Stars / Forks / Last Push / License:** ★8 | ⑂1 | 2026-07-12 | Apache-2.0
- **Category:** Branching Chat
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.84.0`), **`contributes.customEditors`**, `@modelcontextprotocol/sdk`, `js-yaml`, `turndown`.
- **Features Touched (#1–#8):** #1 (multi-provider + custom providers + MCP), #4 (arbitrary tree forking & turn editing), #6 (conversations as Git-versioned, linkable workspace files!).
- **What's Unique / Worth Studying in Source Code:** **Radical, brilliant file-first architecture for research:** every conversation is a plain-text `.chat`/YAML file stored directly in the workspace and rendered via VS Code's **Custom Editor API**. Because a conversation is a tree stored in YAML, researchers can open multiple branches in split editor tabs, **edit any past turn, fork from any node, attach MCP tools, diff/commit derivations in Git**, and cross-link chats from Markdown knowledge notes!
- **Low-Star / Fork Signal:** **Micro-gem (★8)!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Potentially the single highest-leverage architectural pattern for Feature #4 (recursive side-chat trees as Custom Editor documents in VS Code).

#### 2.3 `luisfelipesena/threadside` — Threadside (Side-Chat & Worktree Web-App Docking for VS Code/Cursor)
- **Repo:** `luisfelipesena/threadside` — https://github.com/luisfelipesena/threadside
- **Stars / Forks / Last Push / License:** ★1 | ⑂2 | 2026-11-16 | MIT
- **Category:** Branching Chat
- **Tech Stack & VS Code APIs Used:** Zero-dependency TypeScript (`engines.vscode: ^1.101.0`), Webview docked in Secondary Side Bar + Editor Tabs (`viewsContainers`, `views`, `commands`, `menus`, `keybindings`), bridges an external server web app (T3 Code) into VS Code native file links, `⌘L` selection chips, multi-file diff review (`Review Thread Changes`), and **Remote-SSH auto-discovery**.
- **Features Touched (#1–#8):** #1, #3, #4 (`/btw` side chats, forks, multi-tab threads), #8 (Remote-SSH awareness).
- **What's Unique / Worth Studying in Source Code:** **Masterclass in the "Hybrid Companion" pattern!** Shows how a tiny zero-dep VS Code shell extension can dock a rich external React/web research UI (supporting `/btw` side chats, forks, worktrees, multi-tab threads) directly into VS Code's Secondary Side Bar & Editor Tabs while preserving `file:line` clicks, editor context chips, native multi-file Git diff review, and transparent Remote-SSH tunneling! Also documents real VS Code Webview media codec limits (no AAC/HEVC).
- **Low-Star / Fork Signal:** **1-star micro-gem (pushed Nov 2026)!**
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best blueprint for docking a rich standalone web-app harness cleanly inside VS Code over local & Remote-SSH.

#### 2.4 `jakemismas/claude-code-nest` — Claude Code Nest (Fleet View & Virtual Session Organizer)
- **Repo:** `jakemismas/claude-code-nest` — https://github.com/jakemismas/claude-code-nest
- **Stars / Forks / Last Push / License:** ★40 | ⑂1 | 2026-11-04 | MIT
- **Category:** Branching Chat / Subagent Tracker
- **Tech Stack & VS Code APIs Used:** Zero-dependency TypeScript (`engines.vscode: ^1.66.0`), native VS Code TreeView / Webview (`viewsContainers`, `views`, `jsonValidation`, `walkthroughs`, `commands`, `menus`).
- **Features Touched (#1–#8):** #3 (**Fleet View** of orchestrator/builder/reviewer sessions + unread/question markers), #6 (virtual folders, colored tags, stars, full-text search), #7 (archive surviving CLI auto-cleanup, JSON/Markdown export).
- **What's Unique / Worth Studying in Source Code:** Directly solves the "20 parallel agents + lost chat history" pain point inside VS Code: nested folders, multi-tags, full-text snippet search, **Question Markers** highlighting which running agent is waiting on human input, and a **Fleet View** grouping orchestrator-spawned sub-sessions with Active/Queue filters!
- **Low-Star / Fork Signal:** **Micro-gem (★40, pushed Nov 2026)!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Tiny, zero-dependency reference for subagent Fleet View UX, needs-input queue detection, and virtual session organization.

#### 2.5 `subhashkhileri/agntree` — Agntree (Unified Multi-Agent Worktree Session Manager)
- **Repo:** `subhashkhileri/agntree` — https://github.com/subhashkhileri/agntree
- **Stars / Forks / Last Push / License:** ★10 | ⑂3 | 2026-11-26 | MIT
- **Category:** Branching Chat / Subagent Tracker
- **Tech Stack & VS Code APIs Used:** Zero-dependency TypeScript (`engines.vscode: ^1.93.0`), native TreeView + Editor Tab sessions (`viewsContainers`, `views`, `commands`, `submenus`, `keybindings`).
- **Features Touched (#1–#8):** #1 (unifies **Claude Code, Codex, OpenCode, and Pi** sessions!), #3 (repo/worktree grouping + needs-input priority switcher).
- **What's Unique / Worth Studying in Source Code:** Discovers sessions started anywhere (plain terminal, panel, worktree) across **four distinct agent CLIs**, opens any agent session as a native split/draggable VS Code editor tab, and provides `Ctrl+Cmd+S` quick-switching that **automatically sorts agents waiting for human permission/input to the top**.
- **Low-Star / Fork Signal:** **Micro-gem (★10, pushed Nov 2026)!**
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Shows how to auto-discover and unify heterogeneous CLI agents (Claude Code/Codex/OpenCode/Pi) inside VS Code without lock-in.

#### 2.6 `a9a4k/vscode-deck` — Deck (Multi-Repo Worktree + Persistent tmux Agent Sidebar)
- **Repo:** `a9a4k/vscode-deck` — https://github.com/a9a4k/vscode-deck
- **Stars / Forks / Last Push / License:** ★14 | ⑂6 | 2026-11-10 | MIT
- **Category:** Branching Chat / Subagent Tracker
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.110.0`), `viewsContainers`, `views`, `customEditors`, `icons`, `keybindings`, `tmux` persistence backend.
- **Features Touched (#1–#8):** #1 (Claude Code, Codex, custom CLIs), #3 (live `working` / `needs input` notifications across parallel worktrees).
- **What's Unique / Worth Studying in Source Code:** Solves VS Code's fragile terminal lifecycle: backs every worktree tab with a **persistent `tmux` session** so long-running agent runs & simulations survive VS Code reloads/SSH drops, while surfacing `working` vs `needs input` state in a unified Secondary Sidebar tree.
- **Low-Star / Fork Signal:** **Micro-gem (★14, pushed Nov 2026)!**
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Practical `tmux` persistence + status-detection architecture for long-running remote research agents.

#### 2.7 `JJordan0C/owlr-ai` — owlr (Live Agent Observability & Project Map)
- **Repo:** `JJordan0C/owlr-ai` — https://github.com/JJordan0C/owlr-ai
- **Stars / Forks / Last Push / License:** ★887 | ⑂40 | 2026-12-18 | MIT
- **Category:** Subagent Tracker / Observability
- **Tech Stack & VS Code APIs Used:** Rust core (`Cargo.toml`) + zero-dependency VS Code extension (`vscode/package.json`, `engines.vscode: ^1.95.0`, `viewsContainers`, `views`, `colors`, `icons`, `jsonValidation`).
- **Features Touched (#1–#8):** #1 (Claude Code, Codex, Gemini), #3 (live cursor/edit/read/shell observability), #6 (auto-generated **live project map** lighting up touched files/modules).
- **What's Unique / Worth Studying in Source Code:** Bridges agent observability with spatial comprehension: replays what background agents read/edit live behind named cursors AND draws an interactive repository architecture graph that illuminates live as agents explore — directly inspiring how a **live physics knowledge/provenance graph** could light up as subagents test lemmas and run sweeps!
- **Low-Star / Fork Signal:** Fast-rising 2026 indie Rust + VS Code gem (published on Marketplace & OpenVSX).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Brilliant UX pattern for lighting up a live visual map during multi-agent execution.

#### 2.8 Additional Verified Category 2 Gems & References
- **`molon/hunkwise`** (https://github.com/molon/hunkwise) — ★98 | ⑂16 | 2026-04-02 | MIT | Low-star per-hunk accept/discard review UI in VS Code for Claude Code & OpenCode (`diff`, `ignore`). Touches #1, #7. **Priority:** `Reference-Only`.
- **`benbasha/Claude-Autopilot`** (https://github.com/benbasha/Claude-Autopilot) — ★250 | ⑂18 | 2025-08-21 | MIT | Low-star intelligent task queuing & overnight batch runner for Claude Code inside VS Code/Cursor. Touches #3. **Priority:** `Reference-Only`.
- **`specstoryai/getspecstory`** (https://github.com/specstoryai/getspecstory) — ★1,399 | ⑂94 | 2026-12-18 | Apache-2.0 | Local-first extension auto-archiving AI IDE/CLI chat histories into searchable `.specstory/` Markdown files in-repo (strong #6/#7 provenance pattern!). **Priority:** `Reference-Only`.
- **`biegehydra/BifrostMCP`** (https://github.com/biegehydra/BifrostMCP) — ★225 | ⑂34 | 2026-03-27 | AGPL-3.0 | Low-star VS Code extension hosting an **MCP server that exposes VS Code's own LSP semantic tools** (Find Usages, Rename Symbol, Diagnostics, Go to Definition) to external CLI agents! Touches #1, #5. **Priority:** `Reference-Only` (great architectural pattern: IDE-as-MCP-server!).
- **`tldraw/branching-chat-template`** (https://github.com/tldraw/branching-chat-template) — ★17 | ⑂4 | 2026-12-02 | MIT | Micro-gem UI reference for infinite-canvas node-based branching chat trees. Touches #4, #6. **Priority:** `Reference-Only`.
- **`yashagldit/Claude-Code-History-VSCode`** (https://github.com/yashagldit/Claude-Code-History-VSCode) — ★47 | ⑂2 | 2026-12-08 | **Proprietary EULA** | Reads local session logs of 9 harnesses (Claude Code, Codex, Antigravity, Cursor, OpenCode, DeepSeek, etc.) — useful feature reference, **not open-source**. **Priority:** `Skip` (license blocker).
- *(Also verified ultra-early 0-star prototypes: `MarkoSarkeSrb/flow-forge` ★0 2026-08-25 configurable workflow orchestrator; `vibeskoding/familiar-vscode` ★0 MIT 2026-12-19 persistent background agent tabs.)*

---

## Category 3: VS Code Knowledge Graph, Canvas & Scientific Note / Citation Extensions

#### 3.1 `foambubble/foam` — Foam
- **Repo:** `foambubble/foam` — https://github.com/foambubble/foam
- **Stars / Forks / Last Push / License:** ★17,537 | ⑂793 | 2026-12-18 | MIT (verified directly from `LICENSE`)
- **Category:** Knowledge Graph & Scientific Notes
- **Tech Stack & VS Code APIs Used:** TypeScript (`packages/foam-vscode`, `engines.vscode: ^1.110.0`), `markdown.markdownItPlugins`, `markdown.previewScripts`, `views`, `grammars`, `gray-matter`, `remark-frontmatter`, `mnemonist`, force-directed canvas graph webview.
- **Features Touched (#1–#8):** #5, #6 (wikilinks, backlinks, placeholders, graph view), #7 (**automatic link-sync across the entire repo when renaming or moving files/sections!**).
- **What's Unique / Worth Studying in Source Code:** Battle-tested plain-text Git-native knowledge graph inside VS Code. Its **link-sync-on-rename + backlink index (`FoamGraph` / `FoamWorkspace`)** is directly relevant to both Feature #6 (epistemic notes) and Feature #7 (reference-aware file reorganization & safe garbage collection!).
- **Low-Star / Fork Signal:** Flagship open-source VS Code PKM (actively maintained Dec 2026).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect its workspace indexing, backlink tracking, and rename-refactoring engine.

#### 3.2 `dendronhq/dendron` — Dendron (Maintenance-Only)
- **Repo:** `dendronhq/dendron` — https://github.com/dendronhq/dendron
- **Stars / Forks / Last Push / License:** ★7,473 | ⑂302 | 2025-11-13 | Apache-2.0 (README: *"maintenance only, active development has ceased"*)
- **Category:** Knowledge Graph & Scientific Notes
- **Tech Stack & VS Code APIs Used:** TypeScript monorepo (`packages/plugin-core`), `viewsContainers`, `views`, `yamlValidation`, `markdown.previewStyles`, local Express engine server.
- **Features Touched (#1–#8):** #6 (hierarchical schemas, typed note structures), #7 (bulk `Refactor Hierarchy` across thousands of notes).
- **What's Unique / Worth Studying in Source Code:** Although no longer developed, Dendron solved **"constantly reorganizing knowledge at scale"** via YAML Schemas (`*.schema.yml`) and IDE-grade hierarchy refactoring — worth reading conceptually for Feature #6/#7, but do not adopt its heavy runtime.
- **Low-Star / Fork Signal:** Stalled major project.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Conceptual reference for schema-validated note refactoring only.

#### 3.3 `excalidraw/excalidraw-vscode` — Excalidraw for VS Code
- **Repo:** `excalidraw/excalidraw-vscode` — https://github.com/excalidraw/excalidraw-vscode
- **Stars / Forks / Last Push / License:** ★818 | ⑂133 | 2026-06-09 | MIT
- **Category:** Knowledge Graph & Canvas
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.63.0`), **`contributes.customEditors`**, `languages`, `commands`, `menus`, React/Excalidraw Webview.
- **Features Touched (#1–#8):** #5, #6 (visual physical pictures, circuit/energy-level sketches, conceptual maps).
- **What's Unique / Worth Studying in Source Code:** Cleanest MIT **Custom Editor** pattern for spatial canvases AND embeds editable JSON scene source **directly inside valid `.excalidraw.svg` / `.excalidraw.png` files** — so a physics diagram renders natively in Markdown/LaTeX/GitHub while staying 100% editable in VS Code!
- **Low-Star / Fork Signal:** Official MIT extension.
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Best lightweight MIT template for a Custom Editor infinite canvas with dual-format (editable JSON + rendered SVG/PNG) storage.

#### 3.4 `hediet/vscode-drawio` — Draw.io VS Code Integration
- **Repo:** `hediet/vscode-drawio` — https://github.com/hediet/vscode-drawio
- **Stars / Forks / Last Push / License:** ★9,518 | ⑂471 | 2026-12-18 | GPL-3.0
- **Category:** Knowledge Graph & Canvas
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.70.0`), **`contributes.customEditors`**, `markdown.markdownItPlugins`, `markdown.codeBlockEditorProviders`, `viewsContainers`, `views`, `mobx`, `xml-parser-xo`, Live Share (`vsls`).
- **Features Touched (#1–#8):** #5, #6 (structured diagrams & node-to-code linking).
- **What's Unique / Worth Studying in Source Code:** Two killer capabilities directly relevant to Feature #6: (1) **Code Link feature** binds any diagram node/edge directly to exact source file/line spans (click a lemma or solver node → jump straight to the `.tex`/`.lean`/`.py` definition!), and (2) plain XML `.drawio` files are **directly readable/editable by AI agents** and diff cleanly in Git!
- **Low-Star / Fork Signal:** Widely adopted, actively maintained Dec 2026 (GPL-3.0).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its `CustomEditor` + code-span linking + `markdown.codeBlockEditorProviders` APIs (note GPL-3.0 if copying code).

#### 3.5 `yonge123/vscode-markdown-nodegraph` — Markdown Node Graph View
- **Repo:** `yonge123/vscode-markdown-nodegraph` — https://github.com/yonge123/vscode-markdown-nodegraph
- **Stars / Forks / Last Push / License:** ★0 | ⑂0 | 2026-03-10 | MIT
- **Category:** Knowledge Graph & Canvas
- **Tech Stack & VS Code APIs Used:** Zero-dependency TypeScript (`engines.vscode: ^1.80.0`), Webview panel (`commands`, `menus`, `keybindings`), YAML frontmatter parser (`tags`, custom node icons & colors).
- **Features Touched (#1–#8):** #6.
- **What's Unique / Worth Studying in Source Code:** Solves two classic graph-hairball complaints in a tiny MIT codebase: **frontmatter-driven node typing (tags/icons/colors)** AND **persistent node coordinates saved across sessions** (so manually pinned spatial clusters don't explode on reload!), plus live physics sliders and auto-refresh on file create/delete/modify.
- **Low-Star / Fork Signal:** **0-star hidden gem (2026, MIT)!**
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Tiny, clean MIT code showing persistent human-pinned graph layout coordinates inside a VS Code Webview.

#### 3.6 `t04dJ14n9/Lumiere` — Lumiere (Obsidian-Style Markdown + PDF Reader)
- **Repo:** `t04dJ14n9/Lumiere` — https://github.com/t04dJ14n9/Lumiere
- **Stars / Forks / Last Push / License:** ★1 | ⑂0 | 2026-12-17 | MIT
- **Category:** Knowledge Graph & Scientific Notes
- **Tech Stack & VS Code APIs Used:** TypeScript Custom Editor + Webview (Obsidian-style Live Preview Markdown + fast PDF reader in VS Code/Cursor).
- **Features Touched (#1–#8):** #5 (Live Markdown + PDF), #6 (wikilinks, embeds, properties, outline, backlinks, graph, agent-followable links).
- **What's Unique / Worth Studying in Source Code:** Specifically designed as an **"agent-friendly Obsidian inside VS Code/Cursor"** combining WYSIWYG/Live-Preview Markdown, PDF viewing, and graph/backlink navigation with links coding agents can traverse directly.
- **Low-Star / Fork Signal:** **1-star brand-new gem (Dec 2026, MIT)!**
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Worth watching / testing as an off-the-shelf UI plugin if composing on VS Code.

#### 3.7 Additional Verified Category 3 Extensions (Graphs, Canvas, Citations)
- **`tldraw/tldraw`** (`apps/vscode/extension`, https://github.com/tldraw/tldraw) — ★51,895 | ⑂3,640 | 2026-12-18 | **Custom tldraw License** (free with watermark; commercial license required to remove) | `customEditors` for `.tldr` with programmatic runtime Editor API. Touches #5, #6. **Priority:** `Reference-Only` (watch license terms carefully before building a core knowledge canvas on tldraw).
- **`tchayen/markdown-links`** (https://github.com/tchayen/markdown-links) — ★279 | ⑂55 | 2025-12-30 | MIT | Low-star clean D3/force-directed Markdown graph (`unified`, `remark-wiki-link`, `remark-frontmatter`) synced with active editor. Touches #6. **Priority:** `Reference-Only`.
- **`kortina/vscode-markdown-notes`** (https://github.com/kortina/vscode-markdown-notes) — ★451 | ⑂66 | 2026-01-22 | GPL-3.0 | Low-star minimal `[[wikilink]]`/`#tag` peek & backlinks. Touches #5, #6. **Priority:** `Reference-Only`.
- **`svsool/memo`** (https://github.com/svsool/memo) — ★883 | ⑂47 | 2024-07-20 | MIT | Markdown PKM with wikilink hover preview & rename refactoring. Touches #6, #7. **Priority:** `Reference-Only`.
- **`mblode/vscode-zotero`** (https://github.com/mblode/vscode-zotero) — ★106 | ⑂21 | 2026-12-11 | MIT | Actively maintained Zotero + Better BibTeX citation picker (`alt+shift+z`) supporting Markdown, LaTeX, Typst, Quarto, and notebooks! Touches #6, #8. **Priority:** `Reference-Only` (install directly!).
- **`twday/vscode-bibmanager`** (https://github.com/twday/vscode-bibmanager) — ★7 | ⑂2 | 2026-06-12 | MIT | Micro-gem BibTeX bibliography sidebar view & snippets. Touches #8. **Priority:** `Reference-Only`.
- **`tintinweb/vscode-interactive-graphviz`** (https://github.com/tintinweb/vscode-interactive-graphviz) — ★209 | ⑂33 | 2024-06-26 | GPL-3.0 | WASM Graphviz DOT preview with interactive click-to-trace incoming/outgoing edges (great for proof/provenance DAGs). Touches #6. **Priority:** `Reference-Only`.
- **`Mermaid-Chart/vscode-mermaid-preview`** (★249, MIT, 2026-12-18) & **`mjbvz/vscode-markdown-mermaid`** (★955, MIT, 2026-06-30) — Live pan/zoom Mermaid previews & `notebookRenderer` support. Touches #5, #6. **Priority:** `Reference-Only`.
- **`shd101wyy/vscode-markdown-preview-enhanced`** (https://github.com/shd101wyy/vscode-markdown-preview-enhanced) — ★2,136 | ⑂279 | 2026-12-19 | NCSA Open Source | Rich scientific Markdown preview (KaTeX, MathJax, Vega-Lite, Mermaid, Graphviz, code chunks, Pandoc export). Touches #5, #8. **Priority:** `Reference-Only`.
- **`infranodus/infranodus-vscode-extension`** (https://github.com/infranodus/infranodus-vscode-extension) — ★32 | ⑂10 | 2026-08-04 | **Proprietary (All Rights Reserved)** | Text/code network graph & conceptual-gap detector in Secondary Side Bar — **not open-source**. **Priority:** `Skip`.

---

## Category 4: VS Code Physics, Formal Math, Multimedia, Data Viewer, HPC & Experiment Tracker Extensions

This category is the **strongest argument FOR composing on VS Code**: the scientific multimedia, formal proof, reactive notebook, binary data, and Slurm tooling already available natively in VS Code is years ahead of any standalone Electron/Tauri research harness.

#### 4.1 `James-Yu/LaTeX-Workshop` — LaTeX Workshop
- **Repo:** `James-Yu/LaTeX-Workshop` — https://github.com/James-Yu/LaTeX-Workshop
- **Stars / Forks / Last Push / License:** ★12,456 | ⑂610 | 2026-12-18 | MIT
- **Category:** Physics & Data Viewer (LaTeX IDE)
- **Tech Stack & VS Code APIs Used:** TypeScript (`engines.vscode: ^1.114.0` — note recent minimum version bump!), `customEditors` (`pdfjs-dist`), `mathjax-full` (inline equation hover previews), `latex-utensils`, SyncTeX bidirectional jump, `viewsContainers`, `views`, `languages`, `snippets`.
- **Features Touched (#1–#8):** #5, #8.
- **What's Unique / Worth Studying in Source Code:** Unmatched LaTeX authoring ergonomics (multi-file root detection, recipe pipelines, instant MathJax hover preview of complex equations, bidirectional SyncTeX PDF preview, BibTeX completion). Virtually impossible for a standalone harness to replicate cheaply.
- **Low-Star / Fork Signal:** Industry-standard flagship.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Install directly as a core pillar of any VS Code-based harness.

#### 4.2 `leanprover/vscode-lean4` — Official Lean 4 Extension
- **Repo:** `leanprover/vscode-lean4` — https://github.com/leanprover/vscode-lean4
- **Stars / Forks / Last Push / License:** ★330 | ⑂109 | 2026-12-11 | Apache-2.0
- **Category:** Physics & Data Viewer (Formal Math)
- **Tech Stack & VS Code APIs Used:** TypeScript (`vscode-lean4/package.json`, `engines.vscode: ^1.75.0`), `vscode-languageclient` (LSP), `@leanprover/infoview` + `@leanprover/infoview-api` (React interactive goal-state webview), `@leanprover/unicode-input`, semantic tokens, `views`.
- **Features Touched (#1–#8):** #5, #8.
- **What's Unique / Worth Studying in Source Code:** `@leanprover/infoview-api` exposes structured interactive widgets & RPC calls to the Lean 4 server (proof goals, interactive expressions, custom Lean widgets). Worth studying how an agent/MCP server can query Lean 4 diagnostics & goal states alongside the human Infoview.
- **Low-Star / Fork Signal:** Official Lean FRO extension (★330).
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Inspect `@leanprover/infoview-api` / RPC architecture for human-agent co-proving and bridging to our logical knowledge graph (#6/#8).

#### 4.3 `Paper-Proof/paperproof` — Paperproof (Visual Gentzen Proof Trees for Lean 4)
- **Repo:** `Paper-Proof/paperproof` — https://github.com/Paper-Proof/paperproof
- **Stars / Forks / Last Push / License:** ★565 | ⑂18 | 2026-11-24 | MIT
- **Category:** Physics & Data Viewer / Knowledge Graph (Formal Math)
- **Tech Stack & VS Code APIs Used:** Lean 4 metaprogramming plugin + VS Code extension (`extension/package.json`, `vscode-languageserver-protocol`, `commands`, `menus`) + React Webview (`app/package.json`: `katex`, `perfect-arrows`, `@mui/material`, `monaco-editor`, `zod`).
- **Features Touched (#1–#8):** #5, #6 (visual branching proof dependency tree!), #8 (Lean 4 formalization).
- **What's Unique / Worth Studying in Source Code:** Turns opaque linear Lean tactic states into a **visual, branching pen-and-paper Gentzen proof tree** rendered with KaTeX + `perfect-arrows` inside a VS Code Webview! Directly bridges formal verification (#8) and visual logical organization (#6).
- **Low-Star / Fork Signal:** High-craft academic/indie extension (★565).
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Study both its Lean-LSP-to-Webview RPC bridge and its React/KaTeX/arrow proof-tree visualization architecture.

#### 4.4 `lean-dojo/LeanCopilot` & Lean Blueprint Ecosystem
- **Repos:**
  - `lean-dojo/LeanCopilot` (https://github.com/lean-dojo/LeanCopilot) — ★1,361 | ⑂130 | 2026-11-16 | MIT
  - `PatrickMassot/leanblueprint` (https://github.com/PatrickMassot/leanblueprint) — ★416 | ⑂69 | 2025-12-23 | Apache-2.0 *(Python/plasTeX + Graphviz generator; pairs with VS Code via HTML/Graphviz preview or MCP)*
- **Category:** Physics & Data Viewer (Formal Math)
- **Tech Stack & VS Code APIs Used:** Lean 4 FFI / native tactic suggestions integrated into `vscode-lean4` Infoview (`LeanCopilot`); LaTeX `\uses{}` dependency graph → Lean `\lean{}` status coloring (`leanblueprint`).
- **Features Touched (#1–#8):** #6 (proof dependency blueprint DAG), #8.
- **What's Unique / Worth Studying in Source Code:** Note a real ecosystem gap we discovered: there is **no dominant open-source native VS Code extension specifically for interactive Lean Blueprint graphs** yet (only web/plasTeX generators + niche MCP wrappers). Building a native VS Code Custom Editor / Webview for LaTeX+Lean+Numerics epistemic blueprints would be a genuine differentiator!
- **Low-Star / Fork Signal:** Ecosystem gap identified.
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only`.

#### 4.5 `marimo-team/marimo-lsp` (Successor to Archived `marimo-team/vscode-marimo`)
- **Repo:** `marimo-team/marimo-lsp` — https://github.com/marimo-team/marimo-lsp *(replaces archived `marimo-team/vscode-marimo`, ★144, 2026-07-28, MIT)*
- **Stars / Forks / Last Push / License:** ★140 | ⑂31 | 2026-12-18 | Apache-2.0
- **Category:** Physics & Data Viewer (Reactive Notebooks + Agent Tools)
- **Tech Stack & VS Code APIs Used:** Python LSP + VS Code extension (`extension/package.json`, `engines.vscode: ^1.108.0`). Look at its cutting-edge 2026 `contributes`: **`languageModelTools`, `chatInstructions`, `chatSkills`**, `notebooks`, `notebookRenderer`, `debuggers`, `breakpoints`, `languages`, `viewsContainers`, `views`!
- **Features Touched (#1–#8):** #2 (reactive parameter sweeps without stale notebook cells!), #5 (interactive notebooks stored as clean Git-diffable `.py` files!), #8 (physics/scientific computing).
- **What's Unique / Worth Studying in Source Code:** **Absolute 2026 goldmine!** Not only does Marimo solve Jupyter's hidden-state/JSON-diff disaster by storing reactive DAG notebooks as pure `.py` files, its brand-new official VS Code extension **already exposes `languageModelTools`, `chatInstructions`, and `chatSkills` natively to VS Code's agent layer!** It is the cleanest real-world blueprint for how a scientific VS Code extension should expose structured tools & skills to AI agents.
- **Low-Star / Fork Signal:** **Low-star (★140) official successor repo — easy to miss if you only look at the old deprecated `vscode-marimo`!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Study its `languageModelTools` + `chatSkills` + `notebooks` + LSP architecture immediately.

#### 4.6 `silx-kit/vscode-h5web` — H5Web for VS Code (HDF5 / NeXus / NetCDF4 / JLD2)
- **Repo:** `silx-kit/vscode-h5web` — https://github.com/silx-kit/vscode-h5web
- **Stars / Forks / Last Push / License:** ★54 | ⑂7 | 2026-12-17 | MIT
- **Category:** Physics & Data Viewer (Scientific Binary Data)
- **Tech Stack & VS Code APIs Used:** TypeScript + React (`engines.vscode: >=1.100.0`), **`contributes.customEditors`**, `@h5web/app`, **`@h5web/h5wasm`** + `h5wasm-plugins` (pure WebAssembly HDF5 reader — **zero Python dependency!**), WebGL plots.
- **Features Touched (#1–#8):** #2 (inspect numerical sweep arrays/spectra directly), #5 (HDF5/NeXus/NetCDF4/Julia `.jld2`), #8 (physics/synchrotron/quantum simulation outputs).
- **What's Unique / Worth Studying in Source Code:** Built by ESRF/SILX physicists! Renders multi-dimensional HDF5 datasets (1D line/spectra plots, 2D heatmaps, complex-valued arrays, log/sym-log scales, attributes, slicing) purely in WebAssembly inside a VS Code Custom Editor — meaning it works instantaneously with zero kernel setup, even over Remote-SSH!
- **Low-Star / Fork Signal:** **Low-star physics-native gem (★54, actively maintained Dec 2026)!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Best blueprint for zero-dependency WASM binary scientific data visualization inside a VS Code Custom Editor (and ready to install out-of-the-box!).

#### 4.7 `etienneschalk/scientific-data-viewer` — Scientific Data Viewer (xarray: Zarr, NetCDF, HDF5, GRIB)
- **Repo:** `etienneschalk/scientific-data-viewer` — https://github.com/etienneschalk/scientific-data-viewer
- **Stars / Forks / Last Push / License:** ★27 | ⑂0 | 2026-12-18 | MIT
- **Category:** Physics & Data Viewer (Scientific Binary Data)
- **Tech Stack & VS Code APIs Used:** Zero-NPM-dep TypeScript (`engines.vscode: ^1.74.0`), **`contributes.customEditors`**, `views`, `walkthroughs`, backed by `xarray` in an **extension-managed `uv` Python environment** (or workspace interpreter). Published on BOTH VS Code Marketplace & OpenVSX!
- **Features Touched (#1–#8):** #2, #5 (NetCDF, **Zarr**, HDF5, GRIB, GeoTIFF, CDF, Kerchunk), #8.
- **What's Unique / Worth Studying in Source Code:** Covers **Zarr** and multi-dimensional labeled `xarray` datasets that H5Web does not, AND solves the Python-backend extension packaging headache cleanly via **one-click `uv` managed environment bootstrapping**!
- **Low-Star / Fork Signal:** **Micro-gem (★27, active v0.14.0 pushed Dec 18, 2026)!**
- **Phase 2 Deep-Clone Audit Priority:** `Strong` — Study its `uv`-bootstrapped Python sidecar + Custom Editor pattern for rich scientific inspection.

#### 4.8 `treeverse/vscode-dvc` — DVC Extension for VS Code (Experiment Tables & Overlaid Plots UI)
- **Repo:** `treeverse/vscode-dvc` — https://github.com/treeverse/vscode-dvc *(formerly `iterative/vscode-dvc`, moved to `treeverse` org)*
- **Stars / Forks / Last Push / License:** ★218 | ⑂31 | 2026-12-18 | Apache-2.0
- **Category:** Experiment Tracker
- **Tech Stack & VS Code APIs Used:** TypeScript (`extension/package.json`, `engines.vscode: ^1.90.0`) + React Webview (`webview/package.json`: **`@tanstack/react-table`**, `@reduxjs/toolkit`, `react-redux`, `@vscode/webview-ui-toolkit`, `prism-react-renderer`, Vega-Lite plots). Contributes `viewsContainers`, `views`, `colors`, `commands`, `languages`, `snippets`. No external database or web server required!
- **Features Touched (#1–#8):** #2 (experiment comparison tables, parameter columns, live-updating overlaid plots), #5 (embedded plot comparison dashboard), #7 (Git/DVC artifact versioning).
- **What's Unique / Worth Studying in Source Code:** **The single most important VS Code source-code reference for Feature #2!** While DVC itself is ML-scalar oriented (so it still suffers from ML assumptions unless adapted), its VS Code Webview architecture solves the hardest UI engineering problems: **sticky parameter/metric comparison tables (`@tanstack/react-table`), column pinning/filtering, live-updating multi-run Vega-Lite plot overlays, image/plot grids, and zero-daemon Git-backed state** inside a native VS Code editor tab!
- **Low-Star / Fork Signal:** **Low-star (★218) but production-grade Apache-2.0 codebase!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` — Essential architectural template for building a physics-native non-scalar Simulation Tracker Webview (run cards, regime coverage tables, convergence health badges, overlaid observable plots) inside VS Code.

#### 4.9 `dhimitriosduka1/sCode` & `devon7y/slurm-hpc-dashboard` — Native VS Code Slurm HPC Managers
- **Repos:**
  - `dhimitriosduka1/sCode` (https://github.com/dhimitriosduka1/sCode) — ★37 | ⑂6 | 2026-12-18 | MIT
  - `devon7y/slurm-hpc-dashboard` (https://github.com/devon7y/slurm-hpc-dashboard) — ★1 | ⑂0 | 2026-08-05 | MIT
- **Category:** Experiment Tracker / HPC & Slurm
- **Tech Stack & VS Code APIs Used:** Zero-dependency TypeScript (`engines.vscode: ^1.85.0` / `^1.60.0`), `viewsContainers`, `views`, `commands`, `menus`, status bar items + rich hover tooltips + Webview analytics panel (`slurm-hpc-dashboard`). `sCode` is published on BOTH VS Code Marketplace & OpenVSX!
- **Features Touched (#1–#8):** #2 (remote Slurm simulation job tracking, stdout/stderr log mapping, job arrays), #8 (HPC cluster ergonomics, multi-cluster `sshare` fairshare monitoring, GPU/partition load).
- **What's Unique / Worth Studying in Source Code:** Proves how clean native Slurm control inside VS Code can be over Remote-SSH: `sCode` provides live job queues, `nvidia-smi` partition pressure, one-click `.sh` submission, job array management, and smart right-click `stdout`/`stderr` log resolution; `slurm-hpc-dashboard` adds **multi-cluster status-bar aggregation** (`Fir: 0.372 | train_model (R) 1:23:45`), `sshare` sparklines, and local countdown timers between SSH polls!
- **Low-Star / Fork Signal:** **Micro-gems (★37 and ★1, both active in 2026, MIT)!**
- **Phase 2 Deep-Clone Audit Priority:** `Must` (`sCode`) / `Strong` (`slurm-hpc-dashboard`) — Tiny, clean MIT codebases directly reusable for our remote Slurm HPC simulation runner & monitor!

#### 4.10 `geriyoco/vscode-image-gallery` & Image-Diff / Plot Viewers
- **Repos:**
  - `geriyoco/vscode-image-gallery` (https://github.com/geriyoco/vscode-image-gallery) — ★85 | ⑂20 | 2025-12-25 | MIT (verified from `LICENSE`)
  - `paulheg/image-diff` (https://github.com/paulheg/image-diff) — ★3 | ⑂0 | 2026-04-14 | GPL-2.0
  - `raywiis/vscode-image-diff` (https://github.com/raywiis/vscode-image-diff) — ★15 | ⑂3 | 2026-08-26 | No License
- **Category:** Physics & Data Viewer (Plot Gallery & Diff)
- **Tech Stack & VS Code APIs Used:** `customEditors`, `panzoom` (`vscode-image-gallery`, <1 MB bundle, lazy loading tested on 10k images over Remote-SSH with auto-refresh).
- **Features Touched (#1–#8):** #2 (visual scan across hundreds of parameter-sweep plots), #5 (remote plot gallery + visual diff).
- **What's Unique / Worth Studying in Source Code:** `vscode-image-gallery` specifically targets **Remote-SSH plot/figure browsing at scale** (collapsible subfolder grids, 10k-image lazy loading in 1.5s, live file-watcher refresh as simulation sweeps emit new PNGs/SVGs).
- **Low-Star / Fork Signal:** **Low-star (★85) & micro-gems (★3 / ★15)!**
- **Phase 2 Deep-Clone Audit Priority:** `Reference-Only` — Install directly or reuse its lazy-loading remote thumbnail architecture for sweep plot galleries.

#### 4.11 Additional Verified Category 4 Scientific Data, PDF & Debugger Viewers
- **`haochengxia/vscode-pydata-viewer`** (https://github.com/haochengxia/vscode-pydata-viewer, ★36, MIT, 2026-03-18) & **`haochengxia/vscode-numpy-viewer`** (https://github.com/haochengxia/vscode-numpy-viewer, ★24, MIT, 2026-08-24) — Micro-gem `customEditors` for `.npz`/`.npy`/`.pkl`/`.pt`/`.pth` hooking into `@vscode/python-extension` active interpreter! Touches #5, #8. **Priority:** `Reference-Only`.
- **`dvirtz/vscode-parquet-viewer`** (https://github.com/dvirtz/vscode-parquet-viewer) — ★51 | ⑂6 | 2026-12-13 | MIT | Low-star `customEditors` for `.parquet` using Apache Arrow / `parquet-wasm`. Touches #5, #8. **Priority:** `Reference-Only`.
- **`ppp-one/simple-fits-viewer`** (★32, GPL-3.0, 2026-10-25) & **`gmegh/fitsimagevoy`** (★6, MIT, 2024-01-25) — Micro-gem `customEditors` for scientific FITS images/headers/colormaps. Touches #5, #8. **Priority:** `Reference-Only`.
- **`mathematic-inc/vscode-pdf`** (★72, Apache-2.0, 2026-12-17) & **`anton-dergunov/vscode-pdf-viewer`** (★3, MIT, 2026-11-03) — Lightweight `pdf.js` `customEditors`; `anton-dergunov`'s 3-star gem adds **in-PDF highlight saving & section cross-referencing**! Touches #5, #6, #8. **Priority:** `Reference-Only`.
- **`hediet/vscode-debug-visualizer`** (★8,174, GPL-3.0, 2025-03-17) & **`HugoTini/DebugTShow`** (★18, GPL-3.0, 2023-11-28) — Live in-debugger Plotly/Graphviz/PyTorch tensor visualization. Touches #5, #8. **Priority:** `Reference-Only`. *(Note: `076923/python-image-preview`, ★37, 2026-11-15, is **Proprietary EULA** → `Skip`.)*
- **`microsoft/vscode-jupyter`** (★1,547, MIT, 2026-12-18), **`microsoft/vscode-tensorboard`** (★7, MIT, 2026-12-16), **`quarto-dev/quarto`** (★669, AGPL-3.0, 2026-12-16) — Standard Jupyter/TensorBoard/Quarto VS Code integrations. Touches #2, #5, #8. **Priority:** `Reference-Only`.
- **`jeanp413/open-remote-ssh`** (https://github.com/jeanp413/open-remote-ssh) — ★700 | ⑂161 | 2026-12-14 | MIT | Essential open-source Remote-SSH alternative for VSCodium/Code-OSS (requires `AllowTcpForwarding yes` + `enable-proposed-api`). Touches #8. **Priority:** `Reference-Only`.

---

## Category 5: VS Code Extension Architecture Constraints & Opportunities (2025–2026)

To decide rigorously between **Option A (Fork a Standalone Harness like OpenResearch)** vs. **Option B (Compose on VS Code / VSCodium / Cursor)** vs. **Option C (Hybrid Companion)**, here are the verified engineering realities of the 2026 VS Code platform:

### 5.1 Opportunities (What VS Code Gives Us for Free — and New 2026 Superpowers)
1. **Unbeatable Scientific Editor & Multimedia Substrate:** Installing MIT/Apache extensions (`LaTeX-Workshop`, `vscode-lean4`, `Paperproof`, `marimo-lsp`, `vscode-h5web`, `scientific-data-viewer`, `vscode-pydata-viewer`, `vscode-image-gallery`, `vscode-zotero`, `sCode`, `excalidraw-vscode`, `foam`) immediately covers **~85% of Features #5 and #8** with years of battle-tested polish that would take a small team years to rebuild in Electron/Tauri.
2. **Custom Editors (`CustomEditorProvider` / `CustomTextEditorProvider`):** Any structured workspace file (`.chat` YAML trees like `ice-vscode`, `.kgraph.json` / `.canvas` epistemic maps, `.h5` via WASM like `vscode-h5web`, `.excalidraw.svg` dual-format diagrams) opens as a **first-class draggable, splittable editor tab** right next to `.tex`, `.lean`, and `.py` files — with native Git diffing, Undo/Redo, and dirty-state tracking!
3. **2026 Native Agentic Platform APIs (`microsoft/vscode` v1.109–v1.135+):**
   - **MCP + MCP Apps:** First-class support for `stdio` and Streamable HTTP MCP servers plus **MCP Apps** (rich interactive forms/charts/buttons rendered directly inside chat threads), portable across VS Code, CLI, and external hosts.
   - **Extension-Contributed Agent Tools & Skills:** As proven by `marimo-team/marimo-lsp` (`engines.vscode: ^1.108.0`), any domain extension can contribute **`languageModelTools`**, **`chatInstructions`**, and **`chatSkills`** directly into VS Code's agent loop — meaning our Simulation Tracker, Knowledge Graph, and Workspace Janitor extensions can expose both **human GUI panels AND agent-callable tools** simultaneously!
   - **Model-Agnostic BYOK & ACP:** Either hook custom models into VS Code's built-in chat via **`languageModelChatProviders`** (`vscode-unify-chat-provider`), OR drive Claude Code / OpenCode / Codex / Gemini CLI directly in a sidebar via **ACP (`@agentclientprotocol/sdk`)** (`omercnet/vscode-acp`, `formulahendry/vscode-acp`).
   - **Native `/btw` Side Chats & Agents Window:** VS Code v1.132+ natively supports single-level `/btw` prompt-cache-sharing side chats and subagent status tracking (elapsed time, active tools, models) inside its built-in Agents Window.
4. **Remote-SSH Split Extension Host (`extensionKind: ["workspace"]`):** A killer superpower for HPC computational physics! Extensions marked `"workspace"` execute natively **on the remote HPC login/compute node** right next to Slurm (`squeue`/`sbatch`/`sshare`), Python/conda/`uv`, and multi-GB HDF5/Zarr sweep directories, while VS Code transparently tunnels Webviews, Custom Editors, and file previews to the local Mac/laptop UI!

### 5.2 Hard Architectural Constraints & Pitfalls (Where VS Code Fights You)
1. **Secondary Side Bar (Auxiliary Bar) Has No Declarative Contribution Point:** Extensions **cannot** declare `"secondarybar"` or `"auxiliarybar"` in `package.json`. You must contribute views to the Primary Sidebar or Panel and ask users to drag them (or invoke fragile `workbench.action.moveView` commands that race across remote reconnects). This creates layout friction when trying to maintain a fixed 3-pane research layout (Explorer | Editor/Canvas | Side-Chat Tree).
2. **Webview Sandbox, Memory & IPC Ceiling:**
   - Every Webview runs in an isolated iframe communicating via JSON `postMessage` across the Extension Host IPC bridge. Passing large scientific arrays (>50 MB) over `postMessage` stalls the Extension Host — extensions must either parse binary chunks via WASM/local URI (`vscode-h5web`) or stream from a localhost HTTP/WebSocket daemon (`threadside`, `marimo`).
   - Keeping many Webviews alive (`retainContextWhenHidden: true` — needed for stateful React Flow / Cytoscape knowledge graphs or DVC comparison tables) consumes significant Electron RAM.
   - Chromium builds shipped with VS Code omit proprietary media codecs (AAC/HEVC), and Webviews cannot break out of their pane bounds (no floating multi-monitor pop-out overlays except via separate Auxiliary Editor Windows).
3. **Native Chat Lock-In & Recursive Tree Limitation:**
   - VS Code's built-in `/btw` side chat is **single-level** (not an arbitrary recursive tree-of-side-chats with visual minimap & "distill-and-merge-back"), and native Copilot Chat / Agents Window remains coupled to Microsoft's Copilot auth/UX cadence.
   - Building a **true recursive side-chat tree (#4)** or **non-Git dual-graph epistemic workspace (#6)** requires our own Webview / Custom Editor (`ice-vscode` / `phi` / `threadside` pattern) rather than relying purely on VS Code's built-in chat UI.
4. **The VSCodium / OpenVSX / Cursor Compatibility Minefield:**
   - Official Microsoft `Remote - SSH`, `Pylance`, and `C/C++` debugger are **closed-source and actively block VSCodium / Code-OSS builds**. Running cleanly on VSCodium requires replacing them with `jeanp413/open-remote-ssh` (needs `AllowTcpForwarding yes` + `enable-proposed-api`), `basedpyright`, and `clangd`.
   - Cursor & Windsurf use OpenVSX and sometimes lag upstream VS Code API versions (note `LaTeX-Workshop` already requires VS Code `^1.114.0`, and `languageModelChatProviders` requires `^1.115.0`!). Targeting **VS Code `^1.96–1.105` + OpenVSX-compatible standard APIs (Custom Editors, Webviews, TreeViews, MCP, ACP)** preserves portability across VS Code, Cursor, and VSCodium; relying on bleeding-edge `1.115+` Copilot Chat APIs locks you tightly to Microsoft VS Code.
5. **Cross-Extension State Fragmentation:** Composing 10 independent extensions means Foam doesn't know about DVC runs, DVC doesn't know about Slurm jobs, and ACP chat doesn't know about Paperproof lemmas — **unless a shared workspace-local daemon / plain-text registry + MCP server** acts as the single source of truth tying them together!

### 5.3 Bottom-Line Architectural Takeaway for the Study
- **Do NOT fork VS Code / Code-OSS** (`voideditor/void`'s abandonment of `void-legacy` proves the rebase tax is lethal for a small team).
- **Do NOT fork `cline/cline` wholesale unless you want to inherit 100k+ LOC of fast-churning coding-agent plumbing** (`AI-Hydro` is our Phase 2 test case to check how painful Cline fork maintenance actually is).
- **The High-Leverage "Compose on VS Code" Architecture:** Keep **stock VS Code (or Cursor)** as the shell (inheriting LaTeX Workshop, Lean 4 + Paperproof, Marimo LSP, H5Web, Scientific Data Viewer, Zotero, Image Gallery, and Remote-SSH for free), backed by **one shared local/remote Research Core Daemon (MCP + SQLite/plain-text Git registries + ACP orchestrator)** and **3 thin, focused VS Code extensions / Custom Editors**:
  1. **Agent & Side-Chat Tree Extension** (combining `omercnet/vscode-acp` + `richardhyy/ice-vscode` `.chat` tree / `gnassro/phi` branching + `jakemismas/claude-code-nest` Fleet View)
  2. **Physics Simulation & Slurm Tracker Webview** (adapting `treeverse/vscode-dvc`'s `@tanstack/react-table` + plot overlay architecture + `dhimitriosduka1/sCode`'s Slurm panel for non-scalar convergence/regime runs)
  3. **Dual-Graph Epistemic Canvas Custom Editor** (adapting `excalidraw`/`hediet/vscode-drawio` code-span linking + `yonge123/vscode-markdown-nodegraph` pinned layouts + `foambubble/foam` link-preserving refactors for safe #7 garbage collection).

---

## Phase 2 Deep-Clone Audit Shortlist (14 `Must` + 15 `Strong` Repositories)

### Tier 1 — `Must` Audit in Phase 2 (14 Repos)
1. **`cline/cline`** — Shadow-Git workspace checkpoints, `spawn_agent` subagents, gRPC host/UI split, MCP UX.
2. **`Kilo-Org/kilocode`** (`v2` branch) — MIT-licensed SolidJS VS Code shell wrapping `@opencode-ai/core` + parallel `subagent_delegation` + `kilo-memory`/`kilo-sandbox`.
3. **`Zoo-Code-Org/Zoo-Code`** — Active Roo Code continuation: Boomerang Orchestrator, `.roomodes`, Destructive Command Guard (DCG), worktrees.
4. **`AI-Hydro/AI-Hydro`** — Empirical diff audit: how a real computational science group forked Cline + bridged Python tools (`aihydro-tools`).
5. **`formulahendry/vscode-acp`** & **`omercnet/vscode-acp`** — Clean MIT `@agentclientprotocol/sdk` VS Code clients driving Claude Code / OpenCode / Codex / Gemini CLI + MCP forwarding.
6. **`gnassro/phi`** — Clean 19-star MIT implementation of an interactive branching Conversation Tree inside a VS Code sidebar webview.
7. **`richardhyy/ice-vscode`** — 8-star Apache-2.0 Custom Editor storing forkable conversation trees as plain-text `.chat` YAML files with MCP.
8. **`jakemismas/claude-code-nest`** — 40-star zero-dep MIT Fleet View, unread/question markers, and virtual folder/tag session organizer.
9. **`Paper-Proof/paperproof`** — Visual Gentzen proof-tree rendering (React + KaTeX + `perfect-arrows`) over Lean 4 LSP in VS Code.
10. **`marimo-team/marimo-lsp`** — Cutting-edge 2026 blueprint for a scientific extension contributing `languageModelTools` + `chatSkills` + reactive `.py` notebooks.
11. **`silx-kit/vscode-h5web`** — Zero-Python WASM HDF5/NeXus scientific binary Custom Editor (`@h5web/h5wasm` + WebGL).
12. **`treeverse/vscode-dvc`** & **`dhimitriosduka1/sCode`** — Production `@tanstack/react-table` + overlaid plot Webview architecture (`vscode-dvc`) paired with zero-dep native Slurm HPC cluster UI (`sCode`).

### Tier 2 — `Strong` Audit Candidates (15 Repos)
- **`microsoft/vscode-copilot-chat`** (frozen May 2026 snapshot of VS Code core's `chatSessions`/`chatAgents`/`languageModelChatProviders`/`/btw` architecture)
- **`smallmain/vscode-unify-chat-provider`** (`languageModelChatProviders` BYOK mechanics)
- **`PawanOsman/OpenCursor`** (dual `apps/vscode` + `apps/desktop` MIT monorepo)
- **`DeepMyst/Mysti`** (multi-harness Claude Code + Codex debate & Canvas)
- **`luisfelipesena/threadside`** (1-star hybrid web-app docking into Secondary Side Bar + `/btw` + Remote-SSH)
- **`subhashkhileri/agntree`** & **`a9a4k/vscode-deck`** (multi-CLI worktree/tmux agent session trackers)
- **`JJordan0C/owlr-ai`** (Rust live agent replay + illuminated architecture map)
- **`foambubble/foam`**, **`excalidraw/excalidraw-vscode`**, **`hediet/vscode-drawio`**, **`yonge123/vscode-markdown-nodegraph`** (backlink/rename-sync, dual-format canvas, code-span links, persistent graph coordinates)
- **`etienneschalk/scientific-data-viewer`**, **`leanprover/vscode-lean4`**, **`devon7y/slurm-hpc-dashboard`** (`uv`-managed `xarray` Zarr viewer, Lean Infoview RPC, multi-cluster Slurm fairshare bar).
