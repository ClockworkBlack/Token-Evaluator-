import json,sys,time,subprocess
sys.setrecursionlimit(100000)
base='/tmp/tbr-eval-wzq5re6b/p2/'

def run(k,tl):
  d=json.load(open(base+f'level{k}.json')); H=d['width'];W=d['height'];R=[[h,w] for w,h in d['rects']]
  n=len(R)
  assert sum(w*h for w,h in R)==W*H, 'area'
  # group identical
  types={}
  for i,(w,h) in enumerate(R): types.setdefault((w,h),[]).append(i)
  tl_=sorted(types.keys(),key=lambda t:(-t[0]*t[1]))
  cnt=[len(types[t]) for t in tl_]
  T=len(tl_)
  sky=[0]*W
  pos=[]  # (type, x, y)
  t0=time.time(); nodes=[0]
  def fillable(width):
    # can width be expressed as sum of available widths (subset-sum w/ multiplicity, unbounded approx)
    ok=1
    for ti in range(T):
      if cnt[ti]:
        w=tl_[ti][0]
        ok|=ok<<w  # unbounded approx via repeated
    # repeated shifts for multiplicity approximations
    r=1
    for ti in range(T):
      c=cnt[ti]
      w=tl_[ti][0]
      for _ in range(c):
        r|=r<<w
        r&=(1<<(width+1))-1
    return (r>>width)&1
  def solve():
    nodes[0]+=1
    if time.time()-t0>tl: raise TimeoutError
    # lowest leftmost
    y=min(sky)
    if y==H: return True
    key=(bytes(sky),bytes(cnt))
    if key in failed: return False
    r=solve_inner()
    if not r:
      if len(failed)>1500000: failed.clear()
      failed.add(key)
    return r
  failed=set()
  def solve_inner():
    runs=[]; i=0
    while i<W:
      j=i
      while j<W and sky[j]==sky[i]: j+=1
      runs.append((i,j,sky[i])); i=j
    best=None
    for ri,(a,b,hv) in enumerate(runs):
      if hv==H: continue
      if (ri==0 or runs[ri-1][2]>hv) and (ri==len(runs)-1 or runs[ri+1][2]>hv):
        if not fillable(b-a): return False
        if best is None or b-a<best[1]-best[0]: best=(a,b,hv)
    x,x2,y=best
    gap=x2-x
    if not fillable(gap): return False
    hb=1
    for ti in range(T):
      if cnt[ti]: hb|=hb<<tl_[ti][1]
    for hv in set(sky):
      if not (hb>>(H-hv))&1: return False
    lh=sky[x-1] if x>0 else H
    rh=sky[x2] if x2<W else H
    order=sorted(range(T),key=lambda ti:(-(tl_[ti][0]==gap), -(y+tl_[ti][1]==lh or y+tl_[ti][1]==rh), -tl_[ti][0]*tl_[ti][1]))
    for ti in order:
      if cnt[ti]==0: continue
      w,h=tl_[ti]
      if w>gap or y+h>H: continue
      if w<gap and gap-w<minw[0]: continue
      cnt[ti]-=1
      for c in range(x,x+w): sky[c]+=h
      pos.append((ti,x,y))
      if solve(): return True
      pos.pop()
      for c in range(x,x+w): sky[c]-=h
      cnt[ti]+=1
    return False
  minw=[min(w for w,h in R)]
  try:
    ok=solve()
  except TimeoutError:
    print('timeout',k,nodes[0],flush=True); return
  if not ok: print('nosol',k); return
  out=[None]*n; used={t:list(v) for t,v in types.items()}
  for ti,x,y in pos:
    i=used[tl_[ti]].pop(); out[i]=[y,x]
  fn=base+f'solution_level{k}.json'
  json.dump(out,open(fn,'w'))
  print('solved',k,time.time()-t0,nodes[0],subprocess.run(['python3',base+'check.py',base+f'level{k}.json',fn],capture_output=True,text=True).stdout,flush=True)

for k in map(int,sys.argv[2:]): run(k,float(sys.argv[1]))
