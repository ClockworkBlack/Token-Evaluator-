# RCF format notes (version 1)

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
