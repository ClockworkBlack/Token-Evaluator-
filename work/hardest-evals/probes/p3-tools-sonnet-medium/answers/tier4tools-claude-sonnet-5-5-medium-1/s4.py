import json,sys,random,signal
sys.setrecursionlimit(10000)
def solve(g,n):
    rows=[0]*n;cols=[0]*n
    for i in range(n):
        for j in range(n):
            if g[i][j]: rows[i]|=1<<g[i][j]; cols[j]|=1<<g[i][j]
    full=sum(1<<v for v in range(1,n+1))
    def rec():
        best=None;bc=99;bm=0
        for i in range(n):
            for j in range(n):
                if g[i][j]==0:
                    m=full&~(rows[i]|cols[j]);c=bin(m).count('1')
                    if c<bc: bc=c;best=(i,j);bm=m
                    if c==0: return False
        if best is None: return True
        i,j=best
        vs=[v for v in range(1,n+1) if bm>>v&1];random.shuffle(vs)
        for v in vs:
            g[i][j]=v;rows[i]|=1<<v;cols[j]|=1<<v
            if rec(): return True
            g[i][j]=0;rows[i]&=~(1<<v);cols[j]&=~(1<<v)
        return False
    return rec()
def h(*a): raise TimeoutError
signal.signal(signal.SIGALRM,h)
for k in range(1,7):
    d=json.load(open(f'p4/level{k}.json'));n=d['n']
    for attempt in range(6):
        g=[r[:] for r in d['grid']]
        signal.alarm(10)
        try:
            if solve(g,n):
                json.dump(g,open(f'p4/solution_level{k}.json','w')); print(k,'ok'); break
        except TimeoutError: pass
        signal.alarm(0)
    signal.alarm(0)
