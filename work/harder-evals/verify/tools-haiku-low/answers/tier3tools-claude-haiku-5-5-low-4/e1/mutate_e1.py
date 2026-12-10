import glob
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcodec import decode, encode  # noqa: E402

rng = random.Random(9)
seeds = [open(f, 'rb').read() for f in sorted(glob.glob('samples/*.rcf'))]
other = 0
accepted = 0
for trial in range(20000):
    b = bytearray(rng.choice(seeds))
    for _ in range(rng.randint(1, 3)):
        op = rng.random()
        if op < 0.5 and b:
            b[rng.randrange(len(b))] = rng.randrange(256)
        elif op < 0.75 and b:
            del b[rng.randrange(len(b))]
        else:
            b.insert(rng.randrange(len(b) + 1), rng.randrange(256))
    data = bytes(b)
    # keep the CRC valid sometimes so the body parser is exercised
    if rng.random() < 0.7 and len(data) >= 4:
        import zlib
        data = data[:-4] + zlib.crc32(data[:-4]).to_bytes(4, 'big')
    try:
        recs = decode(data)
        accepted += 1
        if encode(recs) != data:
            other += 1
            print('ACCEPTED BUT NOT CANONICAL', trial)
    except ValueError:
        pass
    except Exception as e:  # noqa
        other += 1
        if other < 5:
            print('WRONG EXCEPTION', trial, repr(e))
print('accepted', accepted, 'other problems', other)
