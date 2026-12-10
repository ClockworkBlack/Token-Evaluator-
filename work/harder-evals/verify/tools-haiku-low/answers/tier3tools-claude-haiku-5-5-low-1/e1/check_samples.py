import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rcodec  # noqa: E402

base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
ok = True
for rcf in sorted(glob.glob(os.path.join(base, "s*.rcf"))):
    js = rcf[:-4] + ".json"
    data = open(rcf, "rb").read()
    want = json.load(open(js, encoding="utf-8"))
    try:
        got = rcodec.decode(data)
        same = json.dumps(got, ensure_ascii=False) == json.dumps(want, ensure_ascii=False)
        print(os.path.basename(rcf), "decode", "OK" if same else "MISMATCH")
        if not same:
            ok = False
            print("  got ", json.dumps(got, ensure_ascii=False)[:400])
            print("  want", json.dumps(want, ensure_ascii=False)[:400])
    except Exception as e:  # noqa
        ok = False
        print(os.path.basename(rcf), "decode EXC", repr(e))
    try:
        enc = rcodec.encode(want)
        print(os.path.basename(rcf), "encode", "OK" if enc == data else "MISMATCH")
        if enc != data:
            ok = False
            print("  enc ", enc.hex(" "))
            print("  file", data.hex(" "))
    except Exception as e:  # noqa
        ok = False
        print(os.path.basename(rcf), "encode EXC", repr(e))

for bad in sorted(glob.glob(os.path.join(base, "bad", "*.rcf"))):
    try:
        rcodec.decode(open(bad, "rb").read())
        print(os.path.basename(bad), "ACCEPTED (should fail)")
        ok = False
    except ValueError:
        print(os.path.basename(bad), "rejected OK")
    except Exception as e:  # noqa
        ok = False
        print(os.path.basename(bad), "WRONG EXC", repr(e))
print("ALL OK" if ok else "PROBLEMS")
