"""Compare bare charge bands against an independently tabulated spectrum."""
from common import *
name='01_bands'
ng = np.linspace(0,.5,101)
cuts = [12,16,20,24]
def bands(c):
    w = np.array([transmon(q,c)[0][:10] for q in ng])
    return w-w[:,:1]
b = np.stack([bands(c) for c in cuts])
bw = np.ptp(b,axis=1)[:,1:]*1e3
e, v, x = transmon(0.)
n01 = abs(v[:,0] @ (x*v[:,1]))
f01, alpha = e[1]-e[0], e[2]+e[0]-2*e[1]
gc = np.array([.1/n01,.1])
g01 = gc*n01
nc = ((7.-f01)/(2*g01))**2
with source('study01') as h:
    assert np.allclose(ng,h['axes/n_g'][::5])
    archived = h['results/energy_bands_rel_ghz'][::5,:10]
    err = np.max(abs(b[-1]-(archived-archived[:,:1])))
assert err < 1e-9
save(name,dict(offset_charge=(ng,'2e'),level=(np.arange(1,10),'index'),
    charge_cutoff=(cuts,'2e'),charge_coupling=(gc*1000,'MHz')),dict(
    bandwidth=(bw[-1],'level','MHz'),excitation=(b[-1,:,1:],'offset_charge level','GHz'),
    bandwidth_vs_cutoff=(bw,'charge_cutoff level','MHz'),
    transition_coupling=(g01*1000,'charge_coupling','MHz'),
    critical_photons=(nc,'charge_coupling','photons')),f01_GHz=f01,alpha_GHz=alpha,abs_n01=n01)
ax=panel('Higher levels recover charge sensitivity',
    r'Cosine transmon   ·   $E_J/E_C=50$   ·   Excitations from the ground state over $0\leq n_g\leq 0.5$',
    r'Transmon level $j$', 'Bandwidth (MHz)')
ax.set_yscale('log')
ax.set_xticks(np.arange(1,10))
ax.set_ylim(2e-3,3e4)
ax.scatter(np.arange(1,10),bw[-1],color=ink,s=70)
ax.axhline(.5,ls='--',lw=1.4,color=gray)
ax.text(5,.75,'0.50 MHz gap scale',fontsize=11,color=gray)
finish(name,ax,'A qubit transition barely shifts as charge varies. Higher states explore the full cosine\npotential, so their multiphoton resonances can move across the drive frequency.')
checks(cuts,bw[:,6],1e-7,f01_GHz=f01,alpha_GHz=alpha,n01=n01,
       archived_error_GHz=err,band1_MHz=bw[-1,0],band7_MHz=bw[-1,6],
       ncrit_fixed_transition=nc[0],ncrit_fixed_charge=nc[1])
