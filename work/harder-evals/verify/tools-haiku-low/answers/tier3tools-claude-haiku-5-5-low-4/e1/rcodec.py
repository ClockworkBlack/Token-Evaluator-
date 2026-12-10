"""RCF version 2 codec (standard library only).

File layout:
  b"RCF", version byte 0x02, varint record count,
  then per record: varint byte length + record bytes (one map each),
  then CRC-32 (zlib.crc32) of everything before it, 4 bytes big-endian.

Value tags:
  0x00-0x3F  int 0..63
  0x40       int: zigzag varint follows
  0x41       float64 (8 bytes BE)
  0x42       string: varint byte length (only for lengths >= 64) + UTF-8
  0x43       list: varint count + items
  0x44       list of ints (count >= 2): varint count + zigzag varint deltas
  0x45       map: varint count + (key, value) pairs
  0x46       list of maps (count >= 3, same non-empty keys in same order):
             varint rows, varint key count, keys, then values row by row
  0x47       string reference: varint index into the string table
  0x48       float32 (4 bytes BE), used when the float is exact in float32
  0x4A       list of bools (count >= 2): varint count + bit-packed bytes (LSB first)
  0x80-0xBF  string of length (tag & 0x3F) bytes (inline, UTF-8)
  0xC0 null, 0xC1 false, 0xC2 true

Map keys are not tagged: varint v. Even v: literal key of v/2 bytes.
Odd v: reference (v-1)/2 into the key table. Literal keys are added to the
key table while it holds fewer than KEY_TABLE_MAX entries. String values of
at least STR_REF_MIN bytes are added to the string table when first written
and referenced afterwards.
"""

import struct
import zlib

KEY_TABLE_MAX = 40
STR_REF_MIN = 4
INT_MIN = -(2 ** 63)
INT_MAX = 2 ** 63 - 1
_MAX_VARINT_BYTES = 20


class _State:
    def __init__(self):
        self.keys = []
        self.key_index = {}
        self.strs = []
        self.str_index = {}


# ---------------------------------------------------------------- encoding

def _varint(n):
    if n < 0:
        raise ValueError("negative varint")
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


def _is_f32(x):
    try:
        f = struct.unpack(">f", struct.pack(">f", x))[0]
    except OverflowError:
        return False
    return struct.pack(">d", f) == struct.pack(">d", x)


def _enc_key(st, key_bytes, key_str):
    idx = st.key_index.get(key_str)
    if idx is not None:
        return _varint(2 * idx + 1)
    out = _varint(2 * len(key_bytes)) + key_bytes
    if len(st.keys) < KEY_TABLE_MAX:
        st.key_index[key_str] = len(st.keys)
        st.keys.append(key_str)
    return out


def _enc_str(st, s):
    b = s.encode("utf-8")  # UnicodeEncodeError is a ValueError
    if len(b) >= STR_REF_MIN:
        idx = st.str_index.get(s)
        if idx is not None:
            return b"\x47" + _varint(idx)
    if len(b) < 32:
        out = bytes([0x80 | len(b)]) + b
    else:
        out = b"\x42" + _varint(len(b)) + b
    if len(b) >= STR_REF_MIN and s not in st.str_index:
        st.str_index[s] = len(st.strs)
        st.strs.append(s)
    return out


def _enc_key_seq(st, keys):
    return b"".join(_enc_key(st, k.encode("utf-8"), k) for k in keys)


def _enc(st, v):
    t = type(v)
    if v is None:
        return b"\xc0"
    if t is bool:
        return b"\xc2" if v else b"\xc1"
    if t is int:
        if not (INT_MIN <= v <= INT_MAX):
            raise ValueError("int out of range")
        if 0 <= v <= 63:
            return bytes([v])
        return b"\x40" + _varint(_zigzag(v))
    if t is float:
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError("non-finite float")
        if _is_f32(v):
            return b"\x48" + struct.pack(">f", v)
        return b"\x41" + struct.pack(">d", v)
    if t is str:
        return _enc_str(st, v)
    if t is list:
        return _enc_list(st, v)
    if t is dict:
        return _enc_map(st, v)
    raise ValueError("unsupported type %s" % t.__name__)


def _enc_map(st, d):
    parts = [b"\x45", _varint(len(d))]
    for k, val in d.items():
        if type(k) is not str:
            raise ValueError("dict key is not a str")
        parts.append(_enc_key(st, k.encode("utf-8"), k))
        parts.append(_enc(st, val))
    return b"".join(parts)


