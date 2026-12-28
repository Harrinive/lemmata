"""Compare photon-addition branches at fixed charge with the charge scan in study 4."""
from branches import COUPLINGS, ladder, onset
from common import amber, blue, checks, finish, h5py, np, panel, save

# ASSERT_CONVENTION(frequency_unit == "GHz")
name = "08_exchange"
with h5py.File("runs/04_crossing.h5") as h:
    q = h.attrs["reference_charge"]

levels = [12, 14, 16, 18]
photons = [60, 74, 82, 88]
cases = [ladder(7.25, COUPLINGS[0], q, l, r, 42) for l, r in zip(levels, photons)]
nt, nr, energy, strength = cases[-1]
thresholds = np.array([onset(t, r)[0] for t, r, _, _ in cases])
side_nt, side_nr, _, _ = ladder(7.25, COUPLINGS[0], .1775, 18, 88, 42)
assert np.all(nt[0, 20:23] < [1, 4, 8]) and nt[0, 22] > 6
assert nt[7, 16] > 6 and nt[7, 18] < 1
assert np.isinf(onset(side_nt, side_nr)).all()
assert np.flatnonzero(nt[0] >= 2)[0] == 21
assert np.argmin(np.where(nt[0] >= 2, nr[0], np.inf)) == 22

axes = dict(seed=(range(len(nt)), "level"), step=(range(nt.shape[1]), "additions"),
            levels=(levels, "states"))
save(name, axes, dict(
    transmon_excitation=(nt, "seed step", "level"),
    resonator_occupation=(nr, "seed step", "photons"),
    energy=(energy, "seed step", "GHz"),
    addition_strength=(strength, "seed step", "1"),
    nearby_excitation=(side_nt, "seed step", "level"),
    nearby_occupation=(side_nr, "seed step", "photons"),
    onset_vs_basis=(thresholds, "levels", "photons"),
    photon_basis=(photons, "levels", "states"),
    center_excitation=([t[0, 21] for t, _, _, _ in cases], "levels", "level")),
    frequency_GHz=7.25, offset_charge=q, comparison_charge=.1775, charge_GHz=COUPLINGS[0])

ax = panel("Two branches exchange their transmon character",
           r"Mean resonator occupation $N_r$", r"Mean transmon excitation $N_t$")
for j, color, marker in [(0, blue, "o"), (7, amber, "s")]:
    x, y = nr[j], nt[j]
    ax.plot(x, y, marker=marker, color=color, ms=6, label=rf"$B_{j}$", zorder=3)
    for k in ([16, 21, 24] if j == 0 else [13, 17, 20]):
        dx, dy = x[k+1]-x[k], y[k+1]-y[k]
        ax.annotate("", (x[k]+.81*dx, y[k]+.81*dy), (x[k]+.37*dx, y[k]+.37*dy),
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=2, mutation_scale=17), zorder=4)
for x, y, text, color in [(13.2,.58,r"$B_0$: ground state",blue),
                          (13.2,6.16,r"$B_7$: level seven",amber),
                          (22.3,6.10,r"$B_0$: level seven",blue),
                          (22.3,.64,r"$B_7$: ground state",amber)]:
    ax.text(x, y, text, color=color, weight="bold", fontsize=12)
ax.annotate("Strong mixing", (19.02,3.43), (14.2,3.43), va="center",
            arrowprops=dict(arrowstyle="->", color="#576C7B"))
ax.set(xlim=(12.8,27), ylim=(-.32,7.35))
finish(name, ax)
checks(levels, thresholds, 1.e-5, charge=q, threshold=thresholds[-1],
       first_step_occupation=nr[0,21], first_step_excitation=nt[0,21],
       after_excitation=nt[0,22], partner_after=nt[7,18], strength_after=strength[0,22],
       nearby_max=side_nt[0].max(), center_excitation_drift=abs(nt[0,21]-cases[-2][0][0,21]))
