from spectrum import *
import time
def scan(args):
    q,r,cut,n,p=args
    return label(q,r,cut,np.arange(n+1),p)
def resolve(args):return center(*args)
if __name__=='__main__':
    res=[]
    for r,n,p,cut in [(8.7,8,None,(15,14,0,15)),(7.25,14,None,(17,19,0,21)),(7.25,0,11.,(17,19,9,6)),(8.7,0,5.,(16,15,6,6))]:
        start=time.time()
        qs=np.linspace(0,.5,45)
        rows=np.array(parallel(scan,[(q,r,cut,n,p) for q in qs]))
        cr=crossings(qs,rows)
        print(r,n,p,'grid',len(cr),'jumps, time',time.time()-start)
        print('max sampled losses %',np.round(100*rows[:,:,:,3].max(0),2).T)
        print('median %',np.round(100*np.median(rows[:,:,:,3],axis=0),2).T)
        if n:print('pull',np.round(np.median(np.diff(rows[:,:,1,1]-rows[:,:,0,1])*1000,0),3))
        for x in cr:
            if abs(x[5])>1: print('mult',x)
        take=[(*x,r,cut,p) for x in cr if abs(x[5])==1 and x[2] in (0,2,3,4,6,8,11,14)]
        cen=np.array(parallel(resolve,take))
        print('total time',time.time()-start)
        for c in cen:
            print('%d,%d -> %d,-%d   q=%.8f  gap %10.6g MHz   partner %.2f   sum %.3f  loss %.3f'%( *c[:4], c[5],c[7],c[10],sum(c[11:13]),c[13]))
        res.append([len(cr),cen[:,7].max(),np.median(rows[:,-1,1,3])])
    with h5py.File('runs/pilot_res.h5','w') as h:table(h,'pilot',res,['swaps','gap_MHz','median_loss1'])
    report('pilot_res',pilot=res)
