"""Charge envelopes and photon statistics for a static design screen."""
from window import *
from scipy.stats import poisson
from scipy.special import gammainc
# Index 12 is used in the last photon difference (index 11).
MAX=12
NN=np.arange(MAX+1)
BOUND=np.column_stack((.006+.003*NN,.010+.0065*NN))
FLOOR=1e-6  # MHz
STEPS=np.array([.8,.4,.2,.1])
QHI=.04
def weighted(x,loss):
    p=poisson.pmf(NN,x)
    # unit loss for uninspected states n>12
    return p@loss+poisson.sf(MAX,x)
def cap(x,ceiling):
    p=poisson.pmf(NN,x)
    return weighted(x,BOUND)+np.max(p[:,None]*(ceiling-BOUND),axis=0)
def near(inp):
    row,cut,do_mesh=inp
    j,n,k,m,i=map(int,row[:5])
    z,d,s=row[5],row[7],abs(row[9])
    w=d*1e-3/s
    b=BOUND[n,j]
    src=n*cut[1]+j
    cache={}
    def vals(q):
        if q not in cache:
            _,V=eig(q,R,cut,idx=(i,i+1))
            cache[q]=np.stack([features(v,j,cut[1]) for v in V.T])
        return cache[q]
    def branch(sign,u):
        return vals(z+sign*u)[int(sign*row[9]<0)]
    at=vals(z)
    def boundary(sign):
        if d<FLOOR:
            u=3.e-9
            v=branch(sign,u)[0]
            assert v<b,(row,v,b)
            return u,v,np.full(len(STEPS),u)
        def f(t):return branch(sign,w*t)[0]-b
        assert f(0)>0 and f(12)<0,(row,f(0),f(12))
        u=brentq(f,0.,12.,xtol=max(3e-15/w,2e-11))
        interp=[]
        if do_mesh:
            for h in STEPS:
                l=u-.41*h
                a,c=f(l),f(l+h)
                interp.append(w*(l-h*a/(c-a)))
        return w*u,f(u)+b,np.array(interp)
    l,vl,il=boundary(-1)
    u,vr,ir=boundary(1)
    # Check both branches from near the center through and beyond each edge
    pp=np.stack([branch(sign,t*(l if sign<0 else u)) for sign in (-1,1) for t in (.01,.1,.35,.7,1.25,2.)])
    if d>=FLOOR:
        assert pp[:,0].max()<=at[:,0].max()+1e-4
    assert max(pp[[4,5,10,11],0])<b
    return np.array([j,n,k,m,z,d,w,b,z-l,z+u,vl,vr,at[:,0].min(),at[:,0].max(),*at.mean(0),*pp[[4,5,10,11],0]]),il+ir
names='j n k m q MHz scale b left right at_left at_right lo_loss hi_loss loss flip p2 p3p p6p p7p l125 l200 r125 r200'.split()
def bounds(intervals):
    ceil=BOUND.copy()
    sep=[]
    for j in (0,1):
        d=intervals[intervals[:,0]==j]
        ix=d[:,8].argsort()
        sep.append(np.min(d[ix[1:],8]-d[ix[:-1],9]))
        for n in NN[4:]:
            g=d[d[:,1]==n]
            # A full unit penalty if even one pair in this manifold is unresolved.
            ceil[n,j]=1. if np.min(g[:,5])<FLOOR else .55
    assert min(sep)>0,sep
    return ceil,sep
def profile(q,cut):
    row=label(q,R,cut,NN)
    return row[:,:,3:9],np.diff(row[:,1,1]-row[:,0,1])*1000,row[:,:,9]
def sample(job):
    return profile(*job)
def direct(job):
    # Both one-sided limits of the max-overlap assignment at every swap.
    row,cut=job
    j,n,i=int(row[0]),int(row[1]),int(row[4])
    e,v=eig(row[5],R,cut)
    rank=np.argmax(abs(v[(NN[:,None]*cut[1]+np.arange(2))]),axis=-1)
    def side(ix):
        rank[n,j]=ix
        p=np.array([[features(v[:,l],a,cut[1]) for a,l in enumerate(pair)] for pair in rank])
        d=1000*np.diff(e[rank[:,1]]-e[rank[:,0]])
        return p,d
    return (side(i),side(i+1))
def readgrid():
    with h5py.File('runs/window.h5') as h:
        root=h['cutoff_roots'][:]
        root=root[:,root[-1,:,1]<=MAX]
        base=h['charge'][:]
        p=np.stack([h[key][:,:13,:] for key in fields[3:9]],axis=-1)
        chi=h['full_pull_MHz'][:,:12]
        sep=h['sep_GHz'][:,:13,:]
    return root,base,p,chi,sep
def checkgrid(qs,p,intervals):
    # Every sampled excess must lie in the strip computed for the corresponding (j,n).
    mask=np.ones(p.shape[:3],bool)
    for j,n,k,m,z,d,w,b,l,u,*rest in intervals:
        mask[(qs>=l)&(qs<=u),int(n),int(j)]=False
    err=(p[:,:,:,0]-BOUND)[mask].max()
    assert err<0,err
    return err
