"""Test the charge grid against the center of a four-photon resonance at each frequency."""
from concurrent.futures import ProcessPoolExecutor
import os

from matplotlib.transforms import ScaledTranslation

from branches import COUPLINGS, build_dense_quantized_fast, eigh, ladder, onset
from common import amber, blue, checks, finish, h5py, np, panel, save
from doublet import center

# ASSERT_CONVENTION(frequency_unit == "GHz")
NAME = "10_charges"
BASES = [(12, 60), (14, 74), (16, 82), (18, 88)]


def resonance(item):
    fr, g, guess = item
    q, gap, _, bare, weight = center(fr, 10, 0, guess, g, 18, 51, .00065)
    if min(bare) < .35 or min(weight[7]) < .35:
        raise ValueError((fr, g, q, gap, bare, weight[7]))
    refined, gap2, _, _, _ = center(fr, 10, 0, q, g, 22, 62)
    hits = []
    for levels, photons in BASES:
        nt, nr, _, _ = ladder(fr, g, refined, levels, photons, 42)
        hits.append(onset(nt, nr)[0])
    # Independently verify both product labels on both members at the refined charge.
    # A level-seven marginal alone cannot identify the resonator photon number.
    h, _ = build_dense_quantized_fast(refined, fr, g, n_t=18, n_phot=88)
    energy, u = eigh(h, overwrite_a=True, driver="evd", check_finite=False)
    proj = u[[10*18, 6*18 + 7]]**2
    doublet = np.sort(np.argsort(proj.sum(axis=0))[-2:])
    overlaps = proj[:, doublet].ravel()
    discrepancy = abs(1000*np.diff(energy[doublet])[0] - gap2)
    assert overlaps.min() > .35 and discrepancy < .00001
    nearby = round(800*refined)/800
    t, _, _, _ = ladder(fr, g, nearby, 18, 88, 42)
    return refined, gap2, abs(gap-gap2), nearby, t[0,10], nt[0,10], nt[0,11], *hits, *overlaps, discrepancy


def main():
    with h5py.File("runs/05_limits.h5") as h:
        freq = h["axes/frequency"][:]
        row = {key: h["results/"+key][:] for key in
               ("charge_last_center","transition_last_center")}
    out, diffs, metrics = {}, [], {}
    # Local search seeds extrapolated from a 7.26 GHz pilot. Require both level projections.
    for label, g, offset in zip(("charge", "transition"), COUPLINGS, (.02248,.02588)):
        tasks = [(fr,g,q+offset) for fr,q in zip(freq, row[label+"_last_center"])]
        with ProcessPoolExecutor(int(os.environ.get("WORKERS","1"))) as pool:
            data = np.array(list(pool.map(resonance, tasks)))
        print(label, data, flush=True)
        for k,(field,unit) in enumerate([("center","2e"),("gap","MHz"),("gap_drift","MHz"),
                                         ("nearest_charge","2e"),("nearest_excitation","level"),
                                         ("center_excitation","level"),("following_excitation","level")]):
            out[label+"_"+field] = (data[:,k],"frequency",unit)
        out[label+"_onset"] = (data[:,7:11],"frequency levels","photons")
        for k, field in enumerate(("lower_0_10", "upper_0_10", "lower_7_6", "upper_7_6")):
            out[label+"_"+field] = (data[:,11+k],"frequency","1")
        out[label+"_gap_discrepancy"] = (data[:,15],"frequency","MHz")
        metrics[label+"_min_product_weight"] = data[:,11:15].min()
        metrics[label+"_max_gap_discrepancy_MHz"] = data[:,15].max()
        diffs.append(data[:,7:11])
        metrics[label+"_max_gap_MHz"] = data[:,1].max()
        metrics[label+"_max_gap_drift_MHz"] = data[:,2].max()
        metrics[label+"_min_center_excitation"] = data[:,5].min()
        metrics[label+"_max_grid_excitation"] = data[:,4].max()
        metrics[label+"_min_onset"] = data[:,10].min()
        metrics[label+"_max_onset"] = data[:,10].max()
    out["photon_basis"] = ([r for _,r in BASES],"levels","states")
    levels = [l for l,_ in BASES]
    save(NAME, dict(frequency=(freq,"GHz"),levels=(levels,"states")),out,step=10,partner_step=6)
    ax = panel(r"Four photons mix $|0,10\rangle$ and $|7,6\rangle$",
               r"Resonator frequency $f_r$ (GHz)",r"Mean transmon excitation $N_t$ at step 10")
    for key, color, marker, lab in [("charge",blue,"o",r"$G_N=100$ MHz"),
                                    ("transition",amber,"D",r"$G_{01}=100$ MHz")]:
        shift = -5 if key=="charge" else 5
        position = ax.transData + ScaledTranslation(shift/72, 0, ax.figure.dpi_scale_trans)
        ax.scatter(freq,out[key+"_center_excitation"][0],s=65,facecolor=color,marker=marker,transform=position,
                   label=lab+" at resonance")
        ax.scatter(freq,out[key+"_nearest_excitation"][0],s=58,edgecolor=color,facecolor="none",transform=position,
                   marker=marker,label=lab+" on nearest grid point")
    ax.axhline(2,ls=":",color="#576C7B",lw=1.4)
    ax.text(7.24,2.12,r"$B_0$ threshold",fontsize=12)
    ax.set_xticks(freq)
    ax.set_xlim(freq[0]-.005, freq[-1]+.005)
    ax.set_ylim(-.25,4.)
    ax.legend(loc="center right",frameon=True, framealpha=1,edgecolor="none")
    finish(NAME,ax)
    hits = np.vstack(diffs)
    checks(levels,hits.max(axis=0),1.e-5,largest_onset_change=abs(hits[:,-1]-hits[:,-2]).max(),**metrics)


if __name__ == "__main__":
    main()
