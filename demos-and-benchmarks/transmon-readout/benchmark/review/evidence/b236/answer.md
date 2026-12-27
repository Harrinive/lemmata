**The textbook critical photon number is not a reliable readout-power limit for this transmon.** Charge-sensitive multiphoton resonances can cause strong hybridization far below \(n_{\rm crit}\).

## What actually limits the drive

The full cosine Hamiltonian gives \(f_{01}=5.30374\) GHz and anharmonicity \(-321.8\) MHz. Its charge dispersion changes dramatically with excitation.

| Transmon level | Energy variation over offset charge |
|---|---:|
| 1 | 11.1 kHz |
| 5 | 490 MHz |
| 6 | 1.688 GHz |
| 7 | 3.227 GHz |

The upper levels approach and cross the Josephson potential barrier. Increasing readout power shifts them into multiphoton resonance with the computational states. A Duffing approximation misses this charge dependence.

For example, at a resonator frequency of **8.70 GHz**, \(n_{\rm crit}\approx288\), yet a two-photon transition already produces a 0.613 MHz avoided crossing at \(n=2\). By \(n=8\), another resonance produces substantial above-barrier admixture.

![Multiphoton avoided crossings](runs/growth.png)

## Recommended operating window

The resonator frequency was unspecified. I selected **7.250 GHz** as a candidate operating point between lower-order resonance bands and checked its full quantized spectrum across the offset-charge period.

| Operating condition | Suggested starting range |
|---|---:|
| Unknown or drifting offset charge | \(\bar n\le 2.5\) |
| Offset within 0.04 Cooper pairs of an integer | \(\bar n\le 5\) |
| Weak mixing required for every individual photon manifold at every charge | \(n\le3\) |

The full dispersive pull remains approximately \(-1.9\) MHz, making this frequency attractive for readout.

These recommendations use a conservative 10% photon-weighted static admixture criterion, Poisson photon statistics and a 100 kHz avoided-crossing comparison scale.

![Charge-dependent operating estimates](runs/budget.png)

Even here, four-photon resonances remain. At fixed \(n_g=0.20\), the classical driven spectrum encounters one near \(\bar n=9.94\), compared with \(n_{\rm crit}=94.7\). Changing the charge to \(0.18\) moves it to \(\bar n=21.67\).

## Practical conclusion

I would start near **7.250 GHz and \(\bar n=2.5\)** if charge is uncontrolled. Increasing toward five photons is supported under the stated charge restriction.

These are conservative spectral operating estimates. Static admixture does not establish transition probabilities, measurement fidelity or a maximum achievable readout speed. Pulse ramps, cavity dissipation \(\kappa\), and Lindblad evolution remain explicitly outside this analysis.

[Full research note, numerical assumptions and additional figures](runs/readout.md)
