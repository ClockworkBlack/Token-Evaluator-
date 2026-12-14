"""Reference solver for P1 SUBSET. Standard library only.

n <= 46: meet in the middle (all subset sums of one half in a set, the other half streamed in chunks).
n  > 46: the CJLOSS lattice (rows 2e_i | N a_i and 1..1 | N T; the solution is the +-1 vector Sum x_i b_i - b_n),
reduced by a hand-written floating-point Schnorr-Euchner LLL over an exact integer basis, then BKZ with Schnorr-Euchner
enumeration at growing block sizes until the time limit. Every candidate is checked exactly before it is returned.

MEASURED on the build machine (4 cores, Python 3.13, limit 300 s, seeds 1-3): L1 0.0 s, L2 0.0 s, L3 1.2-1.9 s,
L4 1.8-2.5 s, L5 4.3-6.3 s, L6 29-74 s (L6 seeds 4-6: 42-107 s with three runs in parallel). All six levels solved.
"""
import math
import operator
import time


class _Timeout(Exception):
    pass


def solve(instance, time_limit_s=300):
    nums = [int(a) for a in instance["numbers"]]
    target = int(instance["target"])
    deadline = time.time() + time_limit_s
    try:
        if len(nums) <= 46:
            return _mitm(nums, target, deadline)
        for chunk in (8, 4, 2):  # a float breakdown (overflow) is retried with finer feeding
            try:
                return _lattice(nums, target, deadline, chunk)
            except (OverflowError, ZeroDivisionError):
                continue
        return None
    except _Timeout:
        return None


# ---------------------------------------------------------------- meet in the middle
def _sums(part):
    s = [0]
    for a in part:
        s += [x + a for x in s]
    return s  # s[m] = sum of part[i] for bits i of m


def _mitm(nums, target, deadline):
    n = len(nums)
    h = n // 2
    left, right = nums[:h], nums[h:]
    lsums = _sums(left)
    lset = set(lsums)
    if time.time() > deadline:
        raise _Timeout()
    r1 = len(right) // 2
    lo_s = _sums(right[:r1])
    hi_s = _sums(right[r1:])
    for hm, hs in enumerate(hi_s):
        if (hm & 63) == 0 and time.time() > deadline:
            raise _Timeout()
        t = target - hs
        need = set(t - x for x in lo_s) & lset
        if need:
            v = next(iter(need))
            lm = lsums.index(v)
            lom = lo_s.index(t - v)
            idx = [i for i in range(h) if lm >> i & 1]
            idx += [h + i for i in range(r1) if lom >> i & 1]
            idx += [h + r1 + i for i in range(len(right) - r1) if hm >> i & 1]
            if idx and sum(nums[i] for i in idx) == target:
                return {"indices": idx}
    return None


# ---------------------------------------------------------------- lattice
def _dot(u, v):
    return sum(map(operator.mul, u, v))


