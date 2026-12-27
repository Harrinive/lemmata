from spectrum import *
import sys
r=8.7
def one(job):
    n,k,cut,p,g=job
    a,b=(.215,.253) if k==5 else (.079,.117)
    L=cut[1]
    def rk(q):
        d,v=eig(q,r,cut,p,g=g)
        return int(np.argmax(abs(v[source(1,n,cut,p)])))
    x,y=rk(a),rk(b)
    row=center(a,b,n,1,min(x,y),y-x,r,cut,p,g)
    assert row[2]==k,(job,row)
    return np.r_[n if p is None else p, row]
def show():
    with h5py.File('runs/resonance.h5') as h:
        fig,ax=panel('Two-photon hybridization well below the exchange scale',r'Photon number $n$ or classical mean $\bar n$',r'Minimum splitting $\Delta_{\rm min}/h$ (MHz)')
        x=h['classical_power'][:]
        ax.plot(x,h['classical_gap_MHz'][:],lw=2.4,label=r'$1\to 5$, classical field',color='#a54221')
        for name,c,desc,m in [('pair','#d46819','two photons','o'),('triple','#006975','three photons','D')]:
            d=h[name+'_power'][:]
            ax.plot(d,h[name+'_gap_MHz'][:],ls='--',lw=1.4,marker=m,ms=6,color=c,label=r'$1\to '+str(int(h[name+'_k'][0]))+'$, '+desc+' (quantized)')
        ax.legend(loc='upper left',fontsize=10)
        ax.text(.97,.075,r'$f_r=8.70$ GHz,  $n_{\rm crit}\simeq 288$',ha='right',transform=ax.transAxes)
        ax.set(xticks=range(0,9),ylim=(-.11,3.68),xlim=(-.1,8.15))
        fig.savefig('runs/growth.png')
        fig,ax=panel('The excited state exchanges character with level 5',r'Offset charge $n_g$ (Cooper pairs)',r'Energy relative to crossing midpoint, $\delta E/h$ (MHz)')
        q=h['line_charge'][:]
        for j in range(2):
            e=h['line_freq'][:,j]
            c=ax.scatter(q,e,c=h['line_prob'][:,j],s=14,cmap='viridis',vmin=0,vmax=1)
        fig.colorbar(c,ax=ax,label=r'Weight on $|1,5\rangle$')
        ax.text(.96,.9,r'$f_r=8.70$ GHz, $n=5$',transform=ax.transAxes,ha='right')
        qm=h['pair_qmin'][3]
        ax.axvline(qm,ls=':',lw=1,c='.4')
        ax.set(xlim=(q[0],q[-1]))
        fig.savefig('runs/exchange.png')
if '--plot-only' in sys.argv:
    show()
    quit()
qstar=brentq(lambda q:atom(q)[0][5]-atom(q)[0][1]-2*r,0,.5)
e,x,_=atom(qstar)
coupling=abs(2*G**2*np.sum(x[1]*x[:,5]/(e[1]+r-e)))*1000
# C,L,M,T. All Fock numbers 0,...,T or Fourier components -M,...,T.
cuts=[(11,10,5,12),(14,14,7,14),(19,18,9,17),(23,22,11,20)]
def ladder(c):
    return [(n,k,c,None,G) for k in [5,8] for n in range(2 if k==5 else 3,9)]+[(0,5,(*c[:3],c[2]),p,G) for p in (1.,5.,8.)]
checks=np.array(parallel(one,sum((ladder(c) for c in cuts),[]))).reshape(len(cuts),-1,len(col)+1)
# columns of row with power prefix
def a(row,k):return row[...,col.index(k)+1]
def obs(x):return np.stack([a(x,s) for s in ['qmin','gap_MHz','mean_loss','mean_p3p','mean_p7p']],axis=-1)
cc=obs(checks).reshape(len(cuts),-1)
cut=cuts[-1]
fc=(*cut[:3],cut[2])
pair,triple=checks[-1,:7],checks[-1,7:13]
px=np.linspace(.125,8,64)
cl=np.array(parallel(one,[(0,5,fc,p,G) for p in px]))
lowG=np.array(parallel(one,[(2,5,cut,None,G*t) for t in (.25,.125,.0625)]+[(0,5,fc,2.,G*t) for t in (.25,.125,.0625)]))
coefs=a(lowG,'gap_MHz').reshape(2,3)/np.array([[2**.5],[2.]])/np.array([.25,.125,.0625])**2
def line(q):
    lo=int(a(pair[3],'rank'))
    e,v=eig(q,r,cut,idx=(lo,lo+1))
    return np.r_[e,v[source(1,5,cut,None)]**2]
z=a(pair[3],'qmin')
qs=z+np.linspace(-.004,.004,161)
ls=np.array(parallel(line,qs))
lines=(ls[:,:2]-ls[80,:2].mean())*1e3
# Left/right brackets on an independently offset grid, then stationary-point fit.
dz=.004
def mesh(K):
    q=z+dz*(np.arange(-K,K+1)+.37)/K
    y=np.array([line(qq) for qq in q[K-1:K+2]])
    gap=(y[:,1]-y[:,0])*1.e3
    a,b,c=gap**2
    shift=(a-c)/2/(a+c-2*b)
    qv=q[K]+shift*dz/K
    v=line(qv)
    return [qv,1.e3*(v[1]-v[0]),*v[2:]]
meshvals=np.array([mesh(k) for k in [4,8,16,32,64,128]])
with h5py.File('runs/resonance.h5','w') as h:
    for name,d in [('pair',pair),('triple',triple),('classical',cl),('weak',lowG)]:
        table(h,name,d,['power']+col)
    axes(h,line_charge=qs,branch=[0,1],level_cut=[c[1] for c in cuts],metric=np.arange(cc.shape[1]),intervals=[4,8,16,32,64,128],mesh_metric=np.arange(4))
    put(h,'line_freq',lines,'line_charge','branch')
    put(h,'line_prob',ls[:,2:],'line_charge','branch')
    put(h,'cutoff_check',cc,'level_cut','metric')
    put(h,'mesh_check',meshvals,'intervals','mesh_metric')
    h.attrs.update(bare_charge=qstar,perturbative_MHz=coupling)
ev0=eig(.15,r,fc,0.)[0]
zeroerr=np.max(abs(ev0-np.sort((np.arange(-fc[2],fc[3]+1)[:,None]*r+atom(.15,*fc[:2])[0]).ravel())))
report('resonance',bare_charge=qstar,second_order_MHz=coupling,scaled_gap=coefs,zero_drive_err=zeroerr,
    cutoff_delta=np.max(abs(np.diff(cc,axis=0)),axis=1),mesh_delta=np.max(abs(np.diff(meshvals,axis=0)),axis=1),
    q_pair=a(pair,'qmin'),MHz_pair=a(pair,'gap_MHz'),MHz_triple=a(triple,'gap_MHz'),
    q_triple=a(triple,'qmin'),q_F=a(cl[[7,39,63]],'qmin'),MHz_F=a(cl[[7,39,63]],'gap_MHz'),
    loss_pair=a(pair,'mean_loss'),p3_pair=a(pair,'mean_p3p'),p7_triple=a(triple,'mean_p7p'),
    at_five=pair[3],at_eight=triple[-1],sym_line=ls[80])
show()
