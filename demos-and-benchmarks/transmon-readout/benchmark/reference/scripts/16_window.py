"""Compare resonator frequencies by the fraction of offset charge with large excitation."""
import sys
from pathlib import Path

from scipy.stats import beta

from common import blue, checks, finish, h5py, ink, np, panel, save
from window_samples import BASES, COUPLINGS, F, FIELDS, INTERIOR, LABELS, SEED, STEPS, collect

# ASSERT_CONVENTION(frequency_unit == "GHz")
NAME = "16_window"
FR = np.sort(np.r_[F, INTERIOR])
BAND = (FR >= 7.24) & (FR <= 7.32)
SIZES = [512, 1024, 2048, 4096]


def load_samples(levels, cached):
    """Join the original frequency survey and independent midpoint calculations."""
    photons, size = BASES[levels]
    q = np.random.default_rng(SEED).uniform(0, .5, size)
    rows = {}
    for grid, prefix in [(F, "sample"), (INTERIOR, "midpoint")]:
        if not cached:
            collect(levels, interior=grid is INTERIOR)
        with h5py.File(f"runs/{prefix}_{levels}.h5") as h:
            assert np.array_equal(h["frequency"][:], grid) and np.array_equal(h["q"][:], q)
            assert h.attrs["steps"] == STEPS and h.attrs["photons"] == photons
            assert tuple(h.attrs["fields"]) == FIELDS
            for i, f in enumerate(grid):
                rows[f] = [h[f"{key}/{i}"][:] for key in LABELS]
    result = np.stack([rows[f] for f in FR], axis=1)
    assert np.isfinite(result).all() and result.shape == (2, len(FR), size, len(FIELDS))
    return q, result


def intervals(hits):
    """Exact binomial limits with simultaneous coverage across the sampled settings."""
    k = hits.sum(axis=-1)
    n = hits.shape[-1]
    tail = .025/k.size
    low = np.where(k == 0, 0., beta.ppf(tail, k, n-k+1))
    high = np.where(k == n, 1., beta.ppf(1-tail, k+1, n-k))
    return low, high


def store_trials(h, data):
    """Keep the per-charge records in sorted charge order with compressed repeated values."""
    for levels, (q, samples) in data.items():
        order = np.argsort(q)
        for device, values in zip(LABELS, samples):
            for i, field in enumerate(FIELDS):
                name = f"results/{device}_{field}_{levels}"
                d = h.create_dataset(name, data=values[:, order, i], compression="gzip", shuffle=True)
                d.attrs["units"] = ("photons" if field == "onset" else
                                    "MHz" if field == "separation" else "additions")
                axes = ["/axes/frequency", f"/axes/charge_{levels}"]
                d.attrs["axis_datasets"] = axes
                for j, ref in enumerate(axes):
                    d.dims[j].label = ref.split("/")[-1]
                    d.dims[j].attach_scale(h[ref])


