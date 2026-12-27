"""Diagonalize either integer cavity manifolds or the time-independent Fourier matrix."""
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)
from circuit import *
from scipy.linalg import eigh
from scipy.optimize import brentq, minimize_scalar
from multiprocessing import get_context
def parallel(fn,jobs):
    with get_context("fork").Pool(WORKERS) as pool:
        return list(pool.imap(fn,jobs,chunksize=1))
def hamiltonian(q,r,cut,power=None,g=G):
    C,L,M,T=cut
    E,X,_=atom(q,C,L)
    # Floquet |j,s> has periodic factor exp(+i 2pi s f_r t). Extended zone.
    s=np.arange(-M if power is not None else 0,T+1)
    amp=np.sqrt(s[1:]) if power is None else np.full(len(s)-1,np.sqrt(power))
    H=np.diag((E[None,:]+r*s[:,None]).ravel())
    w=H.reshape(len(s),L,len(s),L)
    ii=np.arange(len(s)-1)
    w[ii+1,:,ii,:]=w[ii,:,ii+1,:]=amp[:,None,None]*(g*X)
    return H
def eig(q,r,cut,power=None,idx=None,g=G):
    H=hamiltonian(q,r,cut,power,g)
    if idx is None:
        return eigh(H.T,check_finite=False,overwrite_a=True,driver="evd")
    return eigh(H.T,subset_by_index=idx,check_finite=False,overwrite_a=True,driver="evr")
def source(j,n,cut,power):
    return (n if power is None else cut[2])*cut[1]+j
def features(v,j,L,bar=None):
    p=(v.reshape(-1,L)**2).sum(0)
    return np.array([1-p[j],p[1-j],p[2],p[3:].sum(),p[6:].sum(),p[7:].sum()])
def label(q,r,cut,ns,power=None,g=G):
    e,v=eig(q,r,cut,power,g=g)
    js=np.array([[source(j,n,cut,power) for j in [0,1]] for n in ns])
    rank=np.argmax(abs(v[js]),axis=-1)
    amp=v[js,rank]**2
    pop=np.array([[features(v[:,i],j,cut[1]) for j,i in enumerate(pair)] for pair in rank])
    delta=np.minimum(e[rank+1]-e[rank],e[rank]-e[np.maximum(rank-1,0)])
    delta[rank==0]=e[1]-e[0]
    return np.concatenate((rank[:,:,None],e[rank,None],amp[:,:,None],pop,delta[:,:,None]),axis=-1)
def crossings(qs,rows):
    jumps=np.diff(rows[:,:,:,0],axis=0).astype(int)
    return [(qs[i],qs[i+1],int(n),int(j),int(min(rows[i,n,j,0],rows[i+1,n,j,0])),int(jumps[i,n,j])) for i,n,j in zip(*np.nonzero(jumps))]
def center(q0,q1,n,j,lo,jump,r,cut,power=None,g=G,trace=False):
    # Inside a rank swap, rotate the pair into the bare-source projection and its
    # orthogonal partner. Their diagonal difference changes sign through resonance.
    L=cut[1]
    src=source(j,n,cut,power)
    cache={}
    def pair(q):
        if q not in cache:
            e,V=eig(q,r,cut,power,(lo,lo+1),g)
            a,b=V[src,:]**2
            d=e[1]-e[0]
            cache[q]=(d*(a-b)/(a+b),d,e,V)
        return cache[q]
    def dif(q):return pair(q)[0]
    assert abs(jump)==1,(q0,q1,n,j,lo,jump)
    z=brentq(dif,q0,q1,xtol=3e-15,rtol=1e-15)
    det,D,e,V=pair(z)
    slope=(dif(min(z+1.e-6,q1))-dif(max(z-1.e-6,q0)))/(min(z+1.e-6,q1)-max(z-1.e-6,q0))
    # Minimize exact pair spacing independently of the equal-weight center.
    # A scaled local coordinate removes the relative tolerance of bounded.
    w=min(.3*(q1-q0),max(.05*abs(D/slope),1e-10),z,.5-z)
    if D>1.e-9 and w>1.e-12:
        f=lambda t:pair(z+w*t)[1]**2
        # Parabolic interpolation with shrinking bracket
        y=z
        for scale in (1.,.05):
            h=w*scale
            a,b,c=[pair(y+p*h)[1]**2 for p in (-1,0,1)]
            if a+c>2*b:
                y+=np.clip((a-c)/(2*(a+c-2*b)),-1,1)*h
        zm=min([z,y],key=lambda v:pair(v)[1])
    else:zm=z
    gap=pair(zm)[1]
    # Orthogonal combination within the pair after removing source projection
    v=V@np.array([-V[src,1],V[src,0]])/np.linalg.norm(V[src])
    p=v.reshape(-1,L)**2
    l,k=np.unravel_index(p.argmax(),p.shape)
    m=src//L-l
    amps=V[src]**2
    pops=np.stack([features(v,j,L) for v in V.T])
    lower=pops[0] if amps[0]>=amps[1] else pops[1]
    if trace:print('trace',z,zm,D,gap,slope,amps,pops)
    return np.array([j,n,k,m,lo,z,zm,1000*gap,1000*D,slope,p.max(),*amps,*lower,*pops.mean(0),len(cache)])
col='j n k m rank q qmin gap_MHz equal_MHz slope partner_weight bare_lo bare_hi loss flip p2 p3p p6p p7p mean_loss mean_flip mean_p2 mean_p3p mean_p6p mean_p7p calls'.split()
