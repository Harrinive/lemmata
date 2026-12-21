# Repo Audit: `silx-kit/vscode-h5web`

- **URL:** https://github.com/silx-kit/vscode-h5web
- **Audited Commit:** `3944605` (`2026-12-17`) · **Version:** `0.2.6`
- **Verified License:** `MIT` (verified in `LICENSE.md:1-20` and `package.json:8`; ESRF / silx project; all runtime UI/rendering/WASM dependencies verified in `package.json:89-99` and `pnpm-lock.yaml` — `@h5web/app@20.0.0`, `@h5web/h5wasm@20.0.0`, `@h5web/lib@20.0.0`, `h5wasm@0.11.1`, `h5wasm-plugins@0.4.0`, `react@19.3.1`, `three@0.186.1`, `@react-three/fiber@9.8.2`, `@visx/*@4.0.0`, `d3-*`, `ndarray` — zero commercial watermark or proprietary traps)
- **Track:** `Tier-1` — `Track C: VS Code Agent Harnesses, Branching Trees, Fleet & Scientific Extensions`
- **Primary Stack:** TypeScript 6.0 (ESM VS Code Custom Editor extension, `esbuild` 0.28) + React 19 / Vite 8 webview (`@h5web/app@20.0.0`, `@h5web/h5wasm@20.0.0`, `h5wasm@0.11.1` Emscripten WASM + 11 `h5wasm-plugins@0.4.0` `.so` filter codecs, Three.js / `@react-three/fiber` WebGL)
- **Strategic Verdict:** `COMPOSE COMPONENT — USE DIRECTLY`
- **Customization Effort:** `S` (zero-code direct install from VS Code Marketplace / Open VSX for local & `< 500 MB` HDF5/NeXus files; `S` surgical fork of ~3 files / 576 total LOC to add remote `h5grove` slice streaming, fix Remote-SSH reload/export bugs, and add dataset-path deep-linking)

---

## 1. Executive Verdict

`silx-kit/vscode-h5web` is an ultra-clean, **576-LOC** TypeScript/React VS Code `CustomReadonlyEditorProvider` wrapper (`extension/` 247 LOC, `src/` 329 LOC) that embeds ESRF's `@h5web/app@20.0.0` and `h5wasm@0.11.1` (libhdf5 compiled to WASM) plus **11 offline-bundled HDF5 compression codecs** (`blosc`, `blosc2`, `bitshuffle`, `zfp`, `zstd`, `lz4`, `lzf`, `bz2`, `jpeg`, `bitgroom`, `bitround`) directly inside VS Code and Open VSX editors. Out of the box it delivers research-grade interactive inspection across **21 HDF5-backed physics formats** (`.h5`, `.hdf5`, `.nx`/`.nxs`/`.nexus`, `.cxi`, `.nc`/`.nc4`, `.jld2`, `.h5ad`, `.nde`, etc.) with WebGL heatmaps, 3D surface toggling, 1D/complex phase-unwrapped line plots, N-D tensor slicing, NeXus/NetCDF metadata semantics, exact `int64`/`float16` tables, split-screen/multi-window editing (`supportsMultipleEditorsPerDocument: true`), and CSV/JSON slice export. **However, source inspection exposes a critical architectural wall for Remote-SSH & multi-GB HPC physics datasets:** there is **no server-side slice streaming** — `src/Viewer.tsx:19-25` fetches the **entire `< 2 GB` binary file into browser RAM** (`fetch(..., { headers: { Range: 'bytes=0-' } })` -> `res.arrayBuffer()`) across the SSH tunnel (the `Range` header only bypasses VS Code's webview Service Worker cache), and files `>= 2 GB` fall back to a browser `<input type="file">` (`src/StandaloneViewer.tsx:20-24`) that opens **Laptop C's local OS dialog**, making remote multi-GB files completely unopenable over Remote-SSH. Source inspection also reveals four concrete bugs in `extension/H5WebViewer.ts` (stale `size` closure on `watchFile` reload, split-pane `unwatchFile` cancelling sibling watchers, `writeFileSync` + `Uri.file` breaking Remote-SSH local-save exports, and zero command/URI deep-linking to HDF5 internal paths). **Recommendation:** **Compose unmodified** via VS Code / Open VSX for local and small-to-medium (`< ~500 MB`) HDF5/NeXus inspection; for multi-GB Remote-SSH HPC files or agent-driven deep-linking (`file.h5#/sweeps/run_42`), execute an `S`-effort surgical fork (or embed `@h5web/app` directly in our harness UI) backed by a headless `h5grove` server on Machine A.

