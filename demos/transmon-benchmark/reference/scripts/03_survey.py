"""Compare charge refinement with a fixed-charge Floquet scan."""
from common import *
name='03_survey'
with source('study03') as h:
    f,levels,ng=[h['axes/'+k][:] for k in ('f_r_ghz','n_levels_cutoff','n_ng_mesh')]
    g,z,dr,chi=[h['results/'+k][:] for k in ('last_pass_cont_ng_0p50mhz',
       'last_pass_fixed_ng0_0p50mhz','last_pass_dressing_15pct','chi1_low_power_mhz')]
    v,w=[h['results/conv_primary_gap_vs_'+k+'_ghz'][:]*1000 for k in ['nlevels','nng']]
    cap=float(h.attrs['nbar_scan_cap'])
j=(np.rint(1e3*f)>=5800)&(np.rint(1e3*f)<=8000)
f,g,z,dr,chi=[a[j] for a in (f,g,z,dr,chi)]
band=(np.round(f,3)>=7.24)&(np.round(f,3)<=7.32)
i=np.argmin(abs(f-7))
assert g[i]==6 and z[i]==cap and band.sum()==5
save(name,dict(frequency=(f,'GHz'),transmon_levels=(levels,'levels'),charge_samples=(ng,'points')),
    dict(charge_refined_limit=(g,'frequency','photons'),zero_charge_limit=(z,'frequency','photons'),
    typical_dressing_limit=(dr,'frequency','photons'),cavity_pull=(chi,'frequency','MHz'),
    gap_vs_levels=(v,'transmon_levels','MHz'),gap_vs_mesh=(w,'charge_samples','MHz')),
    scan_limit=cap,charge_MHz=100.,gap_threshold_MHz=.5)
ax=panel('Fixing charge at zero hides resonances',
    r'Floquet survey   ·   $G_N=100$ MHz   ·   Gap threshold 0.50 MHz   ·   Scan stops at 50',
    r'Resonator frequency $f_r$ (GHz)',r'Last passing $\bar n$ sample')
ax.scatter(f,z,facecolors='none',edgecolors=gray,s=36,label='Zero charge',lw=1.3)
ax.scatter(f,g,color=ink,s=16,label='Refined charge')
ax.scatter(f[band],g[band],color=blue,s=29,marker='D',lw=.6,edgecolor='white',label='Selected samples')
ax.set(xlim=(5.76,8.04),ylim=(-2,63),yticks=[0,10,20,30,40,50],xticks=np.arange(5.8,8.05,.2))
ax.tick_params(axis='x',labelsize=11)
ax.legend(loc='lower left',bbox_to_anchor=(0,.838),ncol=3,facecolor='white',frameon=False,edgecolor='none',framealpha=.96,columnspacing=1)
finish(name,ax,'Changing charge brings additional levels into resonance. The cluster near 7.3 GHz\nmerits a quantized check. Points at 50 give lower bounds on the cutoff.')
checks(ng,w,.0001,level_error_MHz=abs(v[-1]-v[-2]),zero_charge_bound=z[i],
       refined_at_7GHz=g[i],selected_min=g[band].min(),selected_max=g[band].max())
