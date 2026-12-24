# Transmon high-power readout demo guide

This operator guide sits outside `demos/transmon-readout-demo/` so an agent working inside the demo workspace does not read walkthrough expectations or physical spoilers.

## What this demo exercises

- **Live Knowledge Map growth:** Watch a single seed question (`Q-01`) expand stage by stage into a causal graph with grounded assumptions, analytic derivations, numeric claims with attached verification receipts, a refuted naive baseline, `knowledge/BACKTRACKS.md` entries, and parked follow-up questions.
- **Compute and Data Workbench:** Exercise 2D parameter sweeps, Hilbert-space cutoff convergence warnings, **Compare & Diff** across models, and in-panel `complex128` array slicing (magnitude, phase, real, and imaginary projections).
- **Scoped autonomous exploration:** Start from one open physics prompt with no step count, no time cap, and no scripted section list, while holding an explicit scope boundary around spectral and steady-state driven analysis.

## Starting state in `demos/transmon-readout-demo/`

- `conventions.yaml`: `superconducting-qubits` unit, sign, and branch-tracking lock ($\hbar = 1$, GHz and ns, `exp(-i*omega*t)`).
- `knowledge/claims/Q-01.md`: Single seed node specifying the fixed-frequency transmon ($E_J/h = 14.0\text{ GHz}$, $E_C/h = 0.28\text{ GHz}$, $E_J/E_C = 50$, $g/2\pi = 0.10\text{ GHz}$) and the open readout-limit question.
- `knowledge/BACKTRACKS.md`: Empty template ready for ruled-out approximations or under-resolved truncations.
- `.venv/`: Pre-synced via `uv sync` (`numpy`, `scipy`, `h5py`, `matplotlib`, `marimo`, `sillon`).

## How to run the walkthrough

1. Open `demos/transmon-readout-demo` as a standalone project in **Acpira**. Optionally open the same folder in **VS Code** with the Lemmata extension, or launch the browser workbench from a terminal inside `demos/transmon-readout-demo/`:

```bash
lemmata view .
```

2. Confirm you see the single seed node **`Q-01`** in the **Knowledge Map** and an empty **Compute Matrix**.
3. Copy and paste this prompt verbatim into your agent session:

> We want to speed up dispersive readout on the transmon by pushing the readout photon number $\bar{n}$ higher. Textbook dispersive and Duffing approximations suggest we should be fine well below $n_{\mathrm{crit}} = \Delta^2/(4g^2)$, and at $E_J/E_C = 50$ we normally assume offset-charge noise does not matter. Is that picture actually trustworthy here, what really limits how hard we can drive it, and where is a reliable operating window? Leave time-dynamical and open-system simulation (pulse-ramp dynamics, cavity dissipation $\kappa$, and Lindblad master-equation evolution) out of scope as an explicit boundary for follow-up work.

Do not add step counts, section counts, or hints about Floquet analysis, MIST, Duffing breakdown, cutoff $N_{\mathrm{cut}}$, or offset-charge sensitivity. Let the agent drive the investigation and stop when the spectral and steady-state answer is converged.

## What to inspect during the run

- **Stage-by-stage live updates:** After each completed substantive stage or script, new runs should appear in the **Compute Matrix** and new or updated claims should appear in the **Knowledge Map** rather than waiting until the final response.
- **Bounded literature lookups:** The agent should not stall mid-simulation running dozens of speculative bibliographic searches. Lookups should stay targeted to references the agent actually cites.
- **Zero-plumbing chat output:** The agent should report physics, equations, units, tolerances, and figures without narrating internal tool calls or printing verification-receipt tables.

## What to inspect after the run

### Knowledge Map (`Knowledge` tab)

- Verify that `Q-01` branches into themed clusters covering the dispersive and Duffing baseline, full-cosine driven breakdown and cutoff convergence, and offset-charge robustness with a reliable operating window.
- Inspect causal edges (`assumes`, `depends_on`, `supports`, `refutes`), KaTeX math rendering, attached high-DPI figures, and exact script line links in the **Side Inspector**.
- Confirm status calibration: automated `numeric` claims remain `proposed` with their passing verification receipts attached (queued for independent review), grounded `assumption` and `analytic` claims may be `verified`, and the falsified naive baseline is marked `refuted`.
- Check `knowledge/BACKTRACKS.md` for ruled-out approximations or under-resolved truncations.
- Confirm that out-of-scope follow-ups, including time-dynamical and open-system simulation (pulse ramps, cavity dissipation $\kappa$, Lindblad dynamics) and optionally below-qubit drive frequencies ($\omega_d < \omega_{01}$), are parked as open `question` nodes on the frontier.

### Compute and Data Workbench (`Compute` tab)

- **2D Heatmap and Slicer:** Explore swept readout drive parameters ($\bar{n}$, $\omega_d$, $n_g$) alongside Hilbert-space cutoff $N_{\mathrm{cut}}$, watching amber borders flag unconverged low-cutoff runs.
- **Compare & Diff:** Compare models (such as Duffing versus full cosine) on matched coordinates.
- **Data Browser:** Open saved `.h5` or `.npz` eigenstate or Floquet arrays and toggle between `|z|`, `Phase`, `Re`, and `Im` projections.

### Research frontier

From `demos/transmon-readout-demo/`, run:

```bash
lemmata frontier -w .
```

Confirm that numeric claims with passing receipts appear in `verify_queue` awaiting independent review, and that parked follow-up questions appear in `explore_queue`.

## Resetting for another test run

From the repository root, run the deterministic seed reset helper:

```bash
uv run python scripts/reset_demo_seed.py --demo demos/transmon-readout-demo --verify
```

Or manually replay from a clean 1-node slate:

1. Delete generated scripts, figures, run outputs, `.lemmata/`, `.research/` runtime logs or receipts, and newly created claim files inside `demos/transmon-readout-demo/`. Keep `knowledge/claims/Q-01.md`, `conventions.yaml`, `knowledge/BACKTRACKS.md`, `lemmata.yaml`, `pyproject.toml`, `AGENTS.md`, `README.md`, `hooks/`, `.agents/`, and `notebooks/`.
2. Restore `knowledge/claims/Q-01.md` (removing any edges added during the run) and `knowledge/BACKTRACKS.md` (returning it to the empty template), or re-initialize a fresh directory with `lemmata init` and copy those seed files over.

For the full semi-autonomous **monitor → audit → fix → verify → reset** improvement loop across trials, see [evals/e2e_hillclimb.md](../evals/e2e_hillclimb.md) and [evals/e2e_history.jsonl](../evals/e2e_history.jsonl).
