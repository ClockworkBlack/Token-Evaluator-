"""Codec for the RCF record format, version 2.

File layout:
  b'RCF' + version byte 0x02
  varint: number of records
  for each record: varint length of the record bytes, then the record (a map)
  CRC-32 of everything before it, 4 bytes, big-endian

Value tags:
  0x00-0x3F  integer 0..63 (the tag is the value)
  0x40       integer outside 0..63: zigzag varint
  0x41       float64 (8 bytes, big-endian), used when float32 cannot hold it
  0x48       float32 (4 bytes, big-endian), used when float32 holds it exactly
  0x42       string of 32 bytes or more: varint byte length, UTF-8 bytes
  0x80-0x9F  string of 0..31 bytes: tag minus 0x80 is the length
  0x47       reference to a string of the value table: varint index
  0x43       list: varint count, items
  0x44       list of at least 2 ints: varint count, then zigzag varint deltas
             (each item minus the previous one, the first minus 0)
  0x4A       list of at least 2 bools: varint count, then bits (LSB first)
  0x46       list of at least 3 maps with the same (at least one) keys in the same order:
             varint row count, varint key count, the keys, then the values row by row
  0x45       map: varint entry count, then key and value per entry
  Map key: varint; even 2*n means a new key of n bytes follows; odd 2*i+1
           refers to key number i of the key table.
  String values of 4 bytes or more are entered in the value table when first
  written literally; later equal values are written as 0x47 references.
  0xC0 null, 0xC1 false, 0xC2 true.
"""

import struct
import zlib

# Each of the key table and the value table holds at most this many entries;
# a new key or string beyond that is always written literally.
TABLE_SIZE = 40


def _zig(n):
    return 2 * n if n >= 0 else -2 * n - 1


def _unzig(u):
    return (u >> 1) ^ -(u & 1)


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


