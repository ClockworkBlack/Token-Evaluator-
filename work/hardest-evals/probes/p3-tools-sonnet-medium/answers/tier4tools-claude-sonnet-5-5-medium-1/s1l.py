import json,sys
def lll(b):
    n=len(b)
    dot=lambda x,y:sum(p*q for p,q in zip(x,y))
    b=[None]+b
    d=[0]*(n+1);d[0]=1
    lam=[[0]*(n+1) for _ in range(n+1)]
    d[1]=dot(b[1],b[1])
    k=2;kmax=1
    def red(k,l):
        if 2*abs(lam[k][l])>d[l]:
            q=(2*lam[k][l]+d[l])//(2*d[l])
            b[k]=[x-q*y for x,y in zip(b[k],b[l])]
            lam[k][l]-=q*d[l]
            for i in range(1,l): lam[k][i]-=q*lam[l][i]
    while k<=n:
        if k>kmax:
            kmax=k
            for j in range(1,k+1):
                u=dot(b[k],b[j])
                for i in range(1,j):
                    u=(d[i]*u-lam[k][i]*lam[j][i])//d[i-1]
                if j<k: lam[k][j]=u
                else: d[k]=u
        red(k,k-1)
        if 4*d[k]*d[k-2]<3*d[k-1]**2-4*lam[k][k-1]**2:
            b[k],b[k-1]=b[k-1],b[k]
            for j in range(1,k-1): lam[k][j],lam[k-1][j]=lam[k-1][j],lam[k][j]
            l=lam[k][k-1]
            B=(d[k-2]*d[k]+l*l)//d[k-1]
            for i in range(k+1,kmax+1):
                t=lam[i][k]
                lam[i][k]=(d[k]*lam[i][k-1]-l*t)//d[k-1]
                lam[i][k-1]=(B*t+l*lam[i][k])//d[k]
            d[k-1]=B
            k=max(2,k-1)
        else:
            for l in range(k-2,0,-1): red(k,l)
            k+=1
    return b[1:]
K=int(sys.argv[1])
dd=json.load(open(f'p1/level{K}.json'));a=dd['numbers'];T=dd['target'];n=len(a)
N=int(sys.argv[2]) if len(sys.argv)>2 else 8
rows=[]
for i in range(n):
    r=[0]*(n+1);r[i]=2;rows.append(r+[2*N*a[i]])
rows.append([1]*n+[0,2*N*T]) if False else None
rows.append([1]*n+[2*N*T])
# rows have n+1 entries each? fix: first n rows are n coords + last
rows=[r[:n]+[r[-1]] for r in rows]
B=lll(rows)
for v in B:
    if v[-1]==0 and all(abs(x)==1 for x in v[:n]):
        for s in (1,-1):
            S=[i for i in range(n) if v[i]==s]
            if sum(a[i] for i in S)==T:
                json.dump({"indices":S},open(f'p1/solution_level{K}.json','w'));print('found');sys.exit()
print('none')
print(len(B),[ (max(abs(x) for x in v[:n]),v[-1]) for v in B][:10])
