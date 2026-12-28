"""Locate two subthreshold crossings using local gap minima."""
from common import *
from doublet import pair,center
name='04_crossing'
e,v,x=transmon(0.)
g=.1/abs(v[:,0]@(x*v[:,1]))
cuts=[14,18,24]; dims=[43,54,65]
def trace(n,j,q,g0):
    t=[center(7.25,n,j,q,g0,c,r) for c,r in zip(cuts,dims)]
    print(n,t[-1][:4],flush=True)
    return np.array([[q0,gap,*p] for q0,gap,p,b,w in t])
a=trace(21,0,.17659,.1)
b=trace(15,1,.41628,g)
q=a[-1,0]
off=np.linspace(-.0002,.0002,81)
rows=[pair(7.25,21,0,q+t) for t in off]
p=np.stack([t[1] for t in rows])
gap=np.array([t[0] for t in rows])
assert min(a[-1,2:].min(),b[-1,2:].min())>.45
ends=[0,-1]
product_states=[(0,21),(7,17)]
partner_level,partner_photons=product_states[1]
endpoint_weights=[]
for k in ends:
    partner_gap,partner_weight,partner_overlap,_=pair(7.25,partner_photons,partner_level,q+off[k])
    assert np.isclose(partner_gap,gap[k],rtol=0,atol=1.e-6)
    assert np.allclose(partner_weight,p[k],rtol=0,atol=1.e-9)
    endpoint_weights.append(np.column_stack([rows[k][2],partner_overlap]))
endpoint_weights=np.stack(endpoint_weights)
assert np.all(endpoint_weights.max(axis=2)>.5)
assert np.array_equal(endpoint_weights.argmax(axis=2),[[0,1],[1,0]])
save(name,dict(charge_displacement=(off,'2e'),charge_cutoff=(cuts,'2e'),
     endpoint_charge_displacement=(off[ends],'2e'),eigenstate_energy_order=(range(2),'index')),dict(
     lower_high_weight=(p[:,0],'charge_displacement','1'),
     upper_high_weight=(p[:,1],'charge_displacement','1'),
     splitting=(gap,'charge_displacement','MHz'),photon_dimension=(dims,'charge_cutoff','states'),
     **{f'endpoint_overlap_{j}_{n}':(endpoint_weights[:,:,k],'endpoint_charge_displacement eigenstate_energy_order','1')
        for k,(j,n) in enumerate(product_states)},
     **{k+'_'+s:(t[:,j],'charge_cutoff',unit) for k,t in [('charge',a),('transition',b)]
        for j,(s,unit) in enumerate([('center','2e'),('gap','MHz'),('lower','1'),('upper','1')])}),
     frequency_GHz=7.25,charge_meaning_n=21,transition_meaning_n=15,reference_charge=q)
ax=panel('Eigenstate mixing at the avoided crossing',
 r'Offset charge $n_g-n_g^*$ ($10^{-6}$ Cooper pairs)',r'$P_{\geq 3}$ (%)')
for branch,(label,color,style) in enumerate([
        ('Lower eigenstate',blue,'-'),('Upper eigenstate',amber,'--')]):
    ax.plot(off*1e6,p[:,branch]*100,color=color,ls=style,label=label)
    for end,k in enumerate(ends):
        j,n=product_states[endpoint_weights[end,branch].argmax()]
        shift,align=(-6,'right') if end==0 else (6,'left')
        ax.annotate(rf'$|{j},{n}\rangle$',(off[k]*1e6,p[k,branch]*100),
            xytext=(shift,0),textcoords='offset points',color=color,ha=align,va='center')
ax.set(xlim=(-255,255),ylim=(-3,103),xticks=range(-200,201,100))
ax.legend(loc='upper center')
finish(name,ax)
checks(cuts,a[:,1],.00001,charge_center=q,charge_gap_MHz=a[-1,1],transition_center=b[-1,0],
      transition_gap_MHz=b[-1,1],transition_drift_MHz=abs(b[-1,1]-b[-2,1]),
      charge_lower=a[-1,2],charge_upper=a[-1,3],transition_lower=b[-1,2],transition_upper=b[-1,3],
      minimum_endpoint_product_overlap=endpoint_weights.max(axis=2).min())
