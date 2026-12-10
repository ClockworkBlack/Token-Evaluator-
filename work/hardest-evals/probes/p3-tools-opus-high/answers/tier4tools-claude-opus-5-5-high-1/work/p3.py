import json,sys,random,time,math,subprocess
base='/tmp/tbr-eval-wzq5re6b/p3/'

def isprime(n):
  if n<2: return False
  for p in [2,3,5,7,11,13,17,19,23,29,31,37]:
    if n%p==0: return n==p
  d=n-1;s=0
  while d%2==0: d//=2;s+=1
  for a in [2,3,5,7,11,13,17,19,23,29,31,37,41]:
    x=pow(a,d,n)
    if x in (1,n-1): continue
    for _ in range(s-1):
      x=x*x%n
      if x==n-1: break
    else: return False
  return True

def fermat(N,iters=2000000):
  a=math.isqrt(N)
  if a*a<N: a+=1
  for _ in range(iters):
    b2=a*a-N; b=math.isqrt(b2)
    if b*b==b2: return a-b
    a+=1
  return None

def pm1(N,B=200000):
  a=2;
  ps=[i for i in range(2,B) if all(i%q for q in range(2,int(i**.5)+1))] if B<=1000 else None
  # sieve
  s=bytearray([1])*(B+1); s[0]=s[1]=0
  for i in range(2,int(B**.5)+1):
    if s[i]: s[i*i::i]=bytearray(len(s[i*i::i]))
  for p in range(2,B+1):
    if s[p]:
      pk=p
      while pk*p<=B: pk*=p
      a=pow(a,pk,N)
  g=math.gcd(a-1,N)
  if 1<g<N: return g
  return None

def rho(N,tlimit):
  t0=time.time()
  while time.time()-t0<tlimit:
    c=random.randrange(1,N); y=random.randrange(N); m=256; g=r=q=1
    while g==1:
      x=y
      for _ in range(r): y=(y*y+c)%N
      k=0
      while k<r and g==1:
        ys=y
        for _ in range(min(m,r-k)):
          y=(y*y+c)%N; q=q*abs(x-y)%N
        g=math.gcd(q,N); k+=m
      r*=2
      if time.time()-t0>tlimit: return None
    if g==N:
      g=1
      while g==1:
        ys=(ys*ys+c)%N; g=math.gcd(abs(x-ys),N)
    if 1<g<N: return g
  return None

def save(k,N,p):
  q=N//p; p,q=min(p,q),max(p,q)
  fn=base+f'solution_level{k}.json'
  json.dump({'p':str(p),'q':str(q)},open(fn,'w'))
  print(k,p,q,subprocess.run(['python3',base+'check.py',base+f'level{k}.json',fn],capture_output=True,text=True).stdout,flush=True)

for k in map(int,sys.argv[2:]):
  N=int(json.load(open(base+f'level{k}.json'))['N'])
  t=time.time()
  f=fermat(N,200000)
  if f: print('fermat',k); save(k,N,f); continue
  f=pm1(N,300000)
  if f: print('pm1',k); save(k,N,f); continue
  f=rho(N,float(sys.argv[1]))
  if f: print('rho',k,time.time()-t); save(k,N,f); continue
  print('fail',k,flush=True)
