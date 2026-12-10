"""RCF version 2 codec: encode(records) -> bytes, decode(bytes) -> records.

Layout (derived from the samples in samples/):
  file   = "RCF" 0x02 varint(count) record* crc32(big-endian, 4 bytes)
  record = varint(len) value          (each record is a map, tag 0x45)

Value tags:
  0x00-0x3F        integer 0..63
  0x40 zigzag-varint  other integer
  0x41 float64     (only when the value is not exact as float32)
  0x48 float32     (when the value is exact as float32)
  0x42 varint len, bytes   string of 32 bytes or more
  0x80+len, bytes          string of 0..31 bytes
  0x47 varint idx          reference to a string in the string table
  0x43 count, items        generic list
  0x44 count, zigzag-varint deltas   list of 2+ ints (delta from previous, first from 0)
  0x4a count, packed bits (LSB first)  list of 2+ bools
  0x46 count nkeys keys, then rows   list of 3+ maps with identical key sequence (nkeys >= 1)
  0x45 count, (key, value)*          map
  0xC0 null, 0xC1 false, 0xC2 true

Map keys: varint(2*len) + bytes for a new key (then the key enters the key table),
          varint(2*idx+1) for a key already in the key table.
Tables (per file): keys are added on first use; strings with at least 4 UTF-8 bytes
are added on first use; both tables hold at most TABLE_CAP entries.
"""

import struct
import zlib

TABLE_CAP = 40
INT_MIN = -(2 ** 63)
INT_MAX = 2 ** 63 - 1
MAGIC = b"RCF"
VERSION = 2


def _uvarint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _zigzag(n):
    return (n << 1) if n >= 0 else ((-n) << 1) - 1


def _unzigzag(u):
    return (u >> 1) if not (u & 1) else -((u >> 1) + 1)


def _f32_exact(x):
    try:
        packed = struct.pack(">f", x)
    except OverflowError:
        return None
    if struct.pack(">d", struct.unpack(">f", packed)[0]) == struct.pack(">d", x):
        return packed
    return None


