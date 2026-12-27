"""Frequency Hamiltonians H/h. N counts Cooper pairs and n counts photons."""
# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == true)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)
import os, json
from functools import lru_cache
import numpy as np
from scipy.linalg import eigh_tridiagonal
import h5py
EJ,EC,G=14.,.28,.1
WORKERS=min(5,len(os.sched_getaffinity(0)))
def trans(q,C=21,L=18):
    N=np.arange(-C,C+1,dtype=float)-q
    E,U=eigh_tridiagonal(4*EC*N*N,np.full(2*C,-EJ/2),select="i",select_range=(0,L-1),lapack_driver='stebz')
    X=U.T@(N[:,None]*U)
    return E-E[0],X,E[0]
N01=abs(trans(0,24,2)[1][0,1])
@lru_cache(256)
def atom(q,C=21,L=18):
    E,X,b=trans(q,C,L)
    return E,X/N01,EJ-b
def weak(E,X,r,g=G):
    d=E[:,None]-E[None,:]
    lt=(g*X)**2/(d-r)
    rt=(g*X)**2/(d+r)
    return lt.sum(1),(lt+rt).sum(1)
def axes(h,**vals):
    for k,v in vals.items():
        d=h.create_dataset(k,data=np.asarray(v,dtype='f8'))
        d.make_scale(k)
def put(h,name,x,*keys):
    d=h.create_dataset(name,data=np.asarray(x,dtype='f8'),compression='gzip' if np.size(x)>1000 else None)
    assert len(keys)==d.ndim
    for a,k in enumerate(keys):
        assert len(h[k])==d.shape[a],(name,d.shape,a,k)
        d.dims[a].attach_scale(h[k])
        d.dims[a].label=k
    assert np.isfinite(x).all(),name
    return d
def table(h,name,data,names):
    key=name+'_index'
    axes(h,**{key:np.arange(len(data))})
    for k,a in zip(names,np.asarray(data).T,strict=True):
        put(h,name+'_'+k,a,key)
def report(name,**kw):
    line=json.dumps(kw,default=lambda x:x.tolist(),allow_nan=False)
    with open('runs/'+name+'.json','w') as o:o.write(line+'\n')
    print(line,flush=True)
def panel(title,xlab,ylab):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':11,'axes.spines.right':False,'axes.spines.top':False,'axes.titlepad':12,
                         'axes.titleweight':'bold','legend.frameon':False,'savefig.dpi':195,'axes.axisbelow':True})
    fig,ax=plt.subplots(figsize=(7.4,4.45),layout='constrained')
    ax.set(xlabel=xlab,ylabel=ylab,title=title)
    ax.grid(axis='y',alpha=.22)
    return fig,ax
