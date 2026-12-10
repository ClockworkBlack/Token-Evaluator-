"""Codec for the RCF format, version 2.

File layout:
    b"RCF" | version (0x02) | varint record count
    | for each record: varint byte length, record bytes (a map value)
    | CRC-32 of everything before it, 4 bytes big-endian

Values (tag byte first):
    0x00-0x3F        integer 0..63
    0x40             integer, zigzag varint follows
    0x41             float64, 8 bytes big-endian (used when float32 is not exact)
    0x48             float32, 4 bytes big-endian (used when exact in float32)
    0x42             string, varint byte length, UTF-8 bytes (length >= 32)
    0x80-0x9F        string, length 0..31 in the tag
    0x47             string reference, varint index into the file's string table
    0x43             list, varint count, items
    0x44             list of ints, varint count, zigzag varint deltas (first from 0)
    0x4A             list of bools, varint count, bits packed LSB first
    0x46             list of maps with the same keys, varint rows, varint keys,
                     key tokens, then the values of each row in key order
    0x45             map, varint count, (key, value) pairs
    0xC0 / 0xC1 / 0xC2   null / false / true

Keys are written as a token: even token 2*L is a literal of L bytes follows;
odd token 2*i+1 refers to key table entry i. The key table is per file, takes the
first 40 literal keys, and is filled in written order.

Strings of 4 or more bytes enter the string table when first written as a literal;
later equal strings are written as 0x47 references.

Lists of 3 or more maps with the same non-empty key sequence use 0x46; otherwise
lists of 2 or more ints use 0x44, lists of 2 or more bools use 0x4A, and all other
lists use 0x43.
"""

import struct
import zlib

_MAGIC = b"RCF"
_VERSION = 2
_KEY_TABLE_MAX = 40
_STR_MIN_INTERN = 4
_INT_MIN = -(2 ** 63)
_INT_MAX = 2 ** 63 - 1


# ---------------------------------------------------------------- varints

def _uvarint(n):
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


def _zig(n):
    return (n << 1) if n >= 0 else ((-n) << 1) - 1


def _unzig(v):
    return (v >> 1) if (v & 1) == 0 else -((v + 1) >> 1)


# ---------------------------------------------------------------- encoding

