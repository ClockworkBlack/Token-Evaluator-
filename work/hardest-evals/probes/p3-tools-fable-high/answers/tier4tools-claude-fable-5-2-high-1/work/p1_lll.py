import json,sys,time
def lll(b,num=99,den=100,tlimit=1e9):
    t0=time.time()
    n=len(b)
    D=[1]+[0]*n
    lam=[[0]*n for _ in range(n)]
    k=1;kmax=0
    D[1]=sum(x*x for x in b[0])
    it=0
    while k<n:
        it+=1
        if it%2000==0:
            print('it',it,'k',k,round(time.time()-t0,1),flush=True)
            if time.time()-t0>tlimit: return False
        if k>kmax:
            kmax=k
            bk=b[k];lk=lam[k]
            for j in range(k+1):
                u=sum(x*y for x,y in zip(bk,b[j]))
                lj=lam[j]
                for i in range(j):
                    u=(D[i+1]*u-lk[i]*lj[i])//D[i]
                if j<k: lk[j]=u
                else: D[k+1]=u
        lk=lam[k]
        # red(k,k-1)
        l=k-1;dl=D[l+1]
        if 2*abs(lk[l])>dl:
            q=(2*lk[l]+dl)//(2*dl)
            bl=b[l]
            b[k]=[x-q*y for x,y in zip(b[k],bl)]
            lk[l]-=q*dl
            ll=lam[l]
            for i in range(l): lk[i]-=q*ll[i]
        if den*D[k+1]*D[k-1]<num*D[k]*D[k]-den*lk[k-1]*lk[k-1]:
            b[k],b[k-1]=b[k-1],b[k]
            lk1=lam[k-1]
            for j in range(k-1): lk[j],lk1[j]=lk1[j],lk[j]
            l=lk[k-1]
            Dk=D[k];Dk1=D[k+1]
            B=(D[k-1]*Dk1+l*l)//Dk
            for i in range(k+1,kmax+1):
                li=lam[i]
                t=li[k]
                li[k]=(Dk1*li[k-1]-l*t)//Dk
                li[k-1]=(B*t+l*li[k])//Dk1
            D[k]=B
            k=max(1,k-1)
        else:
            for l in range(k-2,-1,-1):
                dl=D[l+1]
                if 2*abs(lk[l])>dl:
                    q=(2*lk[l]+dl)//(2*dl)
                    bl=b[l]
                    b[k]=[x-q*y for x,y in zip(b[k],bl)]
                    lk[l]-=q*dl
                    ll=lam[l]
                    for i in range(l): lk[i]-=q*ll[i]
            k+=1
    return True
def check(b,a,T,n):
    for v in b:
        if v[n]!=0: continue
        if all(abs(x)==1 for x in v[:n]):
            for sg in (1,-1):
                idx=[i for i in range(n) if v[i]*sg==1]
                if idx and sum(a[i] for i in idx)==T: return idx
    return None
if __name__=='__main__':
    k=int(sys.argv[1]);tl=float(sys.argv[2])
    d=json.load(open('p1/level%d.json'%k))
    a=d['numbers'];T=d['target'];n=len(a)
    K=4*n
    b=[[2*(i==j) for j in range(n)]+[K*a[i]] for i in range(n)]
    b.append([1]*n+[K*T])
    ok=lll(b,tlimit=tl)
    json.dump(b,open('work/p1_basis%d.json'%k,'w'))
    print('lll done',ok,flush=True)
    idx=check(b,a,T,n)
    if idx:
        json.dump({'indices':idx},open('p1/solution_level%d.json'%k,'w'));print('found',k)
    else: print('notfound',k)
