"""Resolve an unusually early excited-branch resonance between neighboring charge samples."""
from concurrent.futures import ProcessPoolExecutor
import os

from branches import COUPLINGS, ladder
from common import amber, blue, checks, finish, h5py, np, panel, save

# ASSERT_CONVENTION(frequency_unit == "GHz")
with h5py.File("runs/09_survey.h5") as h:
    f = h["axes/frequency"][3]
    q = h["axes/offset_charge"][:]
    x = h["results/charge_excited_onset"][3]
    q0 = q[np.argmin(np.where(x < 0, np.inf, x))]


def probe(charge):
    t,r,_,strength = ladder(f,COUPLINGS[0],charge,18,88,15)
    return t[1,7], t[1,8], r[1,7], r[1,8], strength[1,8]


def main():
    offset = np.linspace(-1.e-5,1.e-5,81)
    with ProcessPoolExecutor(int(os.environ.get("WORKERS","1"))) as pool:
        scan = np.array(list(pool.map(probe, q0+offset)))
    assert scan[40,0] > 3 > max(scan[0,0],scan[-1,0])
    widths = []
    for stride in (4,2,1):
        y = scan[::stride,0]
        u = offset[::stride]
        i = np.argmax(y)
        widths.append(1.e6*(np.interp(3,y[:i+1],u[:i+1]) - np.interp(3,y[:i-1:-1],u[:i-1:-1]))*-1)
    name = "13_zoom"
    save(name,dict(charge_displacement=(offset,"2e"),points=([21,41,81],"samples")),
         dict(excitation_at_7=(scan[:,0],"charge_displacement","level"),
              excitation_at_8=(scan[:,1],"charge_displacement","level"),
              occupation_at_7=(scan[:,2],"charge_displacement","photons"),
              occupation_at_8=(scan[:,3],"charge_displacement","photons"),
              strength_at_8=(scan[:,4],"charge_displacement","1"),
              width=(widths,"points","1e-6 Cooper pairs")),
         offset_charge=q0, frequency_GHz=f, charge_GHz=COUPLINGS[0])
    ax = panel("A single charge sample can hide a narrow resonance",
               r"Displacement from $n_g=0.4225$ ($10^{-6}$ Cooper pairs)",
               r"Excitation $N_t$ after seven photon additions")
    ax.plot(offset*1.e6,scan[:,0],color=blue,marker=".",ms=5)
    ax.axhline(3,color=amber,ls="--",label=r"$B_1$ threshold")
    ax.scatter([0],[scan[40,0]],marker="D",color=amber,s=65,zorder=3,label="Uniform grid")
    ax.legend(loc="upper left")
    finish(name,ax)
    checks([21,41,81],widths,.08,charge=q0,peak=scan[:,0].max(),point_seven=scan[40,0],
           point_eight=scan[40,1],width_micro=widths[-1],addition_strength=scan[40,4])


if __name__ == "__main__":
    main()
