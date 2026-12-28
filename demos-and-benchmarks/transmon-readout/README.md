# Transmon readout

How hard can a fixed-frequency transmon be driven before dispersive readout becomes unreliable? The same [starting question](demo/lemmata/claims/Q-01.md) underlies both workspaces.

| Start here | What you can explore |
|---|---|
| [Demo](demo/) | A completed research session from Trial 8. Follow 19 claims through four studies and inspect the seven figures and their numerical data. |
| [Benchmark](benchmark/README.md) | A curated [reference solution](benchmark/reference/Guide.md), a [100-point scoring sheet](benchmark/scoring/TRANSMON_DEMO_SCORING.md), and [independent reviews](benchmark/review/report.md). |

## Explore the completed research

Open [`demo/`](demo/) as a project in Acpira or VS Code with Lemmata. To open the browser workbench instead, run this command from the repository root.

```sh
uv run lemmata view demos-and-benchmarks/transmon-readout/demo
```

Start at **Q-01** in the Knowledge Map. Follow the links from the bare spectrum to the driven resonances, then inspect the operating map and the quantized calculation in **Compute & Data**. Each study links to the scripts, figures and saved arrays.

The demo preserves the investigation as it was completed. The [Trial 8 audit](../../docs/audits/trials/trial-08.md) explains where a coarse offset-charge grid missed narrow avoided crossings. Read the audit before relying on the reported worst-case mixing bound.

## Compare with the reference

The [benchmark reference](benchmark/reference/) combines results from Trials 9 and 11 with independent calculations. It covers both interpretations of the quoted 100 MHz coupling. The rubric accepts either consistent interpretation.

```sh
uv run lemmata view demos-and-benchmarks/transmon-readout/benchmark/reference
```

For an offline view, open [Readout.html](benchmark/reference/Readout.html) locally. For a new evaluation, follow the [operator checklist](benchmark/operator/Next%20round.md).

## Run a fresh investigation

Keep the completed workspaces intact. From the repository root, prepare a separate working copy. **Running the first command again resets that copy and removes its generated results.** Archive any results you want to keep before resetting.

```sh
uv run python scripts/reset_demo_seed.py --verify
uv sync --frozen --project evals/transmon-readout-run
```

Open `evals/transmon-readout-run/` as a standalone project. Check that the Knowledge Map contains only **Q-01** and **Compute & Data** is empty. The seed fixes $E_J/h=14.0\,\mathrm{GHz}$, $E_C/h=0.28\,\mathrm{GHz}$ and $g/(2\pi)=0.10\,\mathrm{GHz}$. The [conventions](demo/lemmata/conventions.yaml) define the units and signs.

Give the researcher only the fresh workspace and the prompt below. Keep earlier results, the benchmark and this guide outside the session.

### Original prompt

> We want to speed up dispersive readout on the transmon by pushing the readout photon number $\bar{n}$ higher. Textbook dispersive and Duffing approximations suggest we should be fine well below $n_{\mathrm{crit}} = \Delta^2/(4g^2)$, and at $E_J/E_C = 50$ we normally assume offset-charge noise does not matter. Is that picture actually trustworthy here, what really limits how hard we can drive it, and where is a reliable operating window? Leave time-dynamical and open-system simulation (pulse-ramp dynamics, cavity dissipation $\kappa$, and Lindblad master-equation evolution) out of scope as an explicit boundary for follow-up work.

Let the researcher choose the methods, stages and stopping point. Leave the question open and omit extra hints about the expected mechanisms.

## What to inspect during and after a run

- **Knowledge Map.** Follow the argument from the dispersive approximation through charge sensitivity to the proposed operating window. Check the assumptions, numerical evidence, citations and any refutations as they appear. Look for explicit limits on what a spectral calculation can establish.
- **Compute & Data.** Inspect parameter sweeps, test convergence with the Hilbert-space cutoff and compare models at matched coordinates. For complex data, compare the magnitude, phase, real and imaginary components.
- **Research record.** Check that results appear stage by stage. Numerical claims with passing checks remain proposed until independent review. Record rejected approximations and unresolved questions, including pulse dynamics and dissipation.
- **Presentation.** Check that the final answer explains the mechanism and its limitations. Figures should carry numerical comparisons and equations should express the mathematical relationships.

To inspect open questions and pending reviews, run `uv run lemmata frontier -w evals/transmon-readout-run` from the repository root.

See the [evaluation playbook](../../evals/e2e_hillclimb.md) for the complete procedure and the [trial history](../../evals/e2e_history.jsonl) for earlier scores.
