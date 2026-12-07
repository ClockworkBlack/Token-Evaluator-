"""E1: reverse-engineer a binary record format (RCF v2) from samples and outdated notes. Python 3.8-compatible."""
import json
import struct
import zlib

E1_README = """# E1. RCF record files

`samples/` holds files in the RCF format, version 2, written by a program we no longer have (the *writer*). Each `sNN.rcf` comes with `sNN.json`: the same records as JSON. `samples/bad/` holds files that are not valid. `FORMAT.md` is the only documentation. It was written for version 1 and never updated: version 2 changed some things and added others. Where `FORMAT.md` and the samples disagree, the samples are right.

Write `rcodec.py` in this folder (importable as `from rcodec import decode, encode` from inside it), standard library only, with:

- `encode(records)`: `records` is a list of dicts. Returns the bytes the writer would write for it, exactly.
- `decode(data)`: `data` is a `bytes` object. Returns the list of records, with the same values and the same types as the JSON files show: an integer is an `int`, `1.0` is a `float`, `true` is a `bool`, `null` is `None`, and dict keys keep the order they have in the file.

Rules (the hidden tests check all of them):

1. The writer is deterministic: for a given list of records there is exactly one byte string it writes. Wherever the format could express a value in more than one way, the samples show which way the writer picks; they include the boundary cases. Every kind of value in the hidden tests also occurs in the samples.
2. `decode(encode(r)) == r` (with equal types) for every list `r` that `encode` accepts, and `encode(decode(b)) == b` for every `b` that `decode` accepts.
3. `decode` accepts exactly the byte strings that the writer could have written: for anything else (wrong magic or version, bad checksum, a truncated file, extra bytes, an unknown tag, invalid UTF-8, or a value written in a way the writer would not have written it) it raises `ValueError`. It never raises any other exception type.
4. `encode` raises `ValueError` when `records` is not a list, a record is not a dict, a dict key is not a str, an int is outside `-2**63 .. 2**63 - 1`, or a value is of any type other than dict, list, str, int, float, bool or `None`.

Values in the records are JSON values: dict (str keys), list, str, int, float, bool, `None`. Floats are finite.
"""

E1_FORMAT = """# RCF format notes (version 1)

These notes describe version 1 of the RCF writer.

## File

- 3 bytes: the ASCII letters `RCF`.
- 1 byte: the format version.
- The number of records, as a varint.
- The records, one after the other. Each record is one value, and it is always a map.
- A CRC-32 checksum (the one in `zlib.crc32`) of the record bytes, as 4 bytes, little-endian.

A *varint* is an unsigned integer in LEB128, as in protocol buffers: 7 bits per byte, the least significant group first, and the high bit set on every byte except the last.

## Values

Every value starts with a tag byte.

| tag | value |
|-----|-------|
| `0x00`-`0x3F` | the integer 0 to 63 (the tag is the value) |
| `0x40` | another integer: a varint follows (version 1 had no negative integers) |
| `0x41` | a float: 8 bytes of IEEE 754 binary64 follow |
| `0x42` | a string: its length as a varint, then the characters |
| `0x43` | a list: the number of items as a varint, then the items |
| `0x45` | a map: the number of entries as a varint, then for each entry its key and its value |
| `0xC0` | null |
| `0xC1` | false |
| `0xC2` | true |

A map key is written like a string value (tag `0x42`, length, characters).

## Open points

- Strings: decide whether the length counts characters or bytes.
- Negative integers.
- Repeated keys take a lot of space.
"""

E1_STUB = None  # no stub: the model writes rcodec.py

