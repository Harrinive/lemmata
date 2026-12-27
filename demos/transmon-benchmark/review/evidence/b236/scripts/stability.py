"""Stable equal-weight populations, independent boundary checks and full pull."""
from budget import *
coeff=1./np.sqrt(2.)
def center_pair(job):
    row,cut=job
    j,n,_,_,i=map(int,row[:5])
    e,V=eig(row[5],R,cut,idx=(i,i+1))
    # Project the bare source onto the two eigenstates and rotate back to
    # exactly equal projected weights. At unresolved gaps the two vectors
    # describe a limiting decomposition, never individual physical predictions.
    a,b=V[n*cut[1]+j]/np.linalg.norm(V[n*cut[1]+j])
    U=V@np.array([[a,-b],[b,a]])@np.array([[1,1],[-1,1]])*coeff
    p=np.array([features(v,j,cut[1]) for v in U.T])
    return p[p[:,0].argsort()],np.max(abs(U.T@U-np.eye(2)))
def purcell(f,g,cut):
    d,V=eig(0,f,cut,g=g)
    a,b=V[:,np.argmax(abs(V[:2]),axis=1)].T.reshape(2,-1,cut[1])
    bare=(g/(atom(0)[0][1]-f))**2
    M=np.sum(a[:-1]*np.sqrt(np.arange(1,len(a)))[:,None]*b[1:])
    return np.r_[bare,abs(M)**2]
def collect(raw,cut):
    def stats(p,d,s,n):
        return np.r_[p[:n+1].max(0).ravel(),-s[:n+1].min(0),d[:n].max(),-d[:n].min()]
    q0,qh,qe=raw
    def maxs(r,n):return np.max(np.array([stats(*a,n) for a in r]),axis=0)
    return np.r_[maxs([q0,qe],3),maxs([q0,qh],12),weighted(5,q0[0][:,:,0]),q0[1]]
def trace_mesh(cut,row,steps):
    # Separate test on staggered grids, using an inner approximation at
    # the sharp cusp and each allowed charge boundary.
    m=[]
    for K in steps:
        raw=parallel(sample,[(q,cut) for q in [.31*.04/K,.04-.31*.04/K,.5-.31*.5/K]])
        v=collect(raw,cut)
        z=row[5]
        w=row[7]*1.e-3/abs(row[9])
        p,d,s=profile(z+.31*w/K,cut)
        scores=[weighted(x,p[:,:,0]) for x in [2.5,3,5]]
        m.append(np.r_[v,p[4,1],np.ravel(scores),d[3:5]])
    return np.array(m)
def both(job):
    z,cut=job
    p,d,s=profile(z,cut)
    return np.r_[p[:,:,0].ravel(),d]
def extra(job):
    row,cut,strip=job
    j,n,k,m,id=map(int,row[:5])
    z,w,l,r=strip[[4,6,8,9]]
    # Independent, model-specific points on each flank and outside the
    # population interval. Include adjacent levels in the finite differences.
    coords=[z-.4*max(w,2e-10),z+.4*max(w,2e-10),l-.05*(z-l),r+.05*(r-z)]
    return np.array([np.r_[q,both((q,cut))] for q in coords])
