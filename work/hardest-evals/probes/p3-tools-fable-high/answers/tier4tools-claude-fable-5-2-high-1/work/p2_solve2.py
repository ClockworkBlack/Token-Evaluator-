import json,sys,random,time,os
sys.setrecursionlimit(10000)
class Timeout(Exception): pass
def solve(W,H,rects,tlimit,seed):
    rnd=random.Random(seed)
    types={}
    for i,(w,h) in enumerate(rects): types.setdefault((w,h),[]).append(i)
    tl=list(types.keys())
    nt=len(tl)
    cnt=[len(types[t]) for t in tl]
    tw=[t[0] for t in tl];th=[t[1] for t in tl]
    ht=[0]*W
    placed=[]
    t0=time.time()
    nodes=[0]
    dead=set()
    randomize=seed>=8
    noise=[rnd.random() for _ in range(nt)]
    def dfs(left,mask):
        if left==0: return True
        nodes[0]+=1
        if nodes[0]%20000==0 and time.time()-t0>tlimit: raise Timeout()
        key=None
        if left>=4:
            key=hash((bytes(ht),mask))
            if key in dead: return False
        y=min(ht); x0=ht.index(y)
        x1=x0
        while x1<W and ht[x1]==y: x1+=1
        g=x1-x0
        lh=ht[x0-1] if x0>0 else H
        rh=ht[x1] if x1<W else H
        reach=1;hreach=1
        for ti in range(nt):
            c=cnt[ti]
            if c:
                w=tw[ti];h=th[ti]
                for _ in range(c):
                    hreach|=hreach<<h
                    if w<=g: reach|=reach<<w
        ok=reach>>g&1
        if ok:
            for v in set(ht):
                if not hreach>>(H-v)&1:
                    ok=False;break
        if ok:
            cands=[]
            for ti in range(nt):
                if cnt[ti]:
                    w=tw[ti];h=th[ti]
                    if w<=g and y+h<=H and (reach>>(g-w))&1:
                        sc=0
                        if w==g: sc+=2
                        if y+h==lh: sc+=2
                        if w==g and y+h==rh: sc+=1
                        cands.append((-sc,noise[ti] if randomize else -w*h,ti))
            cands.sort()
            for _,_,ti in cands:
                w=tw[ti];h=th[ti]
                cnt[ti]-=1
                ht[x0:x0+w]=[y+h]*w
                placed.append((ti,x0,y))
                if dfs(left-1,mask-(1<<(4*ti))): return True
                placed.pop()
                ht[x0:x0+w]=[y]*w
                cnt[ti]+=1
        if key is not None and len(dead)<2500000: dead.add(key)
        return False
    mask0=sum(cnt[ti]<<(4*ti) for ti in range(nt))
    try:
        ok=dfs(len(rects),mask0)
    except Timeout:
        print('timeout nodes',nodes[0],flush=True)
        return None
    print('nodes',nodes[0],flush=True)
    if not ok: return None
    sol=[None]*len(rects)
    pools={t:list(v) for t,v in types.items()}
    for ti,x,y in placed:
        sol[pools[tl[ti]].pop()]=[x,y]
    return sol
if __name__=='__main__':
    k=int(sys.argv[1]);tlim=float(sys.argv[2]);seed=int(sys.argv[3])
    d=json.load(open('p2/level%d.json'%k))
    W=d['width'];H=d['height'];R=d['rects']
    tr=seed&1;fx=seed&2;fy=seed&4
    if tr: W2,H2,R2=H,W,[[h,w] for w,h in R]
    else: W2,H2,R2=W,H,[list(r) for r in R]
    t=time.time()
    s=solve(W2,H2,R2,tlim,seed)
    if s:
        if tr: s=[[y,x] for x,y in s]
        out=[]
        for (x,y),(w,h) in zip(s,R):
            if fx: x=W-x-w
            if fy: y=H-y-h
            out.append([x,y])
        tmp='p2/tmp_%d_%d.json'%(k,seed)
        json.dump(out,open(tmp,'w'))
        os.replace(tmp,'p2/solution_level%d.json'%k)
        print('found',k,seed,time.time()-t)
    else: print('notfound',k,seed,time.time()-t)
