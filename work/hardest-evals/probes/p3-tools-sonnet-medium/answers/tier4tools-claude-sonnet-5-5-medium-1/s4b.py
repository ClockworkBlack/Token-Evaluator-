import json,sys,random,time
sys.setrecursionlimit(100000)
K=int(sys.argv[1]);tl=float(sys.argv[2])
d=json.load(open(f'p4/level{K}.json'));n=d['n']
full=(1<<(n+1))-2
class Lim(Exception):pass
def attempt(grid,limit):
    cand=[[0]*n for _ in range(n)]
    g=[r[:] for r in grid]
    for i in range(n):
        for j in range(n):
            if g[i][j]==0:
                m=full
                for t in range(n):
                    if g[i][t]: m&=~(1<<g[i][t])
                    if g[t][j]: m&=~(1<<g[t][j])
                cand[i][j]=m
    nodes=[0]
    def assign(i,j,v,cand,g,trail,q):
        g[i][j]=v;trail.append((i,j,cand[i][j]));cand[i][j]=0
        b=1<<v
        for t in range(n):
            if g[i][t]==0 and cand[i][t]&b:
                trail.append((i,t,cand[i][t]));cand[i][t]&=~b
                if cand[i][t]==0: return False
                if cand[i][t]&(cand[i][t]-1)==0:q.append((i,t))
            if g[t][j]==0 and cand[t][j]&b:
                trail.append((t,j,cand[t][j]));cand[t][j]&=~b
                if cand[t][j]==0: return False
                if cand[t][j]&(cand[t][j]-1)==0:q.append((t,j))
        return True
    def propagate(q,trail,setl):
        while q:
            i,j=q.pop()
            if g[i][j]: continue
            m=cand[i][j]
            if m==0: return False
            v=m.bit_length()-1
            setl.append((i,j))
            if not assign(i,j,v,cand,g,trail,q): return False
        # hidden singles
        return True
    def hidden(trail,setl,q):
        ch=True
        while ch:
            ch=False
            for i in range(n):
                for v in range(1,n+1):
                    b=1<<v
                    if any(g[i][t]==v for t in range(n)): continue
                    c=[t for t in range(n) if g[i][t]==0 and cand[i][t]&b]
                    if not c: return False
                    if len(c)==1:
                        t=c[0]
                        if cand[i][t]!=b:
                            trail.append((i,t,cand[i][t]));cand[i][t]=b;q.append((i,t));ch=True
            for j in range(n):
                for v in range(1,n+1):
                    b=1<<v
                    if any(g[t][j]==v for t in range(n)): continue
                    c=[t for t in range(n) if g[t][j]==0 and cand[t][j]&b]
                    if not c: return False
                    if len(c)==1:
                        t=c[0]
                        if cand[t][j]!=b:
                            trail.append((t,j,cand[t][j]));cand[t][j]=b;q.append((t,j));ch=True
            if q:
                if not propagate(q,trail,setl): return False
                ch=True
        return True
    def undo(trail,setl):
        for i,j in setl: g[i][j]=0
        for i,j,m in reversed(trail): cand[i][j]=m
    def rec():
        nodes[0]+=1
        if nodes[0]>limit: raise Lim
        best=None;bc=99
        for i in range(n):
            for j in range(n):
                if g[i][j]==0:
                    c=bin(cand[i][j]).count('1')
                    if c<bc: bc=c;best=(i,j)
        if best is None: return True
        i,j=best
        vs=[v for v in range(1,n+1) if cand[i][j]>>v&1];random.shuffle(vs)
        for v in vs:
            trail=[];setl=[];q=[]
            ok=assign(i,j,v,cand,g,trail,q);setl.append((i,j))
            if ok: ok=propagate(q,trail,setl)
            if ok: ok=hidden(trail,setl,q)
            if ok and rec(): return True
            undo(trail,setl)
        return False
    q=[(i,j) for i in range(n) for j in range(n) if g[i][j]==0 and cand[i][j]&(cand[i][j]-1)==0]
    trail=[];setl=[]
    if not propagate(q,trail,setl): return None
    hidden(trail,setl,[])
    try:
        if rec(): return g
    except Lim: return None
    return None
t0=time.time();lim=200
while time.time()-t0<tl:
    r=attempt(d['grid'],lim)
    if r:
        json.dump(r,open(f'p4/solution_level{K}.json','w'));print('ok',K);break
    lim=int(lim*1.2)
