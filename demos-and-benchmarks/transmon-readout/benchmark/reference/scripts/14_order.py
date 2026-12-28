"""Check which features survive a change in photon-addition assignment order."""
from concurrent.futures import ProcessPoolExecutor
import os

from branches import COUPLINGS, build_dense_quantized_fast, eigh, ladder
from common import amber, blue, checks, finish, h5py, np, panel, save

# ASSERT_CONVENTION(frequency_unit == "GHz")
NAME = "14_order"
BASES = [(14, 74), (16, 82), (18, 88)]
STEPS = 42


def priority(fr, g, q, levels, photons, j):
    """Build the selected branch before assigning any competing branch."""
    h, _ = build_dense_quantized_fast(q, fr, g, n_t=levels, n_phot=photons)
    _, u = eigh(h, overwrite_a=True, driver="evd", check_finite=False)
    raised = np.sqrt(np.arange(1, photons))[:, None]
    taken = np.zeros(len(u), bool)
    i = np.argmax(u[j]**2)
    nt, nr = [], []
    for _ in range(STEPS + 1):
        taken[i] = True
        v = u[:, i].reshape(photons, levels)
        nt.append((v**2).sum(axis=0) @ np.arange(levels))
        nr.append((v**2).sum(axis=1) @ np.arange(photons))
        scores = (u[levels:].T @ (raised * v[:-1]).ravel())**2
        i = np.argmax(np.where(taken, -1., scores))
    return np.array(nt), np.array(nr)


def compare(case):
    f, g, q, j, k = case
    t, r, _, _ = ladder(f, g, q, 18, 88, STEPS)
    a, b = priority(f, g, q, 18, 88, j)
    assert t[j, k] >= 2+j and a[k] >= 2+j
    return t[j], r[j], a, b


def main():
    with h5py.File("runs/04_crossing.h5") as h:
        q = h.attrs["reference_charge"]
    cases = [(7.25, COUPLINGS[0], q, 0, 21), (7.26, COUPLINGS[0], .4225, 1, 7)]
    with h5py.File("runs/10_charges.h5") as h:
        for key, g in zip(("charge", "transition"), COUPLINGS):
            cases += [(f, g, x, 0, 10) for f, x in zip(h["axes/frequency"], h["results/"+key+"_center"])]
    with ProcessPoolExecutor(int(os.environ.get("WORKERS", "1"))) as pool:
        t, r, a, b = np.array(list(pool.map(compare, cases))).transpose(1, 0, 2)
    rows = np.arange(len(cases))
    steps = np.array([c[-1] for c in cases])
    threshold = np.array([2+c[-2] for c in cases])[:, None]
    out = {}
    for label, x, y in (("parallel", t, r), ("priority", a, b)):
        hit = x >= threshold
        first = np.argmax(hit, axis=1)
        out[label+"_excitation"] = (x, "case step", "level")
        out[label+"_occupation"] = (y, "case step", "photons")
        out[label+"_first_step"] = (first, "case", "additions")
        out[label+"_first_occupation"] = (y[rows, first], "case", "photons")
        out[label+"_minimum"] = (np.min(np.where(hit, y, np.inf), axis=1), "case", "photons")
    for val, field, unit in zip(zip(*cases), ("frequency", "coupling", "charge", "seed", "crossing_step"),
                               ("GHz", "GHz", "2e", "level", "additions")):
        out[field] = (val, "case", unit)
    after = [priority(7.25, COUPLINGS[0], q, l, p, 0)[0][22] for l, p in BASES]
    out["priority_after"] = (after, "levels", "level")
    out["photon_basis"] = ([p for l,p in BASES], "levels", "states")
    levels = [l for l,p in BASES]
    save(NAME, dict(case=(rows, "index"), step=(range(STEPS+1), "additions"),
                    levels=(levels, "states")), out)
    ax = panel("Branch assignment changes the path after resonance",
               r"Photon addition step on $B_0$", r"Mean transmon excitation $N_t$")
    ax.plot(range(16,28), t[0,16:28], "o-", color=blue, ms=8)
    ax.plot(range(16,28), a[0,16:28], "s--", color=amber, ms=6)
    ax.text(22.45, 6.2, "Parallel branches", color=blue, weight="bold")
    ax.text(22.45, .5, r"$B_0$ assigned first", color=amber, weight="bold")
    ax.annotate("Both find strong mixing", (21,t[0,21]), (16.1,4.1),
                arrowprops=dict(arrowstyle="->", color="#576C7B"))
    ax.set(ylim=(-.45,7.4), xticks=range(16,28))
    finish(NAME, ax)
    checks(levels, after, .00001, parallel_after=t[0,22], priority_after=a[0,22],
           parallel_min=out["parallel_minimum"][0][0], priority_min=out["priority_minimum"][0][0],
           common_hits=len(cases), center_minimum=np.minimum(a,t)[rows,steps].min(),
           low_priority_min=out["priority_minimum"][0][2:].min(),
           high_priority_min=out["priority_minimum"][0][2:].max())


if __name__ == "__main__":
    main()
