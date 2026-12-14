# usage: xcheck.py FAM SOLVER LEVELS SEEDS  -> solver answer scored by the family's own score()
import sys, time, importlib
sys.path.insert(0,'/home/user/Token-Evaluator-/tests/tier4-ladder')
import ladder
fam=importlib.import_module(sys.argv[1]); sol=importlib.import_module('verify.'+sys.argv[2])
def rng(s): a,b=s.split('-') if '-' in s else (s,s); return range(int(a),int(b)+1)
bad=0
for L in rng(sys.argv[3]):
  for sd in rng(sys.argv[4]):
    g=fam.generate(L,sd); t=time.time()
    ans=sol.solve(ladder.HEADER+g['prompt']) if hasattr(ladder,'HEADER') else sol.solve(g['prompt'])
    r=fam.score(g['key'],ladder.extract(fam.ANSWER_KIND,ans)); right=r[0]; Q=r[1]
    ok=right==Q; bad+=not ok
    print(f"L{L} s{sd} right {right}/{Q} {'OK' if ok else 'MISMATCH'} {time.time()-t:.1f}s")
print("mismatches",bad); sys.exit(1 if bad else 0)