---

## 2. Verified Architecture & Code Map

```text
silx-kit/vscode-h5web/              (576 LOC across 16 source/style files; zero DB, zero backend daemon)
├── package.json                    # Contributes 2 Custom Editors (21 extensions + '*' fallback),
│                                   # h5web.colorScheme setting, ESM entry './out/main.js' (L26-88)
├── vite.config.js                  # Vite 8 webview build -> dist/.vite/manifest.json + inline sourcemaps (L5-18)
├── extension/                      # VS Code Extension Host (Node.js ESM, runs on Remote Host under Remote-SSH)
│   ├── index.ts                    # activate(): registers 'h5web.viewer' & 'h5web.fallback-viewer' with
│   │                               # retainContextWhenHidden:true & supportsMultipleEditorsPerDocument:true (L5-22)
│   ├── H5WebViewer.ts              # CustomReadonlyEditorProvider (170 LOC): localResourceRoots (L40-47),
│   │                               # webview IPC Ready/FileInfo/Export (L52-105), fs.watchFile reload (L63-72),
│   │                               # CSV/JSON writeFileSync export (L77-104), HTML + strict CSP + plugin URIs (L108-169)
│   ├── models.ts                   # Discriminated union IPC protocol: Ready | FileInfo | Export (L3-24)
│   ├── plugins.ts                  # Static imports of 11 h5wasm-plugins .so WASM filters via esbuild file loader (L1-26)
│   └── esbuild-env.d.ts            # Ambient '*.so' module typing (L2-5)
└── src/                            # VS Code Webview Frontend (React 19 + WebGL, runs locally on Laptop C Chromium)
    ├── main.tsx                    # Calls enableBigIntSerialization() & mounts <App /> (L8-13)
    ├── App.tsx                     # Webview IPC handshake, 0-byte guard (L34-37), 2 GiB guard (L14,45-57),
    │                               # colorScheme handling (L42-43), ErrorBoundary + Suspense wrapper (L59-71)
    ├── Viewer.tsx                  # Full-file ArrayBuffer fetch w/ Range:bytes=0- SW-cache bypass (L16-26)
    │                               # -> <H5WasmBufferProvider> + <App> (L28-37)
    ├── StandaloneViewer.tsx        # >=2 GiB fallback: local <input type="file"> -> <H5WasmLocalFileProvider>
    │                               # (Emscripten WORKERFS SWMR random access in inline blob worker) (L12-38)
    ├── utils.ts                    # Parses #plugins JSON script tag, lazy fetch(pluginUrl) (L13-32),
    │                               # ExportURL -> vscode.postMessage(Export) bridge (L34-55), FetchError (L57-65)
    ├── ErrorFallback.tsx           # 404 / HTTP status / generic error view (L10-37)
    ├── vscode-api.ts               # Singleton acquireVsCodeApi() export (L1)
    └── index.css / *.module.css    # Dark-mode CSS filter:invert() + canvas/color double-inversion (src/index.css:13-38)
```

**Component Layer Mapping:**
- **Extension Host / Backend:** `extension/index.ts:7-22`, `extension/H5WebViewer.ts:21-170` (stateless Node.js ESM `CustomReadonlyEditorProvider`; no database, no persistent daemon, no HTTP server).
- **Storage / Binary Transport:** Zero persistence layer; reads existing HDF5 files via VS Code's `webview.asWebviewUri(document.uri)` (`extension/H5WebViewer.ts:54`) fetched as a full `ArrayBuffer` (`src/Viewer.tsx:19-25`), or via browser `File` handle into `H5WasmLocalFileProvider` (`src/StandaloneViewer.tsx:20-36`).
- **Agent Runtime / Protocol:** None (single-purpose viewer; zero LLM, MCP, ACP, or VS Code LM tool integrations).
- **UI / Windowing / Rendering:** VS Code Custom Editor tabs/splits/pop-out windows (`extension/index.ts:16-17`) hosting `@h5web/app@20.0.0` (WebGL via `three@0.186.1` + `@react-three/fiber@9.8.2`, SVG axes via `@visx/*@4.0.0` + `d3-*`, theme sync at `src/index.css:13-38`).
- **Remote / HPC Layer:** Relies entirely on VS Code's workspace-extension remote host placement (no `extensionKind` override in `package.json`) + VS Code's built-in webview resource proxy; no `h5grove`/HSDS server-side slicing or HPC/Slurm transport.
- **Plugin / Extension Hooks:** Two contributed custom editors (`package.json:33-54`), one configuration setting (`h5web.colorScheme`, `package.json:58-74`), and an internal build-time HDF5 filter map (`extension/plugins.ts:14-26`). Zero exported API (`extension/index.ts:7`), zero commands, zero URI handlers.

