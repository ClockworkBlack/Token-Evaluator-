import json, sys, os, time, math, random
from operator import mul
import lat
from lat2 import check_row

HERE = os.path.dirname(os.path.abspath(__file__))


class Found(Exception):
    def __init__(self, idx):
        self.idx = idx


class Timeout(Exception):
    pass


class Red:
    def __init__(self, F, n, nums, T, deadline):
        self.F = F
        self.n = n
        self.nums = nums
        self.T = T
        d = len(F)
        self.d = d
        self.mu = [[0.0] * d for _ in range(d)]
        self.rr = [[0.0] * d for _ in range(d)]
        self.rd = [0.0] * d
        self.deadline = deadline
        self.enodes = 0

    def chk(self, row):
        idx = check_row(row, self.n, self.nums, self.T)
        if idx:
            raise Found(idx)

    def lll(self, kstart, delta=0.99):
        F = self.F
        mu = self.mu
        rr = self.rr
        rd = self.rd
        d = self.d
        fn = float(self.n)
        if kstart <= 0:
            F0 = F[0]
            rd[0] = sum(map(mul, F0, F0))
            if rd[0] == fn:
                self.chk(F0)
            k = 1
        else:
            k = kstart
        visits = 0
        while k < d:
            visits += 1
            if (visits & 255) == 0 and time.time() > self.deadline:
                raise Timeout()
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
                self.chk(Fk)
            rkk = c - sum(map(mul, muk[:k], rk[:k]))
            if rkk >= (delta - muk[k - 1] * muk[k - 1]) * rd[k - 1]:
                rd[k] = rkk
                k += 1
            else:
                F[k], F[k - 1] = F[k - 1], F[k]
                if k == 1:
                    F0 = F[0]
                    rd[0] = sum(map(mul, F0, F0))
                    if rd[0] == fn:
                        self.chk(F0)
                else:
                    k -= 1

    def enum(self, j, k, prune):
        mu = self.mu
        rd = self.rd
        n = k - j + 1
        B = rd[j:k + 1]
        muT = [[mu[j + i][j + t] for i in range(t + 1, n)] for t in range(n)]
        R = 0.99 * B[0]
        if prune > 0:
            fr = [min(1.0, (n - t) / n + prune) for t in range(n)]
        else:
            fr = [1.0] * n
        bounds = [R * f for f in fr]
        v = [0] * n
        v[0] = 1
        c = [0.0] * n
        w = [0] * n
        rho = [0.0] * (n + 1)
        last = 0
        t = 0
        best = None
        nodes = 0
        maxnodes = 3000000
        while True:
            nodes += 1
            diff = v[t] - c[t]
            r = rho[t + 1] + diff * diff * B[t]
            if r <= bounds[t]:
                if t == 0:
                    best = v[:]
                    R = r * 0.999
                    bounds = [R * f for f in fr]
                else:
                    rho[t] = r
                    t -= 1
                    ct = -sum(map(mul, v[t + 1:], muT[t]))
                    c[t] = ct
                    v[t] = round(ct)
                    w[t] = 1
                    continue
            t += 1
            if t == n or nodes > maxnodes:
                break
            if t >= last:
                last = t
                v[t] += 1
            else:
                if v[t] > c[t]:
                    v[t] -= w[t]
                else:
                    v[t] += w[t]
                w[t] += 1
        self.enodes += nodes
        return best

    def bkz(self, beta, prune, maxtours):
        d = self.d
        F = self.F
        z = 0
        j = -1
        tours = 0
        t0 = time.time()
        while z < d - 1:
            j += 1
            if j >= d - 1:
                j = 0
                tours += 1
                print('   beta', beta, 'tour', tours, 'b0^2', self.rd[0], 'enodes', self.enodes, 't=%.0f' % (time.time() - t0), flush=True)
                if tours >= maxtours:
                    return
            if time.time() > self.deadline:
                raise Timeout()
            k = min(j + beta - 1, d - 1)
            best = self.enum(j, k, prune)
            if best is None:
                z += 1
                continue
            pos = -1
            for i in range(len(best) - 1, -1, -1):
                if best[i] == 1 or best[i] == -1:
                    pos = i
                    break
            if pos < 0:
                z += 1
                continue
            ncol = len(F[0])
            nv = [0.0] * ncol
            for i, co in enumerate(best):
                if co:
                    Fi = F[j + i]
                    nv = [a + co * b for a, b in zip(nv, Fi)]
            del F[j + pos]
            F.insert(j, nv)
            z = 0
            self.lll(j)


def main():
    level = int(sys.argv[1])
    seed = int(sys.argv[2])
    tlimit = float(sys.argv[3])
    betas = [int(x) for x in sys.argv[4].split(',')]
    prune = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
    nums, T, bits, n = d['numbers'], d['target'], d['bits'], d['n']
    rnd = random.Random(seed)
    t0 = time.time()
    deadline = t0 + tlimit
    perm = list(range(n))
    if seed > 0:
        rnd.shuffle(perm)
    idx, F, Y = lat.reduce_knapsack(nums, T, bits, perm, 12, deadline, verbose=False)
    print('level', level, 'seed', seed, 'LLL done', time.time() - t0, 'found' if idx else 'no', flush=True)
    if not idx:
        K = [F[i] for i in range(len(F)) if Y[i] == 0]
        assert len(K) == n
        for row in K:
            row[n] = 0.0
        red = Red(K, n, nums, T, deadline)
        try:
            red.lll(0)
            for beta in betas:
                print('  start beta', beta, 'time', time.time() - t0, flush=True)
                red.bkz(beta, prune if beta > 22 else 0.0, 12)
            for row in red.F:
                red.chk(row)
        except Found as e:
            idx = e.idx
        except Timeout:
            print('timeout', flush=True)
    if idx:
        assert sum(nums[j] for j in idx) == T
        if not os.path.exists(lat.sol_path(level)):
            lat.save(level, idx)
        print('level', level, 'SOLVED seed', seed, 'time', time.time() - t0, flush=True)
    else:
        print('level', level, 'seed', seed, 'not solved', time.time() - t0, flush=True)


if __name__ == '__main__':
    main()
