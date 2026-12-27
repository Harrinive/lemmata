"""Audit two archived cutoff sequences, resolving both sides of each gap threshold."""
from common import *
from doublet import center
import scipy.sparse as sp
from scipy.sparse.linalg import eigsh
name='05_limits'
freq=np.arange(7240,7321,10)/1000.
raw=json.load(open('sources/study05_summary.json'))
e,v,x=transmon(0.)
gs=[.1,.1/abs(v[:,0]@(x*v[:,1]))]
out={}
def add(key,data,unit='photons',dims='frequency'):
    out[key]=(np.array(data),dims,unit)
def dressed(fr,n,q,g,both=False):
    # Independent shift-invert solve. Sum all photon probabilities at fixed j.
    e,V,x=transmon(q,20)
    L,R=16,50
    e=e[:L]-e[0]
    X=V[:,:L].T@(x[:,None]*V[:,:L])
    m=np.sqrt(np.arange(1,R))
    h=sp.kronsum(sp.diags(e),sp.diags(fr*np.arange(R)),format='csc')
    h+=sp.kron(sp.diags([m,m],[-1,1]),g*X,format='csc')
    p=[]
    for j in (0,1):
        w,u=eigsh(h,k=6,sigma=fr*n+e[j]+.08,which='LM',tol=1.e-12,v0=np.ones(L*R))
        b=abs(u[n*L+j])**2
        assert b.max()>.36
        p.append(1.-np.sum(u[j::L,b.argmax()]**2))
    return (p[1],1.-b.max()) if both else p
errors=[];changes=[];margins=[];limits=[]
with source('study05') as h:
    levels=h['axes/n_t_cutoff'][:]
    mesh=h['axes/n_ng_mesh'][:]
    vals=h['results/conv_primary_gap_ghz'][:]*1e3
    add('gap_vs_levels',vals,'MHz','transmon_levels')
    add('gap_vs_grid',1e3*h['results/conv_primary_gap_vs_nng_ghz'][:],'MHz','charge_samples')
    add('cutoff_vs_grid',h['results/conv_primary_lp_vs_nng'][:],'photons','charge_samples')
    for cal,(axis,prefix,report,tag) in enumerate([
        ('f_r_ghz','quantized','quantized','charge'),('f_r_alt_prim_ghz','alt_g01','alt_g01','transition')]):
        f=h['axes/'+axis][:]
        ix=np.flatnonzero(np.isin(np.rint(f*1000),np.rint(freq*1000)))
        assert np.allclose(f[ix],freq,rtol=0,atol=1.e-10)
        lp,ff,dr,chi=[h['results/'+prefix+'_'+k][:][ix] for k in (
                'last_pass_0p50mhz','first_fail_0p50mhz','last_pass_dress15','chi1_n0_mhz')]
        joint=np.minimum(lp,dr)
        limits.append(joint)
        for key,vec in [('gap_cutoff',lp),('gap_failure',ff),('dressing_cutoff',dr),
                        ('dressing_failure',dr+1),('joint',joint)]:
            add(tag+'_'+key,vec)
        add(tag+'_pull',chi,'MHz')
        rec={round(p['fr_ghz'],5):p for p in raw['primary_band_'+report+'_report']['per_point']}
        tests=[]
        for i,fr in enumerate(freq):
            d=rec[round(fr,5)];q=d['ff05_detail']
            assert [lp[i],ff[i],dr[i],dr[i]+1]==[d[k] for k in ('q_lp05','q_ff05','q_lp_dress15','q_ff_dress15')]
            assert q['branch_j']==0 and q['partner_k']==7 and q['multiphoton_m']==4
            t=[]
            for n in [lp[i],ff[i]]:
                q0=q['ng_star']+.0019*(ff[i]-n)
                x0,gap,p,b,dist=center(fr,int(n),0,q0,gs[cal],16,49,.0012)
                assert min(b)>.35 and min(dist[7])>.35
                t.extend([x0,gap])
            assert t[1]<.5<=t[3],(fr,t)
            errors.append(abs(t[3]-q['gap_mhz']))
            margins.extend([.5-t[1],t[3]-.5])
            for n in [dr[i],dr[i]+1]:
                mat=np.stack([dressed(fr,int(n),ng,gs[cal]) for ng in np.linspace(0,.5,21)])
                small,big=[np.median(mat[::s],axis=0).max() for s in (2,1)]
                changes.append(abs(small-big))
                assert (big<=.15)==(n==dr[i]) and (small<=.15)==(n==dr[i]),(fr,n,small,big)
                t.extend([small,big])
            tests.append(t)
            print(tag,fr,'checked',np.round(t,7),flush=True)
        for j,(label,unit) in enumerate([('last_center','2e'),('last_gap','MHz'),
            ('first_center','2e'),('first_gap','MHz'),('last_median_11','1'),('last_median_21','1'),
            ('first_median_11','1'),('first_median_21','1')]):
            add(tag+'_'+label,np.array(tests)[:,j],unit)
# Distinguish reduced-level dressing from the full product-state deficit.
charges=np.linspace(0,.5,101)
compare=np.array([dressed(7.26,25,q,gs[1],both=True) for q in charges])
reduced,product=np.median(compare,axis=0)
print('median deficits',reduced,product,flush=True)
assert reduced < .15 < product
add('level_deficit',compare[:,0],'1','offset_charge')
add('product_deficit',compare[:,1],'1','offset_charge')
with source('check') as h:
    j=np.flatnonzero(np.isclose(h['axes/gap_threshold_MHz'][:],.5))[0]
    rpt=h['results/prim_last_safe'][[8,12],j]
    assert np.allclose(h['axes/f_primary_GHz'][[8,12]],freq[[1,6]])
    assert np.all(rpt==out['charge_gap_cutoff'][0][[1,6]])
assert max(errors)<.001
save(name,dict(offset_charge=(charges,'2e'),frequency=(freq,'GHz'),transmon_levels=(levels,'states'),charge_samples=(mesh,'points')),
     out,gap_limit_MHz=.5,dressing_limit=.15,charge_GN_MHz=100.,transition_GN_MHz=gs[1]*1000)
ax=panel('The limiting mechanism changes across the samples',
 r'Quantized field   ·   □  Gap below 0.50 MHz   ·   ●  Median dressing at most 15%',
 r'Resonator frequency $f_r$ (GHz)','Last passing Fock index')
for tag,color in [('transition',amber),('charge',blue)]:
    ax.scatter(freq,out[tag+'_gap_cutoff'][0],marker='s',s=155,facecolor='none',lw=1.9,edgecolor=color)
    ax.scatter(freq,out[tag+'_dressing_cutoff'][0],s=35,color=color)
ax.text(7.238,22.9,r'$G_N=100$ MHz',color=blue,weight='bold')
ax.text(7.238,26.85,r'$G_{01}=100$ MHz',color=amber,weight='bold')
ax.set(xticks=freq,yticks=[20,21,22,24,25,26],xlim=(7.235,7.325),ylim=(19.4,27.6))
ax.tick_params(axis='x',labelsize=11)
finish(name,ax,'Dressing limits the first two samples. At the next five, both tests give the same\ncutoff. The four-photon resonance limits the last two. Each test stops at first failure.')
checks(levels,vals,1e-5,level_deficit=reduced,product_deficit=product,common_charge=min(limits[0]),common_transition=min(limits[1]),
       max_gap_discrepancy_MHz=max(errors),minimum_gap_margin_MHz=min(margins),
       max_dressing_mesh_difference=max(changes),replica_cutoff_min=min(rpt))