class _State:
    def __init__(self):
        self.keys = []
        self.key_index = {}
        self.strs = {}
        self.strs_list = []

    def enc_key(self, k):
        if k in self.key_index:
            return _uvarint(2 * self.key_index[k] + 1)
        kb = k.encode("utf-8")
        out = _uvarint(2 * len(kb)) + kb
        if len(self.keys) < _KEY_TABLE_MAX:
            self.key_index[k] = len(self.keys)
            self.keys.append(k)
        return out

    def enc_str(self, s):
        b = s.encode("utf-8")
        if s in self.strs:
            return b"\x47" + _uvarint(self.strs[s])
        if len(b) < 32:
            head = bytes([0x80 + len(b)])
        else:
            head = b"\x42" + _uvarint(len(b))
        if len(b) >= _STR_MIN_INTERN:
            self.strs[s] = len(self.strs)
        return head + b

    def enc_float(self, v):
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError("non-finite float")
        try:
            f32 = struct.pack(">f", v)
            back = struct.unpack(">f", f32)[0]
            if struct.pack(">d", back) == struct.pack(">d", v):
                return b"\x48" + f32
        except OverflowError:
            pass
        return b"\x41" + struct.pack(">d", v)

    def enc_value(self, v):
        if v is None:
            return b"\xc0"
        if v is True:
            return b"\xc2"
        if v is False:
            return b"\xc1"
        if isinstance(v, int):
            if v < _INT_MIN or v > _INT_MAX:
                raise ValueError("int out of range")
            if 0 <= v <= 63:
                return bytes([v])
            return b"\x40" + _uvarint(_zig(v))
        if isinstance(v, float):
            return self.enc_float(v)
        if isinstance(v, str):
            return self.enc_str(v)
        if isinstance(v, list):
            return self.enc_list(v)
        if isinstance(v, dict):
            return self.enc_map(v)
        raise ValueError("unsupported value type")

    def enc_map(self, d):
        out = [b"\x45", _uvarint(len(d))]
        for k, v in d.items():
            if not isinstance(k, str):
                raise ValueError("dict key is not a str")
            out.append(self.enc_key(k))
            out.append(self.enc_value(v))
        return b"".join(out)

    def enc_list(self, lst):
        n = len(lst)
        if n >= 3 and all(isinstance(x, dict) for x in lst):
            keys = list(lst[0].keys())
            if keys and all(list(x.keys()) == keys for x in lst):
                out = [b"\x46", _uvarint(n), _uvarint(len(keys))]
                for k in keys:
                    if not isinstance(k, str):
                        raise ValueError("dict key is not a str")
                    out.append(self.enc_key(k))
                for x in lst:
                    for k in keys:
                        out.append(self.enc_value(x[k]))
                return b"".join(out)
        if n >= 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in lst):
            out = [b"\x44", _uvarint(n)]
            prev = 0
            for x in lst:
                if x < _INT_MIN or x > _INT_MAX:
                    raise ValueError("int out of range")
                out.append(_uvarint(_zig(x - prev)))
                prev = x
            return b"".join(out)
        if n >= 2 and all(isinstance(x, bool) for x in lst):
            packed = bytearray((n + 7) // 8)
            for i, x in enumerate(lst):
                if x:
                    packed[i // 8] |= 1 << (i % 8)
            return b"\x4a" + _uvarint(n) + bytes(packed)
        out = [b"\x43", _uvarint(n)]
        for x in lst:
            out.append(self.enc_value(x))
        return b"".join(out)


def _check_records(records):
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    for r in records:
        if not isinstance(r, dict):
            raise ValueError("record is not a dict")
        for k in r:
            if not isinstance(k, str):
                raise ValueError("dict key is not a str")


def encode(records):
    _check_records(records)
    st = _State()
    body = [_MAGIC, bytes([_VERSION]), _uvarint(len(records))]
    for r in records:
        rb = st.enc_map(r)
        body.append(_uvarint(len(rb)))
        body.append(rb)
    data = b"".join(body)
    return data + struct.pack(">I", zlib.crc32(data) & 0xFFFFFFFF)


# ---------------------------------------------------------------- decoding

class _Reader:
    def __init__(self, buf, pos, end):
        self.buf = buf
        self.pos = pos
        self.end = end
        self.st = _State()

    def byte(self):
        if self.pos >= self.end:
            raise ValueError("truncated")
        b = self.buf[self.pos]
        self.pos += 1
        return b

    def take(self, n):
        if n < 0 or self.pos + n > self.end:
            raise ValueError("truncated")
        out = self.buf[self.pos:self.pos + n]
        self.pos += n
        return out

    def uvarint(self):
        result = 0
        shift = 0
        for _ in range(10):
            b = self.byte()
            result |= (b & 0x7F) << shift
            if not (b & 0x80):
                return result
            shift += 7
        raise ValueError("varint too long")

    def text(self, n):
        try:
            return self.take(n).decode("utf-8")
        except UnicodeDecodeError as e:
            raise ValueError("invalid UTF-8") from e

    def key(self):
        t = self.uvarint()
        if t & 1:
            i = (t - 1) >> 1
            if i >= len(self.st.keys):
                raise ValueError("bad key reference")
            return self.st.keys[i]
        k = self.text(t >> 1)
        if len(self.st.keys) < _KEY_TABLE_MAX:
            self.st.key_index[k] = len(self.st.keys)
            self.st.keys.append(k)
        return k

    def value(self):
        t = self.byte()
        if t <= 0x3F:
            return t
        if t == 0x40:
            return _unzig(self.uvarint())
        if t == 0x41:
            v = struct.unpack(">d", self.take(8))[0]
            return self._finite(v)
        if t == 0x48:
            v = struct.unpack(">f", self.take(4))[0]
            return self._finite(v)
        if t == 0x42:
            return self._str_literal(self.uvarint())
        if 0x80 <= t <= 0x9F:
            return self._str_literal(t - 0x80)
        if t == 0x47:
            i = self.uvarint()
            if i >= len(self.st.strs_list):
                raise ValueError("bad string reference")
            return self.st.strs_list[i]
        if t == 0xC0:
            return None
        if t == 0xC1:
            return False
        if t == 0xC2:
            return True
        if t == 0x43:
            n = self.uvarint()
            return [self.value() for _ in range(n)]
        if t == 0x44:
            n = self.uvarint()
            out = []
            prev = 0
            for _ in range(n):
                prev = prev + _unzig(self.uvarint())
                out.append(prev)
            return out
        if t == 0x4A:
            n = self.uvarint()
            raw = self.take((n + 7) // 8)
            return [bool((raw[i // 8] >> (i % 8)) & 1) for i in range(n)]
        if t == 0x45:
            n = self.uvarint()
            d = {}
            for _ in range(n):
                k = self.key()
                if k in d:
                    raise ValueError("duplicate key")
                d[k] = self.value()
            return d
        if t == 0x46:
            n = self.uvarint()
            nk = self.uvarint()
            keys = [self.key() for _ in range(nk)]
            if len(set(keys)) != len(keys):
                raise ValueError("duplicate key")
            rows = []
            for _ in range(n):
                row = {}
                for k in keys:
                    row[k] = self.value()
                rows.append(row)
            return rows
        raise ValueError("unknown tag")

    def _str_literal(self, n):
        s = self.text(n)
        if len(s.encode("utf-8")) >= _STR_MIN_INTERN:
            self.st.strs_list.append(s)
            self.st.strs[s] = len(self.st.strs_list) - 1
        return s

    @staticmethod
    def _finite(v):
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError("non-finite float")
        return v


def _decode_inner(data):
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError("data must be bytes")
    data = bytes(data)
    if len(data) < 3 + 1 + 1 + 4:
        raise ValueError("too short")
    if data[:3] != _MAGIC:
        raise ValueError("bad magic")
    if data[3] != _VERSION:
        raise ValueError("bad version")
    body_end = len(data) - 4
    if struct.unpack(">I", data[body_end:])[0] != (zlib.crc32(data[:body_end]) & 0xFFFFFFFF):
        raise ValueError("bad checksum")
    rd = _Reader(data, 4, body_end)
    count = rd.uvarint()
    records = []
    for _ in range(count):
        length = rd.uvarint()
        start = rd.pos
        if start + length > body_end:
            raise ValueError("truncated record")
        sub = _Reader(data, start, start + length)
        sub.st = rd.st
        rec = sub.value()
        if sub.pos != start + length or not isinstance(rec, dict):
            raise ValueError("bad record")
        rd.pos = start + length
        records.append(rec)
    if rd.pos != body_end:
        raise ValueError("extra bytes")
    return records


def decode(data):
    try:
        records = _decode_inner(data)
        # Accept only what the writer would write.
        if encode(records) != bytes(data):
            raise ValueError("not in canonical form")
        return records
    except ValueError:
        raise
    except Exception as e:  # any other failure is a malformed input
        raise ValueError("malformed input") from e
