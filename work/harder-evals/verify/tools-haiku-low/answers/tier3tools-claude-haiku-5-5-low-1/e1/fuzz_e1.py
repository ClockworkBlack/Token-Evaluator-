import random
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rcodec  # noqa: E402

R = random.Random(1)


def rv(d=0):
    c = R.randrange(9 if d < 3 else 5)
    if c == 0:
        return R.choice([None, True, False])
    if c == 1:
        return R.randint(-2**63, 2**63 - 1) if R.random() < 0.5 else R.randint(-70, 70)
    if c == 2:
        return R.choice([0.0, -0.0, 0.1, 1.0, 3.25, 1e300, 1e-300, 2.0**24 + 1, R.uniform(-1e6, 1e6)])
    if c == 3:
        return "".join(R.choice("ab é日\n\"") for _ in range(R.randrange(0, 40)))
    if c == 4:
        return R.choice(["k", "ab", "alpha", "x" * 40])
    if c == 5:
        return [rv(d + 1) for _ in range(R.randrange(0, 5))]
    if c == 6:
        return [{R.choice(["a", "b", "c"]): rv(d + 1) for _ in range(R.randrange(0, 4))}
                for _ in range(R.randrange(0, 5))]
    if c == 7:
        return [R.randint(-5, 500) for _ in range(R.randrange(0, 6))]
    return {R.choice(["a", "b", "k" + str(i)]): rv(d + 1) for i in range(R.randrange(0, 50))}


bad = 0
for it in range(3000):
    recs = [{("k%d" % i): rv(1) for i in range(R.randrange(0, 6))} for _ in range(R.randrange(0, 4))]
    b = rcodec.encode(recs)
    back = rcodec.decode(b)
    if rcodec.encode(back) != b or repr(back) != repr(recs):
        bad += 1
        if bad < 3:
            print("MISMATCH", repr(recs)[:200], repr(back)[:200])
print("roundtrip bad", bad)

crash = 0
accepted_mut = 0
base = rcodec.encode([{"a": [1, 2, 3], "b": "hello world!", "c": {"x": 1.5}}])
for i in range(len(base)):
    for delta in (1, 0x80, 0xFF):
        m = bytearray(base)
        m[i] ^= delta
        try:
            rcodec.decode(bytes(m))
            accepted_mut += 1
        except ValueError:
            pass
        except Exception as e:  # noqa
            crash += 1
            print("CRASH", i, repr(e))
for n in range(len(base)):
    try:
        rcodec.decode(base[:n])
    except ValueError:
        pass
    except Exception as e:  # noqa
        crash += 1
        print("CRASH trunc", n, repr(e))
print("crashes", crash, "mutations accepted", accepted_mut)
