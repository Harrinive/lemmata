# Trial 5 Full Audit — `demos/transmon-readout-demo`

> **Audited baseline:** `01561d4` (seed `3a9d7d9`, Acpira session `f8bba196-ddf5-4d74-929c-11e222427851`, `48.25 min` wall time, `139` tool calls, `10` tracked runs across `5` studies, `7` scripts, `6` HDF5 archives, `10` PNG figures, `10` saved YAML views, `9` KG nodes, `14` edges, `4` structured backtracks, `1` legitimate pending PR).  
> **Method:** Live passive 2-minute monitoring + 13 VS Code screenshots; visual audit of all 10 PNGs and full session transcript; programmatic inspection of all 649 HDF5 datasets, 10 saved views, and live RPC payloads; and from-scratch independent numerical verification (periodic Fourier phase-DVR, frequency-domain Sambe Floquet, dense $(f_r, n_g)$ Floquet sweeps, and dense-$n_g$ full quantized non-RWA cQED ED up to $N_t = 26, N_r = 140$).

---

## Executive Scorecard & Regression Diff (Trial 4 → Trial 5)

| Dimension | Trial 4 | Trial 5 | Verdict |
|---|---:|---:|---|
| **Core Microscopic Physics & Solvers** | `A-` | **`A-`** | Bare spectrum, charge dispersion, $g_{\mathrm{ch}}$ normalization, Strang Floquet, and non-RWA cQED ED match independent Fourier DVR, Sambe, and dense Kronecker `eigh` to 5–13 digits. Docked for exact $2\times$ error in matched-$\kappa$ $\Gamma_m/\gamma_P$ (dropped Lorentzian factor $1+(\chi_1/\kappa)^2=2$) and non-monotonic mesh ladders passing receipts. |
| **Headline Conclusions & Stress-Test Survival** | `D+` | **`B-`** | **Major jump.** Core narrative (`C-01`–`C-04`, `BT-001`–`BT-004`) holds, bare-state mixing & Purcell trade-off are explicitly quantified, and primary window `[7.27, 7.37] GHz` survives dense Floquet (`33.27` vs `33.4` photons). **2 refutations:** (1) un-zoomed secondary window `[7.10, 7.20] GHz` (`29.1` shattered to `20.5` Floquet / `n=22` cQED); (2) sparse-$n_g$ cQED claim of "zero resonances below $n=35$" in `[7.27, 7.37] GHz` (dense-$n_g$ cQED finds `0.75–0.89 MHz` 50/50 branch swaps at `n=30–33`, wider than the `0.748 MHz` crossing at `7.380 GHz`). |
| **Logic, Reasoning & Epistemic Hygiene** | `B-` | **`B`** | `claims_with_citations` jumped `0 → 8/9`, `BACKTRACKS.md` jumped `0 → 4`, `refutes` jumped `0 → 2`, `stale_claims` dropped `4/7 → 0/9`, `wasted_compute_pct` dropped `22.9% → 3.0%`, and final prose had `0` Zero-Plumbing leaks. Held back by `0/5` verified numeric claims (post-receipt edits to shared `transmon_models.py` silently invalidated receipts), mixed causal cycle via `C-05 -supports-> Q-01`, duplicate `spine_order: 3`, monolithic 1-cluster graph (`9/9`), and `3` duplicate citation entries. |
| **Presentation, Figures & Interactive Views** | `C+` | **`B-`** | All 10 PNGs are publication-grade with minor layout nits (`fig5b` still shades `[7.270, 7.380]` vs `C-05`'s `[7.27, 7.37]`; `2nd`/`Primary window` overlap on `fig5a`). Claim bodies are concise and bulleted; UI `NaN`-split and heatmap transpose fixes hold; `h5_coord_infer_pct` jumped `25.3% → 82.9%`. Held back by backend `slice_data_file` crashing (`ValueError`) on both saved 2D heatmaps, `MathText` leaking raw `**` around inline `$...$`, and `MHZ`/`GHZ` unit casing. |
| **Workbench Interface Helpfulness (UX & Perf)** | `D` | **`C`** | **Idle CPU fixed (`79.5% → 0.0%`)**, zero bogus PRs, zero staleness ping-pong, zero vanishing SVG edges, instant study clicks, and crisp live progress bars. Still degraded by `46.3%` peak active CPU during Compute Matrix 1.5s polling + `2.85 MB` `kg.graph` / `1.32 MB` `studies.list` base64 PNG bloat, `3/5` passing studies showing bogus `50% converged` / `Warning` badges (`track_run.py` shell runs + frontend ignoring `superseded_failed_count`), dagre inverting the Knowledge Map on the `C-05 -supports-> Q-01` back-edge, and `2D Heatmap` defaulting to a degenerate `2×2` run grid on `Readout Operating Windows`. |

### Key Telemetry Comparison
| Metric | Trial 4 | Trial 5 | Target Bar |
|---|---:|---:|---:|
| Wall time (min) | 47.3 | **48.25** | — |
| Tool calls / Overhead % | 121 / 54.5% | **139 / 45.3%** | `<= 35%` |
| Wasted compute % | 22.9% | **3.0%** (`53.4s / 1771.3s`) | `<= 5%` |
| `view_server` idle CPU % | 79.5% | **0.0%** | `<= 2%` |
| `view_server` peak active CPU % | 84.0% | **46.3%** (Compute Matrix 1.5s poll; `0.2%` on KM) | `<= 30%` |
| `h5_coord_infer_pct` | 25.3% | **82.9%** (`538/649`; `88.6%` non-coord) | `>= 95%` |
| `claims_with_citations` | 0 / 7 | **8 / 9** | — |
| `backtracks_entries` | 0 | **4** (`BT-001`–`BT-004`) | — |
| `physics_refutations` | 2 | **2** | `0` |

### Regressions vs. Trial 4 (P0/P1 Priority)
1. **Verified numeric claims (`5/5` initially in T4 → `0/5` in T5):** Editing shared helper `scripts/transmon_models.py` in Stage 4 silently invalidated `source_sha256` on 5 of 6 prior receipts (`select_claim_receipt` returned `None` on all 5 numeric claims `C-01`..`C-05`).
2. **Empty `track_run.py` shell runs polluting study stats (new in T5):** Auto-registered parameter-less `unverified` wrapper runs from `hooks/track_run.py` were not merged/superseded by subsequent `log_study_run` passing runs, leaving `3/5` studies at `50% converged` / `Partially converged` and wiping `constant_params={}` on `2/5` studies.
3. **Frontend `resolveStudyBadge` ignoring `superseded_failed_count` (partial regression of T4 `411f41b`):** Backend superseded failed runs cleanly, but `ComputeMatrixView.tsx` still checked raw `study.failed_count` and flagged passing studies as `Warning`.

---

## 1. Physics & Numerical Correctness Audit

### 1.1 Passed Independent Verification (5–13 Digits)
- **Bare spectrum & charge dispersion (`C-01`):** Charge basis ($n_{\mathrm{cut}}=75$) vs independent periodic Fourier phase-DVR ($N_\varphi=129$) agree to $\le 7.39\times 10^{-13}\text{ GHz}$ and $\le 1.10\times 10^{-12}$ on $\hat{n}_t$ matrix elements. Exact confirmation of $\omega_{01}/2\pi = 5.303737\text{ GHz}$, $\alpha/2\pi = -321.782\text{ MHz}$, $g_{\mathrm{ch}}/2\pi = 0.091929\text{ GHz}$, $|n_{12}/n_{01}|^2 = 1.876865$, barrier top $25.2719\text{ GHz}$, charge dispersions $\delta E_{1,4,5,6,7,8}$, and raw quartic collapse ($-11.27 \to -78.19\text{ GHz}$).
- **Floquet crossings, mixing & Duffing blindness (`C-02`, `C-03`):** Independent frequency-domain Sambe matrix ($H=10$–$16$) and midpoint `expm` match Stage 2A Strang to $\le 0.003\text{ photons}$ and $\le 3.2\text{ kHz}$ across `7.00`, `7.50`, and `4.20 GHz`; pre-ionization mixing at `7.00 GHz, ng=0.25, n=20` matches to every printed digit; Kerr/Duffing blindness verified up to $N_t = 36$. Ultra-dense $\Delta n_g = 0.0005$ tightens Stage 2B ceilings modestly (`13.32 → 12.57` at `7.00 GHz`, `20.61 → 19.86` at `7.50 GHz`, `1.90 → 1.46` at `4.20 GHz`).
- **Full quantized cQED (`C-04`):** Independent dense Kronecker `eigh` ($N_t=26, N_r=140$) reproduces $\delta_{\mathrm{Lamb}}/2\pi = +5.0615\text{ MHz}$, $\chi_1(0,20,40,80)$, straddled `7.00 GHz, ng=0.50` peak, `7.325 GHz, n=18` mixing, and exact dressed Purcell matrix element ($0.6$–$2.4\%$ of two-level $(g/\Delta)^2$).
- **Primary window `[7.27, 7.37] GHz` Floquet floor:** Dense $(\Delta f_r = 2.5\text{ MHz}, N_{n_g}=201, N_t=26)$ Floquet gives worst $\ge 1.0\text{ MHz}$ crossing at **`33.267` photons** (`7.3525 GHz, ng=0.1025`), confirming `C-05`'s `33.4` Floquet ceiling within $0.14$ photons.

### 1.2 Physics Refutations (`physics_refutations = 2`)
1. **Secondary window `[7.10, 7.20] GHz` (`C-05.md`):** Claimed $\bar{n}_{\ge 1\text{ MHz}} \ge 29.1$ without a fine zoom or dense cQED sweep. A steep $|1\rangle\leftrightarrow|8\rangle$ sheet slipped between the coarse $N_{n_g}=41$ points across `[7.100, 7.125] GHz`: independent Strang & Sambe Floquet find **`20.50`–`22.01` photons** (`gap = 1.04–1.36 MHz`), and independent continuous-$n_g$ full quantized cQED confirms **`n = 22`** (`1.02–1.20 MHz`, $P_{\ge 3} \approx 0.51$).
2. **Quantized cQED "zero resonances below $n=35$" in `[7.27, 7.37] GHz` (`C-05.md`):** Stage 4/4B evaluated cQED only at 1–4 fixed Floquet-$n_g$ values per frequency. Continuous-$n_g$ full quantized cQED uncovers 50/50 branch-swapping resonances at **`n = 30` (`7.370 GHz`, gap `0.753 MHz`)**, **`n = 31` (`7.350 GHz`, `0.796 MHz`)**, **`n = 33` (`7.325 GHz`, `0.888 MHz`)** — all wider than the `0.748 MHz` ($n=29$) crossing at `7.380 GHz` used to exclude `7.380 GHz` — plus `n = 22` (`0.370 MHz`) at `7.270 GHz`.

### 1.3 Formula & Prose-vs-HDF5 Discrepancies
- **Exact $2\times$ error in matched-$\kappa$ $\Gamma_m/\gamma_P$:** `stage4_operating_window_map.py:274` and `stage4b_window_certification.py:215` compute `2 * n_op / purcell_ratio` (`1.3–1.5e4`), omitting the Lorentzian factor $1 + (\chi_1/\kappa)^2 = 2$ at matched $\kappa = |\chi_1|$ (exact ratio is `n_op / purcell_ratio` = `6.53–7.86e3`).
- **`[7.60, 8.60]` vs `[7.60, 8.20]` GHz:** `C-05.md` cites `12–24` photons across `7.60–8.60 GHz`, whereas HDF5 plunges to **`0.80` photons** near `8.45 GHz` (`12.0` was computed only over `[7.60, 8.20]`).
- **`[7.27, 7.37]` vs `[7.270, 7.380]` GHz & unpersisted `cert_cqed`:** `fig5a`/`fig5b` and `stage4b_certified_windows.h5` attributes still label `[7.270, 7.380] GHz`, and `stage4b_window_certification.py` never persisted `cert_cqed` to HDF5.
- **Non-monotonic mesh ladders passed receipts:** Stage 2B (`deltas = [0.000, 0.300, 0.929]`) and Stage 4B (`deltas = [0.741, 0.822]`) had growing step deltas yet passed `last_delta <= 1.5`.
- Minor slips: `BT-001` quotes `28%` underestimate (exact is `22.1%` below exact, or `+28.4%` above RWA); `C-04` cites `0.33%` vs HDF5 `0.357%` for $n=0$ dressing.

---

## 2. Transcript Overhead, Figures & Knowledge Map Audit

- **Tool-call breakdown (`139` calls):** `76` core calls (`54.7%`: `20` `ground_citation`, `20` figure reads, `18` physics script edits, `17` physics/plot runs, `1` `BACKTRACKS.md` edit) vs `63` overhead calls (`45.3%`: `19` cold-start reads + `3` skill loads, `19` KG/MCP calls, `7` todo updates, `6` background-task waits, `5` shell probes, `4` inline Python parses of offloaded truncated `log_study_run` outputs).
- **Wasted compute:** Only **`53.4s / 1771.3s` (`3.0%`)** (two early Stage 2A plotting crashes; `--plot-only` used cleanly thereafter).
- **Figures (10 PNGs):** Publication-grade overall. Minor visual issues: `fig5b` still shades `[7.270, 7.380]` (mismatching `C-05`'s `[7.27, 7.37]`); `fig5a` `2nd` and `Primary window` labels collide; `fig2b` inset title crosses the blue $|0\rangle$ branch; `fig3a` cyan curve draws vertical jumps to scan cap instead of `NaN` breaks; `fig3b` right-panel `n_crit = 30.5` label sits behind curves.
- **Knowledge Graph:** `9` nodes (`1 verified`, `1 refuted`, `7 proposed`), `14` edges (`2 refutes`, `1 supports`), `0` stale claims, valid 38-event hash chain, legitimate pending PR `kpr-f00deabb0029`. Structural gaps missed by `organizer.py`: mixed causal cycle (`C-05 -supports-> Q-01` inverted dagre layout backwards!), duplicate `spine_order: 3` (`C-02` & `C-05`), and monolithic 1-cluster collapse (`9/9` in `Readout Stability`). Duplicate citation artifacts appended on `A-02` (2 dups) and `C-05` (1 dup).

---

## 3. Prioritized General Fixes for Trial 5 → Trial 6

### P0
1. **Backend `slice_data_file` 2D heatmap orientation (`packages/lemmata-runs/src/lemmata_runs/dataset_browser.py:1420-1424`):** Support matching `(x_dataset -> axis 0, y_dataset -> axis 1)` by auto-transposing on the backend with explicit metadata instead of raising `ValueError`.

### P1
2. **Active Compute Matrix CPU burn (`46.3%`) & multi-MB base64 PNG bloat (`vscode-extension/webview/src/App.tsx:246-256, 319-326, 341-346`; `service_studies.py`; `service_knowledge.py`; `service_formatting.py`):**
   - Add a lightweight `studies.progress` RPC (returning only active run status/progress without base64 thumbnails or HDF5 scans) for 1.5s polling, and skip polling `studies.detail` when the selected study has `running_count === 0`.
   - Deduplicate base64 PNG thumbnails across `kg.graph` (`2.85 MB`), `studies.list` (`1.32 MB`), and `studies.detail` (`892 KB`) using a single thumbnail map / JPEG-or-smaller-PNG encoding so thumbnails are never larger than source PNGs.
3. **Empty `track_run.py` shell runs & study badge semantics (`service_studies.py:486-558, 834-839`; `hooks/track_run.py`; `ComputeMatrixView.tsx:56-85, 908-909, 1038`):**
   - Have `log_study_run` adopt `LEMMATA_TRACKED_RUN_ID` or supersede empty `track_run.py` wrapper runs in `service_studies.py` so `constant_params` and `coverage_pct` stay intact.
   - Subtract `superseded_failed_count` in `resolveStudyBadge` and distinguish sanity-passed (`unchecked=0, health=pass`) from unconverged runs.
4. **Degenerate `2D Heatmap` tab default (`ComputeMatrixView.tsx:621, 659`):** Apply `preferH5Explore`'s physical-axis and grid-density guard to `preferH5Heatmap` so HDF5 2D arrays win over sparse `2×2` numerical-param run grids.
5. **Knowledge Map layout inversion & KG audit blind spots (`KnowledgeMapView.tsx`; `packages/lemmata-kg/src/lemmata_kg/organizer.py`):**
   - Exclude cyclic/backward `supports`/`refutes` edges from dagre rank ordering so answering `Q-01` never flips the graph backwards.
   - Detect mixed causal cycles, duplicate/out-of-order `spine_order`, and monolithic single-cluster graphs (`len(clusters)==1` for `>=6` claims) in `organizer.py`.
6. **`MathText` bold+math & nested bullets (`MathText.tsx:668-694`; `ClaimInspector.tsx:124-175, 614-627`):** Protect `$...$` spans before parsing `**bold**` and `*italic*`, and preserve nested list indentation.
7. **Compact `log_study_run` output & receipt drift diagnostics (`mcp_compute.py`, `mcp_knowledge.py`):** Trim verbose HDF5 dataset listings from `log_study_run` responses (eliminating inline JSON-parsing calls), and emit clear per-file drift diagnostics when shared-module edits invalidate older receipts.

### P2
8. **Citation deduplication (`mcp_knowledge.py:648-660`):** Deduplicate claim citation artifacts by canonical identity (`arxiv_id`/`doi`/`zotero_key`) rather than full JSON including `label`.
9. **HDF5 coord inference (`dataset_browser.py:42-86, 138-150`):** Let explicit coordinate tokens (`grid`, `axis`, `coord`, `zoom`) override non-coord qualifiers like `chi` (`n_grid_chi`, `n_zoom`) to push `h5_coord_infer_pct` past `90%`.
10. **SI unit casing & bare-math promotion (`physicsFormat.ts`, `MathText.tsx`, `KnowledgeMapView.tsx`):** Fix `MHZ`/`GHZ` all-caps unit mangling, promote `^Kerr`/`^cos`, `<N_t>`, `/2pi`, and strip the trailing middot in `Changes N ·`.
11. **Physics rigor & workflow prompts (`sc-qubit-numerics/SKILL.md`, `plugins/lemmata/prompts/physics_context.md`, `templates/AGENTS.md`):** Require dense fine-zoom + continuous-$n_g$ quantized ED validation on *every* recommended window (primary and secondary), verify matched-$\kappa$ Lorentzian factors in readout FOMs, persist all cited verification metrics to HDF5 before plotting, check monotonic convergence deltas, and use thematic multi-cluster organization (`>=2` clusters once `>=6` claims).
