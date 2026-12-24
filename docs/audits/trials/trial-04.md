# Trial 4 Full Audit — `demos/transmon-readout-demo`

> **Audited snapshot:** commit `cc4fffd` (`47.3 min` wall time, `121` tool calls, `8` tracked runs, `5` scripts, `5` HDF5 archives, `10` PNG figures, `12` saved YAML views, `7` KG nodes, `12` edges, `1` pending PR).  
> **Fixes landed:** `411f41b` (Python backend/KG/hooks), `124f5e2` (VS Code extension/webview UI), `301c258` (prompts/skills/MCP hints). Trial 5 clean seed: `3a9d7d9`.  
> **Method:** Read-only inspection of all claims, scripts, HDF5 datasets, receipts, session transcript, and live RPC payloads; visual inspection of all 10 PNGs; and from-scratch independent numerical verification (Fourier phase-DVR, Strang/midpoint/Sambe Floquet, dense $\Delta f_r = 5\text{ MHz} \times 65\,n_g$ sweeps, and converged full Quantized ED up to $N_t = 24, N_r = 200$).

---

## Executive Scorecard

| Dimension | Grade | Verdict |
|---|---|---|
| **Core Microscopic Physics & Solvers** (Stages 1, 2, Stage 4 mechanics) | **A-** | Bare spectrum, charge dispersion, $g_{01}$ normalization, beyond-RWA drive correspondence, Yoshida Floquet solver, Duffing baseline, and $+31.5\%$ exact $|\chi_{10}|$ enhancement all pass independent reproduction to 6–13 digits. Minor formula error ($4E_C m^2$ vs. $E_C m^2$) and $34.7\text{ kHz}$ needle aliasing at $n_g = 0.425$. |
| **Operating-Window Conclusions** (`C-04`, `C-05`) | **D+** | **Refuted by independent stress testing.** Both recommended "all-$n_g$-safe, notch-free" windows fail in dense Floquet (`14/25` points in Window A, `14/29` in Window B) **and** in converged Quantized ED at Stage 4's own center frequencies (`7.18 GHz`, `6.04 GHz`) and core (`7.20 GHz`) due to $n_g$-mesh aliasing across continuous **4-photon** charge-dispersive sheets. Also hides `14–30%` bare-$|1\rangle$ hybridization and ignores Purcell decay (`18–38×` penalty on Window B). |
| **Logic, Reasoning & Epistemic Hygiene** | **B-** | Good scientific arc (self-caught Stage 3a's buggy `[3.80, 3.80]` window, verified 8 real papers via `ground_citation`). Undermined by `0` citations attached to KG claims, empty `BACKTRACKS.md`, `0` `refutes` edges, a `supports`-induced staleness cycle, `22.9%` compute wasted on 2 post-sweep mathtext typos, and `54.5%` tool-call overhead. |
| **Presentation & Intuitive Understandability** | **C+** | The final chat summary is clear and well-structured, and static PNGs (`fig1`, `fig2`, `fig6`–`fig9`) tell an intuitive story—though 3 PNG titles clip, `fig5`'s legend hides the $|0\rangle$ collision, and claim bodies are dense 1,500–2,200-char unbroken paragraphs. **Interactive HDF5 views suffered two silent physics-corrupting bugs** (90° transposed heatmap with swapped labels; `NaN`-bridged ionization lines). |
| **Workbench Interface Helpfulness (UX)** | **D** | Provenance links (`claim → run → receipt → figure`) build real trust, **but severe workbench bugs actively obstructed Trial 4**: a P0 infinite `runs.sqlite*` watcher loop pegged `view_server` at `70–84%` CPU (even idle!) and broke Compute Matrix study clicks; Meso links vanished; running state was near-invisible on Knowledge Map; `4/7` finished claims stayed `stale` with a bogus human-edit PR; and `2D Heatmap` vanished on the 2D-map study. |

---

## 1. Physics & Numerical Correctness Audit

### 1.1 What Passed Independent Verification
- **Bare spectrum & charge dispersion (`C-02`):** Exact agreement between charge basis ($N_{\mathrm{ch}}=45$) and Fourier phase-DVR ($N_\varphi = 128$, max diff $8.8\times 10^{-13}\text{ GHz}$): $f_{01}(0) = 5.303737\text{ GHz}$, $\alpha/2\pi = -0.321782\text{ GHz}$, barrier top $E_{\mathrm{top}}-E_0 = 25.272\text{ GHz}$ (7 bound states $m=0\text{--}6$), $\delta f_{01} = 11.097\text{ kHz}$, and $\delta E_{4\dots 8} = (72.11, 490.25, 1687.61, 3226.52, 4339.80)\text{ MHz}$.
- **Coupling normalization & Floquet–quantized correspondence (`C-01`):** Exact matrix elements $|\langle 1|\hat{n}|0\rangle| = 1.087801$, $(n_{12}/n_{01})^2 = 1.876865 < 2$, $|\langle 0|\hat{n}|3\rangle| = 0.039506$. Setting $g_{\mathrm{ch}} = g_{01}/n_{01} = 0.091929\text{ GHz}$ aligns $n_{\mathrm{crit}} = \Delta^2/(4g_{01}^2)$, Duffing, Floquet, and Quantized ED consistently (with explicit $0.845\times$ rescaling noted if $g_{\mathrm{ch}}/2\pi = 0.10\text{ GHz}$ is fixed directly). Semiclassical drive factor of 2 and Yoshida 4th-order integration match independent Strang/midpoint/Sambe solvers.
- **Kerr/Duffing benchmark (`C-03`):** Normal-ordered $f_{01} b^\dagger b + \frac{\alpha}{2} b^{\dagger 2} b^2$ is fair and bounded below. At $f_d = 7.50\text{ GHz}, n_g = 0.30$: independent Strang Floquet confirms $n_{\mathrm{ion}} = (46, 80)$ and exact avoided-crossing gaps $3.127\text{ MHz}$ and $10.265\text{ MHz}$; independent Quantized ED up to $(N_t, N_r) = (24, 200)$ confirms $n_{\mathrm{ion}} = (40, 81)$ at $7.50\text{ GHz}$ and $(5, 3)$ at $4.60\text{ GHz}$.
- **Exact dispersive shift enhancement (`C-05`):** Independent Quantized ED confirms $\Delta_{\mathrm{Lamb}}/2\pi = +4.5127\text{ MHz}$ and $\chi_{10}(0)/2\pi = -2.0523\text{ MHz}$ at $7.18\text{ GHz}$ (`scqubits_relative_to_ground_zero`), $+31.5\%$ above RWA ($-1.560\text{ MHz}$) and $+29.3\%$ above quantized Duffing ($-1.588\text{ MHz}$) due to $g_{12}^2/g_{01}^2 = 1.877 < 2.000$.

### 1.2 Critical Physics Refutation: Windows A & B Under Dense $n_g$ and Quantized ED
`C-04` justifies Window A (`[7.12, 7.24] GHz`) as the gap between 3-photon above-barrier bands ($|1\rangle\leftrightarrow|6\rangle \le 7.123\text{ GHz}$ and $|1\rangle\leftrightarrow|7\rangle \ge 7.359\text{ GHz}$), missing continuous **4-photon and 5-photon charge-dispersive sheets** sweeping across 100% of both windows:
- **Window A (`[7.12, 7.24] GHz`):** $|0\rangle\leftrightarrow|7\rangle$ (4-photon, $n_g \in [0.225, 0.290]$), $|1\rangle\leftrightarrow|8\rangle$ (4-photon, $\delta E_8 = 4.34\text{ GHz}$, $n_g \in [0.365, 0.410]$), plus $|1\rangle\leftrightarrow|6\rangle$ 3-photon at $7.12\text{ GHz}$ ($n_g \in [0.49, 0.50]$).
- **Window B (`[5.98, 6.12] GHz`):** $|1\rangle\leftrightarrow|7\rangle$ (4-photon, $n_g \in [0.115, 0.185]$), plus 5-photon $|0\rangle\leftrightarrow|7\rangle$ and $|1\rangle\leftrightarrow|9\rangle$.

**Why missed:** Stage 3b's `25`-point $n_g$ grid ($\Delta n_g = 0.02083$) stepped $f_r = \Delta E/4$ by $\sim 45\text{ MHz}$ per step across a $20\text{ MHz}$ frequency grid, aliasing over diagonal sheets; its receipt checked only $N_{\mathrm{ch}}$ (not mesh resolution); and Stage 4 tested only 4 $n_g$ points using Floquet's `ng*` (skipping Window A's `7.20 GHz` and Window B's endpoints `5.98`/`6.12 GHz`), missing the $\Delta n_g \approx +0.005$ quantum Lamb shift of the exact crossing.

| Location | Claimed (`C-04` / `C-05`) | Independent Verification | Method |
|---|---|---|---|
| **Window A center `7.18 GHz`, $n_g = 0.3800$** | Zero ionization $< 58$; $\overline{P}_{\ge 3}(23) \le 0.28\%$ | **`n_ion = (nan, 28)`**, **`n_lk1 = 18`**, **`P3_Pois(23) = 13.12%`**, `max Nt1 = 7.34` | Converged Quantized ED |
| **Window A core `7.200 GHz`, $n_g = 0.3958$** | Core safe to $\bar{n} \le 42$; zero ionization $< 58$ | **`n_ion = (36, 58)`**, **`P3_Pois(40) = 72.76%`**, `max(1 - P_0) = 99.93%` | Converged Quantized ED |
| **Window A core `7.205 GHz`, $n_g = 0.3906$** | Core safe to $\bar{n} \le 38\text{--}42$ | **`n_lk1 = 13`**, **`n_ion = 22`**, **`P3_Pois(23) = 53.25%`**, exact $|1\rangle\leftrightarrow|8\rangle$ gap **`0.616 MHz`** | Dense Floquet |
| **Window A `7.125 GHz`, $n_g = 0.3516$** | Uniform $\bar{n}_{\mathrm{safe}} \ge 23$, $n_{\mathrm{ion}} \ge 35$ | **`n_lk1 = 3`**, **`n_ion = 24`**, **`P3_Pois(23) = 42.39%`**, exact $|1\rangle\leftrightarrow|8\rangle$ gap **`1.318 MHz`** | Dense Floquet |
| **Window A overall (`[7.12, 7.24] GHz`)** | Uniform notch-free $\bar{n}_{\mathrm{safe}} \ge 23$ | **14 / 25** fine frequencies violate $\bar{n}_{\mathrm{safe}} \ge 23$ | Dense Floquet |
| **Window B center `6.04 GHz`, $n_g = 0.1510$** | MIST-free; zero ionization $< 57$; `n_safe = 10` | **`n_ion = (nan, 14)`**, **`n_lk1 = 8`**, **`P3_Pois(10) = 2.35%`** | Converged Quantized ED |
| **Window B endpoint `5.98 GHz`, $n_g = 0.1875$** | $\overline{P}_{\ge 3}(8) \le 0.40\%$ (`< 1%`) | **`P3_Pois(8) = 2.52%`** (`6.3×` `C-05` bound) | Converged Quantized ED |
| **Window B overall (`[5.98, 6.12] GHz`)** | MIST-free, $n_{\mathrm{ion}} \ge 16$ (`57` in ED) | **14 / 29** fine frequencies violate floor; `6.10 GHz` ED `n_ion = 27`, `6.12 GHz` ($n_g=0$) ED `n_ion = 54` | Dense Floquet + Quantized ED |

### 1.3 Physics Omissions, Algorithmic Fragilities & Exact Discrepancies
- **Hidden bare-state hybridization:** Defining leakage as $P_{\ge 3}$ and dressing only on $|0\rangle$ at $n_g = 0$ hid `28.0–29.9%` bare $|1\rangle$ infidelity (`12.2–13.9%` in $|2\rangle$, `14.9–15.7%` in $|0\rangle$) in Window B (`65–70%` of $n_{\mathrm{crit}}$) and `14.1–24.3%` bare $|1\rangle$ infidelity (`7.9–13.2%` in $|2\rangle$) in Window A.
- **Omitted Purcell decay:** At matched $\kappa = |\chi_{10}|$, bare Purcell decay $\gamma_P = (g_{01}/\Delta)^2 \kappa$ gives Window A $T_{1,P} = 24\text{--}30\ \mu\text{s}$ ($\Gamma_m/\gamma_P = 8{,}620\text{--}14{,}840$) vs. Window B $T_{1,P} = 0.69\text{--}1.35\ \mu\text{s}$ ($\Gamma_m/\gamma_P = 366\text{--}800$ — **18–38× worse**).
- **Needle aliasing & diabatic skips:** `C-03`'s `n_ion = 2` at `7.50 GHz, n_g = 0.425` is a $34.7\text{ kHz}$ crossing (`width ~ 0.02` photons) inflated to `9%` by integer Poisson convolution; conversely, $\Delta\bar{n} = 1$ max-overlap tracking skipped crossings at $n_g \in \{0.2375, 0.3375, 0.3500, 0.3625\}$.
- **Formula & prose/HDF5 mismatches:** Free-rotor scaling written as `E_m ~ 4 E_C m^2` instead of `4 E_C ceil(m/2)^2 ~ E_C m^2` (`4×` off in `C-02` & `fig1`); `C-04` summary wrote `n̄ <= 23–42` vs. HDF5 `45` at `7.12 GHz`, `n_safe = 1` across `4.20–4.80 GHz` vs. `2.0` at `4.30 GHz`, and `1–15%` vs. `1.1–20.0%` above `7.40 GHz`; `C-05` summary wrote `P_>=3 <= 0.4%` vs. `0.78%` at `7.18 GHz, n=40`; `fig3` annotated `45 (37%)` vs. `C-03`/`fig5` `46 (38%)`.

---

## 2. Logic, Transcript Overhead & Epistemic Hygiene
- **Tool-call breakdown (`121` calls):** `55` core physics/viz/citation calls (`45.5%`) vs. `66` overhead/bookkeeping calls (`54.5%`, down from `68%` in Trial 3), including `14` cold-start reads, `7` `query_knowledge`, `4` `check_conventions_and_backtracks`, and `4` inline Python parses of truncated tool outputs.
- **Wasted compute (`22.9%` / `334.1 s` of `1458.8 s`):** Two full Stage 2 Floquet sweeps crashed post-HDF5 on matplotlib mathtext typos (`\pmod`, `\ge`).
- **Citations & backtracks disconnect:** `ground_citation` succeeded (`9` calls, `8` peer-reviewed papers cited in final chat prose), but **`0` citations** were attached to `knowledge/claims/*.md`, `C-03`'s script artifact was silently stripped (stale `line_end`), `BACKTRACKS.md` stayed empty, and `0` `refutes` edges were used.

---

## 3. Presentation, Figures, Interactive Views & Workbench Bugs

| Severity | Finding | Root Cause | Resolution Commit |
|---|---|---|---|
| **P0** | Infinite 70–84% idle `view_server` CPU spin & stuck Compute Matrix study clicks | `vscode-extension/src/extension.ts:1217` watched `.research/runs.sqlite*` (SQLite WAL/SHM churn on read RPCs) + unguarded dual-panel `1200ms` polling on single FIFO bridge | `124f5e2` |
| **P0** | Silent 90° transposed heatmap (`View #7`) & `NaN`-bridged lines (`View #2`) | `CustomViewsPane.tsx` axis-length mismatch fallback painted mismatched labels; `InteractiveChart.tsx` drew single `<path>` across `NaN`s | `124f5e2` |
| **P0** | `2D Heatmap` vanished on Study 2 & `75%` of HDF5 datasets showed raw indices | `ComputeMatrixView.tsx:612` gated HDF5 fallback on `studyAxes.length === 0`; `dataset_browser.py` skipped sibling `/grids/` coords | `411f41b`, `124f5e2` |
| **P0** | KG staleness ping-pong cycle, `PROPOSED`/`QUESTION` staling, & bogus PR `kpr-b96ce11dbc0d` | `engine.py` propagated along `supports` & eagerly mid-batch, leaving in-memory `curator_state` out of sync with disk watermarks | `411f41b` |
| **P1** | Meso edges vanished until Macro → Meso zoom | `KnowledgeMapView.tsx` omitted `useUpdateNodeInternals()` for parented React Flow v12 `claimCard` nodes | `124f5e2` |
| **P1** | Failed runs locked subtitle to `\pmod` error, wiped `constant_params`, and tainted `coverage_pct` | `service_studies.py` picked `intents[0]`, double-counted failed runs as `unchecked`, and included superseded failures in denominator/constants | `411f41b` |
| **P1** | Premature `done` session activity & near-invisible Knowledge Map running dot | `runtime.py` `on_turn_ended` cleared active session during running scripts; `KnowledgeMapView.tsx` swapped tiny dot without pill/progress | `411f41b`, `124f5e2` |
| **P2** | Clipped PNG titles (`fig2`/`fig3`/`fig5`), `fig5` legend occlusion, walls-of-text claim bodies, narrow-pane `Changes`/`Legend`/`.wb-subtabs`, `MathText` superscripts, `track_run.py` progress jump-backs, `frontier`/`organizer` false positives | Addressed across frontend CSS/`MathText`, `track_run.py`, `frontier.py`, `organizer.py`, and prompt/skill guidance | `411f41b`, `124f5e2`, `301c258` |
