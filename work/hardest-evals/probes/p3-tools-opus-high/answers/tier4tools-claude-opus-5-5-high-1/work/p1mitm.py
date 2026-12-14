import json,sys,time,subprocess
base='/tmp/tbr-eval-wzq5re6b/p1/'
def sums(arr):
  s=[0]
  for a in arr: s=s+[x+a for x in s]
  return s
def save(k,idx):
  fn=base+f'solution_level{k}.json'
  json.dump({'indices':sorted(idx)},open(fn,'w'))
  print(k,subprocess.run(['python3',base+'check.py',base+f'level{k}.json',fn],capture_output=True,text=True).stdout,flush=True)
for k in map(int,sys.argv[1:]):
  d=json.load(open(base+f'level{k}.json')); A=d['numbers']; T=d['target']; n=len(A)
  t0=time.time()
  nl=min(20,n//2); L=A[:nl]; rest=A[nl:]; nr=len(rest); h=nr//2
  R1=rest[:h]; R2=rest[h:]
  SL=sums(L); setL={}
  for m,s in enumerate(SL): setL.setdefault(s,m)
  S1=sums(R1); S2=sums(R2)
  found=None
  for m2,s2 in enumerate(S2):
    t2=T-s2
    for m1,s1 in enumerate(S1):
      v=t2-s1
      if v in setL:
        found=(setL[v],m1,m2);break
    if found: break
  if not found: print('none',k); continue
  ml,m1,m2=found
  idx=[i for i in range(nl) if ml>>i&1]+[nl+i for i in range(h) if m1>>i&1]+[nl+h+i for i in range(nr-h) if m2>>i&1]
  print(time.time()-t0); save(k,idx)
