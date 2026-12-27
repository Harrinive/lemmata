"""Locate two subthreshold crossings using local gap minima."""
from common import *
from doublet import pair,center
name='04_crossing'
e,v,x=transmon(0.)
g=.1/abs(v[:,0]@(x*v[:,1]))
cuts=[14,18,24]; dims=[43,54,65]
def trace(n,j,q,g0):
    t=[center(7.25,n,j,q,g0,c,r) for c,r in zip(cuts,dims)]
    print(n,t[-1][:4],flush=True)
    return np.array([[q0,gap,*p] for q0,gap,p,b,w in t])
a=trace(21,0,.17659,.1)
b=trace(15,1,.41628,g)
q=a[-1,0]
off=np.linspace(-.0002,.0002,81)
rows=[pair(7.25,21,0,q+t) for t in off]
p=np.stack([t[1] for t in rows])
gap=np.array([t[0] for t in rows])
assert min(a[-1,2:].min(),b[-1,2:].min())>.45
save(name,dict(charge_displacement=(off,'2e'),charge_cutoff=(cuts,'2e')),dict(
     lower_high_weight=(p[:,0],'charge_displacement','1'),
     upper_high_weight=(p[:,1],'charge_displacement','1'),
     splitting=(gap,'charge_displacement','MHz'),photon_dimension=(dims,'charge_cutoff','states'),
     **{k+'_'+s:(t[:,j],'charge_cutoff',unit) for k,t in [('charge',a),('transition',b)]
        for j,(s,unit) in enumerate([('center','2e'),('gap','MHz'),('lower','1'),('upper','1')])}),
     frequency_GHz=7.25,charge_meaning_n=21,transition_meaning_n=15,reference_charge=q)
ax=panel('A narrow gap can still mix the states equally',
 r'7.25 GHz   ·   $G_N=100$ MHz   ·   $|0,21\rangle$ and $|7,17\rangle$   ·   Minimum gap 0.463 MHz',
 r'Offset from $n_g^*=0.17659432$  ($10^{-6}$ Cooper pairs)',r'Weight in levels $j\geq 3$ (%)')
ax.plot(off*1e6,p[:,0]*100,color=ink,label='Lower eigenstate')
ax.plot(off*1e6,p[:,1]*100,color=gray,ls='--',label='Upper eigenstate')
ax.set(xlim=(-200,200),ylim=(-3,103))
ax.legend(loc='center left',fontsize=10.5)
finish(name,ax,'The eigenstates exchange their character across a tiny charge interval. Even a gap\nbelow the screening threshold permits strong static mixing at its center.')
checks(cuts,a[:,1],.00001,charge_center=q,charge_gap_MHz=a[-1,1],transition_center=b[-1,0],
      transition_gap_MHz=b[-1,1],transition_drift_MHz=abs(b[-1,1]-b[-2,1]),
      charge_lower=a[-1,2],charge_upper=a[-1,3],transition_lower=b[-1,2],transition_upper=b[-1,3])