---

## 3. Rubric Scorecard (Code-Cited)

*Note: `silx-kit/vscode-h5web` is a single-purpose HDF5/NeXus scientific viewer extension. Out-of-scope agent/harness functional axes (`#1`, `#2`, `#3`, `#4`, `#6`, `#7`) are marked `N/A` (`-1` in JSON) per rubric rules; touched functional axes (`#5`, `#8`) and all six Architecture/UX/Remote/Safety axes (`A1`–`A6`) are scored `0–5`.*

| Axis | Score (0–5 / N/A) | Code-Cited Justification (`file:line`) |
|---|---:|---|
| #1 Model-Agnostic Core | **N/A** | Single-purpose VS Code HDF5 viewer extension; makes no claim to run LLMs, agent CLIs, or MCP/ACP runtimes (`package.json:32-77`, `extension/index.ts:1-22`). |
| #2 Physics Sim Tracker | **N/A** | Stateless single-file readonly editor per `document.uri` (`extension/H5WebViewer.ts:21-29`); no run database, experiment lineage, or job tracker. |
| #3 Subagents Tracker | **N/A** | Out of scope; zero agent/subagent spawning, worktree tracking, or process orchestration. |
| #4 Side-Chat Tree | **N/A** | Out of scope; zero conversational UI or branching chat state. |
| #5 Explorer & Multi-Media | **4** | Reference-quality HDF5/NeXus/NetCDF4/JLD2 viewer inside VS Code: 21 auto-associated extensions + `*` fallback (`package.json:39,45-53`), 11 offline WASM compression filters (`extension/plugins.ts:14-26`, `src/utils.ts:21-32`), `@h5web/app@20.0.0` (1D line, complex phase unwrap, WebGL 2D heatmap + 3D surface, N-D slicing, exact `int64`/`float16`, raw JPEG/PNG stacks, CSV/JSON slice export at `src/utils.ts:34-55`). Short of `5` due to HDF5-only scope (no Zarr/NPZ/Parquet/PDF), zero dataset-path deep-linking (`src/Viewer.tsx:35` passes no `initialPath`), `>= 2 GB` manual fallback (`src/App.tsx:45-57`), and unresolved external HDF5 links (`README.md:75-78`). |
| #6 Logical Knowledge Graph | **N/A** | Out of scope; visualizes internal HDF5 group/dataset trees rather than a scientific claim/belief knowledge graph. |
| #7 File Org & Safe GC | **N/A** | Out of scope; strictly `CustomReadonlyEditorProvider` (`extension/H5WebViewer.ts:21`) with explicit user Save Dialog for exports (`extension/H5WebViewer.ts:84-90`). |
| #8 Physics-Specific (`#8a–#8i`) | **3** | Covers one physics pillar strongly: experimental/computational physics tensor standards (NeXus `NXdata`/`NXnote`/auxiliary signals/error bars/`default_slice`, NetCDF `_FillValue`/`valid_range`, Julia `.jld2`, CXI `.cxi`, complex 2π phase unwrapping, `float16`/`int64` exactness, 11 HPC compression codecs including `blosc2`, `bitshuffle`, `zfp`, `bitgroom`, `bitround` — `package.json:39,90-93`, `extension/plugins.ts:14-26`, `CHANGELOG.md:5-263`). Out of scope for symbolic math, Lean, literature, or Slurm execution. |
| A1 Frontend UI/UX & Workbench Polish | **4** | Inherits full VS Code workbench ergonomics: `supportsMultipleEditorsPerDocument: true` (`extension/index.ts:17`) gives true split-screen and pop-out multi-window comparison; `retainContextWhenHidden: true` (`extension/index.ts:16`) preserves zoom/slice/sidebar state across tab switches; VS Code Explorer handles file-path tracing/reveal/copy; dark-theme CSS double-inversion preserves colormap/canvas colors (`src/index.css:13-38`); export auto-opens CSV/JSON in a new tab (`extension/H5WebViewer.ts:93-96`). Loses 1 point for: color-scheme changes requiring tab reopen (`extension/H5WebViewer.ts:146-148`), static `"Loading..."` with no transfer progress (`src/App.tsx:67`), Linux `snap` WebGL failure (`README.md:80-88`), and split-pane `unwatchFile` bug (`extension/H5WebViewer.ts:70-72`). |
| A2 Remote Control (`C → A → B`) | **2** | **Basic / Brittle under Remote-SSH:** Extension host runs on Machine A and serves `< 2 GB` files via `webview.asWebviewUri` (`extension/H5WebViewer.ts:54`), **but** `src/Viewer.tsx:19-25` downloads the **entire file** into Laptop C's RAM (`res.arrayBuffer()`) with zero server-side slicing; `>= 2 GB` remote files hit `<input type="file">` (`src/StandaloneViewer.tsx:20-24`) which browses **Laptop C's local disk** (total wall for multi-GB remote files); `writeFileSync` + `Uri.file` breaks local-save export (`extension/H5WebViewer.ts:80-90`); and `fs.watchFile` polls every 5 s and re-downloads the entire file on every write (`extension/H5WebViewer.ts:63-68`). |
| A3 Forkability & Rebase Cost | **5** | Exceptionally crisp, self-contained 576-LOC TypeScript/React codebase (`extension/` 247 LOC, `src/` 329 LOC), strict TS 6.0 (`tsconfig.json:16-23`), ESLint `--max-warnings=0`, Vite 8 + esbuild single-command build (`package.json:80-86`), clean host/webview separation. Forking or swapping `H5WasmBufferProvider` for `H5GroveProvider` is localized to 2–3 tiny files with negligible rebase tax. |
| A4 Plugin / Extension Surface | **2** | Composable at file-URI granularity via VS Code `workbench.editorAssociations` (`README.md:28-36`), `h5web.fallback-viewer` (`package.json:45-53`), and `vscode.openWith`, plus clean build-time filter map (`extension/plugins.ts:14-26`). However, `activate()` returns `void` (`extension/index.ts:7`), contributes zero VS Code commands or URI handlers (`package.json:32-77`), cannot deep-link to an HDF5 dataset path (`initialPath` unwired at `src/Viewer.tsx:35`), exposes zero MCP/LM tools, and has no runtime server-provider setting. |
| A5 License & Packaging | **5** | Clean `MIT` license (`LICENSE.md:1-20`, `package.json:8`) with all permissive rendering/WASM deps verified in `pnpm-lock.yaml`; actively maintained by ESRF (`3944605`, `2026-12-17`); dual-published to **VS Code Marketplace AND Open VSX** via OIDC Trusted Publishing (`.github/workflows/publish.yml:34-38`); 100% offline self-contained VSIX (`.vscodeignore:1-12`), zero cloud lock-in or telemetry. |
| A6 Safety & Data-Loss Invariants | **3** | Strictly read-only (`CustomReadonlyEditorProvider`, `extension/H5WebViewer.ts:21`), prompts Save Dialog before writing exports (`extension/H5WebViewer.ts:84-90`), fixes VS Code Service Worker unbounded disk-cache leak via `Range: bytes=0-` (`src/Viewer.tsx:17-19`), guards 0-byte and `>= 2 GiB` files on initial open (`src/App.tsx:34-57`), and enforces strict CSP (`extension/H5WebViewer.ts:137-144`). Docked to `3` for concrete reload/memory bugs: stale `size` closure bypassing the 2 GiB OOM guard on file growth (`extension/H5WebViewer.ts:56,66`), `unwatchFile` stripping sibling split-pane watchers (`extension/H5WebViewer.ts:71`), unguarded `writeFileSync` (`extension/H5WebViewer.ts:90`), unbounded RAM retention across hidden tabs (`extension/index.ts:16`), and unquoted HTML attribute `data-color-scheme=${colorScheme}` (`extension/H5WebViewer.ts:165`). |

