---
id: C-CB0B671D
kind: numeric
title: Offset charge lifts a parity selection rule for four photons
status: proposed
summary: The parity of the charge operator explains why sampling only the two symmetry
  charges can miss the leading resonances.
regime: {}
artifacts:
- file: runs/parity.h5
  hdf5_path: /parity
  role: data
  label: Charge reflection on the lowest nine levels
- file: runs/parity.h5
  hdf5_path: /scaled_splitting_MHz
  role: data
  label: Reduced-coupling four-photon splittings
- file: runs/parity.h5
  hdf5_path: /fourth_order_MHz
  role: data
  label: Fourth-order virtual-transition sum
- run_id: run-a3af9f7c
- file: .research/receipts/rcpt-6a6e424d7ffb.json
  run_id: run-a3af9f7c
  role: verification_receipt
cluster: Multiphoton resonances
edges:
- target: C-2DBB565F
  kind: supports
  note: Parity test for the leading four-photon channels.
- target: C-8162CF85
  kind: derived_from
---

At $q=0$ and $1/2$ the transformation $N\mapsto 2q-N$ leaves the isolated transmon invariant and reverses $X$. Joint reflection and photon parity are conserved, so a transition with $m$ absorbed photons requires $p_k p_j=(-1)^m$, where $p_j$ is transmon reflection parity. For both symmetry charges the first nine levels alternate in parity. Thus $0\to7$ and $1\to8$ are forbidden for four photons at these endpoints. Generic offset charge removes that protection and also changes the detuning.

At a bare four-photon degeneracy, write $D_{ls}=e_j+s f_r-e_l$ in GHz. For $n=4$ the leading splitting in cyclic frequency is
$$2G^4\sqrt{4!}\left|\sum_{a,b,c}\frac{X_{ja}X_{ab}X_{bc}X_{ck}}{D_{a1}D_{b2}D_{c3}}\right|.$$
At $7.25$ GHz the two leading values are $4.398$ and $6.138$ kHz, respectively. Scaling the coupling down makes the exact splitting divided by the fourth power of the scale factor approach these two values. Virtual transitions beyond lowest order matter more on the excited branch.
