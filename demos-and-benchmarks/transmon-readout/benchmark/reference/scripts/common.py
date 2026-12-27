"""Numerical and plotting conventions for the readout comparison."""
import os, json, textwrap
from pathlib import Path
import h5py
import numpy as np
from scipy.linalg import eigh_tridiagonal
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt

# ASSERT_CONVENTION(hamiltonian_factor == "2*pi*f")
# Frequencies are in GHz unless labelled, charge in Cooper pairs.
def transmon(q, cut=24):
    x = np.arange(-cut, cut+1, dtype=float)-q
    e, v = eigh_tridiagonal(1.12*x*x, np.full(2*cut,-7.0))
    return e, v, x

def source(key):
    return h5py.File(next(Path('sources').glob(key+'*.h5')), 'r')

def save(name, axes, outputs, **attrs):
    """Axes are explicit, including for square and complex-valued matrices."""
    with h5py.File('runs/'+name+'.h5','w') as h:
        h.attrs.update(attrs)
        for key, (values, unit) in axes.items():
            a = h.create_dataset('axes/'+key, data=np.asarray(values, float))
            a.make_scale(key)
            a.attrs['units'] = unit
        for key, (values, dims, unit) in outputs.items():
            data = np.asarray(values, np.complex128 if np.iscomplexobj(values) else np.float64)
            assert np.all(np.isfinite(data))
            d = h.create_dataset('results/'+key, data=data)
            paths = ['/axes/'+dim for dim in dims.split()]
            assert data.shape == tuple(len(h[p]) for p in paths)
            for i,p in enumerate(paths):
                d.dims[i].attach_scale(h[p])
                d.dims[i].label = p.split('/')[-1]
            d.attrs['axis_datasets'] = paths
            d.attrs['units'] = unit

def checks(cut, vals, tol, **metrics):
    v = np.array(vals, float)
    assert np.isfinite(v).all() and abs(v[-1]-v[-2]) < tol
    print('CONVERGENCE: '+json.dumps(dict(convergence_cutoffs=list(map(float,cut)),
          convergence_values=v.tolist(), convergence_tol=tol),allow_nan=False))
    print('METRICS_JSON: '+json.dumps({k:float(x) for k,x in metrics.items()},allow_nan=False))

blue, amber, ink, gray = '#005995', '#BC440A', '#122D44', '#576C7B'
mpl.rcParams.update({'font.size':13,'text.color':ink,'axes.labelcolor':ink,
    'xtick.color':ink,'ytick.color':ink,'axes.edgecolor':'#9FAFB9','axes.spines.top':False,
    'axes.spines.right':False,'mathtext.fontset':'dejavusans','legend.frameon':False,
    'legend.fontsize':11.5,'lines.linewidth':2.4,'axes.labelpad':6})

def panel(title, subtitle, xlabel, ylabel):
    fig, ax = plt.subplots(figsize=(9,5.65))
    fig.subplots_adjust(left=.134,right=.961,top=.782,bottom=.30)
    fig.text(.065,.91,title,weight='bold',fontsize=18.3)
    fig.text(.066,.845,subtitle,fontsize=12.2,color=gray)
    ax.set(xlabel=xlabel,ylabel=ylabel)
    ax.grid(axis='y',color='#DFE7EC',lw=.8)
    ax.set_axisbelow(True)
    return ax

def finish(name, ax, caption):
    ax.figure.text(.066,.104,caption,fontsize=12.3,linespacing=1.38,va='top')
    ax.figure.savefig('runs/'+name+'.png',dpi=190,facecolor='white')
    plt.close(ax.figure)