---

## 4. Source-Code Probe Findings

### Probe 1–4: Data Model & Graph Schema (`#2, #6`), Run Cards (`#2, #8a`), Chat Tree (`#4`), Agent Protocol (`#1, #3`)
- **Out of Scope (`N/A`):** Verified across all 16 source files (`extension/*`, `src/*`) that `vscode-h5web` contains zero database/storage schema, zero experiment-run model, zero chat/LLM prompt builder, and zero agent/subagent adapter. Each editor instance holds only a 3-field ephemeral `FileInfo { uri, name, size }` (`extension/models.ts:14-18`) and an in-memory `ArrayBuffer` (or browser `File`) inside React state (`src/App.tsx:17`, `src/Viewer.tsx:16-26`, `src/StandaloneViewer.tsx:14`).

### Probe 5: Workbench UI/UX, Editing & Scientific Media (`#5, A1`)
- **Custom Editor Dual Registration & Multi-Window / Split Support (`package.json:32-54`, `extension/index.ts:5-22`):** Registers `h5web.viewer` as default editor for 21 scientific HDF5 formats (`.h5`, `.hdf`, `.hdf5`, `.hf5`, `.nx`, `.nxs`, `.nx5`, `.nexus`, `.cxi`, `.nc`, `.nc4`, `.loom`, `.jld2`, `.h5ebsd`, `.edaxh5`, `.oh5`, `.dream3d`, `.geoh5`, `.h5oina`, `.h5ad`, `.nde`) and `h5web.fallback-viewer` (`priority: "option"`, `filenamePattern: "*"`) for arbitrary extensions. Setting `supportsMultipleEditorsPerDocument: true` (`extension/index.ts:17`) natively supports side-by-side split panes and VS Code detached pop-out windows on the same or distinct HDF5 files, while `retainContextWhenHidden: true` (`extension/index.ts:16`) keeps zoom/slice/selection intact when switching tabs.
- **Offline WASM Compression Pipeline (`extension/plugins.ts:1-26`, `extension/H5WebViewer.ts:128-135,161`, `src/utils.ts:13-32`, `package.json:82`):** `esbuild` bundles 11 `.so` WASM filter binaries from `h5wasm-plugins@0.4.0` (note: `README.md:63` still cites older `0.2.1`) via `--loader:.so=file` into `out/`. `H5WebViewer` translates each filter path with `webview.asWebviewUri`, embeds the JSON map in `<script id="plugins" type="application/json">`, and `getPlugin(name)` lazily fetches each filter `ArrayBuffer` on demand when a compressed dataset is opened. Works 100% offline.
- **WebGL Rendering & Theme Double-Inversion (`src/index.css:13-38`, `src/App.tsx:42-43`, `extension/H5WebViewer.ts:146-148`):** Uses CSS `filter: invert()` on `#root` under dark mode (`data-vscode-theme-kind='vscode-dark'` or `data-color-scheme='dark'`) and selectively re-inverts `[data-keep-colors]` and `[data-keep-canvas-colors] canvas` so heatmaps, colormaps, and raw RGB/JPEG/PNG datasets preserve true colors while toolbars and explorer trees match VS Code's dark theme. **UX gap:** `colorScheme` is interpolated into the HTML string once at `getHtmlForWebview()` (`extension/H5WebViewer.ts:146-148,165`) with no `workspace.onDidChangeConfiguration` listener, forcing users to close and reopen editors after changing the setting (`README.md:97-98`).
- **Exact Numeric Precision & Export Workflow (`src/main.tsx:8`, `src/utils.ts:34-55`, `extension/H5WebViewer.ts:77-104`):** Calls `enableBigIntSerialization()` before React mount (`src/main.tsx:8`) so 64-bit integers render without JS `Number` truncation. Exporting a 1D/2D dataset or slice to CSV/JSON posts the payload to the extension host, prompts `window.showSaveDialog`, calls `commands.executeCommand('workbench.action.keepEditor')` so preview tabs aren't replaced, and opens the exported file directly via `window.showTextDocument(saveUri)`.
- **No Artifact Deep-Linking / Dataset Anchoring (`extension/index.ts:7-22`, `src/Viewer.tsx:29-36`):** `<App disableDarkMode={disableDarkMode} />` does not pass `initialPath`, and the extension registers no commands or URI handler; an external harness or knowledge graph can open `run_042.h5` via `vscode.openWith`, but cannot jump directly to `/observables/chi_matrix` or restore a slice.

