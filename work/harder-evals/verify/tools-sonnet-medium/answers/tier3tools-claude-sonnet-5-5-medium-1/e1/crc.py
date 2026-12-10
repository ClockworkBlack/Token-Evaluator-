import zlib, struct
d = open('/tmp/tbr-eval-sk4x7tjy/e1/samples/s09.rcf', 'rb').read()
t = d[-4:]
print(t.hex())
tl = struct.unpack('<I', t)[0]; tb = struct.unpack('>I', t)[0]
for i in range(0, 6):
    for j in range(i, 10):
        c = zlib.crc32(d[i:j])
        if c in (tl, tb):
            print('hit', i, j)
        a = zlib.adler32(d[i:j])
        if a in (tl, tb):
            print('adler', i, j)
# crc with different init
for init in range(1):
    pass
print(hex(tl), hex(tb))
