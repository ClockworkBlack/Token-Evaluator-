import json, sys, os, time, math, random
from operator import mul

HERE = os.path.dirname(os.path.abspath(__file__))


def sol_path(level):
    return os.path.join(HERE, 'solution_level%d.json' % level)


def lll(F, Y, s, n, delta=0.99, deadline=None):
    """F: list of float rows (n short coords + 1 scaled last coord). Y: exact last coords. In-place."""
    d = len(F)
    mu = [[0.0] * d for _ in range(d)]
    rr = [[0.0] * d for _ in range(d)]
    rd = [0.0] * d
    F0 = F[0]
    rd[0] = sum(map(mul, F0, F0))
    k = 1
    visits = 0
    ldexp = math.ldexp
    while k < d:
        visits += 1
        if deadline and (visits & 255) == 0 and time.time() > deadline:
            return False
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
            yk = Y[k]
            for j in range(k - 1, -1, -1):
                m = muk[j]
                if m > 0.501 or m < -0.501:
                    q = round(m)
                    changed = True
                    Fj = F[j]
                    Fk = [a - q * b for a, b in zip(Fk, Fj)]
                    yk -= q * Y[j]
                    mj = mu[j]
                    for i in range(j):
                        muk[i] -= q * mj[i]
                    muk[j] = m - q
            if not changed:
                break
            Y[k] = yk
            Fk[n] = ldexp(float(yk), -s)
            F[k] = Fk
        rkk = sum(map(mul, Fk, Fk)) - sum(map(mul, muk[:k], rk[:k]))
        if rkk >= (delta - muk[k - 1] * muk[k - 1]) * rd[k - 1]:
            rd[k] = rkk
            k += 1
        else:
            F[k], F[k - 1] = F[k - 1], F[k]
            Y[k], Y[k - 1] = Y[k - 1], Y[k]
            if k == 1:
                F0 = F[0]
                rd[0] = sum(map(mul, F0, F0))
            else:
                k -= 1
    return True


def find_solution(F, Y, n, nums, T):
    for i in range(len(F)):
        if Y[i] != 0:
            continue
        v = F[i][:n]
        if all(x == 1.0 or x == -1.0 for x in v):
            for sgn in (1, -1):
                idx = [j for j in range(n) if sgn * v[j] > 0]
                if idx and sum(nums[j] for j in idx) == T:
                    return idx
    return None


def save(level, idx):
    path = sol_path(level)
    tmp = path + '.tmp%d' % os.getpid()
    with open(tmp, 'w') as f:
        json.dump({"indices": sorted(idx)}, f)
    os.replace(tmp, path)


def build(nums, T, perm):
    n = len(nums)
    F = []
    Y = []
    for i in perm:
        row = [0.0] * (n + 1)
        row[i] = 2.0
        F.append(row)
        Y.append(nums[i])
    F.append([1.0] * n + [0.0])
    Y.append(T)
    return F, Y


def reduce_knapsack(nums, T, bits, perm, step, deadline, delta=0.99, verbose=True):
    n = len(nums)
    F, Y = build(nums, T, perm)
    s = bits + 2
    t0 = time.time()
    while True:
        for i in range(n + 1):
            F[i][n] = math.ldexp(float(Y[i]), -s)
        ok = lll(F, Y, s, n, delta, deadline)
        if not ok:
            return None, F, Y
        idx = find_solution(F, Y, n, nums, T)
        if verbose:
            print('  stage s=%d done t=%.1f maxnorm2=%.0f' % (s, time.time() - t0, max(sum(map(mul, f, f)) for f in F)), flush=True)
        if idx:
            return idx, F, Y
        if s <= -14:
            break
        s = max(s - step, -14)
    return None, F, Y


def main():
    level = int(sys.argv[1])
    seed = int(sys.argv[2])
    tlimit = float(sys.argv[3])
    step = int(sys.argv[4]) if len(sys.argv) > 4 else 12
    d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
    nums, T, bits, n = d['numbers'], d['target'], d['bits'], d['n']
    rnd = random.Random(seed)
    t0 = time.time()
    deadline = t0 + tlimit
    tries = 0
    while time.time() < deadline:
        if os.path.exists(sol_path(level)):
            return
        perm = list(range(n))
        if tries > 0 or seed > 0:
            rnd.shuffle(perm)
        tries += 1
        idx, F, Y = reduce_knapsack(nums, T, bits, perm, step, deadline)
        if idx:
            assert sum(nums[j] for j in idx) == T
            save(level, idx)
            print('level', level, 'SOLVED by LLL try', tries, 'time', time.time() - t0, flush=True)
            return
        print('level', level, 'try', tries, 'no solution; time', time.time() - t0, flush=True)
    print('level', level, 'not solved', flush=True)


if __name__ == '__main__':
    main()