class _Writer:
    def __init__(self):
        self.buf = bytearray()
        self.keys = {}      # key -> index
        self.vals = {}      # value string -> index (strings of 4+ bytes)

    def key(self, k):
        b = k.encode('utf-8')
        if k in self.keys:
            self.buf += _varint(2 * self.keys[k] + 1)
        else:
            self.buf += _varint(2 * len(b))
            self.buf += b
            if len(self.keys) < TABLE_SIZE:
                self.keys[k] = len(self.keys)

    def value(self, v):
        buf = self.buf
        if v is None:
            buf.append(0xC0)
        elif v is True:
            buf.append(0xC2)
        elif v is False:
            buf.append(0xC1)
        elif isinstance(v, int):
            if not -(2 ** 63) <= v <= 2 ** 63 - 1:
                raise ValueError('integer out of range')
            if 0 <= v <= 63:
                buf.append(v)
            else:
                buf.append(0x40)
                buf += _varint(_zig(v))
        elif isinstance(v, float):
            if v != v or v in (float('inf'), float('-inf')):
                raise ValueError('non-finite float')
            try:
                p = struct.pack('>f', v)
            except OverflowError:
                p = None
            if p is not None and struct.unpack('>f', p)[0] == v:
                buf.append(0x48)
                buf += p
            else:
                buf.append(0x41)
                buf += struct.pack('>d', v)
        elif isinstance(v, str):
            self.string(v)
        elif isinstance(v, list):
            self.list(v)
        elif isinstance(v, dict):
            self.map(v)
        else:
            raise ValueError('unsupported type: %r' % type(v))

    def string(self, s):
        b = s.encode('utf-8')
        n = len(b)
        if n >= 4 and s in self.vals:
            self.buf.append(0x47)
            self.buf += _varint(self.vals[s])
            return
        if n < 32:
            self.buf.append(0x80 | n)
        else:
            self.buf.append(0x42)
            self.buf += _varint(n)
        self.buf += b
        if n >= 4 and len(self.vals) < TABLE_SIZE:
            self.vals[s] = len(self.vals)

    def list(self, items):
        n = len(items)
        buf = self.buf
        if n >= 2 and all(type(x) is int for x in items):
            buf.append(0x44)
            buf += _varint(n)
            prev = 0
            for x in items:
                buf += _varint(_zig(x - prev))
                prev = x
            return
        if n >= 2 and all(type(x) is bool for x in items):
            buf.append(0x4A)
            buf += _varint(n)
            bits = bytearray((n + 7) // 8)
            for j, x in enumerate(items):
                if x:
                    bits[j // 8] |= 1 << (j % 8)
            buf += bits
            return
        if n >= 3 and all(isinstance(x, dict) for x in items):
            keys = list(items[0].keys())
            if keys and all(list(x.keys()) == keys for x in items):
                buf.append(0x46)
                buf += _varint(n)
                buf += _varint(len(keys))
                for k in keys:
                    self.key(k)
                for x in items:
                    for k in keys:
                        self.value(x[k])
                return
        buf.append(0x43)
        buf += _varint(n)
        for x in items:
            self.value(x)

    def map(self, d):
        self.buf.append(0x45)
        self.buf += _varint(len(d))
        for k, v in d.items():
            self.key(k)
            self.value(v)


def _check_records(records):
    if not isinstance(records, list):
        raise ValueError('records must be a list')
    for r in records:
        if not isinstance(r, dict):
            raise ValueError('record must be a dict')
    _check_tree(records)


def _check_tree(v):
    if v is None or isinstance(v, (bool, str)):
        return
    if isinstance(v, int):
        if not -(2 ** 63) <= v <= 2 ** 63 - 1:
            raise ValueError('integer out of range')
        return
    if isinstance(v, float):
        if v != v or v in (float('inf'), float('-inf')):
            raise ValueError('non-finite float')
        return
    if isinstance(v, list):
        for x in v:
            _check_tree(x)
        return
    if isinstance(v, dict):
        for k, x in v.items():
            if not isinstance(k, str):
                raise ValueError('dict key must be a str')
            _check_tree(x)
        return
    raise ValueError('unsupported type: %r' % type(v))


def encode(records):
    """Return the bytes the writer writes for a list of records."""
    _check_records(records)
    w = _Writer()
    w.buf += b'RCF\x02'
    w.buf += _varint(len(records))
    for r in records:
        sub = _Writer()
        sub.keys = w.keys
        sub.vals = w.vals
        sub.map(r)
        w.buf += _varint(len(sub.buf))
        w.buf += sub.buf
    crc = zlib.crc32(bytes(w.buf)) & 0xFFFFFFFF
    w.buf += crc.to_bytes(4, 'big')
    return bytes(w.buf)


class _Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.keys = []
        self.vals = []

    def take(self, n):
        if n < 0 or self.pos + n > len(self.data):
            raise ValueError('truncated')
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def byte(self):
        return self.take(1)[0]

    def varint(self):
        shift = 0
        v = 0
        while True:
            c = self.byte()
            v |= (c & 0x7F) << shift
            shift += 7
            if not c & 0x80:
                return v
            if shift > 80:
                raise ValueError('varint too long')

    def key(self):
        u = self.varint()
        if u & 1:
            i = (u - 1) // 2
            if i >= len(self.keys):
                raise ValueError('bad key reference')
            return self.keys[i]
        b = self.take(u // 2)
        s = b.decode('utf-8')
        if len(self.keys) < TABLE_SIZE:
            self.keys.append(s)
        return s

    def value(self):
        t = self.byte()
        if t <= 0x3F:
            return t
        if t == 0x40:
            return _unzig(self.varint())
        if t == 0x41:
            return struct.unpack('>d', self.take(8))[0]
        if t == 0x48:
            return struct.unpack('>f', self.take(4))[0]
        if 0x80 <= t <= 0x9F:
            return self.string(t & 0x1F)
        if t == 0x42:
            return self.string(self.varint())
        if t == 0x47:
            i = self.varint()
            if i >= len(self.vals):
                raise ValueError('bad value reference')
            return self.vals[i]
        if t == 0x43:
            n = self.varint()
            return [self.value() for _ in range(self._bound(n))]
        if t == 0x44:
            n = self._bound(self.varint())
            out = []
            prev = 0
            for _ in range(n):
                prev = prev + _unzig(self.varint())
                out.append(prev)
            return out
        if t == 0x4A:
            n = self._bound(self.varint())
            bits = self.take((n + 7) // 8)
            return [bool((bits[j // 8] >> (j % 8)) & 1) for j in range(n)]
        if t == 0x46:
            nr = self._bound(self.varint())
            nk = self._bound(self.varint())
            ks = [self.key() for _ in range(nk)]
            rows = []
            for _ in range(nr):
                row = {}
                for k in ks:
                    row[k] = self.value()
                rows.append(row)
            return rows
        if t == 0x45:
            n = self._bound(self.varint())
            d = {}
            for _ in range(n):
                k = self.key()
                d[k] = self.value()
            return d
        if t == 0xC0:
            return None
        if t == 0xC1:
            return False
        if t == 0xC2:
            return True
        raise ValueError('unknown tag 0x%02x' % t)

    def _bound(self, n):
        # every item takes at least one byte, so a count larger than the rest
        # of the data cannot be valid
        if n > len(self.data) - self.pos + 1:
            raise ValueError('count too large')
        return n

    def string(self, n):
        b = self.take(n)
        s = b.decode('utf-8')
        if n >= 4 and len(self.vals) < TABLE_SIZE:
            self.vals.append(s)
        return s


def decode(data):
    """Return the list of records held by the bytes `data`."""
    try:
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError('data must be bytes')
        data = bytes(data)
        if len(data) < 4 + 1 + 4 or data[:3] != b'RCF' or data[3] != 2:
            raise ValueError('bad header')
        r = _Reader(data)
        r.pos = 4
        count = r.varint()
        if count > len(data):
            raise ValueError('count too large')
        records = []
        for _ in range(count):
            length = r.varint()
            start = r.pos
            rec = r.value()
            if r.pos - start != length or not isinstance(rec, dict):
                raise ValueError('bad record')
            records.append(rec)
        if len(data) - r.pos != 4:
            raise ValueError('bad trailer')
        # the writer is deterministic: accept only what it would write
        if encode(records) != data:
            raise ValueError('not in canonical form')
        return records
    except ValueError:
        raise
    except Exception as e:  # any other failure on bad input is a ValueError
        raise ValueError('invalid data: %s' % e) from e
