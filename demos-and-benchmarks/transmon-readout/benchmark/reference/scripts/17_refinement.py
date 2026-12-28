"""Track the same three-photon resonance as the drive shifts the transmon levels."""
import sys
from pathlib import Path

from common import amber, blue, checks, finish, h5py, np, panel, save

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sources/method"))
from study03_floquet_landscape import _bisect_fast_in_ng

# ASSERT_CONVENTION(frequency_unit == "GHz")
name = "17_refinement"
means = np.linspace(5, 8, 31)
levels = [14, 16, 18]
half_steps = [24, 48, 96]
q, gap = np.empty((2, len(levels), len(means)))
for i, (cut, steps) in enumerate(zip(levels, half_steps)):
    for j, mean in enumerate(means):
        pair = _bisect_fast_in_ng(.39, .43, 1, 6, mean, 7., cut, steps)
        assert pair["is_genuine"] and pair["multiphoton_m"] == 3
        q[i, j] = pair["ng_star"]
        gap[i, j] = pair["gap_mhz"]

with h5py.File("runs/11_modes.h5") as h:
    assert abs(h.attrs["reference_charge"] - q[-1, 15]) < 1e-7
    assert abs(h["results/gap_convergence"][-1] - gap[-1, 15]) < 1e-5
assert np.all(np.diff(q, axis=1) > 0) and gap[-1, 10] < .5 < gap[-1, 15]
assert np.max(abs(q[-2]-q[-1])) < 1e-7
save(name, dict(mean_photons=(means, "photons"), levels=(levels, "states")),
     dict(resonant_charge=(q, "levels mean_photons", "2e"),
          minimum_splitting=(gap, "levels mean_photons", "MHz"),
          steps_per_half_period=(half_steps, "levels", "steps")),
     drive_GHz=7., charge_GHz=.1, initial_level=1, partner=6, search_interval=[.39,.43])

ax = panel("The resonant charge moves with drive strength",
           r"Mean drive photon number $\bar n$", r"Resonant offset charge $n_g^*$ (Cooper pairs)")
ax.plot(means, q[-1], color=blue)
for j, label, dx, dy in [(15,"Close-up", -8, 44), (20,"Integer scan", 22, -40)]:
    point = means[j], q[-1, j]
    ax.scatter(*point, color=amber, edgecolor="white", s=94, zorder=3)
    ax.annotate(label + "\n" + rf"$n_g^*={point[1]:.6f}$", point, xytext=(dx,dy),
                textcoords="offset points", ha="right" if dx < 0 else "left",
                arrowprops=dict(arrowstyle="-", color=amber, shrinkB=6), color=amber)
ax.ticklabel_format(useOffset=False, axis="y")
ax.set_xticks(np.arange(5, 8.1, .5))
finish(name, ax)
checks(levels, gap[:, 20], 1.e-5, charge_shift=np.max(abs(q[-1]-q[-2])),
       gap_shift_MHz=np.max(abs(gap[-1]-gap[-2])), closeup_charge=q[-1,15],
       scan_charge=q[-1,20], closeup_gap_MHz=gap[-1,15], scan_gap_MHz=gap[-1,20])
