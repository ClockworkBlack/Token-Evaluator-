# E1. RCF record files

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
