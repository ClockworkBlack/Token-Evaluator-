import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcodec import decode, encode


def types(v):
    if isinstance(v, dict):
        return ('d', tuple((k, types(x)) for k, x in v.items()))
    if isinstance(v, list):
        return ('l', tuple(types(x) for x in v))
    return type(v).__name__


def same(a, b):
    return json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False) and types(a) == types(b)


ok = True
for f in sorted(glob.glob('samples/*.rcf')):
    data = open(f, 'rb').read()
    js = json.load(open(f[:-4] + '.json', encoding='utf-8'))
    try:
        d = decode(data)
        good = same(d, js) and encode(d) == data and encode(js) == data
    except Exception as e:
        good = False
        print('ERR', f, repr(e))
    print(f, 'OK' if good else 'FAIL')
    ok &= good
for f in sorted(glob.glob('samples/bad/*.rcf')):
    try:
        decode(open(f, 'rb').read())
        print(f, 'NOT REJECTED')
        ok = False
    except ValueError:
        print(f, 'rejected')
    except Exception as e:
        print(f, 'WRONG EXC', repr(e))
        ok = False
print('ALL OK' if ok else 'PROBLEMS')
