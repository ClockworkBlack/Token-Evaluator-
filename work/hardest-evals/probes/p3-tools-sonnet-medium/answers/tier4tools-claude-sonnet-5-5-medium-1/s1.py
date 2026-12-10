import json,sys
def mitm(a,T):
    n=len(a);h=n//2
    def sums(arr,off):
        s=[(0,0)]
        for i,v in enumerate(arr):
            s+= [(x+v,m|(1<<(i+off))) for x,m in s if x+v<=T]
        return s
    L=sums(a[:h],0);R=sums(a[h:],h)
    dl={}
    for x,m in L: dl[x]=m
    for x,m in R:
        if T-x in dl:
            m2=dl[T-x]|m
            if m2: return [i for i in range(n) if m2>>i&1]
for k in (1,2,3):
    d=json.load(open(f'p1/level{k}.json'))
    r=mitm(d['numbers'],d['target'])
    if r: json.dump({"indices":r},open(f'p1/solution_level{k}.json','w'));print(k,'ok')
