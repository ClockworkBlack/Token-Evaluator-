import json,sys,time,subprocess,random
base='/tmp/tbr-eval-wzq5re6b/p1/'

def lll(B, delta=0.99, deadline=1e18):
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
  gso(0)
  k=1; it=0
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
    if delta*c[k-1] > c[k]+mu[k][k-1]**2*c[k-1]:
      B[k-1],B[k]=B[k],B[k-1]
      G[k-1],G[k]=G[k],G[k-1]
      for row in G: row[k-1],row[k]=row[k],row[k-1]
      k=max(k-1,1)
      if k==1: gso(0)
    else:
      k+=1
  return B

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

k=int(sys.argv[1]); tl=float(sys.argv[2])
d=json.load(open(base+f'level{k}.json')); A=d['numbers']; T=d['target']; n=len(A)
t0=time.time(); deadline=t0+tl
Ntot=sum(A)
targets=[T]
trial=0
while time.time()<deadline:
  perm=list(range(n))
  if trial: random.seed(trial); random.shuffle(perm)
  Tt=T if trial%2==0 else Ntot-T
  W=n*4
  B=[[0]*(n+1) for _ in range(n+1)]
  for ii,i in enumerate(perm):
    B[ii][ii]=2; B[ii][n]=W*A[i]
  for ii in range(n): B[n][ii]=1
  B[n][n]=W*Tt
  try:
    B=lll(B,0.99,deadline)
  except TimeoutError:
    break
  Ap=[A[i] for i in perm]
  for tgt in (T,Ntot-T):
    idx=check_rows(B,Ap,tgt,n)
    if idx is not None:
      real=[perm[i] for i in idx]
      if tgt!=T: real=[i for i in range(n) if i not in set(real)]
      print('found trial',trial,time.time()-t0); save(k,real); sys.exit()
  print('trial',trial,'no',time.time()-t0,flush=True)
  trial+=1
print('fail',k)
