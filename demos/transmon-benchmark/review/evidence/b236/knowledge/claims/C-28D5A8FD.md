---
id: C-28D5A8FD
kind: numeric
title: A static operating window depends on charge control
status: proposed
summary: The photon-weighted admixture compares a conservative envelope over charge
  with a resonant example and the integer offset. The two markers select starting
  powers.
priority: core
regime: {}
artifacts:
- file: runs/budget.png
  role: figure
  label: Excited-branch admixture and the charge envelope
- file: runs/budget.h5
  hdf5_path: /envelope
  role: data
  label: Both logical-branch envelopes
- file: runs/stability.h5
  hdf5_path: /admixture_limit
  role: data
  label: Sensitivity to the assumed score tolerance
- file: runs/stability.h5
  hdf5_path: /quiet_score_cap
  role: data
  label: Restricted-charge upper estimates including omitted photon weight
- run_id: run-522b0019
- file: runs/readout.md
  line_start: 1
  line_end: 11
  role: supporting
  label: Readout window, physical assumptions and interpretation
  anchor: '# Where to start high-power transmon readout'
- file: .research/receipts/rcpt-e93ead3fe39c.json
  run_id: run-522b0019
  role: verification_receipt
cluster: Readout Stability
edges:
- target: C-206CCBB2
  kind: derived_from
- target: C-2283A2EE
  kind: derived_from
- target: C-2DBB565F
  kind: derived_from
- target: C-82157EC2
  kind: derived_from
- target: Q-01
  kind: supports
  note: Conditional frequency and occupation choices for static screening.
---

For a single $7.250$ GHz mode take Poisson weights $p_n=e^{-\bar n}\bar n^n/n!$ as a design assumption. Evaluate each logical state's static admixture score $A_j=\sum_{n=0}^{12}p_n\ell_{jn}+\Pr(n>12)$ with unit penalty in the tail. This diagonal average does not describe coherent evolution or predict readout errors. Use a chosen $10\%$ score, less than $1\%$ probability beyond the last inspected pull at $n=11$, and a $100$ kHz gap screen for the retained manifolds.

For unknown charge, at most one $n$ per $j$ can lie above its background $b_{jn}$ at a given charge. Thus the numerical envelope is
$$A_j\le \sum_{n=0}^{12}p_n b_{jn}+\Pr(n>12)+\max_{4\le n\le12}p_n(c_{jn}-b_{jn}).$$
Use $c_{jn}=0.55$ for resolved contacts (largest equal-weight loss $0.53849$) and $1$ if any contact at that $j,n$ is below 1 Hz. Through $\bar n=2.5$ the two envelopes stay below $8.46\%$ and $9.50\%$. At $\bar n=3$ the excited score already reaches $10.35\%$ at the $n=4$ resonance. With $|q|\le0.04$ modulo one, $\bar n\le5$ gives a conservative excited score below $7.90\%$ including the tail. At five photons the probability past $n=11$ is $0.545\%$. These are starting points for spectral screening at a specified frequency. There is no charge-independent dynamical threshold inferred here.
