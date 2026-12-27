"""A Fourier eigenproblem at fixed offset charge. No pulse or time evolution."""
from spectrum import *
import sys
R=7.25
def two(q,x,cut):
    C,L,M,T=cut
    src=M*L
    dst=src-4*L+7
    e,V=eig(q,R,cut,x)
    proj=(V[src]**2+V[dst]**2)
    ind=np.sort(np.argpartition(proj,-2)[-2:])
    ev=e[ind]
    A=V[:,ind]
    a,b=A[src]**2
    # Hellmann-Feynman slope versus classical occupation.
    p=A.reshape(M+T+1,L,2)
    E,X,_=atom(q,C,L)
    slopes=G/np.sqrt(x)*np.einsum('kij,il,klj->j',p[1:],X,p[:-1])
    gap=ev[1]-ev[0]
    return np.r_[x,1e3*gap,gap*(a-b)/(a+b),slopes[1]-slopes[0],proj[ind],A[src]**2,A[dst]**2,ev,
                 features(A[:,0],0,L),features(A[:,1],0,L),ind]
def at(t):return two(*t)
def trial():
    data=[]
    for q in [.2,.18]:
        arr=np.array(parallel(at,[(q,p,(15,18,11,7)) for p in range(2,29,2)]))
        data.append(arr)
        print(q,arr[:,[0,1,2,3,4,5,24,25]])
    with h5py.File('runs/fixed_pilot.h5','w') as h:
        axes(h,q=[.2,.18],power=arr[:,0],metric=np.arange(arr.shape[-1]))
        put(h,'pair',data,'q','power','metric')
    report('fixed_pilot',detuning=np.array(data)[:,:,2])
if '--pilot' in sys.argv:
    trial()
    quit()
CUTS=[(12,14,7,5),(16,18,10,7),(20,22,13,10),(24,26,16,12)]
def cross(inp):
    q,cut=inp
    a,b=(8.,11.) if q==.2 else (20.,23.)
    cache={}
    def val(y):
        if y not in cache:cache[y]=two(q,y,cut)
        return cache[y]
    z=brentq(lambda p:val(p)[2],a,b,xtol=1.e-12)
    u=val(z)
    pmin=brentq(lambda p:val(p)[3],z-.08,z+.08,xtol=1.e-12)
    v=val(pmin)
    assert u[-1]-u[-2]==1,(q,z,u)
    h=1e-4
    slope=(val(z+h)[2]-val(z-h)[2])/(2*h)
    return np.r_[z,pmin,v[1],slope,v[1]*.001/abs(slope),*u[4:24]]
def by_q(inp):
    x,cut=inp
    guess=.217-.0017*x
    q=brentq(lambda q:two(q,x,cut)[2],guess-.006,guess+.006,xtol=2e-15)
    v=two(q,x,cut)
    assert abs(v[6]-v[7])<1e-4
    return np.r_[x,q,v[1],v[4:10],v[12:24]]
def meshtest(inp):
    q,z,w,h,cut=inp
    # find the gap minimum from an independently offset parabolic fit.
    a=z+w*h*(np.arange(-1.,2.)+.37)
    y=np.array([two(q,t,cut)[1]**2 for t in a])
    dx=.5*(y[0]-y[2])/(y[0]+y[2]-2*y[1])
    v=two(q,a[1]+dx*h*w,cut)
    return v[[0,1,4,5,6,7,12,13,14,15,17,18,19,20,21,23]]