class _Encoder:
    def __init__(self):
        self.keys = {}
        self.strs = {}

    def key(self, k, out):
        idx = self.keys.get(k)
        if idx is not None:
            out += _uvarint(2 * idx + 1)
            return
        b = k.encode("utf-8")
        out += _uvarint(2 * len(b))
        out += b
        if len(self.keys) < TABLE_CAP:
            self.keys[k] = len(self.keys)

    def string(self, s, out):
        b = s.encode("utf-8")
        if len(b) >= 4:
            idx = self.strs.get(s)
            if idx is not None:
                out.append(0x47)
                out += _uvarint(idx)
                return
        if len(b) < 32:
            out.append(0x80 | len(b))
        else:
            out.append(0x42)
            out += _uvarint(len(b))
        out += b
        if len(b) >= 4 and len(self.strs) < TABLE_CAP:
            self.strs[s] = len(self.strs)

    def value(self, v, out):
        t = type(v)
        if v is None:
            out.append(0xC0)
        elif t is bool:
            out.append(0xC2 if v else 0xC1)
        elif t is int:
            if not (INT_MIN <= v <= INT_MAX):
                raise ValueError("integer out of range")
            if 0 <= v <= 63:
                out.append(v)
            else:
                out.append(0x40)
                out += _uvarint(_zigzag(v))
        elif t is float:
            if v != v or v in (float("inf"), float("-inf")):
                raise ValueError("non-finite float")
            packed = _f32_exact(v)
            if packed is not None:
                out.append(0x48)
                out += packed
            else:
                out.append(0x41)
                out += struct.pack(">d", v)
        elif t is str:
            self.string(v, out)
        elif t is list:
            self.list(v, out)
        elif t is dict:
            out.append(0x45)
            out += _uvarint(len(v))
            for k, item in v.items():
                if type(k) is not str:
                    raise ValueError("dict key is not a str")
                self.key(k, out)
                self.value(item, out)
        else:
            raise ValueError("unsupported value type")

    def list(self, v, out):
        n = len(v)
        if n >= 2 and all(type(x) is int for x in v):
            out.append(0x44)
            out += _uvarint(n)
            prev = 0
            for x in v:
                if not (INT_MIN <= x <= INT_MAX):
                    raise ValueError("integer out of range")
                out += _uvarint(_zigzag(x - prev))
                prev = x
            return
        if n >= 2 and all(type(x) is bool for x in v):
            out.append(0x4A)
            out += _uvarint(n)
            packed = bytearray((n + 7) // 8)
            for i, x in enumerate(v):
                if x:
                    packed[i >> 3] |= 1 << (i & 7)
            out += packed
            return
        if n >= 3 and all(type(x) is dict for x in v):
            keys = list(v[0].keys())
            if keys and all(list(x.keys()) == keys for x in v):
                out.append(0x46)
                out += _uvarint(n)
                out += _uvarint(len(keys))
                for k in keys:
                    if type(k) is not str:
                        raise ValueError("dict key is not a str")
                    self.key(k, out)
                for x in v:
                    for k in keys:
                        self.value(x[k], out)
                return
        out.append(0x43)
        out += _uvarint(n)
        for x in v:
            self.value(x, out)


def encode(records):
    if type(records) is not list:
        raise ValueError("records must be a list")
    for r in records:
        if type(r) is not dict:
            raise ValueError("record must be a dict")
    state = _Encoder()
    body = bytearray()
    for r in records:
        rec = bytearray()
        state.value(r, rec)
        body += _uvarint(len(rec))
        body += rec
    head = MAGIC + bytes([VERSION]) + _uvarint(len(records)) + bytes(body)
    return head + zlib.crc32(head).to_bytes(4, "big")


class _Reader:
    def __init__(self, data, end):
        self.data = data
        self.end = end
        self.keys = []
        self.strs = []

    def take(self, pos, n):
        if n < 0 or pos + n > self.end:
            raise ValueError("truncated")
        return pos + n

    def uvarint(self, pos):
        result = 0
        shift = 0
        while True:
            if pos >= self.end:
                raise ValueError("truncated varint")
            b = self.data[pos]
            pos += 1
            result |= (b & 0x7F) << shift
            if not (b & 0x80):
                return result, pos
            shift += 7
            if shift > 70:
                raise ValueError("varint too long")

    def key(self, pos):
        u, pos = self.uvarint(pos)
        if u & 1:
            idx = u >> 1
            if idx >= len(self.keys):
                raise ValueError("bad key reference")
            return self.keys[idx], pos
        n = u >> 1
        stop = self.take(pos, n)
        s = self.data[pos:stop].decode("utf-8")
        if len(self.keys) < TABLE_CAP:
            self.keys.append(s)
        return s, stop

    def string_bytes(self, pos, n):
        stop = self.take(pos, n)
        s = self.data[pos:stop].decode("utf-8")
        if n >= 4 and len(self.strs) < TABLE_CAP:
            self.strs.append(s)
        return s, stop

    def value(self, pos, depth=0):
        if depth > 500:
            raise ValueError("nesting too deep")
        if pos >= self.end:
            raise ValueError("truncated")
        tag = self.data[pos]
        pos += 1
        if tag <= 0x3F:
            return tag, pos
        if 0x80 <= tag <= 0x9F:
            return self.string_bytes(pos, tag - 0x80)
        if tag == 0x40:
            u, pos = self.uvarint(pos)
            v = _unzigzag(u)
            if not (INT_MIN <= v <= INT_MAX):
                raise ValueError("integer out of range")
            return v, pos
        if tag == 0x41:
            stop = self.take(pos, 8)
            v = struct.unpack(">d", self.data[pos:stop])[0]
            if v != v or v in (float("inf"), float("-inf")):
                raise ValueError("non-finite float")
            return v, stop
        if tag == 0x48:
            stop = self.take(pos, 4)
            v = struct.unpack(">f", self.data[pos:stop])[0]
            if v != v or v in (float("inf"), float("-inf")):
                raise ValueError("non-finite float")
            return v, stop
        if tag == 0x42:
            n, pos = self.uvarint(pos)
            return self.string_bytes(pos, n)
        if tag == 0x47:
            idx, pos = self.uvarint(pos)
            if idx >= len(self.strs):
                raise ValueError("bad string reference")
            return self.strs[idx], pos
        if tag == 0x43:
            n, pos = self.uvarint(pos)
            items = []
            for _ in range(n):
                v, pos = self.value(pos, depth + 1)
                items.append(v)
            return items, pos
        if tag == 0x44:
            n, pos = self.uvarint(pos)
            items = []
            prev = 0
            for _ in range(n):
                u, pos = self.uvarint(pos)
                prev += _unzigzag(u)
                if not (INT_MIN <= prev <= INT_MAX):
                    raise ValueError("integer out of range")
                items.append(prev)
            return items, pos
        if tag == 0x4A:
            n, pos = self.uvarint(pos)
            stop = self.take(pos, (n + 7) // 8)
            raw = self.data[pos:stop]
            return [bool((raw[i >> 3] >> (i & 7)) & 1) for i in range(n)], stop
        if tag == 0x46:
            n, pos = self.uvarint(pos)
            nk, pos = self.uvarint(pos)
            if nk == 0 and n > 0:
                raise ValueError("bad row schema")
            keys = []
            for _ in range(nk):
                k, pos = self.key(pos)
                keys.append(k)
            rows = []
            for _ in range(n):
                row = {}
                for k in keys:
                    v, pos = self.value(pos, depth + 1)
                    row[k] = v
                rows.append(row)
            return rows, pos
        if tag == 0x45:
            n, pos = self.uvarint(pos)
            m = {}
            for _ in range(n):
                k, pos = self.key(pos)
                v, pos = self.value(pos, depth + 1)
                m[k] = v
            return m, pos
        if tag == 0xC0:
            return None, pos
        if tag == 0xC1:
            return False, pos
        if tag == 0xC2:
            return True, pos
        raise ValueError("unknown tag")


def _decode(data):
    if type(data) is not bytes:
        raise ValueError("data must be bytes")
    if len(data) < 4 + 4 or data[:3] != MAGIC or data[3] != VERSION:
        raise ValueError("bad magic or version")
    body_end = len(data) - 4
    if zlib.crc32(data[:body_end]) != int.from_bytes(data[body_end:], "big"):
        raise ValueError("bad checksum")
    reader = _Reader(data, body_end)
    count, pos = reader.uvarint(4)
    records = []
    for _ in range(count):
        ln, pos = reader.uvarint(pos)
        end = pos + ln
        if end > body_end:
            raise ValueError("truncated record")
        sub = _Reader(data, end)
        sub.keys = reader.keys
        sub.strs = reader.strs
        value, stop = sub.value(pos)
        if stop != end or type(value) is not dict:
            raise ValueError("bad record")
        records.append(value)
        pos = end
    if pos != body_end:
        raise ValueError("extra bytes")
    if encode(records) != data:
        raise ValueError("not in canonical form")
    return records


def decode(data):
    try:
        return _decode(data)
    except ValueError:
        raise
    except Exception as exc:  # any other failure is still a malformed input
        raise ValueError("malformed input: %s" % exc) from exc
