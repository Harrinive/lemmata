"""Sparse full charge-photon Hamiltonian, using an energy shift near a bare state."""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import eigsh
from scipy.optimize import minimize_scalar
from common import transmon
from functools import lru_cache

def pair(fr,n,a,q,g=.1,cut=18,nr=47):
    e,v,x=transmon(q,cut)
    ht=sp.diags([np.full(2*cut,-7.),1.12*x*x,np.full(2*cut,-7.)],[-1,0,1])
    m=np.sqrt(np.arange(1,nr))
    h=sp.kronsum(ht,sp.diags(fr*np.arange(nr)),format='csc')
    h+=sp.kron(sp.diags([m,m],[-1,1]),sp.diags(g*x),format='csc')
    w,u=eigsh(h,k=7,sigma=fr*n+e[a]+.07,which='LM',v0=np.ones(h.shape[0]),tol=1.e-13)
    psi=u.reshape(nr,len(x),-1)
    bare=(v[:,a]@psi[n])**2
    j=bare.argmax()
    y=np.argsort(abs(w-w[j]))[:2]
    y=y[np.argsort(w[y])]
    ampl=np.einsum("rmt,mu->rut",psi[:,:,y],v[:,:9])
    high=1.-(ampl[:,:3,:]**2).sum(axis=(0,1))
    return np.diff(w[y])[0]*1e3,high,bare[y],(ampl**2).sum(axis=0)
def center(fr,n,a,q,g=.1,cut=18,nr=47,width=.00025):
    trial=lru_cache(None)(lambda dx:pair(fr,n,a,q+dx,g,cut,nr))
    best=minimize_scalar(lambda dx:trial(dx)[0]**2,bounds=(-width,width),
                         method='bounded',options=dict(xatol=2e-12))
    assert best.success and abs(best.x)<.999*width
    return (q+best.x,*trial(best.x))
