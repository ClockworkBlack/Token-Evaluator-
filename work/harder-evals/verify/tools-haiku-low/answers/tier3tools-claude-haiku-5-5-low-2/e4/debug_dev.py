import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clean

dev_want = sys.argv[1]
devices = clean.load_devices()
q = json.load(open(os.path.join(clean.HERE, 'out', 'quarantine.json')))
rows = []
for name in sorted(os.listdir(clean.EXPORTS)):
    lines = clean.split_lines(open(os.path.join(clean.EXPORTS, name), 'rb').read())
    export = clean.parse_time(lines[0][len('#export_time='):])[0]
    unit = None
    for ln, raw in enumerate(lines, 1):
        if raw == '#unit=Wh':
            unit = 'Wh'; continue
        if raw == '#unit=kWh':
            unit = 'kWh'; continue
        if raw.startswith('#') or raw.strip(' ') == '':
            continue
        f = raw.split(',')
        if len(f) != 3 or f[0].strip(' ').upper() != dev_want:
            continue
        try:
            tb, local = clean.parse_time(f[1])
            wh = clean.parse_counter(f[2], unit)
        except ValueError:
            continue
        dv = devices[dev_want]
        t = tb - dv['offset'] if local else tb
        inst = t - dv['skew']
        key = '%s:%d' % (name, ln)
        rows.append((inst, wh, key, q.get(key), raw))
for r in sorted(rows):
    print(clean.fmt_instant(r[0]), r[1], r[2], r[3], r[4][:60])
