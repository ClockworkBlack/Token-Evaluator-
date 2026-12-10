import json, sys, time, math, random
D = '/tmp/tbr-eval-y1nhn_si/p3/'

def is_prime(n):
    if n < 2: return False
    for p in [2,3,5,7,11,13,17,19,23,29,31,37]:
        if n % p == 0: return n == p
    d = n-1; s = 0
    while d % 2 == 0: d//=2; s+=1
    for a in [2,3,5,7,11,13,17,19,23,29,31,37]:
        x = pow(a,d,n)
        if x in (1,n-1): continue
        for _ in range(s-1):
            x = x*x % n
            if x == n-1: break
        else: return False
    return True

def primes_upto(n):
    s = bytearray([1])*(n+1); s[0]=s[1]=0
    for i in range(2, int(n**0.5)+1):
        if s[i]: s[i*i::i] = bytearray(len(s[i*i::i]))
    return [i for i in range(n+1) if s[i]]

def sqrt_mod(a, p):
    a %= p
    if p == 2: return a
    if a == 0: return 0
    if p % 4 == 3: return pow(a, (p+1)//4, p)
    q = p-1; s = 0
    while q % 2 == 0: q//=2; s+=1
    z = 2
    while pow(z, (p-1)//2, p) != p-1: z += 1
    m, c, t, r = s, pow(z,q,p), pow(a,q,p), pow(a,(q+1)//2,p)
    while t != 1:
        i = 1; t2 = t*t % p
        while t2 != 1: t2 = t2*t2 % p; i += 1
        b = pow(c, 1<<(m-i-1), p)
        m, c, t, r = i, b*b%p, t*b*b%p, r*b%p
    return r

def choose_multiplier(N):
    best = None; bs = -1e9
    ps = primes_upto(1000)
    for k in [1,3,5,7,11,13,15,17,19,21,23,29,31,33,35,37,39,41,43]:
        kN = k*N
        sc = -0.5*math.log(k)
        m8 = kN % 8
        if m8 == 1: sc += 2*math.log(2)
        elif m8 == 5: sc += math.log(2)
        elif m8 in (3,7): sc += 0.5*math.log(2)
        for p in ps[1:]:
            if k % p == 0: sc += math.log(p)/p
            elif pow(kN % p, (p-1)//2, p) == 1: sc += 2*math.log(p)/(p-1)
        if sc > bs: bs = sc; best = k
    return best

def siqs(N, F, M, tlimit=1e9, log=print):
    t0 = time.time()
    k = choose_multiplier(N)
    kN = k*N
    log('multiplier', k)
    fb = [2] if True else []
    ps = primes_upto(200000)
    for p in ps[1:]:
        if len(fb) >= F: break
        if kN % p == 0:
            if N % p == 0: return p
            fb.append(p); continue
        if pow(kN % p, (p-1)//2, p) == 1: fb.append(p)
    F = len(fb)
    sq = [sqrt_mod(kN, p) for p in fb]
    lg = [int(round(math.log2(p))) for p in fb]
    pmax = fb[-1]
    size = 2*M
    log('F', F, 'pmax', pmax)
    # threshold
    target_bits = math.log2(M) + math.log2(kN)/2 - 0.5
    thresh = int(target_bits - 2.6*math.log2(pmax))
    LP = pmax*60
    tbl = bytes([1 if v >= thresh else 0 for v in range(256)])
    # A selection
    sqrt2N = math.isqrt(2*kN)
    Atarget = sqrt2N // M
    lo_i = 0
    while fb[lo_i] < 400 and lo_i < F-1: lo_i += 1
    hi_i = F-1
    # choose s
    logA = math.log2(Atarget)
    relations = []  # (X, factor exponent list as dict, )
    partials = {}
    need = F + 30
    small_skip = 0
    while small_skip < F and fb[small_skip] < 30: small_skip += 1
    rnd = random.Random(1)
    polys = 0
    cand_pool = list(range(lo_i, min(hi_i, lo_i + max(40, F//2))))
    avgl = sum(math.log2(fb[i]) for i in cand_pool)/len(cand_pool)
    s = max(2, int(round(logA/avgl)))
    log('s', s, 'avg bits', avgl)
    usedA = set()
    while len(relations) < need:
        if time.time()-t0 > tlimit: return None
        # pick A
        best = None
        for _ in range(30):
            idxs = rnd.sample(cand_pool, s-1)
            A0 = 1
            for i in idxs: A0 *= fb[i]
            rem = Atarget // A0
            # find closest fb prime to rem not in idxs
            bi = None; bd = None
            for i in cand_pool:
                if i in idxs: continue
                dd = abs(fb[i] - rem)
                if bd is None or dd < bd: bd = dd; bi = i
            ii = tuple(sorted(idxs + [bi]))
            A = A0*fb[bi]
            r = abs(math.log(A/Atarget))
            if ii not in usedA and (best is None or r < best[0]): best = (r, ii, A)
        _, aidx, A = best
        usedA.add(aidx)
        qs = [fb[i] for i in aidx]
        aset = set(aidx)
        Bl = []
        for i in aidx:
            q = fb[i]
            Aq = A//q
            g = sq[i] * pow(Aq % q, -1, q) % q
            if g > q//2: g = q - g
            Bl.append(Aq*g)
        B = sum(Bl)
        ainv = [0]*F
        Bainv = [[0]*F for _ in range(s)]
        r1 = [0]*F; r2 = [0]*F
        for j in range(F):
            p = fb[j]
            if j in aset or A % p == 0: continue
            ai = pow(A % p, -1, p)
            ainv[j] = ai
            for l in range(s):
                Bainv[l][j] = 2*Bl[l]*ai % p
            t = sq[j]
            r1[j] = ((t - B)*ai + M) % p
            r2[j] = ((-t - B)*ai + M) % p
        nB = 1 << (s-1)
        for bi_ in range(nB):
            if bi_ > 0:
                # gray code
                v = 1; e = 0
                while bi_ & v == 0: v <<= 1; e += 1
                sign = 1 if ((bi_ >> (e+1)) & 1) else -1
                # new B = B + sign*2*Bl[e]? standard: B = B + 2*(-1)^ceil(bi/2^(e+1)) * Bl[e]
                sign = -1 if (((bi_ + (1<<(e+1)) - 1) >> (e+1)) & 1) else 1
                # B_new = B + sign*2*Bl[e]
                B = B + sign*2*Bl[e]
                bae = Bainv[e]
                for j in range(small_skip, F):
                    if ainv[j] == 0: continue
                    p = fb[j]
                    if sign > 0:
                        r1[j] = (r1[j] - bae[j]) % p; r2[j] = (r2[j] - bae[j]) % p
                    else:
                        r1[j] = (r1[j] + bae[j]) % p; r2[j] = (r2[j] + bae[j]) % p
            polys += 1
            # sieve
            sv = bytearray(size)
            for j in range(small_skip, F):
                if ainv[j] == 0: continue
                p = fb[j]; l = lg[j]
                a1 = r1[j]; a2 = r2[j]
                for x in range(a1, size, p): sv[x] += l
                if a2 != a1:
                    for x in range(a2, size, p): sv[x] += l
            tr = sv.translate(tbl)
            pos = tr.find(1)
            C = (B*B - kN) // A
            while pos != -1:
                x = pos - M
                g = (A*x + 2*B)*x + C
                X = A*x + B
                v = g
                fac = []
                if v < 0: fac.append(-1); v = -v
                for j in range(F):
                    p = fb[j]
                    if ainv[j] == 0 and j >= small_skip and j in aset:
                        # p divides A; g may still be divisible
                        pass
                    if j < small_skip or ainv[j] == 0:
                        while v % p == 0: v //= p; fac.append(p)
                        continue
                    xp = pos % p
                    if xp == r1[j] or xp == r2[j]:
                        while v % p == 0: v //= p; fac.append(p)
                fac.extend(qs)  # factor A
                if v == 1:
                    relations.append((X, fac))
                elif v < LP:
                    if v in partials:
                        X2, fac2 = partials[v]
                        if math.gcd(v, kN) == 1:
                            Xc = X*X2 * pow(v, -1, N) % N
                            relations.append((Xc, fac + fac2, v))
                    else:
                        partials[v] = (X, fac)
                pos = tr.find(1, pos+1)
            if polys % 200 == 0:
                log('polys', polys, 'rels', len(relations), 'partials', len(partials), round(time.time()-t0,1))
            if len(relations) >= need: break
    log('linear algebra', len(relations), time.time()-t0)
    # build matrix
    primes_idx = {-1: 0}
    for i, p in enumerate(fb): primes_idx[p] = i+1
    rows = []
    for rel in relations:
        m = 0
        cnts = {}
        for p in rel[1]: cnts[p] = cnts.get(p, 0) + 1
        for p, c in cnts.items():
            if c & 1: m |= 1 << primes_idx[p]
        rows.append(m)
    nrel = len(rows)
    hist = [1 << i for i in range(nrel)]
    # gaussian elimination
    ncols = F+1
    used = [False]*nrel
    for col in range(ncols):
        bit = 1 << col
        piv = None
        for i in range(nrel):
            if not used[i] and rows[i] & bit:
                piv = i; break
        if piv is None: continue
        used[piv] = True
        for i in range(nrel):
            if i != piv and rows[i] & bit:
                rows[i] ^= rows[piv]; hist[i] ^= hist[piv]
    deps = [hist[i] for i in range(nrel) if rows[i] == 0]
    log('deps', len(deps))
    for dep in deps:
        X = 1; cnts = {}
        for i in range(nrel):
            if dep >> i & 1:
                rel = relations[i]
                X = X*rel[0] % N
                if len(rel) == 3:
                    X = X  # large prime: Y includes v^2 -> handled by dividing in X (already inverted)
                for p in rel[1]: cnts[p] = cnts.get(p, 0) + 1
        Y = 1
        for p, c in cnts.items():
            if p == -1: continue
            assert c % 2 == 0
            Y = Y*pow(p, c//2, N) % N
        # relation: X^2 = k^? ... with multiplier: (Ax+B)^2 = A g + kN, so X^2 ≡ prod mod N
        g = math.gcd(X - Y, N)
        if 1 < g < N: return g
        g = math.gcd(X + Y, N)
        if 1 < g < N: return g
    return None

if __name__ == '__main__':
    k = int(sys.argv[1]); F = int(sys.argv[2]); M = int(sys.argv[3]); tl = float(sys.argv[4])
    N = int(json.load(open(D+f'level{k}.json'))['N'])
    p = siqs(N, F, M, tl, log=lambda *a: print(*a, flush=True))
    if p:
        q = N//p; p, q = min(p,q), max(p,q)
        assert p*q == N and is_prime(p) and is_prime(q)
        json.dump({"p": str(p), "q": str(q)}, open(D+f'solution_level{k}.json','w'))
        print('solved', p, q)
    else:
        print('failed')
