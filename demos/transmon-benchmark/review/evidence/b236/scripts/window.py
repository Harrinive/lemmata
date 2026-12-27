"""Joint spectrum at the design point. Each trace covers a full symmetry period."""
from spectrum import *
import sys
R=7.25
NMAX=13
NS=np.arange(NMAX+1)
CUTS=[(12,18,0,16),(16,20,0,18),(20,22,0,21),(24,24,0,24)]
fields='rank E_GHz bare loss flip p2 p3p p6p p7p sep_GHz'.split()
def scans(args):
    q,cut=args
    return label(q,R,cut,NS)
def split(job):
    a,b,n,j,l,d,r,cut=job
    if abs(d)==1:return [center(a,b,n,j,l,d,r,cut)]
    y=(a+b)/2
    i=int(label(y,r,cut,[n])[0,j,0])
    aa,bb=(l,l+d) if d>0 else (l-d,l)
    return [row for a1,b1,u,v in [(a,y,aa,i),(y,b,i,bb)] if u!=v for row in split((a1,b1,n,j,min(u,v),v-u,r,cut))]
def adapt(qs,rows,cut,limit):
    # Opposite-slope pairs can cancel in a rank difference. Also split
    # intervals on proximity to neighboring levels. 27 GHz per Cooper pair
    # is larger than the single bare-band slopes in this energy range.
    data=dict(zip(qs,rows))
    a=np.sort(list(data))
    for _ in range(18):
        u=np.stack([data[x] for x in a])
        diff=np.diff(u[:,:, :,0],axis=0)
        small=u[1:,:,:,9]+u[:-1,:,:,9]<27.*np.diff(a)[:,None,None]
        marked=(np.any(small|(abs(diff)>1),axis=(1,2))) & (np.diff(a)>limit)
        if not np.any(marked):break
        new=(.5*(a[1:]+a[:-1]))[marked]
        data.update(zip(new,parallel(scans,[(q,cut) for q in new])))
        a=np.sort(list(data))
    return a,np.stack([data[x] for x in a])
def find(qs,rows,cut):
    cr=crossings(qs,rows)
    cs=np.array(sum(parallel(split,[(*c,R,cut) for c in cr]),[]))
    return cs[np.lexsort((cs[:,3],cs[:,0],cs[:,1]))]
def barechecks():
    cand=[]
    for n in NS:
        for j in (0,1):
            for m in range(1,n+1):
                def de(q):
                    e=atom(q,24,24)[0]
                    return e-e[j]-m*R
                for k in np.where(de(0)*de(.5)<0)[0]:
                    cand.append([j,n,k,m,brentq(lambda q:de(q)[k],0.,.5)])
    return np.array(cand)
def strongest(cs):
    return np.array([cs[mask][cs[mask,7].argmax()] for n in NS[4:] for j in (0,1)
                     if np.any(mask:=(cs[:,1]==n)&(cs[:,0]==j))])
def summary(qs,rows,cs):
    top=strongest(cs)
    # mixing at the avoided crossing is evaluated with the spectral projector of both lines
    # (stable even for degenerate numerical pairs).
    chi=1000*np.diff(rows[:,:,1,1]-rows[:,:,0,1],axis=1)
    ii=np.searchsorted(qs,.25)
    return np.r_[top[:,[5,6,7,19,20,21,22,24]].ravel(),cs[:,[5,7,19,20,21,22,24]].ravel(),
                 rows[ii,:,:,3:9].ravel(),chi[ii],rows[[0,-1],:4,:,3:9].ravel(),chi[[0,-1],:3].ravel()]
def at_offset(job):
    # Independent shifted local charge grids. Linear interpolation of the
    # projected detuning, then re-diagonalization at the predicted center.
    row,h,cut=job
    j,n,k,m,lo=map(int,row[:5])
    q=row[5]
    src=source(j,n,cut,None)
    def data(q):
        e,V=eig(q,R,cut,idx=(lo,lo+1))
        a,b=V[src]**2
        gap=e[1]-e[0]
        return gap*(a-b)/(a+b),gap*1e3,np.mean([features(v,j,cut[1]) for v in V.T],axis=0),abs(a-b)
    l,u=q-.37*h,q+.63*h
    a,b=data(l)[0],data(u)[0]
    y=l-a*h/(b-a)
    det,d,p,w=data(y)
    return np.r_[y,d,p,w]
