---
id: C-206CCBB2
kind: numeric
title: Intermediate-level dressing limits the usable charge interval
status: proposed
summary: Loss of the bare computational state includes exchange between the two qubit
  levels and dressing by level 2 even when higher populations are small.
regime: {}
artifacts:
- file: runs/budget.h5
  hdf5_path: /low
  role: data
  label: Independently refined low-occupation extrema
- file: runs/budget.h5
  hdf5_path: /quiet
  role: data
  label: Restricted-charge extrema
- file: runs/budget.h5
  hdf5_path: /zero_population
  role: data
  label: Level populations at the integer charge point
- file: runs/stability.h5
  hdf5_path: /mesh_check
  role: data
  label: Staggered charge and resonance checks
- run_id: run-522b0019
- file: .research/receipts/rcpt-e93ead3fe39c.json
  run_id: run-522b0019
  role: verification_receipt
cluster: Charge-resolved operating point
edges:
- target: C-2283A2EE
  kind: derived_from
- target: C-2DBB565F
  kind: derived_from
---

At $7.250$ GHz and arbitrary offset charge, the joint states through $n=3$ have maximum transmon infidelities of $0.808\%$ and $2.187\%$ for $j=0,1$. The nearest other line is at least $319$ MHz away. The $n=4$ charge resonances break this uniform low-mixing property. In the restricted range $|q|\le0.04$ modulo one, through $n=12$, the respective maxima are $3.146\%$ and $7.697\%$. At $q=0,n=12$ the excited branch carries $3.352\%$ in level 0, $4.286\%$ in level 2 and $0.0591\%$ in levels $k\ge3$. The ground branch has $3.107\%$ in level 1, $0.0384\%$ in level 2 and $0.000835\%$ in higher levels. The pull for $n=0$ through $11$ lies between $-1.936$ and $-1.903$ MHz in this restricted range. The charge range is a chosen sufficient condition. It requires knowledge of the actual offset including jumps.
