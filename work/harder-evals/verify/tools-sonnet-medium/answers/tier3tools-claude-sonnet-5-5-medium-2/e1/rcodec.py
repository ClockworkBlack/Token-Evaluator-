import struct
import zlib

MAGIC = b"RCF"
VERSION = 2
KEY_CAP = 40
STR_MIN = 4
I64_MIN = -2 ** 63
I64_MAX = 2 ** 63 - 1


def _varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _zz(n):
    return (n << 1) if n >= 0 else ((-n << 1) - 1)


def _unzz(z):
    return (z >> 1) if not z & 1 else -((z + 1) >> 1)


class _Enc:
    def __init__(self):
        self.keys = {}
        self.strs = {}

    def key(self, k, out):
        if not isinstance(k, str):
            raise ValueError("key not str")
        i = self.keys.get(k)
        if i is not None:
            out += _varint((i << 1) | 1)
            return
        try:
            b = k.encode("utf-8")
        except UnicodeError:
            raise ValueError("bad string")
        out += _varint(len(b) << 1)
        out += b
        if len(self.keys) < KEY_CAP:
            self.keys[k] = len(self.keys)

    def string(self, s, out):
        i = self.strs.get(s)
        if i is not None:
            out.append(0x47)
            out += _varint(i)
            return
        try:
            b = s.encode("utf-8")
        except UnicodeError:
            raise ValueError("bad string")
        if len(b) < 32:
            out.append(0x80 | len(b))
        else:
            out.append(0x42)
            out += _varint(len(b))
        out += b
        if len(b) >= STR_MIN:
            self.strs[s] = len(self.strs)

    def value(self, v, out):
        if v is None:
            out.append(0xC0)
        elif v is True:
            out.append(0xC2)
        elif v is False:
            out.append(0xC1)
        elif isinstance(v, int):
            if v < I64_MIN or v > I64_MAX:
                raise ValueError("int range")
            if 0 <= v <= 63:
                out.append(v)
            else:
                out.append(0x40)
                out += _varint(_zz(v))
        elif isinstance(v, float):
            if v != v or v in (float("inf"), float("-inf")):
                raise ValueError("non-finite")
            d = struct.pack(">d", v)
            try:
                f = struct.pack(">f", v)
                ok = struct.pack(">d", struct.unpack(">f", f)[0]) == d
            except OverflowError:
                ok = False
            if ok:
                out.append(0x48)
                out += f
            else:
                out.append(0x41)
                out += d
        elif isinstance(v, str):
            self.string(v, out)
        elif isinstance(v, list):
            self.list(v, out)
        elif isinstance(v, dict):
            out.append(0x45)
            out += _varint(len(v))
            for k, x in v.items():
                self.key(k, out)
                self.value(x, out)
        else:
            raise ValueError("unsupported type")

    def list(self, v, out):
        n = len(v)
        if n >= 2 and all(x is True or x is False for x in v):
            out.append(0x4A)
            out += _varint(n)
            nb = (n + 7) // 8
            ba = bytearray(nb)
            for i, x in enumerate(v):
                if x:
                    ba[i >> 3] |= 1 << (i & 7)
            out += ba
            return
        if n >= 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in v):
            for x in v:
                if x < I64_MIN or x > I64_MAX:
                    raise ValueError("int range")
            out.append(0x44)
            out += _varint(n)
            prev = 0
            for x in v:
                out += _varint(_zz(x - prev))
                prev = x
            return
        if n >= 3 and all(isinstance(x, dict) for x in v):
            ks = list(v[0].keys())
            if ks and all(isinstance(k, str) for k in ks) and all(list(x.keys()) == ks for x in v):
                out.append(0x46)
                out += _varint(n)
                out += _varint(len(ks))
                for k in ks:
                    self.key(k, out)
                for x in v:
                    for k in ks:
                        self.value(x[k], out)
                return
        out.append(0x43)
        out += _varint(n)
        for x in v:
            self.value(x, out)


