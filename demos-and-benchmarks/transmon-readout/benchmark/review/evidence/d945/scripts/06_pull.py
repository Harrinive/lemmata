"""Compare the dressed pull and typical admixture in a representative device."""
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
ax=panel('The cavity pull persists as dressing grows',
    r'7.26 GHz   ·   $G_N=100$ MHz   ·   Median over offset charge   ·   Vacuum pull magnitude 2.27 MHz',
    r'Fock index $n$','Fraction (%)')
ax.plot(n,dr*100,color=ink,label='Dressing')
ax.plot(n,loss*100,ls='--',color=gray,label='Loss of pull magnitude')
ax.axhline(15,color=ink,ls=':',lw=1.5)
ax.text(.6,15.7,'Dressing threshold',fontsize=11)
ax.legend(loc='upper left')
ax.set(ylim=(-1,25),xlim=(0,35))
finish(name,ax,'The qubit branches acquire weight in other levels before their cavity frequencies\nbecome much less distinguishable. The pull alone would miss the dressing limit.')
checks(t,1e3*cv,1.e-5,pull0_MHz=chi[0],pull9_MHz=chi[9],pull21_MHz=chi[21],
       dressing21=dr[21],dressing22=dr[22],loss21=loss[21],level2_at21=p2[21])
