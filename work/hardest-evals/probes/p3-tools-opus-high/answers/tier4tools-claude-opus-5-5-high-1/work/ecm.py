import json,sys,random,time,math,subprocess
base='/tmp/tbr-eval-wzq5re6b/p3/'
sys.path.insert(0,'/tmp/tbr-eval-wzq5re6b/work')

def primes_upto(B):
  s=bytearray([1])*(B+1); s[0]=s[1]=0
  for i in range(2,int(B**.5)+1):
    if s[i]: s[i*i::i]=bytearray(len(s[i*i::i]))
  return [i for i in range(B+1) if s[i]]

def ecm_curve(N,B1,B2,primes,sigma):
  u=(sigma*sigma-5)%N; v=4*sigma%N
  x=pow(u,3,N); z=pow(v,3,N)
  t=pow(v-u,3,N)*(3*u+v)%N
  den=4*x*v%N
  g=math.gcd(den,N)
  if g!=1: return g if g<N else None
  a24=(t*pow(den,-1,N))%N  # (A+2)/4
  def dbl(X,Z):
    s=(X+Z); d=(X-Z); s2=s*s%N; d2=d*d%N; t=s2-d2
    return s2*d2%N, t*(d2+a24*t)%N
  def add(X1,Z1,X2,Z2,Xd,Zd):
    u=(X1-Z1)*(X2+Z2)%N; v=(X1+Z1)*(X2-Z2)%N
    s=u+v; d=u-v
    return Zd*s*s%N, Xd*d*d%N
  def mul(k,X,Z):
    if k==1: return X,Z
    X1,Z1=X,Z; X2,Z2=dbl(X,Z)
    for bit in bin(k)[3:]:
      if bit=='1':
        X1,Z1=add(X2,Z2,X1,Z1,X,Z); X2,Z2=dbl(X2,Z2)
      else:
        X2,Z2=add(X1,Z1,X2,Z2,X,Z); X1,Z1=dbl(X1,Z1)
    return X1,Z1
  X,Z=x,z
  for p in primes:
    if p>B1: break
    pk=p
    while pk*p<=B1: pk*=p
    X,Z=mul(pk,X,Z)
  g=math.gcd(Z,N)
  if g==N: return None
  if g>1: return g
  # stage 2: baby steps of 2Q multiples
  D=2310
  # precompute jQ for odd j< D/2 coprime
  Q2=dbl(X,Z)
  S=[None]*(D//2+1)
  S[1]=(X,Z); S[2]=Q2  # S[i] = (2i-1)Q ... keep simple: S[j]=jQ for j odd
  mult={1:(X,Z)}
  prev=(X,Z); cur=add(Q2[0],Q2[1],X,Z,X,Z)  # 3Q
  mult[3]=cur
  for j in range(5,D//2,2):
    nxt=add(cur[0],cur[1],Q2[0],Q2[1],prev[0],prev[1])
    prev,cur=cur,nxt; mult[j]=cur
  js=[j for j in mult if math.gcd(j,D)==1]
  # giant steps: R = mD Q
  DQ=mul(D,X,Z)
  m=B1//D
  R=mul(m*D,X,Z) if m>0 else DQ
  Rprev=mul((m-1)*D,X,Z) if m>1 else None
  if m<=1: m=1; R=DQ; Rprev=(X,Z)  # crude
  acc=1
  pre={j:(mult[j][0]*pow(1,1,N)%N, mult[j][1]) for j in js}
  while m*D<B2:
    Rx,Rz=R
    for j in js:
      Jx,Jz=mult[j]
      acc=acc*((Rx*Jz-Jx*Rz)%N)%N
    nR=add(R[0],R[1],DQ[0],DQ[1],Rprev[0],Rprev[1])
    Rprev=R; R=nR; m+=1
  g=math.gcd(acc,N)
  if 1<g<N: return g
  return None

def save(k,N,p):
  q=N//p; p,q=min(p,q),max(p,q)
  fn=base+f'solution_level{k}.json'
  json.dump({'p':str(p),'q':str(q)},open(fn,'w'))
  print(k,p,q,subprocess.run(['python3',base+'check.py',base+f'level{k}.json',fn],capture_output=True,text=True).stdout,flush=True)

k=int(sys.argv[1]); B1=int(sys.argv[2]); B2=int(sys.argv[3]); tl=float(sys.argv[4]); seed=int(sys.argv[5])
N=int(json.load(open(base+f'level{k}.json'))['N']) if k>0 else int(sys.argv[6])
primes=primes_upto(B1)
random.seed(seed); t0=time.time(); curves=0
while time.time()-t0<tl:
  sigma=random.randrange(6,N-1)
  g=ecm_curve(N,B1,B2,primes,sigma); curves+=1
  if g and 1<g<N:
    print('found',curves,time.time()-t0,flush=True)
    if k>0: save(k,N,g)
    else: print(g)
    break
  if curves%10==0: print('curves',curves,time.time()-t0,flush=True)
