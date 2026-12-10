import glob, json, sys
sys.path.insert(0, '/tmp/tbr-eval-sk4x7tjy/e1')
from rcodec import decode, encode
for f in sorted(glob.glob('/tmp/tbr-eval-sk4x7tjy/e1/samples/s*.rcf')):
    d = open(f, 'rb').read()
    j = json.load(open(f[:-3] + 'json'))
    try:
        r = decode(d)
        print(f[-7:], r == j and json.dumps(r) == json.dumps(j), encode(j) == d)
    except Exception as e:
        print(f[-7:], 'ERR', e)
for f in glob.glob('/tmp/tbr-eval-sk4x7tjy/e1/samples/bad/*'):
    try:
        decode(open(f, 'rb').read()); print('NO', f)
    except ValueError as e:
        print(f[-20:], e)
