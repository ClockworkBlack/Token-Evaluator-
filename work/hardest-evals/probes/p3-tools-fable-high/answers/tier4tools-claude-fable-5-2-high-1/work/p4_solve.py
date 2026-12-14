import json,sys,random,time
sys.setrecursionlimit(10000)
class Restart(Exception): pass
def solve(n,grid,seed,tlimit):
    rnd=random.Random(seed)
    N=n*n; full=(1<<n)-1
    rows=[[r*n+c for c in range(n)] for r in range(n)]
    cols=[[r*n+c for r in range(n)] for c in range(n)]
    units=rows+cols
    peers=[[x for x in rows[i//n]+cols[i%n] if x!=i] for i in range(N)]
    pc=int.bit_count
    t0=time.time()
    def propagate(dom,queue,dirty):
        while True:
            while queue:
                i=queue.pop(); b=dom[i]
                for j in peers[i]:
                    d=dom[j]
                    if d&b:
                        d^=b
                        if not d: return False
                        dom[j]=d
                        if not d&(d-1): queue.append(j)
                        dirty.add(j//n); dirty.add(n+j%n)
            if not dirty: return True
            u=dirty.pop()
            once=twice=0
            U=units[u]
            for c in U:
                d=dom[c]; twice|=once&d; once|=d
            if once!=full: return False
            h=once&~twice
            if h:
                for c in U:
                    d=dom[c]
                    if d&h and d&(d-1):
                        e=d&h
                        if e&(e-1): return False
                        dom[c]=e
                        queue.append(c)
                        dirty.add(c//n);dirty.add(n+c%n)
    dom0=[full]*N
    q=[]
    for r in range(n):
        for c in range(n):
            v=grid[r][c]
            if v:
                dom0[r*n+c]=1<<(v-1); q.append(r*n+c)
    if not propagate(dom0,q,set(range(2*n))): return None
    cnt=[0,0]
    def dfs(dom):
        best=None;bs=99;ties=0
        for i in range(N):
            d=dom[i]
            if d&(d-1):
                s=pc(d)
                if s<bs:
                    bs=s;best=i;ties=1
                    if s==2:
                        pass
                elif s==bs:
                    ties+=1
                    if rnd.random()*ties<1: best=i
        if best is None: return dom
        cnt[0]+=1
        if cnt[0]>cnt[1]: raise Restart()
        d=dom[best]
        vals=[1<<k for k in range(n) if d>>k&1]
        rnd.shuffle(vals)
        for b in vals:
            nd=dom[:]
            nd[best]=b
            if propagate(nd,[best],{best//n,n+best%n}):
                r=dfs(nd)
                if r is not None: return r
        return None
    limit=200
    while time.time()-t0<tlimit:
        cnt[0]=0;cnt[1]=int(limit)
        try:
            r=dfs(dom0[:])
            if r is not None:
                return [[r[i*n+j].bit_length() for j in range(n)] for i in range(n)]
            return None
        except Restart:
            limit=limit*1.1
    return None
if __name__=='__main__':
    k=int(sys.argv[1]);seed=int(sys.argv[2]);tl=float(sys.argv[3])
    d=json.load(open('p4/level%d.json'%k))
    t=time.time()
    s=solve(d['n'],d['grid'],seed,tl)
    if s:
        json.dump(s,open('p4/solution_level%d.json'%k,'w'))
        print('found',k,time.time()-t)
    else: print('notfound',k,time.time()-t)