### Probe 6: Remote Control & Remote-SSH Binary Streaming Behavior (`#2, #8i, A2`) — *Core Phase 1 Architectural Question*
- **Remote Extension Host Placement (`package.json:78`):** Because `package.json` defines `"main": "./out/main.js"` without `"extensionKind": ["ui"]`, VS Code runs `extension/H5WebViewer.ts` on the **remote SSH host (Machine A or B)**, while the Chromium webview (`src/*`) executes locally on **Laptop C**.
- **CRITICAL FINDING #1 — Full-File Buffer Transfer, NOT Streaming (`src/Viewer.tsx:16-26`):**
  ```ts
  const res = await fetch(fileInfo.uri, { headers: { Range: 'bytes=0-' } });
  if (!res.ok) throw new FetchError(res.status, res.statusText);
  return res.arrayBuffer();
  ```
  Despite using an HTTP `Range: bytes=0-` header, `vscode-h5web` does **NOT** perform chunked or range-based lazy HDF5 reads over Remote-SSH. The inline comment (`src/Viewer.tsx:17-18`) proves `Range: bytes=0-` is strictly a workaround for VS Code's webview Service Worker (`service-worker.js#L443`) to prevent unbounded disk caching of opened files. Immediately afterward, `res.arrayBuffer()` streams the **entire HDF5 file** over the SSH channel into Laptop C's RAM before `H5WasmBufferProvider` (`src/Viewer.tsx:29-34`) mounts it into Emscripten MEMFS and renders even the root group tree! Opening a 1.5 GB simulation archive on a remote node blocks on a 1.5 GB SSH download (with only a static `"Loading..."` label at `src/App.tsx:67`) and holds ~2× file size in local RAM across hidden tabs (`retainContextWhenHidden: true` at `extension/index.ts:16`).
