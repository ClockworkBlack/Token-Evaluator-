import json,sys,random,time
sys.setrecursionlimit(10000)
class Timeout(Exception): pass
def solve(W,H,rects,tlimit,seed):
    rnd=random.Random(seed)
    types={}
    for i,(w,h) in enumerate(rects): types.setdefault((w,h),[]).append(i)
    tl=list(types.keys())
    cnt={t:len(types[t]) for t in tl}
    ht=[0]*W
    placed=[]
    t0=time.time()
    nodes=[0]
    def dfs(left):
        if left==0: return True
        nodes[0]+=1
        if nodes[0]%20000==0 and time.time()-t0>tlimit: raise Timeout()
        y=min(ht); x0=ht.index(y)
        x1=x0
        while x1<W and ht[x1]==y: x1+=1
        g=x1-x0
        lh=ht[x0-1] if x0>0 else H
        rh=ht[x1] if x1<W else H
        # reachable widths
        reach=1
        for t in tl:
            c=cnt[t]
            if c and t[0]<=g:
                w=t[0]
                for _ in range(c): reach|=reach<<w
        if not reach>>g&1: return False
        cands=[]
        for t in tl:
            if cnt[t]:
                w,h=t
                if w<=g and y+h<=H and (reach>>(g-w))&1:
                    sc=0
                    if w==g: sc+=2
                    if y+h==lh: sc+=2
                    if w==g and y+h==rh: sc+=1
                    cands.append((-sc,-w*h,t))
        cands.sort()
        for _,_,t in cands:
            w,h=t
            cnt[t]-=1
            ht[x0:x0+w]=[y+h]*w
            placed.append((t,x0,y))
            if dfs(left-1): return True
            placed.pop()
            ht[x0:x0+w]=[y]*w
            cnt[t]+=1
        return False
    try:
        ok=dfs(len(rects))
    except Timeout:
        return None
    if not ok: return None
    sol=[None]*len(rects)
    pools={t:list(v) for t,v in types.items()}
    for t,x,y in placed:
        sol[pools[t].pop()]=[x,y]
    return sol
if __name__=='__main__':
    k=int(sys.argv[1]);tl=float(sys.argv[2])
    d=json.load(open('p2/level%d.json'%k))
    t=time.time()
    s=solve(d['width'],d['height'],d['rects'],tl,0)
    if s:
        json.dump(s,open('p2/solution_level%d.json'%k,'w'))
        print('found',k,time.time()-t)
    else: print('notfound',k,time.time()-t)
