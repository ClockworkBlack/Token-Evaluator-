import json,sys
k=int(sys.argv[1])
d=json.load(open('p1/level%d.json'%k))
a=d['numbers'];T=d['target'];n=len(a);h=n//2
def sums(xs):
    s=[0]
    for x in xs: s+=[v+x for v in s]
    return s
A=sums(a[:h]);B=sums(a[h:])
D={v:i for i,v in enumerate(A)}
for j,v in enumerate(B):
    i=D.get(T-v)
    if i is not None and (i or j):
        idx=[t for t in range(h) if i>>t&1]+[h+t for t in range(n-h) if j>>t&1]
        json.dump({'indices':idx},open('p1/solution_level%d.json'%k,'w'));print('found',k);break