- **CRITICAL FINDING #2 — Hard Wall on `>= 2 GB` Files Over Remote-SSH (`src/App.tsx:14,45-57`, `src/StandaloneViewer.tsx:12-38`):**
  When `fileInfo.size >= 2_147_483_648` (2 GiB), `App` bypasses `Viewer` and renders `<StandaloneViewer>`, which shows an HTML `<input type="file">` (`src/StandaloneViewer.tsx:20-24`) feeding a browser `File` object into `<H5WasmLocalFileProvider>` (using Emscripten `WORKERFS` inside a `blob:` Web Worker for SWMR random access without loading the full file into JS heap, `extension/H5WebViewer.ts:143`, `CHANGELOG.md:154-157`). **Over Remote-SSH, `<input type="file">` opens Laptop C's local OS file picker — NOT the remote host's filesystem!** Consequently, any HDF5 file `>= 2 GB` living on Machine A or HPC Machine B is **completely unviewable** in `vscode-h5web` unless manually copied or SSHFS-mounted onto Laptop C.
- **CRITICAL FINDING #3 — Polling `fs.watchFile` & Full Re-Transfer Storm (`extension/H5WebViewer.ts:63-68`):**
  Auto-reload uses Node's `fs.watchFile(document.uri.fsPath, ...)` (5 s stat-polling on the remote host) rather than `workspace.createFileSystemWatcher`. On active simulations appending to an HDF5 file on Machine A/B, every stat change fires a fresh `FileInfo` object identity (`extension/H5WebViewer.ts:64-67`), invalidating `suspend(..., [fileInfo])` (`src/Viewer.tsx:26`) and triggering a **full-file re-download over SSH** (plus `h5wasm` parse errors if read mid-write without atomic swap), while adding continuous `stat()` load on shared HPC filesystems (Lustre/GPFS/NFS) and breaking on non-disk virtual VS Code URIs (`vscode-vfs://`, `git://`).
- **CRITICAL FINDING #4 — Remote-SSH Export Bug (`extension/H5WebViewer.ts:80-90`):**
  Export constructs `defaultUri = Uri.file(join(dirname(document.uri.fsPath), ...))` (stripping the `vscode-remote://` scheme/authority) and writes synchronously via `writeFileSync(saveUri.fsPath, payload)` instead of `await workspace.fs.writeFile(saveUri, Buffer.from(payload))`. If a Remote-SSH user chooses "Show Local" in VS Code's Save Dialog to save a CSV/JSON onto Laptop C, `writeFileSync` executes on the remote machine against the local path (failing with `ENOENT` or writing to the wrong machine) and blocks the extension host event loop on large exports.

### Probe 7: Workspace Hygiene, Hooks & Safety Invariants (`#7, A6`)
- **Read-Only Protection & Positive Safety Wins:**
  - Implements `CustomReadonlyEditorProvider` (`extension/H5WebViewer.ts:21`) — zero write path back into source `.h5` files; exports require an explicit Save Dialog (`extension/H5WebViewer.ts:84-87`).
  - **Solved real-world VS Code disk-bloat anti-pattern (`src/Viewer.tsx:17-19`, `CHANGELOG.md:48-50`):** Sending `Range: bytes=0-` stops VS Code's webview Service Worker from permanently caching gigabytes of opened HDF5 files in Chromium's CacheStorage with no eviction policy.
  - **Strict CSP (`extension/H5WebViewer.ts:137-144`):** `default-src 'none'`, `connect-src ${cspSource}`, `style-src ${cspSource}`, `img-src blob:`, `worker-src blob:`. Only `'unsafe-eval'` is relaxed in `script-src` because `@h5web/lib`'s `cwise` dependency compiles typed-array kernels via `new Function`.
  - **Empty-file & Untracked Git Diff Guard (`src/App.tsx:34-37`):** Prevents WASM crashes when VS Code opens a 0-byte/missing left-hand file during Git diff.
