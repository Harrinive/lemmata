"""Count sampled offset charges with a branch excitation by a specified occupation."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import os

from branches import COUPLINGS, ladder, onset
from common import amber, blue, checks, finish, np, panel, save

# ASSERT_CONVENTION(frequency_unit == "GHz")
FREQUENCIES = np.r_[7., np.arange(7240, 7321, 10)/1000]
CHARGES = np.linspace(0, .5, 401)
BUDGETS = np.arange(41)
MESH = np.array([51, 101, 201, 401])
LABELS = ("charge", "transition")
NAME = "09_survey"


def sample(args):
    fr, g, q = args
    nt, nr, energy, strength = ladder(fr, g, q)
    # A negative value denotes absence of a hit on the tracked ladder.
    freq = np.diff(energy[:2], axis=1)
    return (*onset_or_missing(nt, nr, 0), 1000*(freq[1, 10]-freq[0, 10]),
            np.min(strength[:2]), *onset_or_missing(nt, nr, .5),
            *onset_or_missing(nt, nr, -.5))


def onset_or_missing(nt, nr, shift):
    hits = onset(nt-shift, nr)
    return np.where(np.isfinite(hits), hits, -1.)


def fraction(hits, n):
    # Each charge counts once, even when both branches cross.
    first = np.where(hits < 0, np.inf, hits).min(axis=-1)
    stride = (len(CHARGES)-1)//(n-1)
    return (first[:, ::stride, None] <= BUDGETS).mean(axis=1)


def main():
    axes = dict(frequency=(FREQUENCIES, "GHz"), offset_charge=(CHARGES, "2e"),
                occupation=(BUDGETS, "photons"), charge_samples=(MESH, "points"))
    out, metrics = {}, {}
    curves = []
    with ProcessPoolExecutor(int(os.environ.get('WORKERS','1'))) as pool:
        for label, g in zip(LABELS, COUPLINGS):
            values = []
            for fr in FREQUENCIES:
                rows = list(pool.map(sample, product([fr], [g], CHARGES), chunksize=3))
                values.append(rows)
                print(label, fr, "GHz", flush=True)
            data = np.asarray(values)
            for k, (key, unit) in enumerate([("ground_onset", "photons"),
                                            ("excited_onset", "photons"),
                                            ("frequency_difference_at_10", "MHz"),
                                            ("weakest_addition", "1"),
                                            ("higher_ground_onset", "photons"),
                                            ("higher_excited_onset", "photons"),
                                            ("lower_ground_onset", "photons"),
                                            ("lower_excited_onset", "photons")]):
                out[label + "_" + key] = (data[:, :, k], "frequency offset_charge", unit)
            rates = np.stack([fraction(data[:, :, :2], n) for n in MESH])
            curves.append(rates)
            for key, v in [("fraction", rates[-1]),
                           ("higher_threshold_fraction", fraction(data[:, :, 4:6], MESH[-1])),
                           ("lower_threshold_fraction", fraction(data[:, :, 6:8], MESH[-1]))]:
                out[label+"_"+key] = (v, "frequency occupation", "1")
            for budget in (10, 20, 30, 40):
                out[f"{label}_mesh_at_{budget}"] = (rates[:, :, budget], "charge_samples frequency", "1")
            metrics[label+"_in_band_mesh_change"] = abs(rates[-1,1:] - rates[-2,1:]).max()
            for b in (10, 20, 30, 40):
                metrics[f"{label}_max_fraction_at_{b}"] = rates[-1, 1:, b].max()
                metrics[f"{label}_limiter_GHz_at_{b}"] = FREQUENCIES[1+rates[-1, 1:, b].argmax()]
            print(label, rates[-1, :, ::5], flush=True)
    curves = np.stack(curves)
    delta = np.max(abs(np.diff(curves, axis=1)), axis=(0, 2, 3))
    print("maximum change per mesh refinement", delta, flush=True)
    assert delta[-1] < .015
    save(NAME, axes, out, levels=14, photon_basis=74, additions=56, no_hit=-1,
         coefficient_GHz=COUPLINGS, branch_thresholds=[2.,3.], sensitivity_step=.5)
    plot(curves[:, -1])
    checks(MESH, curves[:, :, 1:, 30].max(axis=(0,2)), .015,
           final_mesh_max_change=delta[-1], previous_mesh_max_change=delta[-2], **metrics)


def plot(rates):
    ax = panel("Largest fraction across nine resonator frequencies",
               r"Mean resonator occupation $N_r$", "Charges reaching either threshold (%)")
    for r, color, symbol in zip(rates, (blue, amber), (r"G_N", r"G_{01}")):
        ax.step(BUDGETS, 100*r[1:].max(axis=0), where="post",
                label=rf"${symbol}=100$ MHz", color=color)
    ax.set(xlim=(0,40), ylim=(0,None))
    ax.legend(loc="upper left")
    finish(NAME, ax)


if __name__ == "__main__":
    main()
