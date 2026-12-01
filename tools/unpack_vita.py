#!/usr/bin/env python3
"""Unpack a decrypted Minecraft PS Vita Edition GAMEDATA.bin into its inner files."""
import struct, sys, os

def rle_decode(src, out_size):
    out = bytearray()
    i = 0
    while i < len(src) and len(out) < out_size:
        b = src[i]; i += 1
        if b == 0:
            n = src[i]; i += 1
            out += bytes(n)
        else:
            out.append(b)
    return bytes(out)

data = open(sys.argv[1], 'rb').read()
dest = sys.argv[2]
zero, size = struct.unpack_from('<II', data, 0)
raw = rle_decode(data[8:], size)
print('decompressed', len(raw), 'expected', size)
table, count = struct.unpack_from('<II', raw, 0)
ver = struct.unpack_from('<HH', raw, 8)
print('table at', hex(table), 'files', count, 'versions', ver)
os.makedirs(dest, exist_ok=True)
open(os.path.join(dest, '_container.bin'), 'wb').write(raw)
for k in range(count):
    e = raw[table + 144*k: table + 144*(k+1)]
    name = e[:128].decode('utf-16-le').split('\0')[0]
    length, off, ts = struct.unpack_from('<IIQ', e, 128)
    print(f'{name:40s} {length:9d} @ {off:#x}')
    p = os.path.join(dest, name)
    os.makedirs(os.path.dirname(p) or dest, exist_ok=True)
    open(p, 'wb').write(raw[off:off+length])