def main(cached):
    data = {levels: load_samples(levels, cached) for levels in BASES}
    q, samples = data[14]
    first = samples[..., :2].min(axis=-1)
    hit = first <= STEPS
    limits = intervals(hit)
    steps = np.arange(STEPS+1)
    axes = dict(frequency=(FR, "GHz"), additions=(steps, "steps"),
                samples=(SIZES, "draws"), levels=(list(BASES), "states"))
    for levels, (x, _) in data.items():
        axes[f"charge_{levels}"] = (np.sort(x), "2e")
        assert np.array_equal(x, q[:len(x)])
    out, metrics = {}, {}
    prefix = np.stack([hit[:, :, :n].mean(axis=2) for n in SIZES])
    # Paired comparisons use precisely the same charges at each truncation.
    paired = np.stack([z[:, :, :512, :2].min(axis=-1) <= STEPS for _, z in data.values()])
    switches = np.mean(paired[1:] != paired[:-1], axis=-1)
    for i, key in enumerate(LABELS):
        prob = hit[i].mean(axis=1)
        values = {
            "fraction": prob,
            "lower_bound": limits[0][i],
            "upper_bound": limits[1][i],
            "low_threshold": (samples[i, :, :, 2] <= STEPS).mean(axis=1),
            "high_threshold": (samples[i, :, :, 3] <= STEPS).mean(axis=1),
            "by_occupation_20": (samples[i, :, :, 4] <= 20).mean(axis=1),
            "weight_zero": np.average(hit[i], axis=1, weights=1+np.cos(2*np.pi*q)),
            "weight_half": np.average(hit[i], axis=1, weights=1-np.cos(2*np.pi*q)),
            "median_separation": np.median(samples[i, :, :, 5], axis=1),
        }
        for label, values_f in values.items():
            unit = "MHz" if label == "median_separation" else "1"
            out[f"{key}_{label}"] = (values_f, "frequency", unit)
        cumulative = (first[i, :, :, None] <= steps).mean(axis=1)
        out[key+"_cumulative"] = (cumulative, "frequency additions", "1")
        out[key+"_nested"] = (prefix[:,i], "samples frequency", "1")
        out[key+"_matched"] = (paired[:,i].mean(axis=-1), "levels frequency", "1")
        metrics[key+"_band_min"] = prob[BAND].min()
        metrics[key+"_band_max"] = prob[BAND].max()
        metrics[key+"_upper_max"] = limits[1][i,BAND].max()
        metrics[key+"_control_7"] = prob[0]
        metrics[key+"_control_7p5"] = prob[FR==7.5].item()
        metrics[key+"_weighted_max"] = max(values[k][BAND].max() for k in ("weight_zero","weight_half"))
        metrics[key+"_basis_14_16"] = switches[0,i].max()
        metrics[key+"_basis_16_18"] = switches[1,i].max()
    # Bound finite-sample resolution explicitly. A mesh delta alone cannot exclude rare events.
    span = np.array([np.max(np.subtract(*intervals(hit[:, :, :n])[::-1])[:, BAND])
                     for n in SIZES])
    out["interval_width"] = (span, "samples", "1")
    change = np.max(abs(np.diff(prefix[:, :, BAND], axis=0)), axis=(1,2))
    for n, delta in zip(SIZES[1:], change):
        metrics[f"max_band_change_{n}"] = delta
    metrics["max_band_uncertainty_span"] = span[-1]
    assert BAND.sum() == 17 and np.all(np.diff(FR) > 0)
    assert np.all(span[1:] < span[:-1])
    for i, key in enumerate(LABELS):
        for control in [7.,7.50]:
            # Require the upper endpoint for every candidate to lie below the control.
            assert limits[1][i, BAND].max() < limits[0][i, FR == control].item()
        metrics[key+"_matched_change_1024"] = np.mean(
            (data[16][1][i, :, :, :2].min(axis=2) <= STEPS) != hit[i, :, :1024],
            axis=1).max()
        metrics[key+"_band_union"] = hit[i, BAND].any(axis=0).mean()
    assert change[-1] < .003 and span[-1] < .01
    save(NAME, axes, out, seed=SEED, steps=STEPS, absent=STEPS+1, coupling_GHz=COUPLINGS,
         photons=[b[0] for b in BASES.values()], thresholds=[2.,3.], simultaneous_coverage=.95)
    with h5py.File(f"runs/{NAME}.h5", "a") as h:
        store_trials(h, data)
    plot()
    checks(SIZES, span, .005, **metrics)


def plot():
    with h5py.File(Path("runs") / (NAME+".h5")) as h:
        f = h["axes/frequency"][:]
        lo, p, hi = [100*np.maximum(*[h[f"results/{k}_{field}"][:] for k in LABELS])
                     for field in ("lower_bound","fraction","upper_bound")]
    ax = panel("High excitation within 25 photon additions",
               r"Resonator frequency $f_r$ (GHz)", "Fraction of charge range above threshold (%)")
    ax.axvspan(7.24, 7.32, color="#e4f2fc", zorder=0)
    for mask, color in [(~BAND, ink), (BAND, blue)]:
        ax.vlines(f[mask], lo[mask], hi[mask], color=color, lw=1.1, alpha=.68)
        ax.scatter(f[mask], p[mask], s=25, color=color, zorder=3)
    ax.text(7.28, 2.24, "7.24–7.32 GHz", color=blue, weight="bold", ha="center")
    ax.annotate("", xy=(7.28,1.12), xytext=(7.28,2.16),
                arrowprops=dict(arrowstyle="->",color=blue))
    ax.set(xlim=(6.97,7.63), ylim=(0, max(hi)*1.09), xticks=np.arange(7.,7.61,.1))
    finish(NAME, ax)


if __name__ == "__main__":
    if "--plot-only" in sys.argv:
        plot()
    else:
        main("--from-cache" in sys.argv)
