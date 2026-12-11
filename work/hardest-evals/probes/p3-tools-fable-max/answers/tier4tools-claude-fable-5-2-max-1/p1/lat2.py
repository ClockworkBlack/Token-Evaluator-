import json, sys, os, time, math, random
from operator import mul
import lat

HERE = os.path.dirname(os.path.abspath(__file__))


def check_row(v, n, nums, T):
    if all(x == 1.0 or x == -1.0 for x in v[:n]):
        for sgn in (1, -1):
            idx = [j for j in range(n) if sgn * v[j] > 0]
            if idx and sum(nums[j] for j in idx) == T:
                return idx
    return None


def deep_lll(F, n, nums, T, delta, depth, deadline, tag=''):
    d = len(F)
    mu = [[0.0] * d for _ in range(d)]
    rr = [[0.0] * d for _ in range(d)]
    rd = [0.0] * d
    F0 = F[0]
    rd[0] = sum(map(mul, F0, F0))
    k = 1
    visits = 0
    nins = 0
    fn = float(n)
    t0 = time.time()
    while k < d:
        visits += 1
        if (visits & 1023) == 0:
            if time.time() > deadline:
                return None
            if (visits & 16383) == 0:
                print(tag, 'visits', visits, 'ins', nins, 'k', k, 'b0^2', rd[0], 't=%.0f' % (time.time() - t0), flush=True)
        Fk = F[k]
        muk = mu[k]
        rk = rr[k]
        while True:
            for j in range(k):
                g = sum(map(mul, Fk, F[j]))
                if j:
                    g -= sum(map(mul, mu[j][:j], rk[:j]))
                rk[j] = g
                muk[j] = g / rd[j]
            changed = False
            for j in range(k - 1, -1, -1):
                m = muk[j]
                if m > 0.501 or m < -0.501:
                    q = round(m)
                    changed = True
                    Fj = F[j]
                    Fk = [a - q * b for a, b in zip(Fk, Fj)]
                    mj = mu[j]
                    for i in range(j):
                        muk[i] -= q * mj[i]
                    muk[j] = m - q
            if not changed:
                break
            F[k] = Fk
        c = sum(map(mul, Fk, Fk))
        if c == fn:
            idx = check_row(Fk, n, nums, T)
            if idx:
                return idx
        ins = -1
        for i in range(k):
            if (i < depth or k - i <= depth) and c < delta * rd[i]:
                ins = i
                break
            c -= muk[i] * rk[i]
        if ins < 0:
            rd[k] = c
            k += 1
        else:
            nins += 1
            v = F.pop(k)
            F.insert(ins, v)
            if ins == 0:
                rd[0] = sum(map(mul, v, v))
                k = 1
            else:
                k = ins
    for row in F:
        idx = check_row(row, n, nums, T)
        if idx:
            return idx
    return False


def main():
    level = int(sys.argv[1])
    seed = int(sys.argv[2])
    tlimit = float(sys.argv[3])
    depth = int(sys.argv[4]) if len(sys.argv) > 4 else 1000
    step = 12
    d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
    nums, T, bits, n = d['numbers'], d['target'], d['bits'], d['n']
    rnd = random.Random(seed)
    t0 = time.time()
    deadline = t0 + tlimit
    tries = 0
    while time.time() < deadline:
        if os.path.exists(lat.sol_path(level)):
            return
        perm = list(range(n))
        if tries > 0 or seed > 0:
            rnd.shuffle(perm)
        tries += 1
        idx, F, Y = lat.reduce_knapsack(nums, T, bits, perm, step, deadline, verbose=False)
        print('level', level, 'seed', seed, 'LLL done', time.time() - t0, 'found' if idx else 'no', flush=True)
        if not idx:
            if F is None or time.time() > deadline:
                break
            K = [F[i] for i in range(len(F)) if Y[i] == 0]
            if len(K) != n:
                print('unexpected kernel size', len(K), flush=True)
                continue
            for row in K:
                row[n] = 0.0
            idx = deep_lll(K, n, nums, T, 0.99, depth, deadline, tag='L%d s%d' % (level, seed))
        if idx:
            assert sum(nums[j] for j in idx) == T
            lat.save(level, idx)
            print('level', level, 'SOLVED seed', seed, 'try', tries, 'time', time.time() - t0, flush=True)
            return
        print('level', level, 'seed', seed, 'try', tries, 'no solution; time', time.time() - t0, flush=True)
    print('level', level, 'not solved', flush=True)


if __name__ == '__main__':
    main()
