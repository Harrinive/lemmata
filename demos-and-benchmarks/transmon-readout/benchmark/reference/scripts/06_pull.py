"""Compare the resonator frequency contrast and typical admixture."""
from common import *
name='06_pull'
with source('study06') as h:
    n,t=h['axes/fock_n'][:],h['axes/n_t_cutoff'][:]
    chi,dr,p2,p3,cv=[h['results/'+k][:] for k in ('prim_chi1_typ_mhz',
        'prim_comp_infid_typ','prim_p2_1_typ','prim_leak3_typ','conv_prim_chi1_n20_ghz')]
    fr=h.attrs['f_primary_ghz']
assert np.isclose(fr,7.26) and n[np.flatnonzero(dr>.15)[0]]==22
with h5py.File('runs/05_limits.h5') as h:
    assert h['results/charge_dressing_cutoff'][2]==21
loss=1-abs(chi/chi[0])
save(name,dict(fock_index=(n,'photons'),transmon_levels=(t,'states')),dict(
    cavity_pull=(chi,'fock_index','MHz'),loss_of_contrast=(loss,'fock_index','1'),
    dressing=(dr,'fock_index','1'),level_two_in_excited=(p2,'fock_index','1'),
    upper_weight=(p3,'fock_index','1'),pull_vs_levels=(1e3*cv,'transmon_levels','MHz')),
    frequency_GHz=fr,charge_MHz=100.)
ax=panel('State dressing and resonator contrast',
    r'Fock index $n$','Fraction (%)')
ax.plot(n,dr*100,color=blue,label=r'Dressing $D(n)$')
ax.plot(n,loss*100,ls='--',color=amber,
    label=(r'$1-|\widetilde{\chi}_1(n)/\widetilde{\chi}_1(0)|$' '\n'
           r'$\widetilde{\chi}_1(n)=\mathrm{median}_{n_g}[f_r^{(1)}(n)-f_r^{(0)}(n)]$'))
ax.axhline(15,color=gray,ls=':',lw=1.5,label='Historical 15% dressing screen')
ax.legend(loc='upper left')
ax.set(ylim=(-1,25),xlim=(0,35))
finish(name,ax)
checks(t,1e3*cv,1.e-5,pull0_MHz=chi[0],pull9_MHz=chi[9],pull21_MHz=chi[21],
       dressing21=dr[21],dressing22=dr[22],loss21=loss[21],level2_at21=p2[21])