def _enc_list(st, lst):
    n = len(lst)
    if n >= 3 and all(type(x) is dict for x in lst):
        keys = list(lst[0].keys())
        if keys and all(list(x.keys()) == keys for x in lst):
            parts = [b"\x46", _varint(n), _varint(len(keys))]
            parts.append(_enc_key_seq(st, keys))
            for x in lst:
                for k in keys:
                    parts.append(_enc(st, x[k]))
            return b"".join(parts)
    if n >= 2 and all(type(x) is int for x in lst):
        for x in lst:
            if not (INT_MIN <= x <= INT_MAX):
                raise ValueError("int out of range")
        parts = [b"\x44", _varint(n)]
        prev = 0
        for x in lst:
            parts.append(_varint(_zigzag(x - prev)))
            prev = x
        return b"".join(parts)
    if n >= 2 and all(type(x) is bool for x in lst):
        nbytes = (n + 7) // 8
        bits = bytearray(nbytes)
        for i, x in enumerate(lst):
            if x:
                bits[i // 8] |= 1 << (i % 8)
        return b"\x4a" + _varint(n) + bytes(bits)
    parts = [b"\x43", _varint(n)]
    for x in lst:
        parts.append(_enc(st, x))
    return b"".join(parts)


def encode(records):
    if type(records) is not list:
        raise ValueError("records must be a list")
    for r in records:
        if type(r) is not dict:
            raise ValueError("record is not a dict")
    st = _State()
    body = bytearray()
    for r in records:
        rb = _enc(st, r)
        body += _varint(len(rb)) + rb
    out = b"RCF\x02" + _varint(len(records)) + bytes(body)
    return out + struct.pack(">I", zlib.crc32(out) & 0xFFFFFFFF)


# ---------------------------------------------------------------- decoding

class _Reader:
    def __init__(self, data, pos, end):
        self.data = data
        self.pos = pos
        self.end = end
        self.st = _State()

    def byte(self):
        if self.pos >= self.end:
            raise ValueError("truncated")
        b = self.data[self.pos]
        self.pos += 1
        return b

    def take(self, n):
        if n < 0 or self.pos + n > self.end:
            raise ValueError("truncated")
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def varint(self):
        result = 0
        shift = 0
        for i in range(_MAX_VARINT_BYTES):
            b = self.byte()
            result |= (b & 0x7F) << shift
            if not (b & 0x80):
                return result
            shift += 7
        raise ValueError("varint too long")

    def key(self):
        v = self.varint()
        st = self.st
        if v & 1:
            idx = (v - 1) // 2
            if idx >= len(st.keys):
                raise ValueError("bad key reference")
            return st.keys[idx]
        raw = self.take(v // 2)
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("invalid UTF-8")
        if len(st.keys) < KEY_TABLE_MAX:
            st.key_index[s] = len(st.keys)
            st.keys.append(s)
        return s

    def _str_body(self, raw):
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("invalid UTF-8")
        st = self.st
        if len(raw) >= STR_REF_MIN and s not in st.str_index:
            st.str_index[s] = len(st.strs)
            st.strs.append(s)
        return s

    def value(self, depth=0):
        if depth > 500:
            raise ValueError("nesting too deep")
        tag = self.byte()
        if tag <= 0x3F:
            return tag
        if 0x80 <= tag <= 0x9F:
            return self._str_body(self.take(tag & 0x1F))
        if tag == 0x40:
            z = self.varint()
            v = (z >> 1) if not (z & 1) else -((z + 1) >> 1)
            if not (INT_MIN <= v <= INT_MAX):
                raise ValueError("int out of range")
            return v
        if tag == 0x41:
            f = struct.unpack(">d", self.take(8))[0]
            if f != f or f in (float("inf"), float("-inf")):
                raise ValueError("non-finite float")
            return f
        if tag == 0x48:
            f = struct.unpack(">f", self.take(4))[0]
            if f != f or f in (float("inf"), float("-inf")):
                raise ValueError("non-finite float")
            return f
        if tag == 0x42:
            n = self.varint()
            return self._str_body(self.take(n))
        if tag == 0x47:
            idx = self.varint()
            if idx >= len(self.st.strs):
                raise ValueError("bad string reference")
            return self.st.strs[idx]
        if tag == 0xC0:
            return None
        if tag == 0xC1:
            return False
        if tag == 0xC2:
            return True
        if tag == 0x43:
            n = self.varint()
            return [self.value(depth + 1) for _ in range(n)]
        if tag == 0x44:
            n = self.varint()
            out = []
            prev = 0
            for _ in range(n):
                z = self.varint()
                d = (z >> 1) if not (z & 1) else -((z + 1) >> 1)
                prev = prev + d
                if not (INT_MIN <= prev <= INT_MAX):
                    raise ValueError("int out of range")
                out.append(prev)
            return out
        if tag == 0x4A:
            n = self.varint()
            bits = self.take((n + 7) // 8)
            return [bool((bits[i // 8] >> (i % 8)) & 1) for i in range(n)]
        if tag == 0x45:
            return self._map(depth)
        if tag == 0x46:
            rows = self.varint()
            nk = self.varint()
            keys = [self.key() for _ in range(nk)]
            out = []
            for _ in range(rows):
                row = {}
                for k in keys:
                    row[k] = self.value(depth + 1)
                out.append(row)
            return out
        raise ValueError("unknown tag 0x%02x" % tag)

    def _map(self, depth):
        n = self.varint()
        d = {}
        for _ in range(n):
            k = self.key()
            d[k] = self.value(depth + 1)
        return d


def decode(data):
    try:
        return _decode(data)
    except ValueError:
        raise
    except Exception as exc:  # never leak other exception types
        raise ValueError("invalid data: %s" % exc)


def _decode(data):
    if isinstance(data, (bytearray, memoryview)):
        data = bytes(data)
    if type(data) is not bytes:
        raise ValueError("data must be bytes")
    if len(data) < 3 + 1 + 1 + 4:
        raise ValueError("too short")
    if data[:3] != b"RCF":
        raise ValueError("bad magic")
    if data[3] != 0x02:
        raise ValueError("bad version")
    stored = int.from_bytes(data[-4:], "big")
    if zlib.crc32(data[:-4]) & 0xFFFFFFFF != stored:
        raise ValueError("bad checksum")
    end = len(data) - 4
    r = _Reader(data, 4, end)
    count = r.varint()
    records = []
    for _ in range(count):
        length = r.varint()
        rec_end = r.pos + length
        if rec_end > end:
            raise ValueError("truncated record")
        sub = _Reader(data, r.pos, rec_end)
        sub.st = r.st
        val = sub.value()
        if sub.pos != rec_end:
            raise ValueError("record length mismatch")
        if type(val) is not dict:
            raise ValueError("record is not a map")
        records.append(val)
        r.pos = rec_end
    if r.pos != end:
        raise ValueError("extra bytes")
    # The writer is deterministic: only accept the exact bytes it writes.
    if encode(records) != data:
        raise ValueError("not in canonical form")
    return records