- **Concrete Bugs Verified in Source:**
  1. **Stale `size` Closure Bypasses 2 GiB OOM Guard (`extension/H5WebViewer.ts:56,63-68`):** `const { size } = await workspace.fs.stat(document.uri)` is read **once** on `Ready` and captured in the `watchFile` closure (`data: { uri, name, size }` at line 66). If an HDF5 file starts at 0 bytes and is written later, the viewer stays permanently stuck on `"File does not exist"` (`src/App.tsx:34-36`); if a file grows from `< 2 GB` to `>= 2 GB` on disk, the stale `size` bypasses `MAX_SIZE_IN_BYTES` (`src/App.tsx:45`) and attempts an OOM `ArrayBuffer` allocation.
  2. **Split-Pane `unwatchFile` Bug (`extension/H5WebViewer.ts:70-72`):** Calls `unwatchFile(document.uri.fsPath)` without passing the specific listener function. Because `supportsMultipleEditorsPerDocument: true` (`extension/index.ts:17`), opening one HDF5 file in two split panes and closing **one** pane removes **all** watchers for that path, silently disabling auto-reload in the remaining pane.
  3. **Extensionless File `resourceRoot` Regex (`extension/H5WebViewer.ts:40-42`):** Uses `document.uri.path.replace(/\/[^/]+?\.\w+$/u, '/')` to grant webview access outside workspace folders. If a user opens an **extensionless** file outside the workspace via `h5web.fallback-viewer`, the regex fails to match and `localResourceRoots` receives the file URI rather than its parent directory.
  4. **Unquoted HTML Attribute & Uncaught Export I/O (`extension/H5WebViewer.ts:90,165`):** `writeFileSync(saveUri.fsPath, payload)` lacks error handling (unlike `showTextDocument` on lines 95-102), and `<body data-color-scheme=${colorScheme}>` omits quotes around a user-editable setting value.

### Probe 8: License, Extension Seam & Customization Estimate (`A3, A4, A5`)
- **License Audit:** Repository is `MIT` (`LICENSE.md:1-20`, `package.json:8`). Lockfile inspection (`pnpm-lock.yaml`) confirms all core UI/WebGL/WASM dependencies (`@h5web/*@20.0.0`, `h5wasm@0.11.1`, `h5wasm-plugins@0.4.0`, `react@19.3.1`, `three@0.186.1`, `@react-three/fiber@9.8.2`, `@visx/*@4.0.0`, `d3-*`, `ndarray`, `cwise-compiler`) are permissive open-source licenses with zero watermark/commercial traps.
- **Packaging & Maintenance:** Active institutional stewardship by ESRF (`3944605`, `2026-12-17`), CI linting + building on every PR (`.github/workflows/lint-build.yml`), automated OIDC Trusted Publishing to both **VS Code Marketplace** and **Open VSX Registry** (`.github/workflows/publish.yml:34-38`), targeting `vscode >= 1.100.0` (`package.json:29`).
- **Effort Estimate:** **`S`** for both direct composition (install VSIX immediately) and a surgical fork (~100–200 LOC diff across 3 files to add `h5grove` remote slice streaming, fix all 4 host bugs, and expose an `h5web.openDataset` deep-link command).

---

## 5. Customization Path: Fork vs. Extend vs. Borrow

- **If Composing Unmodified (Recommended Immediate Path — Effort: `S` / Minutes):**
  - Install `h5web.vscode-h5web` directly from VS Code Marketplace or Open VSX (works in VS Code, VSCodium, Cursor, Antigravity) as the IDE Companion viewer for local and `< ~500 MB` `.h5`/`.nx`/`.nc`/`.jld2` files.
  - Extend file-extension coverage without forking via VS Code `workbench.editorAssociations` (`"*.myext": "h5web.viewer"`, `README.md:28-36`), and invoke from our harness or VS Code Companion via `vscode.commands.executeCommand('vscode.openWith', uri, 'h5web.viewer')`.
  - **What remains blocked without forking:** (1) lazy streaming of large (`> 500 MB`) / `>= 2 GB` HDF5 files over Remote-SSH; (2) resolving HDF5 external links; (3) agent/knowledge-graph deep-linking to a specific dataset path inside an HDF5 file (`file.h5#/sweeps/run_042/chi`); (4) non-HDF5 formats (Zarr, NPZ, Parquet).

