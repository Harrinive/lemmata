"""Charge-reflection parity and the four-absorption matrix element."""
from spectrum import *
R=7.25
SCALE=np.array([1.,.7,.5,.35,.25])
def checks(C,L,T):
    signs=[]
    forbidden=[]
    for q in (0.,.5):
        K=np.arange(-C,C+1+int(2*q))-q
        e,U=eigh_tridiagonal(4*EC*K*K,np.full(len(K)-1,-EJ/2),select='i',select_range=(0,8),lapack_driver='stebz')
        par=(U*U[::-1]).sum(0)
        X=U.T@(U*K[:,None])/N01
        signs.append(par)
        forbidden.append(np.max(abs(X[(par[:,None]*par[None,:])>0.])))
    res=[]
    for j in [0,1]:
        k=j+7
        det=lambda q:atom(q,C,L)[0][k]-atom(q,C,L)[0][j]-4*R
        z=brentq(det,0,.5)
        e,x,t=atom(z,C,L)
        v=x[j]
        for m in range(1,4):
            v=(v/(e[j]+m*R-e))@x
        d=2000*G**4*np.sqrt(24)*abs(v[k])
        factors=[]
        for ratio in SCALE:
            cut=(C,L,0,T)
            a,b=z-.012,z+.012
            def rank(q):return np.argmax(abs(eig(q,R,cut,g=G*ratio)[1][4*L+j]))
            l,u=rank(a),rank(b)
            v=center(a,b,4,j,min(l,u),u-l,R,cut,g=G*ratio)
            assert v[2]==k
            factors.append(v[7]/ratio**4)
        res.append([z,d,*factors])
    return np.array(signs),np.array(forbidden),np.array(res)
cuts=[(9,9,6),(11,10,8),(14,12,10),(22,22,15)]
def runner(c):return checks(*c)
signs,f,vals=map(np.array,zip(*parallel(runner,cuts)))
cc=np.column_stack((signs.reshape(4,-1),f,vals[:,:,:4].reshape(4,-1)))
err=abs(vals[-1,:,2:]-vals[-1,:,1:2])/vals[-1,:,1:2]
with h5py.File('runs/parity.h5','w') as h:
    axes(h,level_cut=[c[1] for c in cuts],level=np.arange(9),charge=[0,.5],logical=[0,1],ratio=SCALE,metric=np.arange(cc.shape[1]))
    put(h,'parity',signs,'level_cut','charge','level')
    put(h,'max_even_X',f,'level_cut','charge')
    put(h,'q_bare',vals[:,:,0],'level_cut','logical')
    put(h,'fourth_order_MHz',vals[:,:,1],'level_cut','logical')
    put(h,'scaled_splitting_MHz',vals[:,:,2:],'level_cut','logical','ratio')
    put(h,'cutoff_check',cc,'level_cut','metric')
    h.attrs.update(frequency_GHz=R,cuts=cuts)
report('parity',parity=signs[-1],parity_error=np.max(abs(abs(signs[-1])-1)),forbidden=f[-1],bare_q=vals[-1,:,0],
       scaled=vals[-1,:,2:],fourth_order=vals[-1,:,1],relative_errors=err,
       cutoff_steps=np.max(abs(np.diff(cc,axis=0)),axis=1))