def encode(records):
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    try:
        e = _Enc()
        body = bytearray()
        for r in records:
            if not isinstance(r, dict):
                raise ValueError("record must be dict")
            rb = bytearray()
            e.value(r, rb)
            body += _varint(len(rb))
            body += rb
        head = MAGIC + bytes([VERSION]) + _varint(len(records))
        data = head + bytes(body)
        return data + zlib.crc32(data).to_bytes(4, "big")
    except RecursionError:
        raise ValueError("too deep")


class _Dec:
    def __init__(self, data):
        self.d = data
        self.p = 0
        self.keys = []
        self.strs = []

    def byte(self):
        if self.p >= len(self.d):
            raise ValueError("truncated")
        b = self.d[self.p]
        self.p += 1
        return b

    def take(self, n):
        if n < 0 or self.p + n > len(self.d):
            raise ValueError("truncated")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def varint(self):
        n = 0
        shift = 0
        for _ in range(11):
            b = self.byte()
            n |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                return n
        raise ValueError("varint too long")

    def text(self, n):
        try:
            return self.take(n).decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("bad utf8")

    def key(self):
        h = self.varint()
        if h & 1:
            i = h >> 1
            if i >= len(self.keys):
                raise ValueError("bad key ref")
            return self.keys[i]
        k = self.text(h >> 1)
        if len(self.keys) < KEY_CAP:
            self.keys.append(k)
        return k

    def lit(self, s):
        if len(s.encode("utf-8")) >= STR_MIN:
            self.strs.append(s)
        return s

    def value(self):
        t = self.byte()
        if t < 0x40:
            return t
        if t == 0x40:
            z = self.varint()
            v = _unzz(z)
            if v < I64_MIN or v > I64_MAX:
                raise ValueError("range")
            return v
        if t == 0x41:
            return struct.unpack(">d", self.take(8))[0]
        if t == 0x48:
            return struct.unpack(">f", self.take(4))[0]
        if t == 0x42:
            return self.lit(self.text(self.varint()))
        if 0x80 <= t <= 0x9F:
            return self.lit(self.text(t & 0x1F))
        if t == 0x47:
            i = self.varint()
            if i >= len(self.strs):
                raise ValueError("bad str ref")
            return self.strs[i]
        if t == 0x43:
            n = self.varint()
            return [self.value() for _ in range(n)]
        if t == 0x44:
            n = self.varint()
            if n > len(self.d):
                raise ValueError("truncated")
            out = []
            prev = 0
            for _ in range(n):
                prev += _unzz(self.varint())
                if prev < I64_MIN or prev > I64_MAX:
                    raise ValueError("range")
                out.append(prev)
            return out
        if t == 0x4A:
            n = self.varint()
            raw = self.take((n + 7) // 8)
            return [bool(raw[i >> 3] >> (i & 7) & 1) for i in range(n)]
        if t == 0x45:
            n = self.varint()
            out = {}
            for _ in range(n):
                k = self.key()
                out[k] = self.value()
            return out
        if t == 0x46:
            n = self.varint()
            nk = self.varint()
            if n > len(self.d) or nk > len(self.d):
                raise ValueError("truncated")
            ks = [self.key() for _ in range(nk)]
            rows = []
            for _ in range(n):
                rows.append({k: self.value() for k in ks})
            return rows
        if t == 0xC0:
            return None
        if t == 0xC1:
            return False
        if t == 0xC2:
            return True
        raise ValueError("unknown tag")


def decode(data):
    try:
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("not bytes")
        data = bytes(data)
        if len(data) < 9 or data[:3] != MAGIC or data[3] != VERSION:
            raise ValueError("bad header")
        if zlib.crc32(data[:-4]).to_bytes(4, "big") != data[-4:]:
            raise ValueError("bad checksum")
        d = _Dec(data[:-4])
        d.p = 4
        n = d.varint()
        recs = []
        for _ in range(n):
            ln = d.varint()
            end = d.p + ln
            if end > len(d.d):
                raise ValueError("truncated")
            if d.byte() != 0x45:
                raise ValueError("record not map")
            d.p -= 1
            r = d.value()
            if d.p != end:
                raise ValueError("record length")
            recs.append(r)
        if d.p != len(d.d):
            raise ValueError("extra bytes")
        if encode(recs) != data:
            raise ValueError("non-canonical")
        return recs
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(str(e))