def produce():
    qs=[.2,.18]
    pts=[2.5,5.,10.,20.]
    result=np.stack(parallel(cross,[(q,c) for c in CUTS for q in qs])).reshape(4,2,-1)
    locus=np.stack(parallel(by_q,[(x,c) for c in CUTS for x in pts])).reshape(4,len(pts),-1)
    cc=np.column_stack((result.reshape(4,-1),locus.reshape(4,-1)))
    print('power centers',result[:,:,:5], 'charge centers',locus[-1,:,:3],flush=True)
    inv=np.array([1.,2.,4.,8.,16.])
    mm=np.stack(parallel(meshtest,[(q,v[1],v[4],1/t,CUTS[-1]) for t in inv for q,v in zip(qs,result[-1])])).reshape(len(inv),-1)
    # Also check the small-power Stark shift coefficient directly.
    small=np.array([.1,.05,.025])
    diffs=[]
    zerop=[]
    for q in qs:
        e,x,_=atom(q,*CUTS[1][:2])
        l,s=weak(e,x,R)
        delta=e[7]-4*R
        zerop.append([delta,s[7]-s[0]])
        diffs.append([(two(q,t,CUTS[1])[2]-delta)/t-(s[7]-s[0]) for t in small])
    xp=np.arange(1.,24.01,.5)
    sheet=np.array(parallel(by_q,[(x,CUTS[-2]) for x in xp]))
    with h5py.File('runs/window.h5') as g:
        mask=g['leading_j'][:]==0
        ed=np.c_[g['leading_n'][:][mask],g['leading_q'][:][mask],g['leading_equal_MHz'][:][mask]]
    with h5py.File('runs/fixed.h5','w') as h:
        axes(h,level_cut=[c[1] for c in CUTS],charge=qs,probe_power=pts,power=xp,photon=ed[:,0],step_inv=inv,
             mesh_field=np.arange(mm.shape[1]),field=np.arange(cc.shape[1]),power_field=np.arange(result.shape[-1]),
             charge_field=np.arange(sheet.shape[-1]),test_power=small,coefficient=[0,1])
        put(h,'fixed_charge',result,'level_cut','charge','power_field')
        put(h,'fixed_power',locus,'level_cut','probe_power','charge_field')
        put(h,'classical',sheet,'power','charge_field')
        put(h,'q_ED',ed[:,1],'photon')
        put(h,'gap_ED_MHz',ed[:,2],'photon')
        put(h,'cutoff_check',cc,'level_cut','field')
        put(h,'mesh_check',mm,'step_inv','mesh_field')
        put(h,'stark_residual',diffs,'charge','test_power')
        put(h,'bare_detuning_and_slope',zerop,'charge','coefficient')
        h.attrs.update(cutoffs=CUTS,power_fields='equal_power min_power min_gap_MHz slope_GHz width pair_weights[2] source_weights[2] target_weights[2] quasienergies[2] populations(loss flip p2 p3p p6p p7p)[2,6]',charge_fields='power q gap_MHz pair_weights[2] source_weights[2] target_weights[2] populations[2,6]')
    report('fixed',at_charge=result[-1],at_power=locus[-1,:,:3],q0s=zerop,weak_residual=diffs,
           cutoff_steps=np.abs(np.diff(cc,axis=0)).max(1),mesh_steps=np.abs(np.diff(mm,axis=0)).max(1),
           minimum_pair_weight=sheet[:,3:5].min(),min_dgap=np.diff(sheet[:,2]).min(),max_dq=np.diff(sheet[:,1]).max(),
           sheet_probe_delta=abs(locus[-1]-locus[-2]).max(),probe_gap_delta_MHz=abs(locus[-1,:,2]-locus[-2,:,2]).max())
def draw():
    with h5py.File('runs/fixed.h5') as h:
        fig,ax=panel('The drive moves the four-photon resonance',r'Classical mean $\bar n$ or photon index $n$',r'Resonant charge $n_g^*$ (Cooper pairs)')
        y=h['classical'][:]
        ax.plot(y[:,0],y[:,1],lw=2.4,color='#005972',label='Classical field')
        ax.scatter(h['photon'][:],h['q_ED'][:],color='#d46624',marker='D',s=25,label='Quantized mode')
        for q,n in zip(h['charge'][:],h['fixed_charge'][-1,:,0]):
            ax.plot([0,n,n],[q,q,.17],color='.48',ls='--',linewidth=1)
            ax.scatter(n,q,color='#005972',s=32,zorder=4)
            ax.text(n+.8 if n<15 else n-2.0,q+.0031 if n<15 else q+.0053,rf'$\bar n={n:.2f}$',fontsize=10,color='#005972')
        ax.legend(loc='upper right')
        ax.text(.038,.075,r'$0\to7$,  $f_r=7.250$ GHz',transform=ax.transAxes)
        ax.set(xlim=(0,24),ylim=(.173,.22),xticks=range(0,25,3))
        fig.savefig('runs/motion.png')
if '--plot-only' not in sys.argv:produce()
draw()
