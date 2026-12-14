import json,sys,random
from math import gcd
def rho(N):
    while True:
        c=random.randrange(1,N);y=random.randrange(N);m=512;g=r=q=1
        while g==1:
            x=y
            for _ in range(r): y=(y*y+c)%N
            k=0
            while k<r and g==1:
                ys=y
                for _ in range(min(m,r-k)):
                    y=(y*y+c)%N;q=q*abs(x-y)%N
                g=gcd(q,N);k+=m
            r*=2
        if g==N:
            g=1
            while g==1:
                ys=(ys*ys+c)%N;g=gcd(abs(x-ys),N)
        if g!=N: return g
k=int(sys.argv[1])
N=int(json.load(open(f'p3/level{k}.json'))['N'])
p=rho(N);q=N//p
p,q=sorted([p,q])
json.dump({"p":str(p),"q":str(q)},open(f'p3/solution_level{k}.json','w'));print(k,'done')
