# Transmon readout workspace

A superconducting-qubit research workspace initialized for Lemmata.

## Workspace layout

- [lemmata/conventions.yaml](lemmata/conventions.yaml): Unit, sign, and branch-tracking conventions ($\hbar = 1$, GHz and ns, `exp(-i*omega*t)`).
- [lemmata/claims/Q-01.md](lemmata/claims/Q-01.md): Starting open question (`Q-01`) specifying the transmon and resonator coupling parameters ($E_J/h = 14.0\text{ GHz}$, $E_C/h = 0.28\text{ GHz}$, $E_J/E_C = 50$, $g/2\pi = 0.10\text{ GHz}$).
- [lemmata/BACKTRACKS.md](lemmata/BACKTRACKS.md): Record of ruled-out approximations, parameter regimes, or numerical dead ends.
- `runs/`: Simulation outputs, HDF5 datasets, and generated figures.
- `notebooks/`: Marimo inspection notebooks.
- `.venv/`: Pre-synced Python environment managed with `uv` (`numpy`, `scipy`, `h5py`, `matplotlib`, `marimo`, `sillon`).

## Running the workbench

Launch the browser workbench from this directory:

```bash
lemmata view .
```

Run scripts inside the workspace Python environment:

```bash
uv run python path/to/script.py
```

Inspect the current research frontier:

```bash
lemmata frontier -w .
```
