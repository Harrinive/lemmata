---
id: C-C3F94CB6
kind: numeric
title: A classical field captures gap growth but shifts the resonance
status: proposed
summary: The two-photon gap compares the photon matrix elements in a classical field
  and a quantized resonator.
regime: {}
artifacts:
- file: runs/growth.png
  role: figure
  label: Gap growth with occupation
- file: runs/resonance.h5
  hdf5_path: /weak_gap_MHz
  role: data
  label: Two-photon splitting under reduced coupling
- file: runs/resonance.h5
  hdf5_path: /classical_qmin
  role: data
  label: Location of the minimum in the Fourier spectrum
- run_id: run-b19d8c13
- file: .research/receipts/rcpt-2241b08b319e.json
  run_id: run-b19d8c13
  role: verification_receipt
cluster: Multiphoton resonances
edges:
- target: C-8162CF85
  kind: derived_from
---

At the bare $1\to5$ resonance the two-step absorption amplitude is a sum over intermediate transmon levels $l$. With $e_j=E_j/h$ the leading splitting coefficient is
$$B=2G^2\left|\sum_l\frac{X_{1l}X_{l5}}{e_1+f_r-e_l}\right|=0.43616\ {\rm MHz}.$$
A classical drive $2G\sqrt{\bar n} X\cos(2\pi f_rt)$ gives Fourier block couplings $G\sqrt{\bar n}X$ and splitting $B\bar n$. In a quantized cavity the leading splitting is $B\sqrt{n(n-1)}$. Both coefficients follow independently by reducing $G$ in their respective spectra. At physical coupling and $f_r=8.70$ GHz the classical Fourier eigenproblem gives $2.166$ MHz near $q=0.24129$ for $\bar n=5$. The joint eigenproblem gives $1.929$ MHz near $0.23862$ for $n=5$. These centers differ by more than the characteristic charge width of the latter resonance, $\Delta_{\min}/(h|\partial_q\delta|)\simeq0.0013$ for diabatic detuning $\delta$ in GHz. Charge must be rescanned in the joint spectrum.
