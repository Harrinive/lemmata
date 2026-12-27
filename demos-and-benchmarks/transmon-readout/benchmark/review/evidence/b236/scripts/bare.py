from circuit import *
import sys
def pilot():
    A=np.array([atom(q)[0] for q in (0,.25,.5)])
    R=np.arange(1,9)
    print('n01',N01,'barrier at zero',atom(0)[2])
    for i in range(1,17):
        print(i,np.round(A[:,i],7),'n0i,n1i',abs(atom(.25)[1][:2,i]).round(6), 'resonator intervals')
        for j in [0,1]:
            print(j,[(m,*np.round(np.sort((A[[0,-1],i]-A[[0,-1],j])/m),4)) for m in R if 5.6<(A[:,i]-A[:,j]).max()/m and (A[:,i]-A[:,j]).min()/m<9.6])
    for r in np.arange(6.,9.01,.5):
        e,x,b=atom(0)
        l,z=weak(e,x,r)
        print(r,'ncrit',(r-e[1])**2/.04,'z',z[:3]*1000,'pull',(z[1]-z[0])*1000)
    report('pilot_bare',n01=N01,f01=A[0,1],barrier=atom(0)[2],width8=np.ptp(A[:,8]))
if '--pilot' in sys.argv:
    pilot()
    quit()
def vacuum(E,X,f,g):
    # Independent diagonalization in a weak field, with the vacuum as energy reference
    a=np.diag(np.sqrt(np.arange(1,7)),1)
    H=np.diag((np.arange(7)[:,None]*f+E).ravel())+g*np.kron(a+a.T,X)
    d,v=np.linalg.eigh(H)
    i=np.arange(2)[:,None]+len(E)*np.arange(2)
    ix=np.argmax(v[i]**2,axis=-1)
    en=d[ix]
    return np.array([*(en[:,0]-E[:2]),*(en[:,1]-en[:,0]-f)]),1-v[i,ix]**2
def bands(nc,nq,L,save=None):
    qs=np.linspace(0,.5,nq+1)
    e,x,t=map(np.array,zip(*(atom(q,nc,L) for q in qs)))
    f=7.25
    v=np.array([np.stack(weak(a,b,f))[:,:2] for a,b in zip(e,x)])
    if save is not None:
        axes(save,charge=qs,level=np.arange(L),logical=np.arange(2))
        put(save,'E_GHz',e,'charge','level')
        put(save,'X2',x*x,'charge','level','level')
        put(save,'barrier_GHz',t,'charge')
        put(save,'lamb_GHz',v[:,0,:],'charge','logical')
        put(save,'slope_GHz',v[:,1,:],'charge','logical')
    return np.r_[e[0,1:10],np.ptp(e[:,:10],axis=0)[1:],np.mean(e[:-1,5:9],axis=0),v[0].ravel()]
def draw():
    with h5py.File('runs/bare.h5') as h:
        e,q,t=[h[k][...] for k in ['E_GHz','charge','barrier_GHz']]
    fig,ax=panel('Charge dispersion grows near the cosine barrier',r'Offset charge $n_g$ (Cooper pairs)',r'Transition per photon $(E_k-E_1)/(mh)$ (GHz)')
    for k,m,col,dy in [(4,2,'#9370b8',-.16),(6,3,'#067166',.18),(7,3,'#225e9d',.17),(5,2,'#c5461c',.12)]:
        y=(e[:,k]-e[:,1])/m
        ax.plot(q,y,lw=2.6,c=col)
        i={4:58,5:55,6:373,7:105}[k]
        ax.text(q[i],y[i]+dy,rf'$1\to {k}$,  $m={m}$',c=col,ha='center',va='center',bbox=dict(facecolor='white',edgecolor='none',pad=.4,alpha=.8))
    for r,align in [(7.25,'top'),(8.7,'bottom')]:
        ax.axhline(r,color='#41474b',ls='--',linewidth=1.1)
        ax.text(.499,r+(.015 if r>8 else -.015),f'{r:.2f} GHz',ha='right',va=align,fontsize=10)
    ax.set(xlim=(0,.5),ylim=(6.37,9.13))
    fig.savefig('runs/bands.png')
if '--plot-only' in sys.argv:
    draw()
    quit()
with h5py.File('runs/bare.h5','w') as h:
    # Separate ladders. Mean over reflected open bins has a finite leading mesh error.
    cuts=[(9,10),(12,14),(18,20),(24,24)]
    sz=[64,128,256,512]
    cc=np.stack([bands(c,128,l) for c,l in cuts])
    mm=np.stack([bands(21,n,20) for n in sz])
    vals=bands(24,512,24,h)
    axes(h,charge_cut=[c for c,l in cuts],intervals=sz,metric=np.arange(len(vals)))
    put(h,'level_cut',[l for c,l in cuts],'charge_cut')
    put(h,'cutoff_check',cc,'charge_cut','metric')
    put(h,'mesh_check',mm,'intervals','metric')
    e,x,t=atom(0,24,24)
    f=7.25
    l,s=weak(e,x,f)
    target=np.r_[l[:2],s[:2]]
    ratios=[.1,.05,.025]
    vac=np.array([vacuum(e,x,f,G*scale)[0]/scale**2 for scale in ratios])
    axes(h,g_ratio=ratios,term=np.arange(4))
    put(h,'scaled_shifts',vac,'g_ratio','term')
    put(h,'weak_shifts',target,'term')
    dd,mix=vacuum(e,x,f,0.)
    full,mmix=vacuum(e,x,f,G)
    # First-order eigenvector norm outside |j,n> squared to second order
    def infidelity(j,n):
        d=e[j]-e
        return ((G*x[j])**2*((n+1)/(d-f)**2+n/(d+f)**2)).sum()
    pert=np.array([[infidelity(j,n) for n in [0,1]] for j in [0,1]])
    perr=[np.abs(vacuum(e,x,f,G*r)[1]/r**2-pert).max() for r in ratios]
    ax=e[2]-2*e[1]
    ej=np.arange(10)
    duff=e[1]*ej+ax*ej*(ej-1)/2
    axes(h,duff_level=ej)
    put(h,'duffing_GHz',duff,'duff_level')
    q=.253
    a,b,_=atom(q)
    ar,br,_=atom(1-q)
    report('bare',f01=e[1],anh=ax,n01=N01,X12=abs(x[1,2]),E0=EJ-t,barrier=t,
           ncrit=[(e[1]-freq)**2/(4*G**2) for freq in (7.25,8.7)],
           equal_JC_scales=2*G*np.sqrt([(e[1]-freq)**2/(4*G**2) for freq in (7.25,8.7)]),
           width_GHz=vals[9:18],E=e[:10],duffing_error=duff-e[:10],
           cutoff_linf=np.max(abs(np.diff(cc,axis=0)),axis=1),mesh_linf=np.max(abs(np.diff(mm,axis=0)),axis=1),
           E6mean=mm[:,19],charge_symmetry_err=np.max(abs(ar-a)),X2_symmetry_err=np.max(abs(br**2-b**2)),
           weak_GHz=target,weak_error=np.max(abs(vac-target),axis=1),mix_error=perr,zero_err=max(np.max(abs(dd)),mix.max()),
           full_GHz=full,full_pull_MHz=1000*(full[3]-full[2]),full_infidelity=mmix)
draw()
