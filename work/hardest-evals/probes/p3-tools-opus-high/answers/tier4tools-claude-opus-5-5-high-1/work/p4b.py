import json,sys,random,time,subprocess
sys.setrecursionlimit(100000)
base='/tmp/tbr-eval-wzq5re6b/p4/'
class TO(Exception): pass

def bits(m):
  while m:
    b=m&-m; yield b.bit_length()-1; m^=b

def run(k,tlimit):
  d=json.load(open(base+f'level{k}.json')); n=d['n']; grid=d['grid']
  full=(1<<n)-1
  # state: cell[r*n+c] mask of vals, rp[r*n+v] mask of cols, cp[c*n+v] mask of rows ; dc, dr, dcol done flags
  cell=[full]*(n*n); rp=[full]*(n*n); cp=[full]*(n*n)
  dc=[0]*(n*n); dr=[0]*(n*n); dl=[0]*(n*n)
  sol=[0]*(n*n)
  def assign(S,r,c,v):
    cell,rp,cp,dc,dr,dl,sol=S
    if dc[r*n+c] or dr[r*n+v] or dl[c*n+v]: return False
    if not (cell[r*n+c]>>v)&1: return False
    sol[r*n+c]=v+1
    m=cell[r*n+c]; cell[r*n+c]=0; dc[r*n+c]=1
    for v2 in bits(m):
      rp[r*n+v2]&=~(1<<c); cp[c*n+v2]&=~(1<<r)
    m=rp[r*n+v]; rp[r*n+v]=0; dr[r*n+v]=1
    for c2 in bits(m):
      cell[r*n+c2]&=~(1<<v); cp[c2*n+v]&=~(1<<r)
    m=cp[c*n+v]; cp[c*n+v]=0; dl[c*n+v]=1
    for r2 in bits(m):
      cell[r2*n+c]&=~(1<<v); rp[r2*n+v]&=~(1<<c)
    return True
  S=(cell,rp,cp,dc,dr,dl,sol)
  for r in range(n):
    for c in range(n):
      if grid[r][c]:
        if not assign(S,r,c,grid[r][c]-1): print('bad'); return
  def propagate(S):
    cell,rp,cp,dc,dr,dl,sol=S
    while True:
      best=None; bc=99; changed=False
      for i in range(n*n):
        if not dc[i]:
          m=cell[i]; cnt=bin(m).count('1')
          if cnt==0: return False,None
          if cnt==1:
            if not assign(S,i//n,i%n,m.bit_length()-1): return False,None
            changed=True; continue
          if cnt<bc: bc=cnt; best=('c',i,m)
        if not dr[i]:
          m=rp[i]; cnt=bin(m).count('1')
          if cnt==0: return False,None
          if cnt==1:
            if not assign(S,i//n,m.bit_length()-1,i%n): return False,None
            changed=True; continue
          if cnt<bc: bc=cnt; best=('r',i,m)
        if not dl[i]:
          m=cp[i]; cnt=bin(m).count('1')
          if cnt==0: return False,None
          if cnt==1:
            if not assign(S,m.bit_length()-1,i//n,i%n): return False,None
            changed=True; continue
          if cnt<bc: bc=cnt; best=('l',i,m)
      if not changed: return True,best
  t0=time.time(); seed=int(time.time())%100000*100; limit=20000
  S0=tuple(x[:] for x in S)
  while time.time()-t0<tlimit:
    random.seed(seed); nodes=[0]
    def solve(S):
      nodes[0]+=1
      if nodes[0]>limit: raise TO
      ok,best=propagate(S)
      if not ok: return None
      if best is None: return S
      typ,i,m=best
      opts=list(bits(m)); random.shuffle(opts)
      for o in opts:
        S2=tuple(x[:] for x in S)
        if typ=='c': a=(i//n,i%n,o)
        elif typ=='r': a=(i//n,o,i%n)
        else: a=(o,i//n,i%n)
        if assign(S2,*a):
          res=solve(S2)
          if res: return res
      return None
    try:
      res=solve(tuple(x[:] for x in S0))
      if res:
        sol=res[6]; g=[[sol[r*n+c] for c in range(n)] for r in range(n)]
        fn=base+f'solution_level{k}.json'
        json.dump(g,open(fn,'w'))
        print('solved',k,seed,time.time()-t0, subprocess.run(['python3',base+'check.py',base+f'level{k}.json',fn],capture_output=True,text=True).stdout,flush=True)
        return True
    except TO: pass
    seed+=1; limit=int(limit*1.2)
    print('restart',k,seed,limit,time.time()-t0,flush=True)
  print('fail',k,flush=True)

for k in map(int,sys.argv[2:]): run(k,float(sys.argv[1]))