E1_REF = '''"""RCF version 2 codec. See README."""
import struct
import zlib

MAGIC = b"RCF\\x02"
LO, HI = -(2 ** 63), 2 ** 63 - 1
KEY_CAP = 40
STR_MIN = 4


def _uv(n, out):
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return


def _zz(n):
    return 2 * n if n >= 0 else -2 * n - 1


def _unzz(z):
    return z >> 1 if z % 2 == 0 else -((z + 1) >> 1)


def _isint(x):
    return type(x) is int


class _T(object):
    """Tables shared by the whole file: keys (capped) and long string values."""
    def __init__(self):
        self.keys = {}
        self.strs = {}


def _key(k, out, t):
    if type(k) is not str:
        raise ValueError("key")
    if k in t.keys:
        _uv(2 * t.keys[k] + 1, out)
    else:
        b = k.encode("utf-8")
        _uv(2 * len(b), out)
        out += b
        if len(t.keys) < KEY_CAP:
            t.keys[k] = len(t.keys)


def _f32(v):
    try:
        raw = struct.pack(">f", v)
    except OverflowError:
        return None
    return raw if struct.unpack(">f", raw)[0] == v else None


def _enc(v, out, t):
    if v is None:
        out.append(0xC0)
    elif v is False:
        out.append(0xC1)
    elif v is True:
        out.append(0xC2)
    elif _isint(v):
        if not LO <= v <= HI:
            raise ValueError("int out of range")
        if 0 <= v <= 63:
            out.append(v)
        else:
            out.append(0x40)
            _uv(_zz(v), out)
    elif type(v) is float:
        raw = _f32(v)
        if raw is not None:
            out.append(0x48)
            out += raw
        else:
            out.append(0x41)
            out += struct.pack(">d", v)
    elif type(v) is str:
        b = v.encode("utf-8")
        if len(b) >= STR_MIN and v in t.strs:
            out.append(0x47)
            _uv(t.strs[v], out)
            return
        if len(b) >= STR_MIN:
            t.strs[v] = len(t.strs)
        if len(b) <= 31:
            out.append(0x80 | len(b))
        else:
            out.append(0x42)
            _uv(len(b), out)
        out += b
    elif type(v) is list:
        if len(v) >= 2 and all(type(x) is bool for x in v):
            out.append(0x4A)
            _uv(len(v), out)
            bits = bytearray((len(v) + 7) // 8)
            for i, x in enumerate(v):
                if x:
                    bits[i // 8] |= 1 << (i % 8)
            out += bits
        elif len(v) >= 2 and all(_isint(x) for x in v):
            for x in v:
                if not LO <= x <= HI:
                    raise ValueError("int out of range")
            out.append(0x44)
            _uv(len(v), out)
            _uv(_zz(v[0]), out)
            for a, b in zip(v, v[1:]):
                _uv(_zz(b - a), out)
        elif len(v) >= 3 and all(type(x) is dict and x for x in v) and all(list(x) == list(v[0]) for x in v):
            out.append(0x46)
            _uv(len(v), out)
            _uv(len(v[0]), out)
            for k in v[0]:
                _key(k, out, t)
            for row in v:
                for x in row.values():
                    _enc(x, out, t)
        else:
            out.append(0x43)
            _uv(len(v), out)
            for x in v:
                _enc(x, out, t)
    elif type(v) is dict:
        out.append(0x45)
        _uv(len(v), out)
        for k, x in v.items():
            _key(k, out, t)
            _enc(x, out, t)
    else:
        raise ValueError("type")


def encode(records):
    if type(records) is not list:
        raise ValueError("records")
    out = bytearray(MAGIC)
    _uv(len(records), out)
    t = _T()
    for r in records:
        if type(r) is not dict:
            raise ValueError("record")
        body = bytearray()
        _enc(r, body, t)
        _uv(len(body), out)
        out += body
    out += struct.pack(">I", zlib.crc32(bytes(out)) & 0xFFFFFFFF)
    return bytes(out)


class _R(object):
    def __init__(self, data, pos, end):
        self.d = data
        self.p = pos
        self.end = end

    def byte(self):
        if self.p >= self.end:
            raise ValueError("truncated")
        b = self.d[self.p]
        self.p += 1
        return b

    def take(self, n):
        if self.p + n > self.end:
            raise ValueError("truncated")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def uv(self):
        n = 0
        shift = 0
        while True:
            b = self.byte()
            n |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                return n
            if shift > 70:
                raise ValueError("varint too long")


def _dkey(r, t):
    k = r.uv()
    if k % 2:
        if k // 2 >= len(t[0]):
            raise ValueError("bad key ref")
        return t[0][k // 2]
    key = r.take(k // 2).decode("utf-8")
    if len(t[0]) < KEY_CAP:
        t[0].append(key)
    return key


def _dstr(s, t):
    if len(s.encode("utf-8")) >= STR_MIN:
        t[1].append(s)
    return s


def _dec(r, t, depth=0):
    if depth > 500:
        raise ValueError("too deep")
    tag = r.byte()
    if tag <= 0x3F:
        return tag
    if tag == 0x40:
        return _unzz(r.uv())
    if tag == 0x41:
        return struct.unpack(">d", r.take(8))[0]
    if tag == 0x48:
        return struct.unpack(">f", r.take(4))[0]
    if 0x80 <= tag <= 0x9F:
        return _dstr(r.take(tag & 0x1F).decode("utf-8"), t)
    if tag == 0x42:
        return _dstr(r.take(r.uv()).decode("utf-8"), t)
    if tag == 0x47:
        i = r.uv()
        if i >= len(t[1]):
            raise ValueError("bad string ref")
        return t[1][i]
    if tag == 0x43:
        return [_dec(r, t, depth + 1) for _ in range(r.uv())]
    if tag == 0x44:
        n = r.uv()
        if n == 0:
            raise ValueError("empty packed list")
        v = [_unzz(r.uv())]
        for _ in range(n - 1):
            v.append(v[-1] + _unzz(r.uv()))
        return v
    if tag == 0x4A:
        n = r.uv()
        bits = r.take((n + 7) // 8)
        return [bool(bits[i // 8] >> (i % 8) & 1) for i in range(n)]
    if tag == 0x46:
        rows = r.uv()
        cols = r.uv()
        if cols == 0:
            raise ValueError("table without columns")
        keys = [_dkey(r, t) for _ in range(cols)]
        out = []
        for _ in range(rows):
            out.append(dict((k, _dec(r, t, depth + 1)) for k in keys))
        return out
    if tag == 0x45:
        d = {}
        for _ in range(r.uv()):
            key = _dkey(r, t)
            d[key] = _dec(r, t, depth + 1)
        return d
    if tag == 0xC0:
        return None
    if tag == 0xC1:
        return False
    if tag == 0xC2:
        return True
    raise ValueError("unknown tag")


def _decode(data):
    data = bytes(data)
    if len(data) < 8 or data[:4] != MAGIC:
        raise ValueError("magic")
    body, crc = data[:-4], data[-4:]
    if struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF) != crc:
        raise ValueError("checksum")
    r = _R(body, 4, len(body))
    count = r.uv()
    t = ([], [])
    out = []
    for _ in range(count):
        size = r.uv()
        sub = _R(body, r.p, r.p + size)
        if sub.end > len(body):
            raise ValueError("truncated")
        out.append(_dec(sub, t))
        if sub.p != sub.end:
            raise ValueError("record length")
        r.p = sub.end
    if r.p != len(body):
        raise ValueError("extra bytes")
    return out


def decode(data):
    try:
        out = _decode(data)
        again = encode(out)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(str(e))
    if again != bytes(data):
        raise ValueError("not written by the writer")
    if any(type(r) is not dict for r in out):
        raise ValueError("record is not a map")
    return out
'''