def optimize(domain,cut,number):
    # Resolve every global population maximum, smallest neighbor spacing and both
    # extreme pulls separately. The unrestricted low-n and quiet-charge domains
    # contain no rank swaps. Retain the edges and inspect off-grid turning points.
    q0,qe,nn=domain
    xx=np.linspace(q0,qe,number+1)
    def flatten(v):
        p,d,s=v
        return np.r_[p[:nn+1].max(axis=0).ravel(),-s[:nn+1].min(0),d[:nn].max(),-d[:nn].min()]
    vs=np.array([flatten(z) for z in parallel(sample,[(q,cut) for q in xx])])
    cache=dict(zip(xx,vs))
    def ev(x):
        if x not in cache:cache[x]=flatten(profile(x,cut))
        return cache[x]
    for i,v in enumerate(vs.T):
        for k in np.where((v[1:-1]>=v[2:])&(v[1:-1]>v[:-2]))[0]+1:
            if v[k]<v.max()-1e-11 or v.max()-v.min()<1.e-13:continue
            minimize_scalar(lambda x:-ev(x)[i],bounds=(xx[k-1],xx[k+1]),method='bounded',options={'xatol':1e-8})
    # independently evaluate off-grid flank of both closed interval endpoints
    for q in (q0+.29*(xx[1]-xx[0]),qe-.37*(xx[1]-xx[0])):ev(q)
    x=np.array(list(cache))
    values=np.vstack(list(cache.values()))
    return values.max(0),x[values.argmax(0)]
def trace_point(job):
    q,cut=job
    p,d,s=profile(q,cut)
    return p[4,1],d[3],d[4]
def produce():
    root,qs,p,d,s=readgrid()
    cvals=[]
    cutsdata=[]
    for i,cut in enumerate(CUTS):
        final=i==len(CUTS)-1
        it,meshes=zip(*parallel(near,[(row,cut,final) for row in root[i]]))
        it=np.array(it)
        print('cut',cut,'contacts',len(it),flush=True)
        ceil,sep=bounds(it)
        r=it[:,5]>=FLOOR
        assert it[r,13].max()<.55
        low,ql=optimize((0.,.5,3),cut,[10,16,24,64][i])
        quiet,qq=optimize((0.,QHI,12),cut,[10,16,24,64][i])
        idx=np.flatnonzero((it[:,1]==4)&(it[:,0]==1))[0]
        cen=direct((root[i,idx],cut))
        witness=np.stack([weighted(x,cen[0][0][:,:,0]) for x in [2.5,3.,5.]])
        vzero,dzero,szero=profile(0.,cut)
        vals=np.r_[low,quiet,sep,cap(2.5,ceil),it[:,[4,8,9,14,15,16,17,19]].ravel(),witness.ravel(),
                   weighted(5.,vzero[:,:,0]),dzero,1000*(it[:,9]-it[:,8]).sum(),it[r,13].max()]
        cvals.append(vals)
        cutsdata.append(it)
        print('separation',sep,'max resolved loss',it[r,13].max(),'low',low,'quiet',quiet,'proxy',cap(2.5,ceil),'witness',witness,flush=True)
    cc=np.array(cvals)
    mesh=np.array(meshes).T*1.e6
    # Validate off-grid neighboring photon differences and each occupation even
    # for sub-Hz contacts, preserving both limiting states.
    contacts=parallel(direct,[(row,cut) for row in root[-1]])
    pp=np.array([[v[0] for v in z] for z in contacts])
    dd=np.array([[v[1] for v in z] for z in contacts])
    off=max(checkgrid(qs,p,it),checkgrid(np.repeat(it[:,4],2),pp.reshape(-1,*pp.shape[2:]),it))
    # Poisson envelope and witness comparison. One term at most can exceed BOUND.
    means=np.linspace(0.,5.5,221)
    bound=np.array([cap(x,ceil) for x in means])
    zero=np.array([weighted(x,vzero[:,:,0]) for x in means])
    witness=np.array([weighted(x,pp[idx,0,:,:,0]) for x in means])
    threshold=brentq(lambda x:max(cap(x,ceil))-.1,2.,3.)
    z=it[idx,4]
    scale=it[idx,6]
    delta=np.linspace(-5.,5.,101)
    # Compute the profile with the lower-cost centered subspace solver
    line=[]
    for t in delta:
        i=int(root[-1,idx,4])
        _,V=eig(z+t*scale,R,cut,idx=(i,i+1))
        line.append(features(V[:,np.argmax(abs(V[4*cut[1]+1]))],1,cut[1]))
    line=np.array(line)
    centers=np.c_[it[:,0:6],it[:,8:10]]
    with h5py.File('runs/budget.h5','w') as h:
        axes(h,level_cut=[c[1] for c in CUTS],value=np.arange(cc.shape[1]),inv_step=1/STEPS,
             root=np.arange(len(it)),logical=[0,1],photon=NN,line_index=NN[:-1],mean=means,side=[0,1],
             pop=np.arange(6),feature=np.arange(len(low)),delta_q=scale*delta,field=np.arange(len(names)))
        put(h,'cutoff_check',cc,'level_cut','value')
        put(h,'mesh_microcharge',mesh,'inv_step','root')
        put(h,'intervals',cutsdata,'level_cut','root','field')
        put(h,'lower_limit',BOUND,'photon','logical')
        put(h,'upper_limit',ceil,'photon','logical')
        for name,v in [('low',low),('quiet',quiet),('low_charge',ql),('quiet_charge',qq)]:
            put(h,name,v,'feature')
        for name,v in [('envelope',bound),('zero',zero),('witness',witness)]:
            put(h,name,v,'mean','logical')
        put(h,'center_population',pp,'root','side','photon','logical','pop')
        put(h,'center_pull_MHz',dd,'root','side','line_index')
        put(h,'zero_population',vzero,'photon','logical','pop')
        put(h,'zero_pull_MHz',dzero,'line_index')
        put(h,'resonant_population',line,'delta_q','pop')
        table(h,'strip',it,names)
        h.attrs.update(cutoffs=CUTS,charge=QHI,strip_fields=json.dumps(names),observable=json.dumps(fields[3:9]),
            feature_labels='j0 then j1 loss flip p2 p3p p6p p7p, negative min separations per j (GHz), max pull and negative min pull (MHz)')
    tails=np.array([[poisson.sf(n,x) for n in (11,12)] for x in [2.5,3.,5.]])
    report('budget',n_intervals=len(it),min_separation=sep,cap2p5=cap(2.5,ceil),envelope_point=threshold,
        tail_11_12=tails,tail_cross_check=np.max(abs(tails-np.array([[1-poisson.pmf(np.arange(n+1),x).sum() for n in (11,12)] for x in [2.5,3.,5.]]))),
        max_resolved_loss=it[r,13].max(),max_outside_excess=off,lowest_unresolved=it[~r,1].min(),
        cutoff_steps=np.max(abs(np.diff(cc,axis=0)),axis=1),grid_steps=np.max(abs(np.diff(mesh,axis=0)),axis=1),
        mesh_error=np.max(abs(mesh-1.e6*(it[:,9]-it[:,8])),axis=1),quiet=quiet,quiet_at=qq,low=low,low_at=ql,
        witness=it[idx],witness_scores=witness[[100,120,200]],nominal_scores=zero[[100,120,200]],
        zero12=vzero[12],extreme_center_pull=[dd.min(),dd.max()],nominal_pull=dzero,
        witness_probabilities=pp[idx,0,4,1],prop_sum_check=np.max(abs(pp[...,0]-pp[...,1:4].sum(-1))),
        strip_fractions=[2*np.sum((it[:,9]-it[:,8])[it[:,0]==j]) for j in (0,1)])
