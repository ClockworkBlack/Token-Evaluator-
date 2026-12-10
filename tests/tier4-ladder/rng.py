"""Deterministic random numbers for the tier4 suites: identical on every Python version. Standard library only.

Use R("tier4", EPOCH, family, level, seed) as the root of an instance and r.child("label") for independent sub-streams.
Never use the `random` module, hash(), set order of strings, the clock or os.urandom in a generator.
"""
import hashlib

EPOCH = "2026-12a"  # change this for a completely fresh set of instances
_MASK = (1 << 64) - 1


class R(object):
    def __init__(self, *parts):
        self.label = "|".join(str(p) for p in parts)
        self.s = int.from_bytes(hashlib.sha256(self.label.encode("utf-8")).digest()[:8], "big")

    def child(self, *parts):
        """An independent stream named after this one plus the given labels (does not advance this stream)."""
        return R(self.label, *parts)

    def next(self):
        """Next 64-bit value (splitmix64)."""
        self.s = (self.s + 0x9E3779B97F4A7C15) & _MASK
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return z ^ (z >> 31)

    def bits(self, k):
        """A uniform integer with at most k bits (k >= 1)."""
        x, got = 0, 0
        while got < k:
            x = (x << 64) | self.next()
            got += 64
        return x >> (got - k)

    def below(self, n):
        """Uniform integer in [0, n)."""
        if n <= 0:
            raise ValueError("below() needs n >= 1")
        k = max(1, (n - 1).bit_length())
        while True:
            x = self.bits(k)
            if x < n:
                return x

    def between(self, a, b):
        """Uniform integer in [a, b], both ends included."""
        return a + self.below(b - a + 1)

    def chance(self, num, den):
        """True with probability num/den."""
        return self.below(den) < num

    def choice(self, seq):
        return seq[self.below(len(seq))]

    def shuffle(self, lst):
        """Shuffle a list in place (Fisher-Yates) and return it."""
        for i in range(len(lst) - 1, 0, -1):
            j = self.below(i + 1)
            lst[i], lst[j] = lst[j], lst[i]
        return lst

    def sample(self, seq, k):
        """k distinct items of seq, in random order."""
        pool = list(seq)
        if k > len(pool):
            raise ValueError("sample larger than the population")
        for i in range(k):
            j = i + self.below(len(pool) - i)
            pool[i], pool[j] = pool[j], pool[i]
        return pool[:k]