# e1w1: everything right except the canonical check: decode accepts any decodable input (rule 3 missed).
E1_W1 = E1_REF.replace('''    if again != bytes(data):
        raise ValueError("not written by the writer")
''', '')
# e1w2: packed-list test uses isinstance, so a list of bools/ints is packed (True counts as an int).
E1_W2 = E1_REF.replace('''def _isint(x):
    return type(x) is int''', '''def _isint(x):
    return isinstance(x, int)''').replace('''    elif _isint(v):
        if not LO''', '''    elif type(v) is int:
        if not LO''')
assert E1_W1 != E1_REF and E1_W2 != E1_REF


def ref_module():
    ns = {}
    exec(compile(E1_REF, "rcodec_ref", "exec"), ns)
    return ns


# ------------------------------------------------------------------ independent second codec (for the two-way key)
def indep_decode(data):
    """Plain re-implementation written from the format description below, used to cross-check the reference."""
    def varint(buf, i):
        val, sh = 0, 0
        while True:
            c = buf[i]
            i += 1
            val += (c % 128) * (2 ** sh)
            sh += 7
            if c < 128:
                return val, i

    def sint(z):
        return z // 2 if z % 2 == 0 else -(z // 2) - 1

    assert data[:4] == b"RCF\x02"
    assert int.from_bytes(data[-4:], "big") == zlib.crc32(data[:-4])
    keys = []
    texts = []

    def name(buf, i):
        k, i = varint(buf, i)
        if k % 2 == 1:
            return keys[(k - 1) // 2], i
        nm = buf[i:i + k // 2].decode("utf-8")
        if len(keys) < 40:
            keys.append(nm)
        return nm, i + k // 2

    def text(s):
        if len(s.encode("utf-8")) >= 4:
            texts.append(s)
        return s

    def val(buf, i):
        tag = buf[i]
        i += 1
        if tag < 64:
            return tag, i
        if tag == 64:
            z, i = varint(buf, i)
            return sint(z), i
        if tag == 65:
            return struct.unpack(">d", buf[i:i + 8])[0], i + 8
        if tag == 72:
            return struct.unpack(">f", buf[i:i + 4])[0], i + 4
        if 128 <= tag < 160:
            ln = tag - 128
            return text(buf[i:i + ln].decode("utf-8")), i + ln
        if tag == 66:
            ln, i = varint(buf, i)
            return text(buf[i:i + ln].decode("utf-8")), i + ln
        if tag == 71:
            k, i = varint(buf, i)
            return texts[k], i
        if tag == 67:
            n, i = varint(buf, i)
            items = []
            for _ in range(n):
                x, i = val(buf, i)
                items.append(x)
            return items, i
        if tag == 68:
            n, i = varint(buf, i)
            items = []
            acc = 0
            for k in range(n):
                z, i = varint(buf, i)
                acc = sint(z) if k == 0 else acc + sint(z)
                items.append(acc)
            return items, i
        if tag == 74:
            n, i = varint(buf, i)
            nb = (n + 7) // 8
            raw = buf[i:i + nb]
            return [bool((raw[k // 8] >> (k % 8)) & 1) for k in range(n)], i + nb
        if tag == 70:
            rows, i = varint(buf, i)
            cols, i = varint(buf, i)
            names = []
            for _ in range(cols):
                nm, i = name(buf, i)
                names.append(nm)
            out = []
            for _ in range(rows):
                row = {}
                for nm in names:
                    row[nm], i = val(buf, i)
                out.append(row)
            return out, i
        if tag == 69:
            n, i = varint(buf, i)
            d = {}
            for _ in range(n):
                nm, i = name(buf, i)
                d[nm], i = val(buf, i)
            return d, i
        return {192: None, 193: False, 194: True}[tag], i

    n, i = varint(data, 4)
    recs = []
    for _ in range(n):
        size, i = varint(data, i)
        r, j = val(data, i)
        assert j == i + size
        recs.append(r)
        i = j
    assert i == len(data) - 4
    return recs


def features(records):
    """Set of encoding features a list of records uses (used to prove samples cover the hidden cases)."""
    f = set()
    keys = {}
    beyond = set()
    strs = set()
    shorts = set()

    def key(k):
        if k in keys:
            f.add("key-ref")
            return
        f.add("key-new")
        if len(k.encode("utf-8")) != len(k):
            f.add("key-utf8")
        if k == "":
            f.add("key-empty")
        if len(keys) >= 40:
            f.add("key-beyond-cap")
            if k in beyond:
                f.add("key-beyond-cap-repeat")
            beyond.add(k)
        else:
            keys[k] = len(keys)

    def walk(v):
        if v is None or type(v) is bool:
            f.add("const")
        elif type(v) is int:
            if 0 <= v <= 63:
                f.add("smallint")
                if v in (0, 63):
                    f.add("smallint-edge")
            else:
                f.add("varint-neg" if v < 0 else "varint-pos")
                if v in (64, -1):
                    f.add("varint-edge")
                if abs(v) >= 2 ** 62:
                    f.add("varint-huge")
        elif type(v) is float:
            try:
                raw = struct.pack(">f", v)
                small = struct.unpack(">f", raw)[0] == v
            except OverflowError:
                small = False
            if small:
                f.add("float32-integral" if v == int(v) else "float32-frac")
                if str(v).startswith("-0.0"):
                    f.add("float-neg0")
                if v == 2.0 ** 24:
                    f.add("f32-2p24")
            else:
                f.add("float64")
                if v == 2.0 ** 24 + 1:
                    f.add("f64-2p24p1")
                if v != 0 and abs(v) < 1e-30:
                    f.add("float64-tiny")
                if abs(v) > 1e38:
                    f.add("float64-huge")
        elif type(v) is str:
            b = len(v.encode("utf-8"))
            if b >= 4 and v in strs:
                f.add("strref")
                if v in keys:
                    f.add("strref-equals-key")
                if len(v) < 4:
                    f.add("strref-bytes-not-chars")
                return
            if b >= 4:
                strs.add(v)
                if b == 4:
                    f.add("str-edge-4")
            else:
                if v in shorts:
                    f.add("str-short-repeat")
                    if b == 3:
                        f.add("str-short-repeat-3")
                shorts.add(v)
            if v in keys:
                f.add("str-value-equals-key")
            f.add("short-str" if b <= 31 else "long-str")
            if b in (31, 32):
                f.add("str-edge-%d" % b)
            if b != len(v):
                f.add("str-utf8")
                f.add("str-utf8-" + ("short" if b <= 31 else "long"))
                if len(v) <= 31 < b:
                    f.add("str-chars-short-bytes-long")
            if b == 0:
                f.add("str-empty")
            if b >= 128:
                f.add("str-len-2byte-varint")
        elif type(v) is list:
            if len(v) >= 2 and all(type(x) is bool for x in v):
                f.add("boolpack")
                if len(v) > 8:
                    f.add("boolpack-multibyte")
                if len(v) == 8:
                    f.add("boolpack-8")
                if not any(v):
                    f.add("boolpack-allfalse")
            elif len(v) >= 2 and all(type(x) is int for x in v):
                f.add("packed")
                if any(b < a for a, b in zip(v, v[1:])):
                    f.add("packed-negdelta")
                if len(v) == 2:
                    f.add("packed-2")
            elif len(v) >= 3 and all(type(x) is dict and x for x in v) and all(list(x) == list(v[0]) for x in v):
                f.add("table")
                if len(v) == 3:
                    f.add("table-3rows")
                for k in v[0]:
                    key(k)
                for row in v:
                    for x in row.values():
                        if type(x) in (dict, list):
                            f.add("table-nested")
                        walk(x)
            else:
                f.add("list")
                if len(v) == 0:
                    f.add("list-empty")
                elif len(v) == 1 and type(v[0]) is int:
                    f.add("list-one-int")
                elif len(v) == 1 and type(v[0]) is bool:
                    f.add("list-one-bool")
                elif any(type(x) is bool for x in v) and all(type(x) in (int, bool) for x in v):
                    f.add("list-int-bool")
                if len(v) == 2 and all(type(x) is dict and x for x in v) and list(v[0]) == list(v[1]):
                    f.add("table-2rows-plain")
                if len(v) >= 3 and all(type(x) is dict and x for x in v):
                    f.add("table-keys-plain")
                if len(v) >= 3 and all(type(x) is dict for x in v) and not all(x for x in v) and \
                        all(list(x) == list(v[0]) for x in v):
                    f.add("table-empty-plain")
                for x in v:
                    walk(x)
        elif type(v) is dict:
            f.add("map")
            if not v:
                f.add("map-empty")
            for k, x in v.items():
                key(k)
                walk(x)

    nrec = 0
    for r in records:
        walk(r)
        nrec += 1
    if nrec == 0:
        f.add("no-records")
    if nrec >= 2:
        f.add("multi-record")
    return f


# ------------------------------------------------------------------ samples
def samples():
    """List of (name, records). Every sample is written by the reference writer."""
    S = []
    S.append(("s01", [{"id": 1, "name": "ant", "ok": True}]))
    S.append(("s02", [{"id": 2, "name": "bee", "ok": False, "note": None},
                      {"id": 3, "name": "cat", "ok": True, "note": "fine"}]))
    S.append(("s03", [{"n": 0, "m": 63, "big": 64, "neg": -1, "neg2": -64, "neg3": -65, "k": 300, "huge": 2 ** 63 - 1,
                       "tiny": -(2 ** 63)}]))
    S.append(("s04", [{"pi": 3.25, "one": 1.0, "neg": -0.5, "zero": 0.0, "third": 0.1, "big": 1e300}]))
    S.append(("s05", [{"short": "abc", "empty": "", "s31": "x" * 31, "s32": "y" * 32,
                       "long": "The quick brown fox jumps over the lazy dog. " * 4}]))
    S.append(("s06", [{"café": "crème brûlée", "jp": "日本語",
                       "e16": "é" * 16, "e15": "é" * 15, "mix": "naïve → ok"}]))
    S.append(("s07", [{"ints": [1, 2, 3, 10, 7], "pair": [5, 5], "one": [42], "none": [], "flags": [1, True, 0],
                       "mixed": [1, "a", None, 2.5], "floats": [1.0, 2.0], "neg": [-3, 100, -2 ** 40]}]))
    S.append(("s08", [{"user": {"name": "ann", "tags": ["a", "b"], "meta": {}}, "level": 2, "role": "user"},
                      {"user": {"name": "bob", "tags": ["a"], "meta": {"admin": True}}, "level": 3, "role": "user"},
                      {"level": 1, "user": {"meta": {"admin": False}, "name": "cy", "tags": ["z", "z"]}, "role": "name"}]))
    S.append(("s09", []))
    S.append(("s10", [{}, {"": 0, "k": {"": [{"k": 1}]}}]))
    S.append(("s11", [{"rows": [{"t": 1700000000, "v": -12.5, "q": "ok"}, {"t": 1700000060, "v": 0.25, "q": "late"},
                                {"t": 1700000120, "v": 3.0, "q": None}],
                       "ids": [9000, 8999, 9001, 12, 70000],
                       "text": "line one\nline two\ttabbed \"quoted\" \\ back" * 3}]))
    S.append(("s12", [{"a": 0.5, "b": 2.0, "c": 16777216.0, "d": 16777217.0, "e": 0.1, "f": -0.0, "g": 1e-300,
                       "h": 1e300, "i": -1.25, "j": 100.0}]))
    S.append(("s13", [{"a": [True, False], "b": [True] * 9, "c": [False] * 8,
                       "d": [True, False, True, True, False, False, True, False, True, True, True, False, False, False,
                             False, True],
                       "e": [True], "f": [True, 1, False], "g": [False, False]}]))
    S.append(("s14", [{"title": "alpha", "who": "bob", "code": "abcd", "again": "alpha", "w3": "bob", "far": "F" * 40,
                       "far2": "F" * 40},
                      {"title": "alpha", "t": "éé", "u": "éé", "v": "ab", "x": "ab", "code": "abcd", "alpha": "alpha"}]))
    S.append(("s15", [{"rows": [{"id": 1, "tag": "north", "ok": True}, {"id": 2, "tag": "south", "ok": False},
                                {"id": 3, "tag": "north", "ok": True}],
                       "pair": [{"id": 4, "tag": "east"}, {"id": 5, "tag": "west"}],
                       "mix": [{"a": 1, "b": 2}, {"b": 3, "a": 4}, {"a": 5, "b": 6}],
                       "holes": [{}, {}, {}]},
                      {"grid": [{"cell": [{"x": 1}, {"x": 2}, {"x": 3}], "n": 1},
                                {"cell": [{"x": 4}, {"x": 5}, {"x": 6}], "n": 2},
                                {"cell": [], "n": 3},
                                {"cell": [{"x": 7}, {"x": 8}, {"x": 9}, {"x": 10}], "n": 4}]}]))
    many = dict(("k%02d" % i, i) for i in range(45))
    S.append(("s16", [many, {"k44": 7, "k40": 8, "k39": 9, "k00": 1}, {"k40": 1, "k44": 2}]))
    return S


def bad_samples():
    """Invalid files shipped in samples/bad/ (name, bytes, reason shown only in a comment here)."""
    m = ref_module()
    good = m["encode"]([{"a": 1, "b": "xy"}])
    out = []

    def fix_crc(body):
        return body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    out.append(("b1-checksum.rcf", good[:-1] + bytes([good[-1] ^ 1])))           # bad checksum
    out.append(("b2-truncated.rcf", fix_crc(good[:-6])))                      # cut short, checksum recomputed
    out.append(("b3-version.rcf", fix_crc(b"RCF\x01" + good[4:-4])))          # version 1
    body = bytearray(good[:-4])
    # "xy" written in the long string form (0x42 len 2): not what the writer writes
    i = body.index(b"\x82xy")
    nb = bytes(body[:i]) + b"\x42\x02xy" + bytes(body[i + 3:])
    # fix the record length (one byte longer)
    nb = bytearray(nb)
    nb[5] += 1
    out.append(("b4-longform.rcf", fix_crc(bytes(nb))))
    return out


def _uvarint(n, out):
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return


def _hexcase(cid, data, spec, exp):
    return (cid, "decode", [data.hex()], spec, exp)


def hidden_cases():
    """Returns list of (cid, fn, args, spec, expected) with expected {"ok": ...} or {"error": "ValueError"}."""
    m = ref_module()
    enc = m["encode"]
    E = {"error": "ValueError"}
    C = []
    vals = [
        ("e01", [{"id": 7, "name": "dog", "ok": True, "note": None, "alias": "dog", "kind": "name"}]),
        ("e02", [{"a": -1, "b": 64, "c": 63, "d": 0, "e": -(2 ** 63), "f": 2 ** 63 - 1, "g": 128, "h": -8193}]),
        ("e03", [{"s": "z" * 31, "t": "w" * 32, "u": "", "v": "é" * 16, "w": "é" * 15, "x": "€" * 11}]),
        ("e04", [{"l": [3, 1], "m": [7], "n": [], "o": [True, 1], "p": [0, False], "q": [2.0, 3], "r": [-5, -5, 2 ** 40, 0]}]),
        ("e05", [{"x": 1.0, "y": -0.0, "z": 0.1, "w": 1e-300}]),
        ("e06", [{"k": 1, "j": {"k": 2, "i": {"j": 3}}}, {"i": 4, "k": [{"j": 5, "new": 6}]}, {"new": {"k": None}}]),
        ("e07", []),
        ("e08", [{}, {}, {"": ""}]),
        ("e09", [{"ümläut": "x", "üml": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]},
                 {"ümläut": "y" * 200}]),
        ("e11", [{"rows": [{"id": 7, "tag": "alpha", "ok": True}, {"id": 8, "tag": "alpha", "ok": False},
                           {"id": 9, "tag": "be", "ok": True}, {"id": 10, "tag": "gamma", "ok": True}],
                  "pair": [{"id": 1, "tag": "x"}, {"id": 2, "tag": "x"}], "n": "alpha",
                  "mix": [{"a": 1, "b": 2}, {"a": 3}, {"a": 5, "b": 6}], "bob": "bob", "bobb": "bob"},
                 {"tag": "alpha", "note": "gamma"}]),
        ("e12", [{"f": [0.5, 0.1, 16777216.0, 16777217.0, 1e300, -0.0, 3.0, 1e-300, -2.5, 65536.0, 0.0]}]),
        ("e13", [{"a": [True, False, True], "b": [False] * 9, "c": [True] * 16, "d": [True], "e": [True, 1],
                  "f": [False, False, False, False, False, False, False, True], "g": [True, False, None]}]),
        ("e14", [dict(("k%02d" % i, [i, "v%d" % i]) for i in range(43)), {"k42": "a", "k41": 1, "k39": 2, "k00": 3},
                 {"k41": [True, False], "k42": "abcd", "k40": 0}]),
        ("e15", [{"grid": [{"cell": [{"x": 1}, {"x": 2}, {"x": 3}], "n": 1}, {"cell": [{"x": 4}, {"x": 5}, {"x": 6}], "n": 2},
                           {"cell": [], "n": 3}], "name": "grid", "holes": [{}, {}, {}]},
                 {"grid": [{"é": "éé", "n": 1}, {"é": "éé", "n": 2}, {"é": "ab", "n": 3}], "other": [{"é": 1, "n": 2}, {"é": 3, "n": 4}]}]),
        ("e10", [{"ids": [10 ** 15, -10 ** 15, 0, 1, 1], "f": [1.5, 2.5], "flags": [True, False], "mixed": [1, None]}]),
    ]
    for cid, v in vals:
        # spec: `encode(records)`: `records` is a list of dicts. Returns the bytes the writer would write for it, exactly.
        C.append((cid, "encode", [v], "Returns the bytes the writer would write for it, exactly.", {"ok": enc(v).hex()}))
    for cid, v in vals:
        did = "d" + cid[1:]
        # spec: `decode(data)`: `data` is a `bytes` object. Returns the list of records, with the same values and the same types
        C.append(_hexcase(did, enc(v), "Returns the list of records, with the same values and the same types as the JSON files show", {"ok": v}))
    # encode errors
    # spec: `encode` raises `ValueError` when `records` is not a list, a record is not a dict, ... an int is outside `-2**63 .. 2**63 - 1`
    for cid, v in (("x01", {"a": 1}), ("x02", [[1, 2]]), ("x03", [{"a": 2 ** 63}]), ("x04", [{"a": [1, -(2 ** 63) - 1]}]),
                   ("x05", [{"a": 1}, "b"])):
        C.append((cid, "encode", [v], "`encode` raises `ValueError` when `records` is not a list, a record is not a dict, a dict key is not a str, an int is outside `-2**63 .. 2**63 - 1`", E))
    # decode errors
    good = enc([{"name": "ann", "n": 5, "tags": ["a", "b"], "m": {"name": "x"}}])
    body = good[:-4]

    def crc(b):
        return b + struct.pack(">I", zlib.crc32(b) & 0xFFFFFFFF)

    spec3 = "`decode` accepts exactly the byte strings that the writer could have written"
    bad = []
    bad.append(("y01", good[:-4] + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)))   # little-endian crc
    bad.append(("y02", crc(body + b"\x00")))                                            # extra byte inside, crc ok
    bad.append(("y03", good + b"\x00"))                                                 # trailing byte
    bad.append(("y04", crc(body[:-2])))                                                 # truncated, crc ok
    bad.append(("y05", b""))
    bad.append(("y06", crc(b"RCF\x02\x01\x02\x46\x00")))                                  # unknown tag 0x46
    bad.append(("y07", crc(b"RCF\x02\x01\x04\x45\x01\x02a")))                             # value missing
    bad.append(("y08", crc(b"RCF\x02\x01\x04\x45\x01\x03\x01")))                          # key ref to empty table
    bad.append(("y09", crc(b"RCF\x02\x01\x05\x45\x01\x02a\x05")))                         # ok record? (valid) -> control below
    bad.append(("y10", crc(b"RCF\x02\x01\x06\x45\x01\x02a\x40\x0a")))                    # int 5 written as 0x40 varint
    bad.append(("y11", crc(b"RCF\x02\x01\x07\x45\x01\x02a\x40\x80\x01")))                # 64 ok? (valid) -> control
    bad.append(("y12", crc(b"RCF\x02\x01\x08\x45\x01\x02a\x40\x81\x80\x00")))            # non-minimal varint
    bad.append(("y13", crc(b"RCF\x02\x01\x07\x45\x01\x02a\x44\x01\x02")))                 # packed list of one item
    bad.append(("y14", crc(b"RCF\x02\x01\x08\x45\x01\x02a\x43\x02\x01\x02")))             # int list not packed
    bad.append(("y15", crc(b"RCF\x02\x01\x07\x45\x01\x02a\x82\xc3\x28")))                 # invalid utf-8
    bad.append(("y16", crc(b"RCF\x02\x01\x08\x45\x02\x02a\x01\x02a\x02")))                # same key written twice inline
    bad.append(("y17", crc(b"RCF\x02\x01\x01\x01")))                                    # record that is an int
    bad.append(("y18", crc(b"RCF\x02\x02\x05\x45\x01\x02a\x01")))                         # count 2, one record
    bad.append(("y19", crc(b"RCF\x01\x01\x05\x45\x01\x02a\x01")))                         # version 1
    bad.append(("y20", crc(b"RCF\x02\x01\x08\x45\x01\x02a\x42\x02hi")))                   # short string in long form
    bad.append(("y21", crc(b"RCF\x02\x01\x07\x45\x02\x02a\x01\x01\x02")))                 # key ref -> duplicate key
    bad.append(("y22", crc(b"RCF\x02\x01\x0d\x45\x01\x02a\x41" + struct.pack("<d", 2.5))))  # float little-endian (decodes, not canonical? ->)
    def framed(*bodies):
        raw = bytearray(b"RCF\x02")
        _uvarint(len(bodies), raw)
        for bd in bodies:
            _uvarint(len(bd), raw)
            raw += bd
        return crc(bytes(raw))

    bad.append(("y23", framed(b"\x45\x01\x02a\x46\x02\x01\x02k\x01\x02")))        # two-row table: written as a list
    bad.append(("y24", framed(b"\x45\x01\x02a\x47\x05")))                             # string ref to nothing
    bad.append(("y25", framed(b"\x45\x01\x02a\x41" + struct.pack(">d", 1.5))))        # 1.5 written as float64
    bad.append(("y26", framed(b"\x45\x01\x02a\x43\x02\xc2\xc1")))                   # bool list not packed
    bad.append(("y27", framed(b"\x45\x02\x02a\x84abcd\x02b\x84abcd")))              # repeated long string written again
    bad.append(("y28", framed(b"\x45\x01\x02a\x4a\x02\x07")))                       # bool list with a stray bit
    bad.append(("y29", framed(b"\x45\x01\x02a\x46\x03\x00\x03\x03\x03")))         # table without columns
    bad.append(("y31", framed(b"\x45\x01\x51\x01")))                                  # key ref 40 with an empty table
    for cid, data in bad:
        try:
            v = m["decode"](data)
            exp = {"ok": v}
        except ValueError:
            exp = E
        C.append(_hexcase(cid, data, spec3, exp))
    return C


def sample_files():
    m = ref_module()
    files = {}
    for name, recs in samples():
        data = m["encode"](recs)
        files["e1/samples/%s.rcf" % name] = data
        files["e1/samples/%s.json" % name] = (json.dumps(recs, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    for name, data in bad_samples():
        files["e1/samples/bad/" + name] = data
    return files
