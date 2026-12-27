"""Resolve a three-photon Floquet doublet by a second one-period propagator."""
from common import *
from scipy.linalg import eigh
name='02_floquet'
with source('study02') as h:
    q,n,nt,ns=[h['axes/'+k][:] for k in ('n_g','n_bar','n_levels_cutoff','n_steps_cutoff')]
    gap,leak,duff,cv,cs=[h['results/'+k][:] for k in ('cosine_max_bisected_gap_mhz',
        'cosine_leak3_in_1_2d','duffing_leak3_state1','convergence_gap_vs_nlevels_ghz',
        'convergence_gap_vs_nsteps_ghz')]
i=np.flatnonzero(gap>=.5)[0]
assert n[i]==6.5 and n[i-1]==6.
q0=.40659494890666
def modes(steps,L=16):
    e,v,x=transmon(q0)
    h0=np.diag(e[:L]-e[0])
    drive=.2*np.sqrt(n[i])*(v[:,:L].T@(x[:,None]*v[:,:L]))
    U=np.eye(L,dtype=complex)
    for t in (np.arange(steps)+.5)/steps:
        w,V=eigh(h0+drive*np.cos(2*np.pi*t))
        U=V@(np.exp(-2j*np.pi*w/(7*steps))[:,None]*(V.T@U))
    z,u=np.linalg.eig(U)
    pair=np.argsort(np.sum(abs(u[[1,6]])**2,axis=0))[-2:]
    return U,1000*7*abs(np.angle(z[pair[0]]/z[pair[1]]))/(2*np.pi),abs(u[1,pair])**2
steps=[256,512,1024,2048]
trial=[modes(s) for s in steps]
U,g,w=trial[-1]; cc=np.array([v[1] for v in trial])
err=abs(g-gap[i])
assert err<.001 and min(w)>.3
save(name,dict(mean_photons=(n,'photons'),offset_charge=(q,'2e'),transmon_levels=(nt,'levels'),
    quadrature_steps=(ns,'steps'),midpoint_steps=(steps,'steps'),input_level=(range(16),'index'),
    output_level=(range(16),'index')),dict(
    upper_weight=(leak.max(axis=0),"mean_photons","1"),avoided_gap=(gap,'mean_photons','MHz'),cosine_upper_weight=(leak,'offset_charge mean_photons','1'),
    duffing_upper_weight=(duff,'mean_photons','1'),gap_vs_levels=(1e3*cv,'transmon_levels','MHz'),
    gap_vs_steps=(1e3*cs,'quadrature_steps','MHz'),midpoint_gap=(cc,'midpoint_steps','MHz'),
    period_propagator=(U,'output_level input_level','1')),drive_GHz=7.,charge_MHz=100.,
    propagator_ng=q0,propagator_mean=n[i])
ax=panel('The cosine spectrum admits sharp resonances',
    r'7.00 GHz   ·   $G_N=100$ MHz   ·   Period-averaged weights on the excited branch',
    r'Mean photon number $\bar n$',r'Weight in levels $j\geq 3$ (%)')
mask=(n>0)&(n<=12)
ax.set_yscale('log')
ax.scatter(n[mask],100*leak.max(axis=0)[mask],s=44,color=ink,label='Cosine, largest of 101 charges')
ax.plot(n[mask],100*duff[mask],ls='--',color=gray,label='Matched Duffing')
ax.set(xticks=range(0,13,2),xlim=(0,12.4),ylim=(1e-4,100))
ax.legend(loc='upper left')
finish(name,ax,'Charge tunes upper transmon levels into resonance. The matched oscillator misses\nthese peaks. A finer charge search resolves crossings between the samples.')
checks(steps,cc,.001,first_sample=n[i],gap_before_MHz=gap[i-1],gap_MHz=gap[i],
       midpoint_error_MHz=err,unitarity_error=np.linalg.norm(U.conj().T@U-np.eye(16)),
       minimum_state1_share=min(w),step_error_MHz=abs(cs[-1]-cs[-2])*1e3,
       cosine_weight=leak[:,i].max(),duffing_weight=duff[i])
