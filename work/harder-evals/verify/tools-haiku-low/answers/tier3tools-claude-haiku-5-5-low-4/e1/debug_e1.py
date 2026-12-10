import json
from rcodec import decode, encode

for n in ['s05', 's06', 's14']:
    b = open('samples/%s.rcf' % n, 'rb').read()
    js = json.load(open('samples/%s.json' % n, encoding='utf-8'))
    enc = encode(js)
    # first differing byte after the record-length prefix (search from offset 7)
    i = next((k for k in range(7, min(len(enc), len(b))) if enc[k] != b[k]), None)
    print(n, len(b), len(enc), 'first body diff at', i)
    if i is not None:
        print('  sample:', b[max(0, i - 12):i + 8].hex(' '))
        print('  encode:', enc[max(0, i - 12):i + 8].hex(' '))
    print('  sample tail:', b[-40:-4].hex(' '))
    print('  encode tail:', enc[-40:-4].hex(' '))