- **If Executing a Surgical Fork (Recommended Phase 2 Upgrade for Remote HPC & Deep-Linking — Effort: `S`):**
  - **Exact files to touch (only 4 files out of 16, very low upstream rebase risk):**
    1. `extension/H5WebViewer.ts`:
       - Fix `watchFile` stale `size` closure (`L56,63-68`) by re-running `workspace.fs.stat(document.uri)` inside a debounced listener (or switching to `workspace.createFileSystemWatcher`), and pass the named listener function to `unwatchFile(path, listener)` (`L71`) so split panes don't cancel each other.
       - Replace `Uri.file(...)` + `writeFileSync(...)` (`L80-90`) with `Uri.joinPath` + `await workspace.fs.writeFile(saveUri, Buffer.from(payload))` wrapped in `try/catch` for Remote-SSH & virtual-FS safety.
       - Fix extensionless `resourceRoot` (`L40-42`) using `Uri.joinPath(document.uri, '..')` and quote `data-color-scheme="${colorScheme}"` (`L165`) + listen to `workspace.onDidChangeConfiguration`.
       - Add optional `h5web.h5groveUrl` setting (or auto-spawned local/remote `h5grove` Python server on Machine A) and pass `{ provider: 'h5grove', url, path, initialPath }` in `FileInfo` — eliminating the 2 GB Remote-SSH wall and enabling true lazy chunked slice streaming + HDF5 external links!
    2. `extension/index.ts` & `package.json`:
       - Register command `h5web.openDataset(uri, datasetPath)` (and export an extension API / URI handler) storing pending `initialPath` per `uri` so agents, run cards, and knowledge-graph nodes can deep-link straight to `/group/dataset`.
    3. `src/Viewer.tsx` & `src/App.tsx`:
       - Switch between `<H5WasmBufferProvider>` (local/offline `< 2 GB`) and `@h5web/app`'s built-in `<H5GroveProvider>` (remote/large files over SSH) and pass `initialPath={fileInfo.initialPath}` to `<App />` (`src/Viewer.tsx:35`).
  - **Upstream Rebase Risk:** **Very Low** — upstream commits are almost exclusively `@h5web/*` version bumps (`CHANGELOG.md:5-263`) against a tiny, stable 576-LOC shell.

- **Best Modules / Patterns to Borrow Directly (If Embedding `@h5web/app` in a Standalone Web/Electron Harness UI):**
  1. **`Range: bytes=0-` Service Worker Cache-Bypass Fetch (`src/Viewer.tsx:17-19`):** Essential pattern whenever serving large scientific binaries inside VS Code Webviews so Chromium's Service Worker doesn't silently leak gigabytes of un-evicted cache on disk.
  2. **Offline WASM HDF5 Filter Bundling (`extension/plugins.ts:1-26`, `package.json:82`, `src/utils.ts:13-32`):** Clean `esbuild --loader:.so=file` + lazy `getPlugin(name)` fetch pattern supporting all 11 scientific compression codecs (`blosc2`, `bitshuffle`, `zfp`, `zstd`, `bitgroom`, `bitround`, etc.) completely offline.
  3. **True-Color-Preserving Dark Mode CSS Double-Inversion (`src/index.css:13-38`):** Zero-JS, 25-line CSS technique applying `filter: invert()` to scientific viewer chrome while double-inverting `[data-keep-colors]` and `[data-keep-canvas-colors] canvas` so heatmaps and colormaps remain scientifically faithful in dark IDEs.
  4. **Exact 64-Bit Integer Setup (`src/main.tsx:8`):** Calling `enableBigIntSerialization()` at entry before mounting `@h5web/app` so `int64`/`uint64` physics datasets display without IEEE-754 precision loss.
  5. **Direct Library Composition (`@h5web/app` + `@h5web/h5wasm` / `H5GroveProvider`):** Rather than re-implementing HDF5/NeXus WebGL plots, our standalone harness UI (or Machine A daemon web UI) can embed `@h5web/app@20.0.0` (MIT) directly against an `h5grove` Python endpoint on Machine A/B to stream arbitrarily large (`100 GB+`) HDF5/NeXus datasets over HTTP/SSH without any 2 GB browser ceiling.
