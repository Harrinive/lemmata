"""Map inclusive Fock cutoffs to mean photon numbers for a coherent field."""
from common import *
from scipy.stats import poisson
from scipy.optimize import brentq
import math
name='07_tail'
with h5py.File('runs/05_limits.h5') as h:
    joint=np.array([h['results/'+k+'_joint'][:] for k in ('charge','transition')],int)
cut=np.min(joint,axis=1)
inner=np.min(joint[:,2:],axis=1)
mean=np.linspace(4.,17.,261)
eps=1.e-3
tail=lambda n,x: poisson.sf(n,x)
def root(n):
    return brentq(lambda x:tail(n,x)-eps,0,n,xtol=1e-13)
def series(n,x,nmax):
    return math.fsum(math.exp(-x)*x**k/math.factorial(k) for k in range(int(n)+1,nmax+1))
bounds=np.array([root(k) for k in cut])
choice=np.floor(bounds)
weights=tail(cut,choice)
assert np.all(weights<eps) and np.all(tail(cut,choice+1)>eps)
limits=[36,44,52,60]
direct=np.array([[series(n,x,L) for L in limits] for n,x in zip(cut,bounds)])
assert abs(direct[:,-1]-eps).max()<1.e-13
print('means',bounds,'choices',choice,'tails',weights,'restricted',[root(k) for k in inner])
save(name,dict(mean_photons=(mean,'photons'),cutoff=(cut,'photons'),series_end=(limits,'photons')),
    dict(tail_probability=(tail(cut[:,None],mean[None,:]),'cutoff mean_photons','1'),
    mean_at_threshold=(bounds,'cutoff','photons'),working_mean=(choice,'cutoff','photons'),
    working_tail=(weights,'cutoff','1'),tail_at_cutoff=(tail(cut,cut),'cutoff','1'),
    explicit_sum=(direct,'cutoff series_end','1'),seven_point_mean=([root(k) for k in inner],'cutoff','photons')),
    target_probability=eps,first_frequency_GHz=7.24,last_frequency_GHz=7.32)
ax=panel('Poisson tails above historical cutoffs',
    r'Mean photon number $\bar n$',r'$\Pr(N_{\rm ph}>K)$')
ax.set_yscale('log')
for k,color,lab,x in zip(cut,[blue,amber],[r'$G_N=100$ MHz',r'$G_{01}=100$ MHz'],bounds):
    ax.plot(mean,tail(k,mean),color=color,label=lab+rf', $K={k}$')
    ax.scatter(x,eps,marker='o',color=color,edgecolor='white',s=72,zorder=3)
    ax.annotate(f'{x:.2f}',(x,eps),xytext=(6,-8),textcoords='offset points',
        ha='left',va='top',color=color)
ax.axhline(eps,ls=':',lw=1.8,color=gray,label=r'Example threshold $10^{-3}$')
ax.set(ylim=(1.e-8,.5),xlim=(4,17),yticks=[1e-8,1e-6,1e-4,1e-3,1e-2,1e-1])
ax.legend(loc='upper left')
finish(name,ax)
checks(limits,direct[1],1.e-12,charge_mean=bounds[0],transition_mean=bounds[1],
    charge_tail=weights[0],transition_tail=weights[1],max_series_error=abs(direct[:,-1]-eps).max())
