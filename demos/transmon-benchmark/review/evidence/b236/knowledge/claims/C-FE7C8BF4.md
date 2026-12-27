---
id: C-FE7C8BF4
kind: numeric
title: Two photons can hybridize the excited state far below critical power
status: proposed
summary: The colors in the avoided crossing show where the computational weight goes.
  The photon index labels the incoming cavity manifold.
priority: core
regime: {}
artifacts:
- file: runs/exchange.png
  role: figure
  label: Color is the bare joint-state weight
- file: runs/resonance.h5
  hdf5_path: /pair_gap_MHz
  role: data
  label: Two-photon splittings
- file: runs/resonance.h5
  hdf5_path: /triple_mean_p7p
  role: data
  label: Above-barrier admixture in the three-photon pair
- run_id: run-b19d8c13
- file: .research/receipts/rcpt-2241b08b319e.json
  run_id: run-b19d8c13
  role: verification_receipt
cluster: Multiphoton resonances
edges:
- target: C-8162CF85
  kind: derived_from
- target: C-D2ED8892
  kind: derived_from
---

At $f_r=8.70$ GHz a charge-tuned $|1,n\rangle\leftrightarrow |5,n-2\rangle$ resonance occurs already at $n=2$, with minimum splitting $0.613$ MHz around $q=0.24255$, versus $n_{\rm crit}=288.4$. The bare center is $q=0.24778$. Vacuum and photon-dependent energy shifts move the minimum to $q=0.23862$ at $n=5$ and $0.23458$ at $n=8$. At five photons the two lines split by $1.929$ MHz and each carries about half the input weight. Level 5 lies below the cosine maximum. A separate $|1,8\rangle\leftrightarrow |8,5\rangle$ crossing at $q\simeq0.10047$ has a $1.308$ MHz splitting. There the two central states average $40\%$ probability in levels $k\ge7$, above the barrier. This is susceptibility to ionization in the joint spectrum. The spectrum alone gives no escape probability.
