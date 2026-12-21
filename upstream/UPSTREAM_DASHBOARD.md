# Upstream Repo Radar Dashboard

> **Generated:** `2026-12-19T07:20:58+00:00` · **Mode:** Live GitHub API (`gh api`) · **Registry:** [`registry.yaml`](registry.yaml) · **Raw JSON:** [`status.json`](status.json)

Run `uv run lemmata-upstream check --write-dashboard --json-out upstream/status.json` to refresh live GitHub health.

## Summary

| Total | ✅ Healthy | ⬆️ Update Available | ⏳ Stale | 🗄️ Archived | 🚨 License Changed | ⚠️ Unreachable |
|---:|---:|---:|---:|---:|---:|---:|
| **35** | 29 | 4 | 2 | 0 | 0 | 0 |

## Urgent Alerts & Swap Recommendations

| Repo | Capability | Role | Health | Alerts | Suggested Swaps & Playbook |
|---|---|---|---|---|---|
| [`NyxFoundation/lean-atlas`](https://github.com/NyxFoundation/lean-atlas) | `knowledge_graph` | `borrowed` | ⏳ stale | Stale repository: last commit 229d ago (threshold 180d); Swap playbook available: upstream/swap-playbooks/kg-lemmata-kg-to-trackinizer.md | `rekursiv-ai/trackinizer` · [playbook](swap-playbooks/kg-lemmata-kg-to-trackinizer.md) |
| [`psi-oss/get-physics-done`](https://github.com/psi-oss/get-physics-done) | `verification` | `borrowed` | ⏳ stale | Stale repository: last commit 204d ago (threshold 180d) | `wengao65-svg/SimFlow` |

## Pending Upstream Updates

| Repo | Capability | Role | Audited → Live Commit (Age) | Latest Release | Audit |
|---|---|---|---|---|---|
| [`marimo-team/marimo`](https://github.com/marimo-team/marimo) | `notebooks` | `primary` | `461f02e` → `7c0ad94` (0d) | `0.26.1` (2026-12-03) | [audit](../docs/study/02-repo-audits/marimo-team--marimo.md) |
| [`nikhils4/forkspace`](https://github.com/nikhils4/forkspace) | `cleanup` | `borrowed` | `a4681a5` → `cc0cbb3` (0d) | `v0.180.0` (2026-12-19) | [audit](../docs/study/02-repo-audits/nikhils4--forkspace.md) |
| [`rekursiv-ai/trackinizer`](https://github.com/rekursiv-ai/trackinizer) | `knowledge_graph` | `fallback` | `34e8d16` → `2f9a7a8` (0d) | `v0.1.17` (2026-12-06) | [audit](../docs/study/02-repo-audits/rekursiv-ai--trackinizer.md) |
| [`aipoch/open-science`](https://github.com/aipoch/open-science) | `shell` | `watchlist` | `9b815a6` → `7c31905` (0d) | `v1.4.5` (2026-12-17) | [audit](../docs/study/02-repo-audits/aipoch--open-science.md) |

## Tracked Repositories by Capability

### Multi-CLI Shell & Plugin Backbone (`shell`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`hotic/acpira`](https://github.com/hotic/acpira) | `backbone` | ✅ healthy | `f0ed7d8` (1d) | `v2.2.2` (2026-12-16) | `MIT` ✅ | 28★ / 1 | [audit](../docs/study/02-repo-audits/hotic--acpira.md) | `deepseek-ai/deepseek-harness`, `spacering-net/codeg` · [playbook](swap-playbooks/shell-acpira-to-deepseek-harness.md) |
| [`deepseek-ai/deepseek-harness`](https://github.com/deepseek-ai/deepseek-harness) | `fallback` | ✅ healthy | `9e7a095` (1d) | — | `MIT` ✅ | 297,346★ / 0 | [audit](../docs/study/02-repo-audits/deepseek-ai--deepseek-harness.md) | `spacering-net/codeg`, `Enderfga/claw-orchestrator` · [playbook](swap-playbooks/shell-acpira-to-deepseek-harness.md) |
| [`Enderfga/claw-orchestrator`](https://github.com/Enderfga/claw-orchestrator) | `fallback` | ✅ healthy | `e9f197c` (2d) | `v8.14.0` (2026-12-17) | `MIT` ✅ | 672★ / 1 | [audit](../docs/study/02-repo-audits/Enderfga--claw-orchestrator.md) | `deepseek-ai/deepseek-harness` |
| [`spacering-net/codeg`](https://github.com/spacering-net/codeg) | `fallback` | ✅ healthy | `454a557` (1d) | `v0.56.0` (2026-12-18) | `Apache-2.0` ✅ | 5,029★ / 504 | [audit](../docs/study/02-repo-audits/spacering-net--codeg.md) | `deepseek-ai/deepseek-harness`, `Enderfga/claw-orchestrator` |
| [`aipoch/open-science`](https://github.com/aipoch/open-science) | `watchlist` | ⬆️ update | `9b815a6` → `7c31905` (0d) | `v1.4.5` (2026-12-17) | `Apache-2.0` ✅ | 4,042★ / 55 | [audit](../docs/study/02-repo-audits/aipoch--open-science.md) | `deepseek-ai/deepseek-harness` |

### Simulation Provenance & Run Cards (`sim_store`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`balerat/sillon`](https://github.com/balerat/sillon) | `primary` | ✅ healthy | `9c804b5` (13d) | — | `Apache-2.0` ✅ | 1★ / 0 | [audit](../docs/study/02-repo-audits/balerat--sillon.md) | `gradio-app/trackio`, `glotzerlab/signac` · [playbook](swap-playbooks/sim-sillon-to-trackio.md) |
| [`glotzerlab/signac-dashboard`](https://github.com/glotzerlab/signac-dashboard) | `borrowed` | ✅ healthy | `d00dabe` (12d) | `v0.7.0` (2026-07-09) | `BSD-3-Clause` ✅ | 16★ / 23 | [audit](../docs/study/02-repo-audits/glotzerlab--signac-dashboard.md) | `gradio-app/trackio` |
| [`glotzerlab/signac`](https://github.com/glotzerlab/signac) | `fallback` | ✅ healthy | `4642203` (2d) | `v2.4.2` (2026-11-13) | `BSD-3-Clause` ✅ | 148★ / 11 | [audit](../docs/study/02-repo-audits/glotzerlab--signac.md) | `gradio-app/trackio` |
| [`gradio-app/trackio`](https://github.com/gradio-app/trackio) | `fallback` | ✅ healthy | `9dacc19` (8d) | `trackio@0.47.0` (2026-12-10) | `MIT` ✅ | 1,833★ / 13 | [audit](../docs/study/02-repo-audits/gradio-app--trackio.md) | `glotzerlab/signac` · [playbook](swap-playbooks/sim-sillon-to-trackio.md) |

### HPC / Slurm Remote Compute (`hpc_runner`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`iowarp/clio-kit`](https://github.com/iowarp/clio-kit) | `primary` | ✅ healthy | `968b602` (10d) | `v2.14.0` (2026-12-08) | `BSD-3-Clause` ✅ | 35★ / 33 | [audit](../docs/study/02-repo-audits/iowarp--clio-kit.md) | — |
| [`ksterx/srunx`](https://github.com/ksterx/srunx) | `primary` | ✅ healthy | `7919701` (8d) | `v6.3.0` (2026-12-02) | `Apache-2.0` ✅ | 23★ / 7 | [audit](../docs/study/02-repo-audits/ksterx--srunx.md) | `Charlie-Z-work/slurm-mcp-server`, `glotzerlab/row` · [playbook](swap-playbooks/hpc-srunx-to-slurm-mcp-server.md) |
| [`Charlie-Z-work/slurm-mcp-server`](https://github.com/Charlie-Z-work/slurm-mcp-server) | `fallback` | ✅ healthy | `9ee0fe3` (81d) | — | `MIT` ✅ | 6★ / 1 | [audit](../docs/study/02-repo-audits/Charlie-Z-work--slurm-mcp-server.md) | `glotzerlab/row` · [playbook](swap-playbooks/hpc-srunx-to-slurm-mcp-server.md) |
| [`glotzerlab/row`](https://github.com/glotzerlab/row) | `fallback` | ✅ healthy | `0109dfe` (2d) | `1.2.0` (2026-11-09) | `BSD-3-Clause` ✅ | 19★ / 2 | [audit](../docs/study/02-repo-audits/glotzerlab--row.md) | `Charlie-Z-work/slurm-mcp-server` |

### HDF5 & Scientific Binary Viewers (`hdf5_viewer`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`silx-kit/h5web`](https://github.com/silx-kit/h5web) | `primary` | ✅ healthy | `02496a6` (1d) | `v20.0.0` (2026-12-17) | `MIT` ✅ | 269★ / 58 | [audit](../docs/study/02-repo-audits/silx-kit--h5web.md) | `etienneschalk/scientific-data-viewer` |
| [`silx-kit/vscode-h5web`](https://github.com/silx-kit/vscode-h5web) | `primary` | ✅ healthy | `3944605` (1d) | `v0.2.6` (2026-12-17) | `MIT` ✅ | 54★ / 3 | [audit](../docs/study/02-repo-audits/silx-kit--vscode-h5web.md) | `etienneschalk/scientific-data-viewer` |
| [`etienneschalk/scientific-data-viewer`](https://github.com/etienneschalk/scientific-data-viewer) | `fallback` | ✅ healthy | `03e0bf5` (7d) | `v0.14.0` (2026-12-11) | `MIT` ✅ | 27★ / 38 | [audit](../docs/study/02-repo-audits/etienneschalk--scientific-data-viewer.md) | `silx-kit/vscode-h5web` |

### Reactive Notebooks (`notebooks`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`marimo-team/marimo`](https://github.com/marimo-team/marimo) | `primary` | ⬆️ update | `461f02e` → `7c0ad94` (0d) | `0.26.1` (2026-12-03) | `Apache-2.0` ✅ | 24,011★ / 575 | [audit](../docs/study/02-repo-audits/marimo-team--marimo.md) | `dmarienko/skena` |
| [`marimo-team/marimo-lsp`](https://github.com/marimo-team/marimo-lsp) | `primary` | ✅ healthy | `53510ef` (0d) | `0.19.2` (2026-11-24) | `Apache-2.0` ✅ | 140★ / 20 | [audit](../docs/study/02-repo-audits/marimo-team--marimo-lsp.md) | `dmarienko/skena` |

### Manuscript Binding & Publication (`manuscript`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`calkit/calkit`](https://github.com/calkit/calkit) | `primary` | ✅ healthy | `9661dc0` (0d) | `v0.55.4` (2026-12-16) | `MIT` ✅ | 62★ / 904 | [audit](../docs/study/02-repo-audits/calkit--calkit.md) | — |

### Physics Verification & Formal Math (`verification`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`psi-oss/get-physics-done`](https://github.com/psi-oss/get-physics-done) | `borrowed` | ⏳ stale | `0f41769` (204d) | `v1.2.2` (2026-05-07) | `Apache-2.0` ✅ | 990★ / 46 | [audit](../docs/study/02-repo-audits/psi-oss--get-physics-done.md) | `wengao65-svg/SimFlow` |
| [`wengao65-svg/SimFlow`](https://github.com/wengao65-svg/SimFlow) | `borrowed` | ✅ healthy | `c0f3575` (97d) | `v1.2.0` (2026-08-14) | `MIT` ✅ | 3★ / 0 | [audit](../docs/study/02-repo-audits/wengao65-svg--SimFlow.md) | `psi-oss/get-physics-done` |
| [`hanwenzhu/LeanArchitect`](https://github.com/hanwenzhu/LeanArchitect) | `watchlist` | ✅ healthy | `213af0d` (1d) | `v4.38.0-rc1` (2026-12-17) | `Apache-2.0` ✅ | 99★ / 8 | [audit](../docs/study/02-repo-audits/hanwenzhu--LeanArchitect.md) | — |
| [`Paper-Proof/paperproof`](https://github.com/Paper-Proof/paperproof) | `watchlist` | ✅ healthy | `86dd2b8` (24d) | `v3.0.0` (2026-11-23) | `MIT` ✅ | 565★ / 9 | [audit](../docs/study/02-repo-audits/Paper-Proof--paperproof.md) | — |

### Living Logical Knowledge Graph (`knowledge_graph`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`hotherio/claimgraph`](https://github.com/hotherio/claimgraph) | `borrowed` | ✅ healthy | `f344616` (24d) | — | `MIT` ✅ | 1★ / 3 | [audit](../docs/study/02-repo-audits/hotherio--claimgraph.md) | `rekursiv-ai/trackinizer` · [playbook](swap-playbooks/kg-lemmata-kg-to-trackinizer.md) |
| [`Kdevos12/seshat`](https://github.com/Kdevos12/seshat) | `borrowed` | ✅ healthy | `ae85e04` (5d) | — | `Apache-2.0` ✅ | 5★ / 0 | [audit](../docs/study/02-repo-audits/Kdevos12--seshat.md) | `rekursiv-ai/trackinizer`, `ModernRelay/omnigraph` · [playbook](swap-playbooks/kg-lemmata-kg-to-trackinizer.md) |
| [`mikamikasuki/forest`](https://github.com/mikamikasuki/forest) | `borrowed` | ✅ healthy | `e81a2da` (0d) | — | `Apache-2.0` ✅ | 324★ / 37 | [audit](../docs/study/02-repo-audits/mikamikasuki--forest.md) | `rekursiv-ai/trackinizer` · [playbook](swap-playbooks/kg-lemmata-kg-to-trackinizer.md) |
| [`NyxFoundation/lean-atlas`](https://github.com/NyxFoundation/lean-atlas) | `borrowed` | ⏳ stale | `3a81e19` (229d) | `v0.1.2` (2026-03-23) | `MIT` ✅ | 28★ / 1 | [audit](../docs/study/02-repo-audits/NyxFoundation--lean-atlas.md) | `rekursiv-ai/trackinizer` · [playbook](swap-playbooks/kg-lemmata-kg-to-trackinizer.md) |
| [`ModernRelay/omnigraph`](https://github.com/ModernRelay/omnigraph) | `fallback` | ✅ healthy | `b0f5a75` (0d) | `v0.18.1` (2026-12-10) | `MIT` ✅ | 3,569★ / 188 | [audit](../docs/study/02-repo-audits/ModernRelay--omnigraph.md) | `rekursiv-ai/trackinizer` |
| [`rekursiv-ai/trackinizer`](https://github.com/rekursiv-ai/trackinizer) | `fallback` | ⬆️ update | `34e8d16` → `2f9a7a8` (0d) | `v0.1.17` (2026-12-06) | `Apache-2.0` ✅ | 134★ / 19 | [audit](../docs/study/02-repo-audits/rekursiv-ai--trackinizer.md) | `ModernRelay/omnigraph` · [playbook](swap-playbooks/kg-lemmata-kg-to-trackinizer.md) |

### Recursive Side-Chat Tree (`side_chat`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`chenxiachan/thoughtdag`](https://github.com/chenxiachan/thoughtdag) | `borrowed` | ✅ healthy | `a3e1801` (10d) | `v0.5.30` (2026-12-03) | `MIT` ✅ | 855★ / 19 | [audit](../docs/study/02-repo-audits/chenxiachan--thoughtdag.md) | — |
| [`sluminositys/dsh-nested-followups`](https://github.com/sluminositys/dsh-nested-followups) | `borrowed` | ✅ healthy | `6344efb` (32d) | `v0.2.3` (2026-11-03) | `MIT` ✅ | 54★ / 4 | [audit](../docs/study/02-repo-audits/sluminositys--dsh-nested-followups.md) | — |

### Literature & Zotero Grounding (`literature`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`firekern/zusia`](https://github.com/firekern/zusia) | `primary` | ✅ healthy | `65b42fa` (4d) | `v1.9.0` (2026-12-15) | `MIT` ✅ | 46★ / 2 | [audit](../docs/study/02-repo-audits/firekern--zusia.md) | `calkit/calkit` |

### Workspace Hygiene & Safe Cleanup (`cleanup`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`nikhils4/forkspace`](https://github.com/nikhils4/forkspace) | `borrowed` | ⬆️ update | `a4681a5` → `cc0cbb3` (0d) | `v0.180.0` (2026-12-19) | `MIT` ✅ | 3★ / 0 | [audit](../docs/study/02-repo-audits/nikhils4--forkspace.md) | `calkit/calkit` |

### Spatial Scientific Canvases (`canvas`)

| Repo | Role | Health | Commit (Age) | Release | License | Stars / Issues | Audit | Swap Target / Playbook |
|---|---|---|---|---|---|---:|---|---|
| [`dmarienko/skena`](https://github.com/dmarienko/skena) | `watchlist` | ✅ healthy | `2c0e455` (29d) | — | `MIT` ✅ | 9★ / 0 | [audit](../docs/study/02-repo-audits/dmarienko--skena.md) | `hishamk/spatialboard` |
| [`hishamk/spatialboard`](https://github.com/hishamk/spatialboard) | `watchlist` | ✅ healthy | `50f098a` (47d) | `v0.3.5` (2026-10-14) | `MIT` ✅ | 29★ / 9 | [audit](../docs/study/02-repo-audits/hishamk--spatialboard.md) | `dmarienko/skena` |

## Swap Playbooks

| Capability | Playbook | Inspect Command |
|---|---|---|
| `shell` | [shell-acpira-to-deepseek-harness.md](swap-playbooks/shell-acpira-to-deepseek-harness.md) | `uv run lemmata-upstream swap-plan shell` |
| `sim_store` | [sim-sillon-to-trackio.md](swap-playbooks/sim-sillon-to-trackio.md) | `uv run lemmata-upstream swap-plan sim_store` |
| `hpc_runner` | [hpc-srunx-to-slurm-mcp-server.md](swap-playbooks/hpc-srunx-to-slurm-mcp-server.md) | `uv run lemmata-upstream swap-plan hpc_runner` |
| `knowledge_graph` | [kg-lemmata-kg-to-trackinizer.md](swap-playbooks/kg-lemmata-kg-to-trackinizer.md) | `uv run lemmata-upstream swap-plan knowledge_graph` |