def show():
    with h5py.File('runs/budget.h5') as h:
        fig,ax=panel('A narrow four-photon resonance at 7.25 GHz',r'Charge displacement $10^6(n_g-n_g^*)$',r'Transmon probability (%)')
        xx=h['delta_q'][:]*1.e6
        y=h['resonant_population'][:]*100
        ax.plot(xx,y[:,0],lw=2.5,color='#113e72',label=r'$1-P_1$')
        ax.plot(xx,y[:,3],ls='--',lw=2.1,color='#d65422',label=r'$P_{\geq 3}$')
        ax.plot(xx,y[:,2],lw=1.6,color='#007768',label=r'$P_2$')
        ax.plot(xx,y[:,1],ls=':',lw=1.6,color='#715287',label=r'$P_0$')
        ax.text(.03,.95,r'$|1,4\rangle\leftrightarrow |8,0\rangle$'+'\n'+r'$n_g^*\simeq0.4187004$',va='top',transform=ax.transAxes)
        ax.legend(loc='upper right',ncol=1)
        ax.set(xlim=(-3,3),ylim=(0,56))
        fig.savefig('runs/narrow.png')
        fig,ax=panel('Charge sensitivity of the photon-weighted admixture',r'Mean photon number $\bar n$',r'Excited-state admixture score (%)')
        x=h['mean'][:]
        ax.axhline(10,color='.4',ls=':',lw=1.2)
        ax.text(.08,10.3,'10% screen',fontsize=10)
        ax.plot(x,100*h['envelope'][:,1],color='#ab4426',lw=2.4,label='Charge envelope')
        ax.plot(x,100*h['witness'][:,1],color='#755795',lw=2.1,ls='--',label='Four-photon center')
        ax.plot(x,100*h['zero'][:,1],color='#006562',lw=2.4,label='Zero offset')
        for v,key,c in [(2.5,'envelope','#ab4426'),(5.,'zero','#006562')]:
            ax.scatter([v],100*h[key][int(v*40),1],s=60,color=c,zorder=4)
        ax.set(xlim=(0,5.5),ylim=(0,16),xticks=np.arange(0,5.51,.5))
        ax.text(.97,.95,'7.25 GHz',ha='right',va='top',transform=ax.transAxes)
        ax.legend(loc='upper left',fontsize=10)
        fig.savefig('runs/budget.png')
if __name__=='__main__':
    if '--plot-only' not in sys.argv:produce()
    show()
