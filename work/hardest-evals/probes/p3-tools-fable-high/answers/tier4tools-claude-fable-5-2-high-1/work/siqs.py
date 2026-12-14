import json,sys,math,random,re,time,bisect
from multiprocessing import Pool

def tonelli(n,p):
    n%=p
    if p==2: return n
    if p%4==3: return pow(n,(p+1)//4,p)
    q=p-1;s=0
    while q%2==0: q//=2;s+=1
    z=2
    while pow(z,(p-1)//2,p)!=p-1: z+=1
    m=s;c=pow(z,q,p);t=pow(n,q,p);r=pow(n,(q+1)//2,p)
    while t!=1:
        i=0;tt=t
        while tt!=1: tt=tt*tt%p;i+=1
        b=pow(c,1<<(m-i-1),p)
        m=i;c=b*b%p;t=t*c%p;r=r*b%p
    return r

def primes_upto(B):
    s=bytearray([1])*(B+1);s[0]=s[1]=0
    for i in range(2,int(B**0.5)+1):
        if s[i]: s[i*i::i]=bytearray(len(s[i*i::i]))
    return [i for i in range(B+1) if s[i]]

G={}
def init(N,nfb,M):
    FB=[];TS=[]
    for p in primes_upto(nfb*40):
        if p==2 or pow(N,(p-1)//2,p)==1:
            FB.append(p);TS.append(tonelli(N,p))
            if len(FB)>=nfb: break
    B=FB[-1]
    LPB=B*60
    L=2*M
    gmax=math.log2(M)+math.log2(N)/2-0.5
    thresh=int(gmax-math.log2(LPB)-6)
    initv=128-thresh
    tabs={}
    TAB=[]
    for p in FB:
        l=int(round(math.log2(p)))
        if l not in tabs: tabs[l]=bytes(min(255,i+l) for i in range(256))
        TAB.append(tabs[l])
    target=math.isqrt(2*N)//M
    s=max(2,round(math.log(target)/math.log(2000)))
    root=target**(1.0/s)
    pool=[i for i,p in enumerate(FB) if root/2<=p<=root*2 and p>2]
    P=1
    for p in FB: P*=p
    G.update(N=N,FB=FB,TS=TS,M=M,L=L,LPB=LPB,initv=initv,TAB=TAB,target=target,s=s,pool=pool,P=P,
             finder=re.compile(b'[\x80-\xff]').finditer,B=B)

def work(seed):
    N=G['N'];FB=G['FB'];TS=G['TS'];M=G['M'];L=G['L'];LPB=G['LPB'];TAB=G['TAB'];P=G['P'];finder=G['finder']
    target=G['target'];s=G['s'];pool=G['pool']
    rnd=random.Random(seed)
    while True:
        ch=rnd.sample(pool,s-1)
        a=1
        for i in ch: a*=FB[i]
        need=target//a
        j=bisect.bisect_left(FB,need)
        j+=rnd.randrange(-2,3)
        if j<5 or j>=len(FB): continue
        if j in ch: continue
        ch.append(j);a*=FB[j]
        if 0.5<a/target<2: break
    amask=0
    for i in ch: amask^=1<<(i+1)
    chs=set(ch)
    Bs=[]
    for i in ch:
        q=FB[i];aq=a//q
        gamma=TS[i]*pow(aq,-1,q)%q
        if gamma>q//2: gamma=q-gamma
        Bs.append(aq*gamma)
    sv=[(i,FB[i],TS[i],pow(a,-1,FB[i]),TAB[i]) for i in range(1,len(FB)) if i not in chs]
    rels=[]
    base=bytes([G['initv']])*L
    for signs in range(1<<(s-1)):
        b=Bs[0]
        for k in range(1,s):
            b+=Bs[k] if signs>>(k-1)&1 else -Bs[k]
        c=(b*b-N)//a
        sb=bytearray(base)
        bm=M-b
        for i,p,t,ai,tab in sv:
            x=ai*t; y=ai*b
            r1=(x-y+M)%p
            r2=(-x-y+M)%p
            sb[r1::p]=sb[r1::p].translate(tab)
            sb[r2::p]=sb[r2::p].translate(tab)
        for m in finder(sb):
            x=m.start()-M
            g=a*x*x+2*b*x+c
            v=abs(g)
            if v==0: continue
            w=v
            while True:
                d=math.gcd(w,P%w)
                if d==1: break
                while w%d==0: w//=d
                if w==1: break
            if w>=LPB: continue
            mask=amask
            if g<0: mask^=1
            for idx,p in enumerate(FB):
                if v%p==0:
                    e=0
                    while v%p==0: v//=p;e+=1
                    if e&1: mask^=1<<(idx+1)
                    if v==w: break
            if v!=w: continue
            rels.append((a*x+b,a*g,mask,w))
    return rels

def factor(N,nfb,M,nproc,tlimit):
    t0=time.time()
    init(N,nfb,M)
    pool=Pool(nproc,init,(N,nfb,M))
    full=[];partial={};seen=set()
    nfull=0;ncomb=0
    need=nfb+40
    seed=1;done=False;npoly=0
    try:
        while not done:
            for rels in pool.imap_unordered(work,range(seed,seed+4*nproc)):
                npoly+=1
                for u,v,mask,w in rels:
                    if u in seen: continue
                    seen.add(u)
                    if w==1:
                        full.append((u,v,mask));nfull+=1
                    elif w in partial:
                        u2,v2,m2=partial[w]
                        full.append((u*u2%N,v*v2,mask^m2));ncomb+=1
                    else: partial[w]=(u,v,mask)
            seed+=4*nproc
            print('a-polys',npoly,'full',nfull,'comb',ncomb,'partial',len(partial),'need',need,'t',round(time.time()-t0,1),flush=True)
            if len(full)>=need:
                r=linalg(N,full)
                if r: return r
                need=len(full)+50
            if time.time()-t0>tlimit: return None
    finally:
        pool.terminate()

def linalg(N,full):
    piv={}
    for i,(u,v,mask) in enumerate(full):
        vec=mask;h=1<<i
        while vec:
            low=vec&-vec
            pv=piv.get(low)
            if pv is None:
                piv[low]=(vec,h);break
            vec^=pv[0];h^=pv[1]
        else:
            X=1;V=1
            j=0
            while h:
                if h&1:
                    X=X*full[j][0]%N;V*=full[j][1]
                h>>=1;j+=1
            Y=math.isqrt(V)
            if Y*Y!=V:
                print('not square?!',flush=True);continue
            g=math.gcd(X-Y,N)
            if 1<g<N: return g
    return None

if __name__=='__main__':
    k=int(sys.argv[1]);nfb=int(sys.argv[2]);M=int(sys.argv[3]);nproc=int(sys.argv[4]);tl=float(sys.argv[5])
    N=int(json.load(open('p3/level%d.json'%k))['N'])
    p=factor(N,nfb,M,nproc,tl)
    if p:
        q=N//p;p,q=min(p,q),max(p,q)
        assert p*q==N
        json.dump({'p':str(p),'q':str(q)},open('p3/solution_level%d.json'%k,'w'))
        print('found',k,p,q)
    else: print('notfound')
