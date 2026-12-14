import json,sys,math,random
k=int(sys.argv[1])
N=int(json.load(open('p3/level%d.json'%k))['N'])
def rho(n):
    if n%2==0: return 2
    while True:
        y=random.randrange(1,n);c=random.randrange(1,n);m=1000;g=r=q=1
        while g==1:
            x=y
            for _ in range(r): y=(y*y+c)%n
            kk=0
            while kk<r and g==1:
                ys=y
                for _ in range(min(m,r-kk)):
                    y=(y*y+c)%n;q=q*abs(x-y)%n
                g=math.gcd(q,n);kk+=m
            r*=2
        if g==n:
            g=1
            while g==1:
                ys=(ys*ys+c)%n;g=math.gcd(abs(x-ys),n)
        if g!=n: return g
r=math.isqrt(N)
p=None
# fermat quick
a=r+1
for _ in range(100000):
    b2=a*a-N;b=math.isqrt(b2)
    if b*b==b2: p=a-b;break
    a+=1
if p is None: p=rho(N)
q=N//p
p,q=min(p,q),max(p,q)
assert p*q==N
json.dump({'p':str(p),'q':str(q)},open('p3/solution_level%d.json'%k,'w'));print('found',k,p,q)