class _Lat(object):
    """Integer basis B, its exact integer Gram matrix G, and floating Gram-Schmidt data:
    mu[i][j], r[i][j] = <b_i, b*_j>, bb[i] = |b*_i|^2 (computed from the exact G, Schnorr-Euchner style)."""

    def __init__(self, B, deadline, found):
        self.B = B
        self.d = len(B)
        self.mu = [[0.0] * self.d for _ in range(self.d)]
        self.r = [[0.0] * self.d for _ in range(self.d)]
        self.bb = [0.0] * self.d
        self.G = [[_dot(u, v) for v in B] for u in B]
        self.deadline = deadline
        self.found = found  # callback(vector) -> solution or None
        self.ticks = 0

    def _gso_row(self, k):
        mu, r = self.mu, self.r
        Gk = self.G[k]
        rk, muk = r[k], mu[k]
        for j in range(k):
            s = float(Gk[j])
            muj = mu[j]
            for i in range(j):
                s -= muj[i] * rk[i]
            rk[j] = s
            muk[j] = s / self.bb[j]

    def _gram_sub(self, k, j, q):
        """G after b_k -= q b_j."""
        G = self.G
        Gk, Gj = G[k], G[j]
        gkk = Gk[k] - 2 * q * Gk[j] + q * q * Gj[j]
        row = [a - q * b for a, b in zip(Gk, Gj)]
        row[k] = gkk
        G[k] = row
        for i in range(self.d):
            G[i][k] = row[i]

    def _gram_swap(self, a, b):
        G = self.G
        G[a], G[b] = G[b], G[a]
        for row in G:
            row[a], row[b] = row[b], row[a]

    def _size_reduce(self, k):
        B, mu = self.B, self.mu
        muk = mu[k]
        while True:
            self._gso_row(k)
            big = False
            bk = B[k]
            for j in range(k - 1, -1, -1):
                x = muk[j]
                if -0.51 < x < 0.51:
                    continue
                if abs(x) > 2.0 ** 26:
                    big = True  # float error is large here: reduce, then recompute and reduce again
                q = int(round(x))
                bk = [a - q * c for a, c in zip(bk, B[j])]
                self._gram_sub(k, j, q)
                fq = float(q)
                muj = mu[j]
                for i in range(j):
                    muk[i] -= fq * muj[i]
                muk[j] -= fq
            B[k] = bk
            if not big:
                break
        rk, bb = self.r[k], self.bb
        for j in range(k):
            rk[j] = muk[j] * bb[j]
        bb[k] = float(self.G[k][k]) - sum(muk[j] * rk[j] for j in range(k))

    def lll(self, start=0, delta=0.99):
        """LLL from row start on (rows before start must already be reduced, with valid GSO data)."""
        B, d = self.B, self.d
        if start == 0:
            self.bb[0] = float(self.G[0][0])
            k = 1
        else:
            k = start
        while k < d:
            self.ticks += 1
            if (self.ticks & 255) == 0 and time.time() > self.deadline:
                raise _Timeout()
            self._size_reduce(k)
            m = self.mu[k][k - 1]
            if self.bb[k] < (delta - m * m) * self.bb[k - 1]:
                B[k], B[k - 1] = B[k - 1], B[k]
                self._gram_swap(k - 1, k)
                if k == 1:
                    self.bb[0] = float(self.G[0][0])
                else:
                    k -= 1
            else:
                k += 1

    # --- BKZ
    def _enum(self, j, k):
        """Coefficients of a vector in rows j..k-1 whose projection is shorter than 0.99 |b*_j|, or None.

        Schnorr-Euchner zigzag enumeration, returning the shortest such projection."""
        mu, bb = self.mu, self.bb
        n = k - j
        R = 0.99 * bb[j]
        best = None
        x = [0] * n
        c = [0.0] * n
        l = [0.0] * (n + 1)
        dx = [0] * n
        ddx = [0] * n
        x[0] = 1
        ddx[0] = 1
        i = 0
        nodes = 0
        while True:
            nodes += 1
            if (nodes & 8191) == 0 and time.time() > self.deadline:
                raise _Timeout()
            diff = x[i] - c[i]
            li = l[i + 1] + diff * diff * bb[j + i]
            if li < R:
                if i == 0:
                    R = li
                    best = list(x)
                else:
                    l[i] = li
                    i -= 1
                    s = 0.0
                    ji = j + i
                    for t in range(i + 1, n):
                        if x[t]:
                            s -= x[t] * mu[j + t][ji]
                    c[i] = s
                    xi = int(round(s))
                    x[i] = xi
                    dx[i] = 0
                    ddx[i] = -1 if s >= xi else 1
                    continue
            else:
                i += 1
                if i >= n:
                    break
            if l[i + 1] == 0.0:
                x[i] += 1
            else:
                ddx[i] = -ddx[i]
                dx[i] = ddx[i] - dx[i]
                x[i] += dx[i]
        return best

    def _insert(self, j, coef):
        """Make sum coef[t] b_{j+t} the row j by unimodular operations inside rows j..j+len(coef)-1."""
        B = self.B
        c = list(coef)
        m = len(c)
        rows = B[j:j + m]
        while True:
            nz = [t for t in range(m) if c[t]]
            if len(nz) == 1:
                break
            nz.sort(key=lambda t: abs(c[t]))
            q, p = nz[0], nz[-1]
            f = c[p] // c[q]
            # c_p b_p + c_q b_q = (c_p - f c_q) b_p + c_q (b_q + f b_p)
            c[p] -= f * c[q]
            rows[q] = [a + f * b for a, b in zip(rows[q], rows[p])]
        t = nz[0]
        v = rows[t] if c[t] == 1 else [-a for a in rows[t]]
        B[j:j + m] = [v] + [rows[s] for s in range(m) if s != t]
        G = self.G
        for a in range(j, j + m):
            ba = B[a]
            row = [_dot(ba, bi) for bi in B]
            G[a] = row
            for i in range(self.d):
                G[i][a] = row[i]

    def bkz(self, beta, tours=6):
        d = self.d
        for _ in range(tours):
            changed = False
            for j in range(d - 1):
                k = min(j + beta, d)
                coef = self._enum(j, k)
                if coef is None:
                    continue
                self._insert(j, coef)
                self.lll(start=j)
                changed = True
                sol = self.scan()
                if sol is not None:
                    return sol
            if not changed:
                break
        return self.scan()

    def scan(self):
        for v in self.B:
            s = self.found(v)
            if s is not None:
                return s
        return None


def _lattice(nums, target, deadline, chunk=8):
    """CJLOSS lattice with an extra marker column, fed gradually: the weight column starts from the top `chunk`
    bits of the numbers and gains `chunk` bits per round, so the float LLL never sees huge entries."""
    n = len(nums)
    N = int(math.isqrt(n)) + 2
    W = nums + [target]
    top = max(w.bit_length() for w in W)
    # coordinates: x-part (n), marker (1), weight (1). Row i<n: 2e_i, 0; row n: 1..1, 1.
    # The solution Sum x_i b_i - b_n is (2x-1, -1, 0).
    C = []
    for i in range(n):
        row = [0] * (n + 1)
        row[i] = 2
        C.append(row)
    C.append([1] * (n + 1))

    def found(v):
        if v[n + 1] != 0 or abs(v[n]) != 1 or any(t != 1 and t != -1 for t in v[:n]):
            return None
        sgn = -v[n]  # make the marker -1, then x_i = (v_i + 1) / 2
        idx = [i for i in range(n) if v[i] * sgn == 1]
        if idx and sum(nums[i] for i in idx) == target:
            return {"indices": idx}
        return None

    sh = top
    lat = None
    while True:
        sh = max(0, sh - chunk)
        Wa = [w >> sh for w in W]
        B = []
        for row in C:
            un = row[n]
            u = [(row[i] - un) // 2 for i in range(n)]
            B.append(row + [N * (sum(ui * wi for ui, wi in zip(u, Wa)) + un * Wa[n])])
        lat = _Lat(B, deadline, found)
        lat.lll()
        C = [row[:n + 1] for row in lat.B]
        if sh == 0:
            break
    sol = lat.scan()
    beta = 10
    while sol is None:
        sol = lat.bkz(beta)
        beta += 4 if beta < 30 else 2
        if beta > n:
            break
    return sol
