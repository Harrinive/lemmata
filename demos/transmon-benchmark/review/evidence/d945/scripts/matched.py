"""Matched Duffing control for the same mean photon axis as the cosine scan."""
from common import *
import sys
sys.path.insert(0,str(Path('sources/method').resolve()))
from study02_duffing_vs_cosine import floquet_sweep_duffing
with source('study02') as h:
    grid=h['axes/n_bar'][:]
    old=h['results/duffing_leak3_state1'][:]
e,v,x=transmon(0.)
cuts=[8,12,16,20]
mat=np.array([floquet_sweep_duffing(7.,grid,e[1]-e[0],e[2]+e[0]-2*e[1],
                 .1*abs(v[:,0]@(x*v[:,1])),L,128)['leak3_1'] for L in cuts])
ix=np.flatnonzero(grid==6.5)[0]
save('02_control',dict(mean_photons=(grid,'photons'),transmon_levels=(cuts,'states')),
    dict(upper_weight=(mat[-1],'mean_photons','1'),weight_vs_levels=(mat,'transmon_levels mean_photons','1')),
    drive_GHz=7.,charge_MHz=100.,model='Duffing')
checks(cuts,mat[:,ix],1e-6,duffing_weight=mat[-1,ix],archived_difference=abs(mat[-1,ix]-old[ix]),
       max_change_to_12=np.max(abs(mat[-1,:25]-mat[-2,:25])))
