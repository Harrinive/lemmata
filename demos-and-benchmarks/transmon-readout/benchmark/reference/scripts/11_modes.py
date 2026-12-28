"""Resolve the two Floquet modes near the three-photon resonance at fixed drive."""
from scipy.linalg import eigh
from matplotlib.colors import LinearSegmentedColormap

from common import amber, blue, checks, finish, h5py, np, panel, save, transmon

# ASSERT_CONVENTION(hamiltonian_factor == "2*pi*f")
name = "11_modes"
with h5py.File("runs/02_floquet.h5") as h:
    q0 = h.attrs["propagator_ng"]
    mean = h.attrs["propagator_mean"]
    fr = h.attrs["drive_GHz"]
    g = h.attrs["charge_MHz"]/1000


def doublet(q, steps, levels=16):
    e, v, x = transmon(q)
    bare = np.diag(e[:levels]-e[0])
    drive = 2*g*np.sqrt(mean)*(v[:,:levels].T @ (x[:,None]*v[:,:levels]))
    u = np.eye(levels, dtype=complex)
    for t in (np.arange(steps)+.5)/steps:
        w, basis = eigh(bare + np.cos(2*np.pi*t)*drive)
        u = basis @ (np.exp(-2j*np.pi*w/(fr*steps))[:,None]*(basis.T @ u))
    z, vec = np.linalg.eig(u)
    weights = abs(vec[[1,6]])**2
    pair = weights.sum(axis=0).argsort()[-2:]
    eps = (-np.angle(z)*fr/(2*np.pi)) % fr
    order = pair[eps[pair].argsort()]
    return np.r_[eps[order]*1000, weights[:,order].ravel()]


steps = [256,512,1024,2048]
levels = [12,14,16,18]
conv = np.stack([doublet(q0,s) for s in steps])
basis = np.stack([doublet(q0,1024,l) for l in levels])
gaps = conv[:,1]-conv[:,0]
q = q0+np.linspace(-.00055,.00055,81)
traces = np.stack([doublet(charge,1024) for charge in q])
eps = traces[:,:2]-traces[len(q)//2,:2].mean()
p1, p6 = traces[:,2:4], traces[:,4:6]
assert np.min(p1+p6) > .75
assert np.argmax(p1[0]) != np.argmax(p1[-1])
save(name, dict(charge=(q,"2e"),mode=([0,1],"energy order"),
                levels=(levels,"states"),time_steps=(steps,"steps")),
     dict(quasienergy=(eps,"charge mode","MHz"),level_one=(p1,"charge mode","1"),
          level_six=(p6,"charge mode","1"),gap_convergence=(gaps,"time_steps","MHz"),
          basis_convergence=(basis[:,1]-basis[:,0],"levels","MHz")),
     drive_GHz=fr,mean=mean,charge_GHz=g,reference_charge=q0,drive_phase=0.)
ax = panel(r"Three photons mix $|1\rangle$ and $|6\rangle$",
           r"Offset charge $n_g$ (Cooper pairs)",r"Relative quasienergy $\varepsilon/h$ (MHz)")
cmap = LinearSegmentedColormap.from_list("state", [amber,"#956D78",blue])
for i in (0,1):
    points = ax.scatter(q,eps[:,i],c=p1[:,i],s=36,cmap=cmap,vmin=0,vmax=1)
    for k,sign in [(0,-1),(-1,1)]:
        label = r"$|1\rangle$" if p1[k,i] > p6[k,i] else r"$|6\rangle$"
        ax.annotate(label,(q[k],eps[k,i]),xytext=(sign*16,0),textcoords="offset points",
                    ha="center",va="center",color=cmap(p1[k,i]),fontsize=14)
ax.ticklabel_format(axis="x",useOffset=False)
ax.set_xlim(q0-.00065,q0+.00065)
ax.figure.colorbar(points,ax=ax,label=r"Level-one weight at $t=0$")
finish(name,ax)
checks(steps,gaps,.0002,gap_MHz=gaps[-1],basis_drift_MHz=abs(np.diff(basis[-2:,1]-basis[-2:,0])[0]),
       lower_level_one=p1[40,0],upper_level_one=p1[40,1],doublet_min_weight=np.min(p1+p6))
