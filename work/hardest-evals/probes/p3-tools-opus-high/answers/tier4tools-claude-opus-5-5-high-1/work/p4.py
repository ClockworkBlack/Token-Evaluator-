import json,sys,random,time,subprocess
sys.setrecursionlimit(100000)
base='/tmp/tbr-eval-wzq5re6b/p4/'

class TO(Exception): pass

def run(k, tlimit):
  d=json.load(open(base+f'level{k}.json')); n=d['n']; g0=[r[:] for r in d['grid']]
  full=(1<<n)-1
  t0=time.time(); seed=0; limit=5000
  while time.time()-t0<tlimit:
    g=[r[:] for r in g0]
    row=[0]*n; col=[0]*n
    for i in range(n):
      for j in range(n):
        if g[i][j]: row[i]|=1<<(g[i][j]-1); col[j]|=1<<(g[i][j]-1)
    empt=[(i,j) for i in range(n) for j in range(n) if g[i][j]==0]
    random.seed(seed); nodes=[0]
    def solve():
      nodes[0]+=1
      if nodes[0]>limit: raise TO
      best=None;bc=99;bm=0
      for (i,j) in empt:
        if g[i][j]: continue
        m=full&~(row[i]|col[j])
        c=bin(m).count('1')
        if c<bc:
          bc=c;best=(i,j);bm=m
          if c<=1: break
      if best is None: return True
      if bc==0: return False
      # hidden singles: value v must have a place in each row/col
      hs=None
      for r in range(n):
        if row[r]!=full:
          u=0; once=0
          for c2 in range(n):
            if g[r][c2]==0:
              m=full&~(row[r]|col[c2]); once=(once&~m)|(m&~u); u|=m
          if (u|row[r])!=full: return False
          if hs is None and once and bc>1:
            b=once&-once
            for c2 in range(n):
              if g[r][c2]==0 and (full&~(row[r]|col[c2]))&b: hs=(r,c2,b);break
      for c2 in range(n):
        if col[c2]!=full:
          u=0
          for r in range(n):
            if g[r][c2]==0: u|=full&~(row[r]|col[c2])
          if (u|col[c2])!=full: return False
      if hs is not None:
        i,j,b=hs; vals=[b]
      else:
        i,j=best; vals=[]; m=bm
        while m:
          b=m&-m; m^=b; vals.append(b)
        random.shuffle(vals)
      for b in vals:
        g[i][j]=b.bit_length(); row[i]|=b; col[j]|=b
        if solve(): return True
        g[i][j]=0; row[i]^=b; col[j]^=b
      return False
    try:
      if solve():
        fn=base+f'solution_level{k}.json'
        json.dump(g,open(fn,'w'))
        print('solved',k,seed,time.time()-t0, subprocess.run(['python3',base+'check.py',base+f'level{k}.json',fn],capture_output=True,text=True).stdout,flush=True)
        return True
    except TO:
      pass
    seed+=1; limit=int(limit*1.1)
  print('fail',k,flush=True)

for k in map(int,sys.argv[2:]):
  run(k,float(sys.argv[1]))
