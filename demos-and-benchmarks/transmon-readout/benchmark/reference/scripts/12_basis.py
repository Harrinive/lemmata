"""Retest both computational branches at every sampled charge with larger bases."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import os

from branches import COUPLINGS, ladder, onset
from common import amber, blue, checks, finish, h5py, np, panel, save

# ASSERT_CONVENTION(frequency_unit == "GHz")
NAME = "12_basis"


def retest(args):
    fr, g, q = args
    t, r, _, _ = ladder(fr, g, q, 18, 88)
    x = onset(t, r)
    return np.where(np.isfinite(x), x, -1.)


def main():
    with h5py.File("runs/09_survey.h5") as h:
        f, q, budgets = [h["axes/"+key][:] for key in ("frequency","offset_charge","occupation")]
        old = {key: h["results/"+key][:] for key in h["results"]}
    out, metrics = {}, {}
    with ProcessPoolExecutor(int(os.environ.get("WORKERS","1"))) as pool:
        for mode, g in zip(("charge","transition"), COUPLINGS):
            hits = []
            for fr in f:
                hits.append(list(pool.map(retest,product([fr],[g],q),chunksize=2)))
                print(mode,fr,flush=True)
            new = np.array(hits)
            for j, branch in enumerate(("ground","excited")):
                key = mode+"_"+branch+"_onset"
                out[key] = (new[:,:,j],"frequency offset_charge","photons")
            first = np.where(new < 0, np.inf, new).min(axis=2)
            rates = (first[:,:,None] <= budgets).mean(axis=1)
            out[mode+"_fraction"] = (rates,"frequency occupation","1")
            metrics[mode+"_max_change"] = np.max(abs(rates-old[mode+"_fraction"]))
            for budget in (10,20,30,40):
                metrics[f"{mode}_max_at_{budget}"] = rates[1:,budget].max()
    qstar = q[np.argmin(old["charge_excited_onset"][3]+100*(old["charge_excited_onset"][3]<0))]
    levels = [14,16,18,20]
    photons = [74,82,88,94]
    trials = [ladder(f[3],COUPLINGS[0],qstar,l,r) for l,r in zip(levels,photons)]
    early = np.array([onset(t,r)[1] for t,r,_,_ in trials])
    assert f[3]==7.26 and abs(early[-1]-early[0]) < .001
    out["early_onset"] = (early,"levels","photons")
    out["photon_basis"] = (photons,"levels","states")
    out["early_excitation"] = (trials[-1][0][1],"addition_step","level")
    out["early_occupation"] = (trials[-1][1][1],"addition_step","photons")
    save(NAME, dict(frequency=(f,"GHz"),offset_charge=(q,"2e"),occupation=(budgets,"photons"),
                    levels=(levels,"states"),addition_step=(range(57),"additions")),out,
         early_charge=qstar,early_frequency_GHz=f[3],levels=18,photon_basis=88,no_hit=-1)
    ax = panel("A rare resonance on the excited branch at 7.26 GHz",
               r"Mean resonator occupation $N_r$", r"Mean transmon excitation $N_t$")
    ax.plot(trials[-1][1][1,:19],trials[-1][0][1,:19],"o-",color=blue,label=r"$B_1$")
    ax.axhline(3,color=amber,ls="--",label="Excited branch threshold")
    ax.legend()
    finish(NAME,ax)
    checks(levels,early,.00001,early_charge=qstar,early_threshold=early[-1],**metrics)


if __name__ == "__main__":
    main()
