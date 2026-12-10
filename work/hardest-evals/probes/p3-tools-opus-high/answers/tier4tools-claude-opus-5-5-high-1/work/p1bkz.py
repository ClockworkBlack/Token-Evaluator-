import json,sys,time,subprocess,random,math
base='/tmp/tbr-eval-wzq5re6b/p1/'

def lll(B, delta=0.99, start=1, deadline=1e18):
  n=len(B)
  G=[[0]*n for _ in range(n)]
  for i in range(n):
    for j in range(i+1):
      G[i][j]=G[j][i]=sum(x*y for x,y in zip(B[i],B[j]))
  mu=[[0.0]*n for _ in range(n)]; r=[[0.0]*n for _ in range(n)]; c=[0.0]*n
  def gso(k):
    rk=r[k]; muk=mu[k]; Gk=G[k]
    for j in range(k):
      s=float(Gk[j]); muj=mu[j]
      for l in range(j): s-=muj[l]*rk[l]
      rk[j]=s; muk[j]=s/c[j]
    s=float(Gk[k])
    for j in range(k): s-=muk[j]*rk[j]
    c[k]=s
  start=max(1,start)
  for i in range(start): gso(i)
  k=start; it=0
  while k<n:
    it+=1
    if (it&1023)==0 and time.time()>deadline: raise TimeoutError
    while True:
      gso(k)
      big=False; muk=mu[k]
      for j in range(k-1,-1,-1):
        if abs(muk[j])>0.5:
          q=round(muk[j])
          if abs(q)>(1<<24): big=True
          Bk=B[k]; Bj=B[j]
          B[k]=[a-q*b for a,b in zip(Bk,Bj)]
          Gk=G[k]; Gj=G[j]
          gkk=Gk[k]-2*q*Gk[j]+q*q*Gj[j]
          for i in range(n):
            if i!=k:
              v=Gk[i]-q*Gj[i]; Gk[i]=v; G[i][k]=v
          Gk[k]=gkk
          muj=mu[j]
          for l in range(j): muk[l]-=q*muj[l]
          muk[j]-=q
      if not big: break
    if G[k][k]==0:
      del B[k]; del G[k]
      for row in G: del row[k]
      del mu[k]; del r[k]; del c[k]; n-=1
      continue
    if delta*c[k-1] > c[k]+mu[k][k-1]**2*c[k-1]:
      B[k-1],B[k]=B[k],B[k-1]
      G[k-1],G[k]=G[k],G[k-1]
      for row in G: row[k-1],row[k]=row[k],row[k-1]
      k=max(k-1,1)
      if k==1: gso(0)
    else:
      k+=1
  return B,mu,c

def enum(mu,c,j,bs,R):
  # find coefficient vector x (len bs) minimizing projected norm in block [j,j+bs) below R
  k=bs
  best=None; bestn=R
  x=[0]*k; ctr=[0.0]*k; dx=[0]*k; ddx=[0]*k; l=[0.0]*(k+1)
  i=k-1
  x[i]=1; ctr[i]=0.0; dx[i]=1; ddx[i]=1  # start with x[last]=1? do standard
  # standard SE enumeration starting at x=(1,0,...,0)
  x=[0]*k; x[0]=1
  l=[0.0]*(k+1)
  dx=[0]*k; ddx=[0]*k; ctr=[0.0]*k
  dx[0]=1; ddx[0]=1
  sigma=[[0.0]*(k+1) for _ in range(k+1)]
  t=0; lastnz=0; nodes=0
  cc=[c[j+i] for i in range(k)]
  mm=[[mu[j+a][j+b] for b in range(k)] for a in range(k)]
  while True:
    nodes+=1
    if nodes>300000: break
    d=x[t]-ctr[t]
    nl=l[t+1]+d*d*cc[t]
    if nl<bestn:
      if t==0:
        if nl>1e-9:
          bestn=nl; best=x[:]
      else:
        t-=1
        l[t+1]=nl
        s=0.0
        for a in range(t+1,k): s-=x[a]*mm[a][t]
        ctr[t]=s
        x[t]=round(s); dx[t]=0; ddx[t]=-1 if s<x[t] else 1
        continue
    t+=1
    if t>=k: break
    if t>lastnz:
      lastnz=t; x[t]+=1
    else:
      if l[t+1]==0.0:
        x[t]+=1
      else:
        ddx[t]=-ddx[t]; dx[t]=-dx[t]+ddx[t]; x[t]+=dx[t]
  return best,bestn

def check_rows(B,A,T,n):
  for v in B:
    if v[n]!=0: continue
    if all(abs(x)==1 for x in v[:n]):
      for sgn in (1,-1):
        idx=[i for i in range(n) if v[i]*sgn==1]
        if sum(A[i] for i in idx)==T: return idx
  return None

def save(k,idx):
  fn=base+f'solution_level{k}.json'
  json.dump({'indices':sorted(idx)},open(fn,'w'))
  print(k,subprocess.run(['python3',base+'check.py',base+f'level{k}.json',fn],capture_output=True,text=True).stdout,flush=True)

k=int(sys.argv[1]); tl=float(sys.argv[2]); seed=int(sys.argv[3])
d=json.load(open(base+f'level{k}.json')); A=d['numbers']; T=d['target']; n=len(A)
t0=time.time(); deadline=t0+tl
Ntot=sum(A)
random.seed(seed)
perm=list(range(n)); random.shuffle(perm)
Ap=[A[i] for i in perm]
W=n*4
B=[[0]*(n+1) for _ in range(n+1)]
for ii in range(n):
  B[ii][ii]=2; B[ii][n]=W*Ap[ii]
for ii in range(n): B[n][ii]=1
B[n][n]=W*T
def found(B):
  for tgt in (T,Ntot-T):
    idx=check_rows(B,Ap,tgt,n)
    if idx is not None:
      real=[perm[i] for i in idx]
      if tgt!=T: real=[i for i in range(n) if i not in set(real)]
      print('found',time.time()-t0,flush=True); save(k,real); sys.exit()
try:
  B,mu,c=lll(B,0.99,1,deadline)
  found(B)
  print('lll done',time.time()-t0,flush=True)
  for bs in (10,16,20,24,28):
    changed=True; tour=0
    while changed and time.time()<deadline:
      changed=False; tour+=1
      m=len(B)
      for j in range(m-1):
        if time.time()>deadline: raise TimeoutError
        b=min(bs,m-j)
        x,nv=enum(mu,c,j,b,0.99*c[j])
        if x is None: continue
        v=[0]*(n+1)
        for a in range(b):
          if x[a]:
            Ba=B[j+a]; xa=x[a]
            v=[p+xa*q for p,q in zip(v,Ba)]
        B.insert(j,v)
        B,mu,c=lll(B,0.99,j,deadline)
        found(B)
        changed=True
      print('bs',bs,'tour',tour,time.time()-t0,'min norm',min(sum(t*t for t in v) for v in B),flush=True)
except TimeoutError:
  pass
print('fail')