def produce():
    roots,qs,p,d,s=readgrid()
    with h5py.File('runs/budget.h5') as h:
        strips=h['intervals'][:]
        cc=h['cutoff_check'][:]
        orig=cc[:,-1].copy()
        peak=h['center_pull_MHz'][:]
        low=h['low'][:]
        quiet=h['quiet'][:]
        zero_d=h['zero_pull_MHz'][:]
        ceiling=h['upper_limit'][:]
    cen=[]
    rad=[]
    bare_chk=[]
    for i,cut in enumerate(CUTS):
        st=stamps=strips[i]
        pp,err=zip(*parallel(center_pair,[(row,cut) for row in roots[i]]))
        pair=np.array(pp)
        pick=st[:,5]>=FLOOR
        cc[i,-1]=pair[pick,:,0].max()
        cen.append(pair)
        rad.append(max(err))
        bare_chk.append([purcell(f,G,cut) for f in (7.25,8.7)])
    cen=np.array(cen)
    bare_chk=np.array(bare_chk)
    cc=np.column_stack((cc,cen.reshape(len(cc),-1),bare_chk.reshape(len(cc),-1)))
    off=parallel(extra,[(row,cut,t) for row,t in zip(roots[-1],st)])
    off=np.array(off).reshape(-1,1+2*len(NN)+MAX)
    offerr=checkgrid(off[:,0],off[:,1:27].reshape(-1,13,2,1),st)
    idx=np.flatnonzero((st[:,0]==1)&(st[:,1]==4))[0]
    ks=[4,8,16,32,64,128]
    mesh=trace_mesh(cut,roots[-1,idx],ks)
    # Extrapolate in photon statistics only through the retained finite
    # sum; a positive omitted tail enters the score with unit loss.
    limits=[.05,.075,.1,.125]
    xlim=[brentq(lambda x:max(cap(x,ceiling))-b,.01,4.) for b in limits]
    scores=np.array([cap(x,ceiling) for x in xlim])
    max_support=brentq(lambda x:poisson.sf(11,x)-.01,1,8)
    zero_delta=parallel(sample,[(q,cut) for q in [0.,.04,.5]])
    mesh_target=collect(zero_delta,cut)
    weak=np.array([[purcell(f,r*G,CUTS[1]) for f in (7.25,8.7)] for r in (.25,.125,.0625)])
    # Cross-check off-grid values of every reported pull and population.
    def bounds_at_region(limit,n):
        selected=qs<=limit
        pm=p[selected,:n+1].max((0,1))
        diffs=d[selected,:n]
        return np.r_[pm.ravel(),-s[selected,:n+1].min((0,1)),diffs.max(),-diffs.min()]
    ex=np.r_[bounds_at_region(.5,3)-low,bounds_at_region(.04,12)-quiet]
    qtest=st[idx,4]
    q_detailed=np.linspace(qtest-4*st[idx,6],qtest+4*st[idx,6],21)
    # Physical bound for zero-offset extension from per-index maxima and Poisson tail
    q_tail=quiet[[0,6]]+poisson.sf(12,5.)
    with h5py.File('runs/stability.h5','w') as h:
        axes(h,level_cut=[c[1] for c in CUTS],metric=np.arange(cc.shape[1]),root=np.arange(len(st)),
             side=[0,1],pop=np.arange(6),mesh=np.array(ks,float),feature=np.arange(mesh.shape[1]),
             freq=[7.25,8.7],model=[0,1],g_ratio=[.25,.125,.0625],tolerance=limits,logical=[0,1],
             line_index=NN[:-1],photon=NN,local_charge=off[:,0])
        put(h,'cutoff_check',cc,'level_cut','metric')
        put(h,'mesh_check',mesh,'mesh','feature')
        put(h,'equal_populations',cen,'level_cut','root','side','pop')
        put(h,'raw_peak_loss',orig,'level_cut')
        put(h,'vacuum_matrix_square',bare_chk,'level_cut','freq','model')
        put(h,'weak_matrix_square',weak,'g_ratio','freq','model')
        put(h,'admixture_limit',xlim,'tolerance')
        put(h,'envelope',scores,'tolerance','logical')
        put(h,'off_loss',off[:,1:27].reshape(-1,13,2),'local_charge','photon','logical')
        put(h,'off_pull_MHz',off[:,27:],'local_charge','line_index')
        put(h,'zero_pull_MHz',zero_d,'line_index')
        put(h,'limits_pull_MHz',peak,'root','side','line_index')
        put(h,'quiet_score_cap',q_tail,'logical')
        h.attrs.update(freq_GHz=R,statistic='sum of photon probabilities times transmon infidelity with unit tail penalty',screened_max_n=12)
    report('stability',max_loss=cc[:,-cen[0].size-5],raw_max_loss=orig,peak_correction=orig-cc[:,-cen[0].size-5],orthogonality=rad,
           max_resolution_residual=np.max(abs(cen[-1,pick,1,0]-st[pick,13])),
           cutoff_steps=np.max(abs(np.diff(cc,axis=0)),axis=1),mesh_steps=np.max(abs(np.diff(mesh,axis=0)),axis=1),
           edge_steps=np.max(abs(np.diff(mesh[:,:len(mesh_target)],axis=0)),axis=1),
           mesh_boundary_error=np.max(abs(mesh[:,:len(mesh_target)]-mesh_target),axis=1),
           vacuum=bare_chk[-1],weak_error=abs(weak[:,:,1]/weak[:,:,0]-1),max_excess_on_grid=ex.max(),off_excess=offerr,
           admixture_levels=limits,means=xlim,scores=scores,poisson_1pct_tail_index11=max_support,cap5_quiet=q_tail,
           peak_pull_range=[peak.min(),peak.max()],off_pull_range=[off[:,27:].min(),off[:,27:].max()],
           quiet_pull_range=[-quiet[15],quiet[14]],low_pull_range=[-low[15],low[14]],
           quiet_quantities=quiet,low_quantities=low,q0pull=zero_d,
           prob_n4=[poisson.pmf(4,x) for x in [2.5,3.,5.]],weights=cap(2.5,ceiling))
def show():
    with h5py.File('runs/stability.h5') as h:
        fig,ax=panel('The cavity pull stays sizable as the transmon mixes',r'Initial photon index $n$ for the $n\to n+1$ line',r'Full pull $\chi_1(n)/(2\pi)$ (MHz)')
        D=h['limits_pull_MHz'][:].reshape(-1,MAX)
        d=h['zero_pull_MHz'][:]
        for ix,col,key in [(D.min(0),'#9b4220','Lower'),(D.max(0),'#007761','Upper')]:
            ax.scatter(NN[:-1],ix,c=col,s=31,label=key+' value at crossing centers',zorder=3)
        ax.plot(NN[:-1],d,color='#0d4075',lw=2.4,marker='o',mfc='white',ms=5,label='Zero offset')
        ax.set(xlim=(-.25,11.28),xticks=range(12),ylim=(-1.965,-1.836))
        ax.legend(loc='upper left',fontsize=10)
        ax.text(.965,.943,'7.25 GHz',va='top',ha='right',transform=ax.transAxes)
        fig.savefig('runs/pull.png')
if __name__=='__main__':
    if '--plot-only' not in sys.argv:produce()
    show()
