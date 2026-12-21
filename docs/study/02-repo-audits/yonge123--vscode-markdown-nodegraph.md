# Repo Audit: `yonge123/vscode-markdown-nodegraph`

- **URL:** https://github.com/yonge123/vscode-markdown-nodegraph
- **Audited Commit:** `06a8672` (`2026-03-10`) · **Version:** `1.0.2` (branch `master`)
- **Verified License:** `MIT` (verified in `LICENSE:1-21`, `Copyright (c) 2026 JeongYongHwang`; note `package.json:1-43` omits a `"license"` field). Runtime graph engine `vis-network@10.0.2` (dual-licensed `Apache-2.0` / `MIT`, zero commercial watermark trap) is **not** declared in `package.json` or bundled locally—it is fetched at runtime from `https://cdnjs.cloudflare.com` (`extension.js:445-446, 685-687`).
- **Track:** `Tier-2` — `Tier-2: VS Code Micro-Gems` *(Phase 1 question: "0★, MIT — pinned graph coordinates")*
- **Primary Stack:** Vanilla CommonJS JavaScript (`extension.js`, 1,252 LOC) + VS Code Webview API (`^1.80.0`) + CDN-loaded `vis-network@10.0.2` (zero bundler, zero TypeScript compilation, zero runtime npm dependencies, zero tests; direct VS Code port of `yonge123/mkdocs-nodegraph`, `README.md:5`).
- **Strategic Verdict:** `ANTI-PATTERN / DO NOT ADOPT`
- **Customization Effort:** `N/A` *(do not adopt, compose, or maintain a fork—the single 1,252-LOC script's coordinate persistence, CDN loading, and link resolution are structural anti-patterns; if desired, only 2–3 tiny 10–25 line VS Code/canvas UX idioms are worth referencing while building a clean workspace-scoped, offline, typed-edge graph viewer over Cytoscape or React Flow).*

---

## 1. Executive Verdict

`yonge123/vscode-markdown-nodegraph` is a single-file, **1,252-LOC** VS Code Webview extension (`extension.js`) ported from `mkdocs-nodegraph` (`README.md:5`) that scans workspace `.md` files for `[[wikilinks]]` and `[text](*.md)` links and renders an undirected `vis-network` force-directed graph. What it gets right is minimal and ergonomic: a zero-build single-file footprint, non-focus-stealing click-to-open (`preserveFocus: true` into `ViewColumn.One`, `Ctrl/Cmd+Click` for new tab, `Alt+Click` for frontmatter `mdfile_site`, `extension.js:58-62, 1012-1016`), viewport-synced `<canvas>` background grid (`extension.js:1162-1185`), and two pragmatic dark-mode `vis-network` workarounds (`safeNodeUpdate` and `_restoreAllNodeColors`, `extension.js:847-864, 1035-1046`).

**However, source-code inspection directly refutes the Phase 1 "pinned graph coordinates" hypothesis and uncovers critical anti-patterns for a physics research harness:**
1. **No true per-node pinning & opaque cross-workspace state collision:** Saved node `(x, y)` coordinates are NOT stored in a Git-diffable workspace JSON file—they are stored in VS Code's opaque SQLite `context.globalState` under a **single global key `'nodegraph.state'`** (`extension.js:45, 77, 84`). Opening Workspace B silently collides with and overwrites Workspace A's layout on the first click or drag (`extension.js:1006-1007, 1031`). Worse, restored nodes are explicitly marked `fixed: false` (`extension.js:953`) while physics is globally frozen (`extension.js:965`), leaving the Physics checkbox falsely checked (`extension.js:1051, 1065`), stranding newly added nodes unsimulated, and causing all arranged nodes to drift if physics is toggled back on.
2. **Offline / air-gapped HPC breakage:** `vis-network@10.0.2` JS and CSS are fetched at runtime from `https://cdnjs.cloudflare.com` with no bundled fallback (`extension.js:445-446, 685-687`); without public internet access on Laptop C, the webview hangs forever on the loading spinner (`extension.js:674-677`).
3. **Broken graph fidelity & stale updates:** Duplicate basenames (e.g., `run_01/README.md` vs. `run_02/README.md`) drop overwritten files from `pathSet` so no edges can target them (`extension.js:134-136, 183`); relative Markdown links (`./`, `../`) ignore `path.dirname(relPath)` (`extension.js:178-182`); all edges are undirected, untyped, and unlabeled (`extension.js:185-186, 393-405`); `tags:` advertised in `README.md:34-37` is unimplemented; `onDidChange` is omitted and no Refresh button exists despite `README.md:27, 68` (`extension.js:109-110, 654-658`); and reopening the panel permanently leaks a `FileSystemWatcher` each time (`extension.js:98-111`).

**Takeaway:** **Do not adopt, compose, or fork.** Use this audit purely as a design-antipattern checklist (never use `globalState` for workspace layouts, never simulate pinning via global physics disable, never load webview renderers from CDN) and borrow at most the `preserveFocus: true` click-to-open idiom and `canvasToDOM` grid sync if relevant.

---

## 2. Verified Architecture & Code Map

```text
yonge123/vscode-markdown-nodegraph/     (7 files total; 1,394 text LOC; zero bundler/tests/lockfile)
├── LICENSE                  (21 LOC)   # Standard MIT License (Copyright 2026 JeongYongHwang)
├── package.json             (43 LOC)   # Contributes 1 command (nodegraph.open), editor/title icon, Ctrl/Cmd+Shift+G;
│                                       # zero dependencies, zero configuration settings, omits "license" field (L1-43)
├── README.md                (78 LOC)   # Docs citing mkdocs-nodegraph origin (L5); claims unimplemented tags (L34-37),
│                                       # on-modify auto-refresh (L27), and Refresh button (L68)
├── extension.js          (1,252 LOC)   # Monolithic CommonJS extension host + inline HTML/CSS/JS webview:
│   ├── L1-115                          # activate(): singleton WebviewPanel (ViewColumn.Beside), IPC bus
│   │                                   # (ready/openFile/openUrl/saveState/resetState/dead refresh), leaked watcher
│   ├── L117-234                        # collectGraphData(): *.md glob, broken basenameToPath/pathSet (L130-136),
│   │                                   # sync fs.readFileSync (L151), regex frontmatter (L153-161), undirected links
│   │                                   # (L174-188), 6 parallel full-workspace image findFiles scans (L210-232)
│   ├── L236-337                        # fixSvgColors() (L236-304, dead at runtime) + resolveIconDataUri() (L305-337)
│   ├── L339-425                        # Node/edge builders (L339-409) + sendGraphData() postMessage wrapper (L412-425)
│   ├── L429-688                        # getWebviewContent(): CSP + cdnjs vis-network CSS/JS + inline dark CSS + HTML
│   ├── L689-932                        # Inline Webview JS: DEFAULT_PREFS, DOM control builders, safeNodeUpdate (L847),
│   │                                   # slider/toggle/color handlers (L867-931)
│   ├── L934-1103                       # buildGraph(), initNetwork(), _restoreAllNodeColors(), loadPreferences(),
│   │                                   # savePrefs(), resetPrefs(), savePositions()
│   └── L1108-1252                      # Node visibility, debounced search/navMatch, drawGrid() canvas sync (L1162),
│                                       # showTooltip(), message handler topology-skip (L1212-1228), Math.random nonce
└── src/
    ├── nodegraph_icon.svg    (8 LOC)   # Extension icon vector source
    ├── nodegraph_icon.png   (binary)   # Extension icon PNG referenced by package.json:7
    └── image001.png         (binary)   # README screenshot
```

**Component Layer Mapping:**
- **Extension Host / Backend:** `extension.js:16-115` (`activate`), `extension.js:122-425` (`collectGraphData`, `sendGraphData`). Runs inside VS Code's Node.js extension host; zero persistent daemon, zero HTTP/WebSocket server, zero database engine of its own.
- **Storage / Persistence:** Strictly VS Code's opaque user-level SQLite `context.globalState` under a single unnamespaced key `'nodegraph.state'` (`extension.js:45, 77, 84, 91, 104`). Zero workspace files written; `.md` files are read-only (`extension.js:151`).
- **Agent Runtime / Protocol:** None (zero LLM, agent CLI, ACP, MCP, or VS Code Language Model tool code anywhere in the repository).
- **UI / Windowing / Canvas:** Singleton `vscode.WebviewPanel` opened in `ViewColumn.Beside` with `retainContextWhenHidden: true` (`extension.js:11, 22-34`), rendering a CDN-loaded `vis-network@10.0.2` canvas layered over an HTML5 2D grid `<canvas>` and an absolute frosted-glass control overlay (`extension.js:459-486, 627-687`).
- **Remote / HPC Layer:** None implemented. Inherits VS Code Remote-SSH extension-host placement (`package.json:15` has no `extensionKind` override), but fails on offline/air-gapped clients due to `cdnjs.cloudflare.com` (`extension.js:445-446, 685-687`).
- **Plugin / Extension Hooks:** Single command `nodegraph.open` (`package.json:17-23`), editor-title menu icon (`package.json:24-31`), and keybinding (`package.json:32-38`). `activate()` returns `void` (`extension.js:16-115`); zero `contributes.configuration`, zero exported API, zero URI handlers.

---

## 3. Rubric Scorecard (Code-Cited)

*Note: `yonge123/vscode-markdown-nodegraph` is a single-purpose VS Code Markdown link-graph visualizer. Genuinely out-of-scope functional axes (`#1`, `#2`, `#3`, `#4`, `#7`, `#8`) are marked `N/A` (`-1` in JSON) per rubric rules ("Physics" in `extension.js:707, 993` is purely `vis-network` spring-force layout, not scientific physics). Touched functional axes (`#5`, `#6`) and all six Architecture/UX/Remote/Safety axes (`A1`–`A6`) are scored `0–5`.*

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| **#1 Model-Agnostic Core** | **N/A** | Single-purpose VS Code Markdown graph extension; zero LLM, agent CLI, MCP, or ACP code (`package.json:1-43`, `extension.js:1-1252`). |
| **#2 Physics Sim Tracker** | **N/A** | Out of scope; no experiment/run ledger, metric cards, parameter sweeps, tolerance checks, or job tracking. |
| **#3 Subagents Tracker** | **N/A** | Out of scope; zero subagent spawning, worktree ownership, or process orchestration. |
| **#4 Side-Chat Tree** | **N/A** | Out of scope; zero chat session schema, branching message UI, or prompt builder. |
| **#5 Explorer & Multi-Media** | **2** | Works as a basic visual `.md` file launcher: non-focus-stealing click-to-open (`preserveFocus: true` in `ViewColumn.One`), `Ctrl/Cmd+Click` new tab, `Alt+Click` external `mdfile_site` (`extension.js:58-62, 1012-1016`), workspace SVG/PNG node icons via `asWebviewUri` (`extension.js:305-324`), debounced filename/path search with animated camera jump (`extension.js:1117-1149`), and relative-path tooltips (`extension.js:1188-1206`). Brittle: `.md`-only (no LaTeX/Lean/code/PDF/HDF5/plot views), strips `#heading` anchors (`extension.js:139`), lacks reveal-in-explorer or copy-path actions, runs 6 full-workspace image globs per build (`extension.js:210-232`), and fails completely offline via CDN (`extension.js:685-687`). |
| **#6 Logical Knowledge Graph** | **2** | Extracts `[[wikilinks]]` and `[text](*.md)` links (`extension.js:139-140`), keeps coordinates separate from `.md` content (`extension.js:151`), scales node size by degree (`extension.js:348`), and persists `(x, y)` + viewport (`extension.js:1070-1103`). Severely brittle for research graphs: (1) **opaque colliding `context.globalState` single key `'nodegraph.state'`** (`extension.js:45, 77`)—non-Git-diffable and corrupts across workspaces; (2) **no per-node pinning** (`fixed: false` + global physics freeze, `extension.js:953, 965`); (3) **undirected, untyped, unlabeled edges** (`extension.js:185-186, 393-405`) and unimplemented `tags:` (`extension.js:158` vs `README.md:34-37`); (4) **duplicate basenames dropped from `pathSet`** (`extension.js:134-136`) and un-resolved relative `./`/`../` links (`extension.js:178-182`); (5) **silent edit blindness** (`onDidChange` omitted, no Refresh button, count-only diff at `extension.js:109-110, 654-658, 1218-1225`). |
| **#7 File Org & Safe GC** | **N/A** | Out of scope; strictly read-only workspace visualizer (`fs.readFileSync` only at `extension.js:151, 331, 335`) with zero file organization, worktree management, or deletion logic. |
| **#8 Physics-Specific (`#8a–#8i`)** | **N/A** | Out of scope; generic Markdown/MkDocs wiki graph extension (`README.md:5`). Its "Physics" toggle/sliders (`extension.js:707-719, 993-1000`) control `vis-network` `forceAtlas2Based` graph layout forces, not scientific physics workflows. |
| **A1 Frontend UI/UX & Workbench Polish** | **2** | Inherits VS Code `WebviewPanel` docking/splitting (`ViewColumn.Beside`, `retainContextWhenHidden: true`, `extension.js:22-34`), thoughtful `preserveFocus: true` browsing (`extension.js:61`), collapsible frosted-glass HUD (`extension.js:459-486`), keyboard search cycling (`extension.js:775-777`), infinite `canvasToDOM` grid (`extension.js:1162-1185`), and `vis-network` dark-mode fixes (`extension.js:847-864, 1035-1046`). Docked to `2` for: singleton panel (`extension.js:11, 18-21`), hard-coded dark colors ignoring `--vscode-*` theme tokens (`extension.js:450-623`), Physics toggle UI/engine desync (`extension.js:965, 1051, 1065`), invalid `rgba(...)` default on `<input type="color">` resetting to black (`extension.js:711, 833`), missing Refresh button (`extension.js:654-658` vs `README.md:68`), infinite spinner on CDN failure (`extension.js:674-677`), and zero context menu / path tracing actions. |
| **A2 Remote Control (`C → A → B`)** | **1** | Zero remote daemon, standalone web UI, or `A → B` Slurm/HPC layer. While VS Code Remote-SSH runs `extension.js` on Machine A (`package.json:15`), the webview **fails completely on air-gapped/offline networks** due to CDN `vis-network` (`extension.js:445-446, 685-687`), `context.globalState` collides across all remote workspaces on Machine A (`extension.js:45, 77`), and synchronous `fs.readFileSync` + 6 full-workspace image globs stall on large remote HPC/NFS trees (`extension.js:151, 210-232`). |
| **A3 Forkability & Rebase Cost** | **3** | Tiny, immediately readable 1,252-LOC single-file MIT extension with zero npm runtime dependencies and near-zero upstream churn (`0★`, `2026-03-10`). Held back from `4–5` by zero modularity (host code + HTML + CSS + 550 LOC of webview JS jammed inside one template literal at `extension.js:433-1240`), zero TypeScript/linting/tests/bundler/lockfile, and dead code (`fixSvgColors` at `extension.js:236-304`, `'refresh'` handler at `extension.js:90-94`). |
| **A4 Plugin / Extension Surface** | **1** | Contributes only a single command (`nodegraph.open`), editor-title icon, and shortcut (`package.json:16-39`). Zero `contributes.configuration` settings (contradicting `package.json:4`), `activate()` exports `void` (`extension.js:16-115`), zero Custom Editor/URI handler/MCP hooks, and zero workspace-level JSON schema for external tools or agents to read/write graph nodes or coordinates. |
| **A5 License & Packaging** | **2** | Clean `MIT` `LICENSE:1-21` and dual `Apache-2.0`/`MIT` `vis-network@10.0.2` (zero commercial watermark traps). Heavily docked for poor packaging hygiene: `package.json` omits `"license"`, `"dependencies"`, and build/package scripts (`package.json:1-43`), no lockfile or `.vscodeignore`, manual `~/.vscode/extensions/` copy instructions (`README.md:48-51`), runtime CDN dependency (`cdnjs.cloudflare.com`, `extension.js:445-446, 685-687`) breaking offline VSIX guarantees, nonexistent `media/` in `localResourceRoots` (`extension.js:30`), and bus factor = 1 (`0★`). |
| **A6 Safety & Data-Loss Invariants** | **2** | Positive invariants: strictly read-only on workspace files (`fs.readFileSync` only at `extension.js:151`), XSS-safe `textContent` DOM rendering (`extension.js:794, 812, 1195-1203`), and CSP header present (`extension.js:438-443`). Undercut by concrete verified bugs: (1) **cross-workspace layout overwrite/loss** via single `globalState` key `'nodegraph.state'` (`extension.js:45, 77, 1007`); (2) **permanent `FileSystemWatcher` leak** on every panel reopen (`extension.js:98-111`); (3) **weak `Math.random()` CSP nonce** (`extension.js:1243-1248`) + external CDN script execution (`extension.js:440`); (4) **unvalidated `openUrl` URI schemes** (`extension.js:70-72`), unchecked `path.join` in `openFile` (`extension.js:55`), and arbitrary absolute `mdfile_icon` disk reads (`extension.js:315`); (5) **blocking `fs.readFileSync` + 6 workspace-wide image scans** (`extension.js:151, 210-232`). |

---

## 4. Source-Code Probe Findings

### Probe 1 — Data Model, Graph Schema & "Pinned Graph Coordinates" (`#2, #6`) — *Core Phase 1 Question*
- **Coordinate Persistence Anti-Pattern #1 — Single Global Key Collision (`extension.js:45, 77, 84, 91, 104, 1006-1007, 1031`):**
  Every state read and write targets VS Code's user-global SQLite database via one hard-coded key:
  ```js
  const savedState = context.globalState.get('nodegraph.state', {});
  ...
  await context.globalState.update('nodegraph.state', msg.state);
  ```
  There is no workspace URI prefix, no `context.workspaceState`, and no workspace `.json` layout file. Because `network.on('click', () => savePositions())` (`extension.js:1006-1007`) and `dragEnd` (`extension.js:1031`) overwrite `'nodegraph.state'` with the *current* workspace's `network.getPositions()`, opening a second repository and clicking any node permanently destroys the first repository's entire saved layout. Furthermore, opaque SQLite storage in VS Code's `globalStorage` cannot be Git-diffed, shared across collaborators, or updated by agents.
- **Coordinate Persistence Anti-Pattern #2 — Global Physics Freeze, NOT Per-Node Pinning (`extension.js:948-967, 1051, 1065`):**
  ```js
  return p ? { ...n, x: p.x, y: p.y, fixed: false } : n;
  ...
  if (hasSavedPos) {
    network.setOptions({ physics: { enabled: false, stabilization: { enabled: false } } });
    network.fit({ animation: false });
  }
  ```
  Restored nodes are explicitly given `fixed: false` (`extension.js:953`). Persistence is faked by turning off the global physics engine whenever `Object.keys(savedPos).length > 0` (`extension.js:963-967`). Three concrete failures follow directly:
  1. **UI/Engine Desync:** `loadPreferences(hasSavedPos)` checks the Physics checkbox according to `prefs.physics` (default `true`, `extension.js:707, 1051`), but skips applying it to `network` when `hasSavedPos` is true (`extension.js:1065`)—so the UI says Physics is ON while simulation is OFF.
  2. **Stranded New Nodes:** Creating a new `.md` note in a workspace with saved coordinates leaves the new node without an `(x, y)` entry while physics is globally disabled (`extension.js:952-965`), piling new nodes unsimulated.
  3. **All-or-Nothing Unpinning:** Toggling Physics ON to lay out new nodes causes *every* previously arranged node to drift away because all nodes carry `fixed: false`.
  *(By contrast, true per-node pinning stores `{ id: { x, y, pinned: true } }` in a workspace-local Git-diffable JSON sidecar, sets `fixed: { x: true, y: true }` only on explicitly pinned nodes, and allows force-layout or hierarchical ELK/Dagre placement for unpinned/new nodes.)*
- **Content Separation (Positive Principle, Flawed Backend):** `.md` files are strictly read-only (`extension.js:151`) and never polluted with coordinate frontmatter—conceptually separating layout from content, though persisted to the wrong backend.
- **Undirected, Untyped Link Model & Basename-Collision Data Bug (`extension.js:127-188, 381-407`):**
  - **Duplicate Basename Edge Drop (`extension.js:130-136, 183, 391`):**
    ```js
    for (const uri of uris) {
      const rel  = vscode.workspace.asRelativePath(uri, false);
      const base = path.basename(rel, '.md');
      basenameToPath[base] = rel;
    }
    const pathSet = new Set(Object.values(basenameToPath));
    ```
    Building `pathSet` from `Object.values(basenameToPath)` instead of all `rel` paths means that whenever two folders share a filename (ubiquitous in research trees: `exp_a/README.md` & `exp_b/README.md`, `sweep1/notes.md` & `sweep2/notes.md`), the overwritten file is **absent from `pathSet`** and rejected by `if (!targetPath || !pathSet.has(targetPath)) continue` (`extension.js:183, 391`)—making it impossible for any edge to connect to it, even via an exact relative Markdown link!
  - **Unresolved Relative Markdown Links (`extension.js:178-182, 387-390`):** Links like `[derivation](./appendix.md)` or `[overview](../index.md)` are never resolved relative to `path.dirname(relPath)`; `directHit` misses and falls back to the colliding `basenameToPath[linkBase]`. Multi-root workspaces also collide because `asRelativePath(uri, false)` omits the root folder name (`extension.js:132, 146`).
  - **Raw Regex Parsing & Undirected Collapsing (`extension.js:139-140, 153-170, 185-186, 393-405`):** Links inside fenced code blocks or inline code spans are parsed as real edges; `dataDic` is symmetrized (`:185-186`) and `edgeSet` sorts `[relPath, targetPath]` (`:393`), destroying link directionality and allowing zero edge types, labels, or weights.
  - **Unimplemented `tags:` Frontmatter (`extension.js:153-161` vs. `README.md:30-43`):** The frontmatter parser (`/^(\w+):\s*(.+)/` at `:158`) cannot parse YAML lists and never reads `tags`; only `mdfile_color` (`:346`), `mdfile_site` (`:349`), and `mdfile_icon` (`:352`) are consumed.
  - **Fragile Implicit Edge IDs (`extension.js:405, 908-913, 938-940`):** `edges.push(...)` omits `id` (`:405`), `edgesBackup` copies `edges` right after `new vis.DataSet(edges)` (`:938-940`), and `applyEdgeSliders()` updates by `e.id` (`:912`), implicitly depending on `vis.DataSet` mutating caller objects in place.
- **Silent Staleness on File Edits (`extension.js:100-111, 654-658, 1212-1228`):**
  - Contradicting `README.md:27` (*"Auto-refresh when markdown files are created, deleted, or modified"*), `watcher.onDidChange` is intentionally omitted (`extension.js:109-110`).
  - Contradicting `README.md:68` (*"Refresh | Re-scan workspace files"*), no Refresh button exists in the panel HTML (`extension.js:654-658`), stranding the host's `case 'refresh'` handler (`extension.js:90-94`) as dead code.
  - Even if triggered, the webview handler (`extension.js:1218-1225`) short-circuits whenever `cur.length === incoming.length && visEdges.get().length === msg.edges.length` and all node IDs still exist—silently dropping edge rewirings (`A-B` → `A-C`) and frontmatter color/icon/URL changes.

### Probes 2–4 — Run Cards (`#2, #8a`), Chat Tree (`#4`), Agent Protocol & Subagents (`#1, #3`)
- **Out of Scope (`N/A`):** Verified across all 1,252 LOC of `extension.js` and `package.json:1-43` that the repo contains zero simulation run schema, metric/plot comparison, conversation tree, prompt builder, LLM provider, MCP/ACP adapter, or subagent/worktree logic.

### Probe 5 — Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **Good Ergonomic Primitives Worth Noting:**
  - **Non-focus-stealing navigation (`extension.js:58-62, 1012-1016`):** Clicking a graph node opens the Markdown document in `ViewColumn.One` with `preserveFocus: true` so the user can rapidly inspect notes from the graph without losing canvas focus; `Ctrl/Cmd+Click` opens a persistent non-preview tab in `ViewColumn.Active`; `Alt+Click` opens frontmatter `mdfile_site` externally.
  - **`vis-network` Dark-Theme Stability Workarounds (`extension.js:847-864, 1028-1046`):** `safeNodeUpdate()` merges live `shape`, `image`, `color`, `opacity`, and `shapeProperties` before partial `visNodes.update()` calls (preventing `vis-network` from blanking image nodes), and `_restoreAllNodeColors()` reverts `vis-network`'s dark-unfriendly selection dimming on `selectNode`/`deselectNode`/`dragStart`/`dragEnd`.
  - **Viewport-Synced Infinite Grid (`extension.js:1162-1185`):** Renders a crisp 2D grid on an underlying `<canvas>` locked to `network.canvasToDOM({ x: 0, y: 0 })` across `zoom`, `dragEnd`, `animationFinished`, and `resize`.
  - **Keyboard Search Cycling (`extension.js:773-777, 1117-1159`):** 200 ms debounced substring search across basename/label/path, storing node IDs only (avoiding stale node snapshots), cycling with `Enter`/`Shift+Enter` and up/down buttons via animated `network.moveTo()`.
- **UI/Media Gaps & Verified Bugs:**
  - **Broken `gridColor` Picker (`extension.js:711, 831-835`):** `DEFAULT_PREFS.gridColor` is `'rgba(255,255,255,0.055)'`, assigned directly to `<input type="color">.value` (`:833`), which rejects non-`#rrggbb` strings and snaps the picker swatch to `#000000`.
  - **Hard-coded dark palette (`extension.js:450-624`):** Uses raw hex literals (`#0d0f14`, `#191b20`, `#c8d0e0`) instead of VS Code `--vscode-*` CSS variables, clashing with light/high-contrast themes.
  - **Singleton panel (`extension.js:11, 18-21`):** Only one `WebviewPanel` can exist per window; no multi-view or filtered-subgraph side-by-side comparison.
  - **Dead SVG color normalizer (`extension.js:236-304, 321-336`):** `sendGraphData` always passes `panel.webview` (`:414`), so `if (webview)` at `:321` always returns `asWebviewUri`, making the 69-line `fixSvgColors()` function and base64 fallback unreachable dead code at runtime.
  - **Zero scientific media or path tracing:** Markdown-only; no LaTeX/Lean/code/PDF/HDF5/NPZ/plot previews, no reveal-in-explorer or copy-path context menu, and wikilink `#section` anchors are stripped (`extension.js:139`).

### Probe 6 — Remote Control & HPC Execution (`#2, #8i, A2`)
- **Offline/Air-Gapped Failure (`extension.js:438-446, 684-687`):** Loading `vis-network@10.0.2` CSS and JS from `https://cdnjs.cloudflare.com` breaks completely on air-gapped HPC environments, restricted lab networks, or offline laptops—throwing `ReferenceError: vis is not defined` inside `buildGraph` while `#ngLoading` spins forever (`extension.js:674-677`).
- **Remote-SSH Bottlenecks (`extension.js:45, 151, 210-232`):** Because `package.json:15` has no `extensionKind`, Remote-SSH runs `extension.js` on Machine A. On every open or `.md` create/delete, it runs **6 parallel `vscode.workspace.findFiles('**/*.{svg,png,jpg,jpeg,gif,webp}')` scans** across the entire remote workspace (`:210-232`)—even if zero files declare `mdfile_icon`—and synchronously reads every `.md` file via `fs.readFileSync` (`:151`), stalling the remote extension host on large NFS/Lustre simulation directories containing thousands of plots. Meanwhile, `context.globalState` collides across every workspace opened on Machine A. Zero persistent daemon or `A → B` Slurm/SSH execution exists.

### Probe 7 — Workspace Hygiene, Hooks & Safety Invariants (`#7, A6`)
- **Read-Only Workspace Safety:** Never writes, moves, or deletes any workspace file (`fs.readFileSync` only at `extension.js:151, 331, 335`), and uses `textContent` rather than `innerHTML` for node/tooltip rendering (`extension.js:1194-1205`).
- **Concrete Safety, Leak & Reliability Bugs Verified in Source:**
  1. **Cross-Workspace Layout Loss (`extension.js:45, 77, 84, 1006-1007`):** Single global `'nodegraph.state'` key causes clicking any node in Workspace B to erase Workspace A's saved positions.
  2. **Permanent `FileSystemWatcher` Leak (`extension.js:17-112`):** Each time the user closes the graph tab and runs `nodegraph.open`, a fresh `createFileSystemWatcher('**/*.md')` is created (`:101`) and pushed to `context.subscriptions` (`:111`), never disposed in `panel.onDidDispose` (`:98`). Reopening the panel N times leaks N permanent watchers until window reload.
  3. **Weak Nonce & Broad CSP (`extension.js:438-443, 1243-1248`):** `getNonce()` uses non-cryptographic `Math.random()` instead of `crypto.randomBytes`; CSP authorizes remote script/style execution from `https://cdnjs.cloudflare.com`, `style-src 'unsafe-inline'`, and `img-src https:`.
  4. **Unvalidated IPC & Path Handling (`extension.js:55, 70-72, 315`):** `openUrl` passes frontmatter `mdfile_site` straight to `vscode.env.openExternal(vscode.Uri.parse(msg.url))` without enforcing `http:`/`https:`; `openFile` joins `msg.filePath` without checking workspace-root containment (`path.resolve` prefix check); `resolveIconDataUri` checks `path.isAbsolute(iconValue) && fs.existsSync(iconValue)` (`:315`), probing arbitrary host paths from frontmatter.
  5. **Nonexistent `media` Resource Root (`extension.js:30`):** Grants `localResourceRoots` to `vscode.Uri.joinPath(context.extensionUri, 'media')`, a folder absent from the repository.

### Probe 8 — Forkability, Extension Surface & Packaging (`A3, A4, A5`)
- **Zero Extension Surface (`package.json:16-43`, `extension.js:16-115`):** Only one command (`nodegraph.open`); despite `package.json:4` advertising *"customize via settings"*, `contributes.configuration` is completely absent. `activate()` returns `void` with zero cross-extension API, URI handler, or external JSON layout format.
- **Unpackaged Dev Repo:** `package.json` lacks `"license"`, `"scripts"`, runtime `"dependencies"`, lockfile, and `.vscodeignore`; `README.md:48-51` asks users to manually copy the source folder into `~/.vscode/extensions/`.

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **Fork Verdict (`DO NOT FORK`):** Because `extension.js` is a single untyped 1,252-LOC script embedding raw HTML/CSS/JS with no build system, fixing its structural walls (replacing `globalState` with workspace-scoped Git-diffable JSON, implementing true per-node `fixed: { x, y }` pinning, bundling an offline graph engine instead of CDN `vis-network`, adding typed directed edges/ontology, fixing basename/relative-link resolution, adding `onDidChange` incremental diffing, fixing the watcher leak, and adding VS Code theme tokens) means **rewriting >90% of `extension.js`**. There is zero upside to forking or tracking upstream.
- **Extend Verdict (`NOT EXTENSIBLE`):** Zero exported API (`extension.js:16-115`), zero configuration schema (`package.json:16-39`), and zero workspace file contract (`context.globalState` only) make zero-fork extension impossible.
- **Tiny Patterns Worth Referencing (Clean-Room, 10–25 LOC each) & Anti-Patterns to Avoid:**
  - *Reference (UX idioms):*
    1. **Non-focus-stealing graph browsing (`extension.js:58-62, 1012-1016`):** `showTextDocument(doc, { preview: !newTab, viewColumn: newTab ? Active : One, preserveFocus: true })` + `Alt+Click` external reference URL (`mdfile_site` / DOI / arXiv link).
    2. **Viewport-synced infinite background grid (`extension.js:1162-1185`):** Drawing grid lines on a lightweight underlying `<canvas>` anchored to `canvasToDOM({ x: 0, y: 0 })` modulo `gridScale`.
    3. **`vis-network` dark-mode defensive update (`extension.js:847-864, 1035-1046`):** Only relevant if a future component explicitly chooses `vis-network` (we instead recommend offline-bundled Cytoscape.js, React Flow, or ELK for typed scientific DAGs).
  - *Anti-Patterns Explicitly Documented Not to Repeat:*
    1. Never persist per-workspace graph coordinates in `context.globalState` under a single key—store optional layout overrides in a deterministic, key-sorted, Git-diffable workspace sidecar (e.g., `.harness/graph-layout.json`) keyed by canonical relative path / node UUID, keeping semantic truth strictly separate from `(x, y)`.
    2. Never implement "pinned coordinates" by globally disabling layout physics with `fixed: false`—track per-node `pinned: boolean` so new nodes auto-place cleanly without disturbing manually pinned landmarks.
    3. Never load Webview JS/CSS libraries from external CDNs (`cdnjs.cloudflare.com`)—always vendor and bundle locally for offline and air-gapped HPC compatibility.
