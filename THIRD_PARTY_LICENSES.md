# Third-Party Licenses

`lemmata` is licensed under the MIT License (see `LICENSE`). Certain bundled frontend assets and vendored evaluation libraries include third-party software under their own licenses, summarized below.

## Bundled Frontend Assets

The built frontend bundles (`vscode-extension/media/workbench.js` and `packages/lemmata-cli/src/lemmata_cli/assets/research_canvas.js`) include the following packages. Companion `*.LEGAL.txt` files emitted by `esbuild --legal-comments=linked` ship alongside each bundle.

### `elkjs` (Eclipse Public License 2.0)

- Upstream source: https://github.com/kieler/elkjs (Eclipse Layout Kernel: https://github.com/eclipse/elk)
- License: Eclipse Public License 2.0 (EPL-2.0), https://www.eclipse.org/legal/epl-2.0/
- Source availability notice (EPL-2.0 Section 3(b)): `elkjs` is included unmodified from the npm registry as pinned in `vscode-extension/package-lock.json`. Its complete source code is available from the upstream repository above.

### `react` and `react-dom` (MIT)

- Copyright (c) Meta Platforms, Inc. and affiliates.
- Upstream source: https://github.com/facebook/react
- License: MIT

### `@xyflow/react` (MIT)

- Copyright (c) webkid GmbH
- Upstream source: https://github.com/xyflow/xyflow
- License: MIT

### `katex` and KaTeX Web Fonts (MIT)

- Copyright (c) 2013-2020 Khan Academy and other contributors
- Upstream source: https://github.com/KaTeX/KaTeX
- License: MIT
- Applies to bundled KaTeX assets in `vscode-extension/media/`, `packages/lemmata-cli/src/lemmata_cli/assets/`, and `plugins/lemmata/ui/shared/katex_mathml.js`.

## Vendored Evaluation Assets

### `axe-core` (Mozilla Public License 2.0)

- Path: `evals/vendor/axe.min.js`
- Full license text: `evals/vendor/AXE_LICENSE.txt`
- Upstream source: https://github.com/dequelabs/axe-core
- License: MPL-2.0 (file-level copyleft; used only in offline UI accessibility evaluations under `evals/`, not shipped in Python wheels or the VS Code extension).
