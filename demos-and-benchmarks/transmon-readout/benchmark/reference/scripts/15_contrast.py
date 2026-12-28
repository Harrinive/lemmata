"""Compare the two state-conditioned resonator frequencies at step ten."""
from common import amber, blue, checks, finish, h5py, np, panel, save

# ASSERT_CONVENTION(frequency_unit == "GHz")
name = "15_contrast"
meshes = [51, 101, 201, 401]
results, metrics, values = {}, {}, []
with h5py.File("runs/09_survey.h5") as h:
    f = h["axes/frequency"][1:]
    charges = h["axes/offset_charge"][:]
    assert np.allclose(charges, np.linspace(0, .5, 401))
    for key in ("charge", "transition"):
        contrast = h["results/" + key + "_frequency_difference_at_10"][1:]
        data = np.array([np.median(contrast[:, ::400//(n-1)], axis=1) for n in meshes])
        results[key+"_median"] = (data, "charge_samples frequency", "MHz")
        values.append(data)
        metrics[key+"_at_7p26_MHz"] = data[-1, 2]
        metrics[key+"_min_MHz"] = data[-1].min()
        metrics[key+"_max_MHz"] = data[-1].max()
        metrics[key+"_last_mesh_change_MHz"] = np.max(abs(data[-1] - data[-2]))
        assert metrics[key+"_last_mesh_change_MHz"] < 1e-4
save(name, dict(frequency=(f,"GHz"), charge_samples=(meshes,"points")), results,
     initial_step=10, final_step=11, levels=14, photon_basis=74)

ax = panel("Resonator frequency separation after ten additions",
           r"Resonator frequency $f_r$ (GHz)", r"Median separation $\widetilde{\chi}_1$ (MHz)")
for data, color, marker, label in zip(values, (blue, amber), ("o","D"), ("G_N", "G_{01}")):
    ax.plot(f, data[-1], marker, color=color, ms=8)
    ax.annotate("$"+label+"=100$ MHz", (f[4], data[-1,4]), xytext=(0, 14), ha="center",
                textcoords="offset points", color=color, fontsize=14)
    ax.scatter(f[2], data[-1,2], s=240, edgecolor=color, facecolor="none", lw=1.5)
ax.set_xticks(f)
ax.set_ylim(-2.31,-1.72)
finish(name, ax)
checks(meshes, np.max(np.abs(values),axis=(0,2)), 1.e-4, **metrics)
