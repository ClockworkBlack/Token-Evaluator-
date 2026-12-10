import glob, json
from rcodec import *
for f in sorted(glob.glob('samples/s*.rcf')):
    d = open(f, 'rb').read(); r = decode(d)
    j = json.load(open(f[:-3] + 'json'))
    assert json.dumps(r) == json.dumps(j) and encode(j) == d, f
for f in glob.glob('samples/bad/*'):
    try:
        decode(open(f, 'rb').read()); print('NOT', f)
    except ValueError as e:
        print(f, e)
print('ok')
