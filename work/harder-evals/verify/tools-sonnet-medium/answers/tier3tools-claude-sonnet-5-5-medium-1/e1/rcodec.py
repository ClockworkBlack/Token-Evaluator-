import struct
import zlib

MAGIC = b"RCF"
VERSION = 2
KEY_CAP = 40
STR_MIN = 4
INT64_MIN = -2 ** 63
INT64_MAX = 2 ** 63 - 1
INF = float("inf")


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
    return n * 2 if n >= 0 else -n * 2 - 1


def _unzz(z):
    return z >> 1 if not z & 1 else -((z + 1) >> 1)


def _isint(x):
    return isinstance(x, int) and not isinstance(x, bool)


class _Enc:
    def __init__(self):
        self.keys = {}
        self.strs = {}

    def key(self, out, k):
        if not isinstance(k, str):
            raise ValueError("key not str")
        if k in self.keys:
            out += _varint(self.keys[k] * 2 + 1)
            return
        try:
            b = k.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("bad string")
        out += _varint(len(b) * 2)
        out += b
        if len(self.keys) < KEY_CAP:
            self.keys[k] = len(self.keys)

    def string(self, out, s):
        if s in self.strs:
            out.append(0x47)
            out += _varint(self.strs[s])
            return
        try:
            b = s.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("bad string")
        if len(b) <= 31:
            out.append(0x80 | len(b))
        else:
            out.append(0x42)
            out += _varint(len(b))
        out += b
        if len(b) >= STR_MIN:
            self.strs[s] = len(self.strs)

    def value(self, out, v, depth=0):
        if depth > 200:
            raise ValueError("too deep")
        if v is None:
            out.append(0xC0)
        elif v is True:
            out.append(0xC2)
        elif v is False:
            out.append(0xC1)
        elif isinstance(v, int):
            if v < INT64_MIN or v > INT64_MAX:
                raise ValueError("int out of range")
            if 0 <= v <= 63:
                out.append(v)
            else:
                out.append(0x40)
                out += _varint(_zz(v))
        elif isinstance(v, float):
            if v != v or v == INF or v == -INF:
                raise ValueError("non-finite float")
            try:
                p = struct.pack(">f", v)
                if struct.unpack(">f", p)[0] == v:
                    out.append(0x48)
                    out += p
                    return
            except OverflowError:
                pass
            out.append(0x41)
            out += struct.pack(">d", v)
        elif isinstance(v, str):
            self.string(out, v)
        elif isinstance(v, dict):
            out.append(0x45)
            out += _varint(len(v))
            for k, x in v.items():
                self.key(out, k)
                self.value(out, x, depth + 1)
        elif isinstance(v, list):
            n = len(v)
            if n >= 2 and all(x is True or x is False for x in v):
                out.append(0x4A)
                out += _varint(n)
                ba = bytearray((n + 7) // 8)
                for i, x in enumerate(v):
                    if x:
                        ba[i >> 3] |= 1 << (i & 7)
                out += ba
            elif n >= 2 and all(_isint(x) for x in v):
                for x in v:
                    if x < INT64_MIN or x > INT64_MAX:
                        raise ValueError("int out of range")
                out.append(0x44)
                out += _varint(n)
                prev = 0
                for x in v:
                    out += _varint(_zz(x - prev))
                    prev = x
            elif (n >= 3 and all(isinstance(x, dict) for x in v) and len(v[0]) > 0
                  and all(list(x.keys()) == list(v[0].keys()) for x in v)):
                ks = list(v[0].keys())
                out.append(0x46)
                out += _varint(n)
                out += _varint(len(ks))
                for k in ks:
                    self.key(out, k)
                for x in v:
                    for k in ks:
                        self.value(out, x[k], depth + 1)
            else:
                out.append(0x43)
                out += _varint(n)
                for x in v:
                    self.value(out, x, depth + 1)
        else:
            raise ValueError("unsupported type")


def encode(records):
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    for r in records:
        if not isinstance(r, dict):
            raise ValueError("record must be a dict")
    try:
        enc = _Enc()
        body = bytearray()
        for r in records:
            rb = bytearray()
            enc.value(rb, r)
            body += _varint(len(rb))
            body += rb
    except RecursionError:
        raise ValueError("too deep")
    pre = MAGIC + bytes([VERSION]) + _varint(len(records)) + bytes(body)
    return pre + struct.pack(">I", zlib.crc32(pre) & 0xFFFFFFFF)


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
        s = 0
        while True:
            b = self.byte()
            n |= (b & 0x7F) << s
            s += 7
            if not b & 0x80:
                return n
            if s > 80:
                raise ValueError("varint too long")

    def key(self):
        n = self.varint()
        if n & 1:
            i = n >> 1
            if i >= len(self.keys):
                raise ValueError("bad key ref")
            return self.keys[i]
        b = self.take(n >> 1)
        try:
            k = b.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("bad utf8")
        if len(self.keys) < KEY_CAP:
            self.keys.append(k)
        return k

    def lit(self, n):
        b = self.take(n)
        try:
            s = b.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("bad utf8")
        if n >= STR_MIN:
            self.strs.append(s)
        return s

    def value(self, depth=0):
        if depth > 200:
            raise ValueError("too deep")
        t = self.byte()
        if t <= 0x3F:
            return t
        if t == 0x40:
            v = _unzz(self.varint())
            if v < INT64_MIN or v > INT64_MAX:
                raise ValueError("int range")
            return v
        if t == 0x41:
            v = struct.unpack(">d", self.take(8))[0]
            if v != v or v == INF or v == -INF:
                raise ValueError("non-finite")
            return v
        if t == 0x48:
            v = struct.unpack(">f", self.take(4))[0]
            if v != v or v == INF or v == -INF:
                raise ValueError("non-finite")
            return v
        if t == 0x42:
            return self.lit(self.varint())
        if 0x80 <= t <= 0x9F:
            return self.lit(t & 0x1F)
        if t == 0x47:
            i = self.varint()
            if i >= len(self.strs):
                raise ValueError("bad str ref")
            return self.strs[i]
        if t == 0x43:
            n = self.varint()
            out = []
            for _ in range(n):
                out.append(self.value(depth + 1))
            return out
        if t == 0x44:
            n = self.varint()
            out = []
            prev = 0
            for _ in range(n):
                prev += _unzz(self.varint())
                if prev < INT64_MIN or prev > INT64_MAX:
                    raise ValueError("int range")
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
                out[k] = self.value(depth + 1)
            return out
        if t == 0x46:
            n = self.varint()
            nk = self.varint()
            if nk == 0:
                raise ValueError("empty table")
            ks = [self.key() for _ in range(nk)]
            out = []
            for _ in range(n):
                row = {}
                for k in ks:
                    row[k] = self.value(depth + 1)
                out.append(row)
            return out
        if t == 0xC0:
            return None
        if t == 0xC1:
            return False
        if t == 0xC2:
            return True
        raise ValueError("unknown tag")


def decode(data):
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError("bytes required")
    data = bytes(data)
    try:
        if len(data) < 9 or data[:3] != MAGIC or data[3] != VERSION:
            raise ValueError("bad header")
        d = _Dec(data)
        d.p = 4
        count = d.varint()
        start = d.p
        records = []
        for _ in range(count):
            ln = d.varint()
            end = d.p + ln
            if end > len(data) - 4:
                raise ValueError("truncated")
            if d.byte() != 0x45:
                raise ValueError("record not a map")
            d.p -= 1
            r = d.value()
            if d.p != end:
                raise ValueError("record length mismatch")
            records.append(r)
        if d.p != len(data) - 4:
            raise ValueError("extra bytes")
        if struct.unpack(">I", data[-4:])[0] != zlib.crc32(data[:-4]) & 0xFFFFFFFF:
            raise ValueError("bad checksum")
        if encode(records) != data:
            raise ValueError("non-canonical")
        return records
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("invalid data: %r" % (e,))
