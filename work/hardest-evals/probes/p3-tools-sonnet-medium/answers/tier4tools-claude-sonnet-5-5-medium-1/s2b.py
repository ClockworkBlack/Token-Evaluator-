import json,sys,signal,random
sys.setrecursionlimit(10000)
def h(*a): raise TimeoutError
signal.signal(signal.SIGALRM,h)
RND=0
def solve(W,H,rects):
    n=len(rects);used=[False]*n;sky=[0]*W;pos=[None]*n
    def rec(cnt):
        if cnt==n: return True
        m=min(sky);x=sky.index(m)
        e=x
        while e<W and sky[e]==m: e+=1
        span=e-x
        seen=set()
        order=sorted(range(n),key=lambda i:-rects[i][0]*rects[i][1]+random.random()*RND)
        for i in order:
            if used[i]: continue
            w,hh=rects[i]
            if w>span or m+hh>H or (w,hh) in seen: continue
            seen.add((w,hh))
            used[i]=True;pos[i]=(x,m)
            for k in range(x,x+w): sky[k]+=hh
            # prune: leftover gap of width<min remaining
            ok=True
            if w<span:
                rem=span-w
                bs=1
                for j in range(n):
                    if not used[j] and m+rects[j][1]<=H: bs|=bs<<rects[j][0]
                if not (bs>>rem)&1: ok=False
            if ok and rec(cnt+1): return True
            for k in range(x,x+w): sky[k]-=hh
            used[i]=False
        return False
    return pos if rec(0) else None
for k in range(4,7):
    d=json.load(open(f'p2/level{k}.json'))
    for a in range(300):
        RND=(a%20)*40
        signal.alarm(15)
        try:
            r=solve(d['width'],d['height'],d['rects']);signal.alarm(0)
            if r:
                json.dump([list(p) for p in r],open(f'p2/solution_level{k}.json','w'));print(k,'ok');break
        except TimeoutError: pass
    signal.alarm(0)
