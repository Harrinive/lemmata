---
id: C-2DBB565F
kind: numeric
title: At 7.25 GHz the largest charge-tuned gaps require four photons
status: proposed
summary: The two series follow the strongest avoided crossings after continuous charge
  refinement. The horizontal line is a chosen spectral tolerance.
priority: core
regime: {}
artifacts:
- file: runs/gaps.png
  role: figure
  label: Largest resolved splitting on each logical branch
- file: runs/window.h5
  hdf5_path: /root_gap_MHz
  role: data
  label: Refined gaps for every rank swap
- file: runs/window.h5
  hdf5_path: /root_mean_loss
  role: data
  label: Pair-averaged bare transmon infidelity
- file: runs/window.h5
  hdf5_path: /bare_root_q
  role: data
  label: Independent candidate charge roots
- run_id: run-e7959f2b
- file: .research/receipts/rcpt-e6ea47e304ea.json
  run_id: run-e7959f2b
  role: verification_receipt
cluster: Charge-resolved operating point
edges:
- target: C-8162CF85
  kind: derived_from
- target: C-FE7C8BF4
  kind: derived_from
---

At the single design frequency $f_r=7.250$ GHz the quantized spectrum delays resonant hybridization of both logical branches to $n=4$. From there through $n=13$ the largest gaps belong to $|0,n\rangle\leftrightarrow|7,n-4\rangle$ and $|1,n\rangle\leftrightarrow|8,n-4\rangle$. The leading gap through $n=12$ is $96.80$ kHz at $q=0.1983713$ on the ground branch. The excited branch reaches $95.73$ kHz. A $100$ kHz screen thus passes through $12$ and first fails at $13$ ($116.15$ kHz). Choosing $50$ or $75$ kHz gives first failures at $9$ or $11$. These cutoffs refer to integer manifolds across the full charge period. No transfer threshold is implied.

Rank changes of maximum-overlap states were bracketed in charge, splitting close approaches even when opposite rank changes cancel. Matching $e_k-e_j=m f_r$ independently supplies 110 candidate pairs through $n=13$. Each is accounted for in the shifted spectrum. Minimum pair spacing and equal bare weights are distinct criteria. Of those contacts, 71 have splittings at least 1 Hz. Smaller splittings are treated as unresolved for individual populations. Even for $n=4$ the $5.52$ kHz excited-branch crossing at $q=0.4187004$ gives about $51.4\%$ loss of transmon level 1 at equal weights. Ignoring small gaps would conceal large static admixture.
