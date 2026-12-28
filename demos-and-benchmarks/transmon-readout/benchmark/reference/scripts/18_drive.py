"""Resolve representative three- and four-photon avoided crossings under a coherent drive."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import os
from pathlib import Path
import sys

from common import amber, blue, checks, finish, h5py, ink, np, panel, save

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sources/method"))
from floquet_bisection import bisect_floquet_crossing_in_ng

# ASSERT_CONVENTION(frequency_unit == "GHz")
NAME = "18_drive"
F = np.r_[7., np.arange(7240,7321,5)/1000, 7.5]
MEANS = np.arange(4., 26.)
LEVELS = [14, 16, 18]
QUADRATURE = [64, 128, 256]
with h5py.File("runs/01_bands.h5") as h:
    COUPLINGS = (.1, .1/h.attrs["abs_n01"])


def channel(f):
    # Initial and final transmon levels, search bracket in Cooper pairs.
    if f == 7.:
        return 1, 6, .3, .5
    if f == 7.5:
        return 0, 5, .25, .47
    return 0, 7, .08, .30


def locate(item):
    (levels, steps), f, g, n = item
    j, k, left, right = channel(f)
    v = bisect_floquet_crossing_in_ng(left, right, j, k, n, f, g,
                                      n_levels=levels, n_steps_period=steps)
    assert v["is_genuine"] and v["min_comp_share"] > .3 and v["partner_pop_at_center"] > .2
    assert v["multiphoton_m"] == (4 if k == 7 else 3)
    return v["ng_star"], v["gap_mhz"], v["min_comp_share"], v["partner_pop_at_center"]


def main():
    tasks = product(zip(LEVELS, QUADRATURE), F, COUPLINGS, MEANS)
    with ProcessPoolExecutor(int(os.getenv("WORKERS","1"))) as pool:
        a = np.asarray(list(pool.map(locate, tasks, chunksize=3)))
    a = a.reshape(len(LEVELS), len(F), 2, len(MEANS), 4)
    q, gap = a[..., 0], a[..., 1]
    d_q, d_gap = [np.max(abs(np.diff(x, axis=0)), axis=(1,2,3)) for x in (q, gap)]
    print("charge and gap changes", d_q, d_gap, flush=True)
    assert d_q[-1] < 1.e-6 and d_gap[-1] < 1.e-4
    assert np.all(np.diff(q[-1,1:-1], axis=-1) < 0)
    assert np.all(np.diff(gap[-1], axis=-1) > 0)
    ratio = gap[-1,1:-1].max(axis=0)/gap[-1,[0,-1]].min(axis=0)
    assert ratio.max() < 1
    out = dict(time_steps=(QUADRATURE,"levels","steps"),
               initial_level=([channel(f)[0] for f in F],"frequency","level"),
               partner_level=([channel(f)[1] for f in F],"frequency","level"))
    for i,key in enumerate(("charge","transition")):
        for k, (field, unit) in enumerate((("resonant_charge","2e"),("gap","MHz"),
                                          ("logical_weight","1"),("partner_weight","1"))):
            out[key+"_"+field] = (a[-1,:,i,:,k],"frequency mean_photons",unit)
        for value, tag, unit in ((gap, "gap", "MHz"),(q,"charge","2e")):
            out[key+"_"+tag+"_drift"] = (np.max(abs(value[:,:,i]-value[-1,:,i]),axis=2),
                                        "levels frequency",unit)
    save(NAME,dict(frequency=(F,"GHz"),mean_photons=(MEANS,"photons"),levels=(LEVELS,"states")),
         out,coefficient_GHz=COUPLINGS)
    plot()
    checks(LEVELS,gap.max(axis=(1,2,3)),1e-4,max_charge_change=d_q[-1],max_gap_change_MHz=d_gap[-1],
           max_gap_ratio=ratio.max(),smallest_logical_share=a[-1,...,2].min(),
           charge_at_4=q[-1,9,0,0],charge_at_25=q[-1,9,0,-1],
           max_in_band_at_20=gap[-1,1:-1,:,16].max(),min_control_at_20=gap[-1,[0,-1],:,16].min())


def plot():
    ax=panel("The four-photon gap grows more slowly",
             r"Mean drive photon number $\bar n$",r"Minimum splitting $\delta\varepsilon/h$ (MHz)")
    with h5py.File(f"runs/{NAME}.h5") as h:
        for key,style,label in [("charge","-",r"$G_N=100$ MHz"),
                                ("transition","--",r"$G_{01}=100$ MHz")]:
            y=h["results/"+key+"_gap"][:]
            ax.plot(MEANS,y[0],style,color=amber)
            ax.plot(MEANS,y[-1],style,color=ink)
            ax.plot(MEANS,y[9],style,color=blue)
            ax.plot([],[],style,color="#506777",label=label)
    for y,lab,color in [(2.49,r"7.00 GHz   $|1\rangle\leftrightarrow|6\rangle$",amber),
                        (1.58,r"7.50 GHz   $|0\rangle\leftrightarrow|5\rangle$",ink),
                        (.69,r"7.28 GHz   $|0\rangle\leftrightarrow|7\rangle$",blue)]:
        ax.text(25.45,y,lab,color=color,fontsize=12.5,va="center")
    ax.set(xlim=(4,33),ylim=(0,2.85),xticks=[4,8,12,16,20,25])
    ax.legend(loc="upper left")
    finish(NAME,ax)


if __name__=="__main__":
    if "--plot-only" in sys.argv:
        plot()
    else:
        main()