def produce():
    b=barechecks()
    print('bare rank swaps',len(b),flush=True)
    cvals=[]
    checks=[]
    for i,cut in enumerate(CUTS):
        K=[80,128,160,512][i]
        qs=np.linspace(0,.5,K+1)
        rows=np.stack(parallel(scans,[(q,cut) for q in qs]))
        aq,ar=adapt(qs,rows,cut,[4.e-5,3.e-5,2.e-5,1.e-5][i])
        print("adaptive",len(aq),flush=True)
        cs=find(aq,ar,cut)
        print('cut',cut,'swaps',len(cs), 'count by n',np.bincount(cs[:,1].astype(int)),flush=True)
        miss=set(map(tuple,b[:,:4]))-set(map(tuple,cs[:,:4]))
        extra=set(map(tuple,cs[:,:4]))-set(map(tuple,b[:,:4]))
        print('bare discrepancy',np.array(list(miss),int),np.array(list(extra),int),flush=True)
        print('peaks',strongest(cs)[-4:,7],flush=True)
        checks.append(cs)
        cvals.append(summary(qs,rows,cs))
    assert not miss and not extra
    cc=np.stack(cvals)
    top=strongest(cs)
    fulljump=[int(np.abs(np.diff(rows[::s,:,:,0],axis=0)).sum()) for s in (8,4,2,1)]
    # Step size is local to each maximum. Ensure possible multiple swaps per interval
    # have been separated by the rank method first.
    inv=[10000,20000,40000,80000]
    mesh=np.array(parallel(at_offset,[(row,1/d,cut) for d in inv for row in top])).reshape(len(inv),len(top),-1)
    target=np.column_stack([top[:,5],top[:,8],top[:,19:25],abs(top[:,11]-top[:,12])])
    with h5py.File('runs/window.h5','w') as h:
        axes(h,charge=qs,photon=NS,logical=[0,1],line_index=NS[:-1],level_cut=[c[1] for c in CUTS],value=np.arange(cc.shape[1]),
             reciprocal_step=inv,maximum=np.arange(len(top)),observable=np.arange(mesh.shape[-1]),check_row=np.arange(len(cs)),check_field=np.arange(len(col)))
        for ix,k in enumerate(fields):
            put(h,k,rows[...,ix],'charge','photon','logical')
        put(h,'full_pull_MHz',1000*np.diff(rows[:,:,1,1]-rows[:,:,0,1],axis=1),'charge','line_index')
        axes(h,adaptive_charge=aq)
        put(h,'adaptive_rank',ar[:,:,:,0],'adaptive_charge','photon','logical')
        put(h,'adaptive_sep',ar[:,:,:,9],'adaptive_charge','photon','logical')
        table(h,'root',cs,col)
        table(h,'bare_root',b,['j','n','k','m','q'])
        table(h,'leading',top,col)
        put(h,'cutoff_check',cc,'level_cut','value')
        put(h,'cutoff_roots',checks,'level_cut','check_row','check_field')
        put(h,'mesh_check',mesh,'reciprocal_step','maximum','observable')
        put(h,'mesh_target',target,'maximum','observable')
        h.attrs.update(resonator_GHz=R,cutoffs=CUTS,fields=json.dumps(col))
    gap=top[:,7].reshape(-1,2)
    cap=top[top[:,1]<=12]
    c0=cap[cap[:,7].argmax()]
    mask=cs[:,7]>=1e-6
    report('window',n_roots=len(cs),adaptive_count=len(aq),rank_variation=fulljump,unassigned=len(miss)+len(extra),
           gap_MHz=gap,leading_at_12=c0,first_above=[int(n[0]+4) if len(n:=np.nonzero(np.max(gap,axis=1)>g)[0]) else -1 for g in (.025,.05,.075,.1,.2)],
           cutoff_steps=np.max(abs(np.diff(cc,axis=0)),axis=1),cutoff_gap_steps=np.max(abs(np.diff(np.array(checks)[:,:,7],axis=0)),axis=1),
           mesh_steps=np.max(abs(np.diff(mesh,axis=0)),axis=(1,2)),mesh_maxerr=np.max(abs(mesh-target),axis=(1,2)),
           mesh_steps_by_field=np.max(abs(np.diff(mesh,axis=0)),axis=1),n_resolved=mask.sum(),
           min_resolved_loss=np.min(cs[mask,13]),extreme_mean_loss=[cs[:,19].min(),cs[:,19].max()],
           min_q_leading=cap[:,5].min(),min_q=cs[cs[:,1]<=12,5].min(),min_q_including_13=cs[:,5].min(),
           coords_below04=int((cs[cs[:,1]<=12,5]<.04).sum()),max_higher_order=cs[cs[:,3]>4,7].max(),max_charge_shift=np.max(abs(cs[:,5]-b[:,4])),
           min_partner=cs[:,10].min(),max_center_imbalance=np.max(abs(cs[mask,11]-cs[mask,12])),
           gap_pull_scale=gap[-2].max(),peak_sampled=np.max(rows[:,:13,:,3],axis=(0,1)))
def show():
    with h5py.File('runs/window.h5') as h:
        fig,ax=panel('Four-photon transitions set the largest gaps at 7.25 GHz',r'Incoming photon index $n$',r'Largest minimum splitting $\Delta_{\rm min}/h$ (kHz)')
        n=h['leading_n'][::2]
        d=h['leading_gap_MHz'][:].reshape(-1,2)*1000
        for j,c,m in [(0,'#005e76','o'),(1,'#bf4527','s')]:
            ax.plot(n,d[:,j],marker=m,c=c,lw=2,ms=6,mfc='white' if not j else c,mew=1.6,label=rf'$|{j},n\rangle\,\to\,|{7+j},n-4\rangle$')
        ax.axhline(100,color='.25',ls='--',lw=1.25)
        ax.text(4,103,'100 kHz screen',fontsize=10)
        ax.legend(loc='upper left',bbox_to_anchor=(0,.82),fontsize=10)
        ax.set(xlim=(3.7,13.33),xticks=n,ylim=(0,125))
        fig.savefig('runs/gaps.png')
if __name__=='__main__':
    if '--summarize' in sys.argv:
        # Distinguish the lowest charge of all contacts from that of the leading four-photon pairs.
        with h5py.File('runs/window.h5') as h,open('runs/window.json') as f:
            info=json.load(f)
            u=h['root_n'][:]<=12
            q=h['root_q'][:]
            info.update(min_q_leading=h['leading_q'][:][h['leading_n'][:]<=12].min(),
                        min_q=q[u].min(),min_q_including_13=q.min(),coords_below04=int((q[u]<.04).sum()),
                        max_higher_order=h['root_gap_MHz'][:][h['root_m'][:]>4].max())
        report('window',**info)
        quit()
    if '--plot-only' not in sys.argv:produce()
    show()
