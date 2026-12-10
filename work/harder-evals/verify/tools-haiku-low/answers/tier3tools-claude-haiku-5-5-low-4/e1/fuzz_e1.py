import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcodec import decode, encode  # noqa: E402


def rnd_str(rng):
    alphabet = "abcxyz é日→ 0"
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 70)))


def rnd_val(rng, depth=0):
    c = rng.random()
    if depth > 3 or c < 0.5:
        k = rng.randint(0, 7)
        if k == 0:
            return rng.randint(-2 ** 63, 2 ** 63 - 1)
        if k == 1:
            return rng.randint(-200, 200)
        if k == 2:
            return rng.choice([0.5, 1.0, -0.0, 0.1, 1e300, 16777217.0, 3.25, -7.5e-5])
        if k == 3:
            return rng.random() < 0.5
        if k == 4:
            return None
        if k == 5:
            return rnd_str(rng)
        if k == 6:
            return rng.choice(["k", "name", "x" * 70, "é" * 4])
        return rng.uniform(-1e6, 1e6)
    if c < 0.75:
        return [rnd_val(rng, depth + 1) for _ in range(rng.randint(0, 5))]
    return {rng.choice(["a", "bb", "ccc", "dddd", "", "e" * 50]): rnd_val(rng, depth + 1)
            for _ in range(rng.randint(0, 4))}


def main():
    rng = random.Random(3)
    fails = 0
    for trial in range(2000):
        recs = [{rng.choice(["k%d" % i for i in range(50)]): rnd_val(rng) for _ in range(rng.randint(0, 4))}
                for _ in range(rng.randint(0, 3))]
        try:
            b = encode(recs)
            d = decode(b)
            if encode(d) != b or repr(d) != repr(recs):
                fails += 1
                if fails < 3:
                    print("MISMATCH", trial)
        except Exception as e:  # noqa
            fails += 1
            if fails < 3:
                print("EXC", trial, repr(e))
    print("roundtrip failures:", fails)
    bad_inputs = [None, {}, [1], [{1: 2}], [{"a": (1,)}], [{"a": 2 ** 63}], [{"a": float("nan")}],
                  [{"a": b"x"}], [{"a": 1.0j}]]
    for x in bad_inputs:
        try:
            encode(x if isinstance(x, list) else [x] if x is not None else x)
            print("no error for", repr(x))
        except ValueError:
            pass
        except Exception as e:
            print("wrong exception for", repr(x), repr(e))
    print("encode checks done")


if __name__ == "__main__":
    main()
