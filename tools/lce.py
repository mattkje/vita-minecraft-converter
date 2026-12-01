"""Reader for Minecraft Legacy Console (PS Vita, aquatic / chunk v12) region files."""
import struct, zlib

def rle255(src):
    out = bytearray(); i = 0; n = len(src)
    while i < n:
        b = src[i]; i += 1
        if b == 255:
            c = src[i]; i += 1
            if c < 3: out += b'\xff' * (c + 1)
            else: out += bytes([src[i]]) * (c + 1); i += 1
        else: out.append(b)
    return bytes(out)

def region_chunks(raw):
    """yield (index, chunk bytes) for a Vita region file (little-endian header)."""
    for k in range(1024):
        e = struct.unpack_from('<I', raw, 4 * k)[0]
        if not e: continue
        a = (e >> 8) * 4096
        f, usz = struct.unpack_from('<II', raw, a)
        d = zlib.decompress(raw[a + 8:a + 8 + (f & 0x3fffffff)])
        if f & 0x80000000: d = rle255(d)
        yield k, d

SIZES = {0x2: (1, False), 0x3: (1, True), 0x4: (2, False), 0x5: (2, True),
         0x6: (3, False), 0x7: (3, True), 0x8: (4, False), 0x9: (4, True)}

def _bits(buf, bpb, base):
    """64 palette indices from bpb bit-planes of 8 bytes each starting at base."""
    out = []
    for i in range(8):
        v = [buf[base + i + j * 8] for j in range(bpb)]
        for j in range(8):
            m = 0x80 >> j
            idx = 0
            for k in range(bpb):
                if v[k] & m: idx |= 1 << k
            out.append(idx)
    return out

def parse_grid(sec, idxval):
    """return (blocks[64], liquid[64] or None); each entry a (b0,b1) raw value."""
    fmt = (idxval >> 12) & 0xF
    if fmt == 0:
        v = (idxval & 0xFF, (idxval >> 8) & 0xFF)
        return [v] * 64, None
    off = 0x80 + (idxval & 0xFFF) * 4
    if fmt in (0xE, 0xF):
        blocks = [(sec[off + 2 * i], sec[off + 2 * i + 1]) for i in range(64)]
        liquid = [(sec[off + 128 + 2 * i], sec[off + 128 + 2 * i + 1]) for i in range(64)] if fmt == 0xF else None
        return blocks, liquid
    bpb, has_liq = SIZES[fmt]
    n = 1 << bpb
    pal = [(sec[off + 2 * i], sec[off + 2 * i + 1]) for i in range(n)]
    blocks = [pal[i] for i in _bits(sec, bpb, off + 2 * n)]
    liquid = [pal[i] for i in _bits(sec, bpb, off + 2 * n + bpb * 8)] if has_liq else None
    return blocks, liquid

def block_of(v):
    b0, b1 = v
    return (((b1 << 4) | (b0 >> 4)) & 0xFFF, b0 & 0xF)

def parse_chunk(d):
    ver, cx, cz, last, inh = struct.unpack_from('>hiiqq', d, 0)
    blen = struct.unpack_from('>H', d, 0x1A)[0] * 0x100
    jumps = struct.unpack_from('>16H', d, 0x1C)
    sizes = d[0x3C:0x4C]
    sections = {}
    for s in range(16):
        if sizes[s] == 0: continue
        sec = d[0x4C + jumps[s]: 0x4C + jumps[s] + sizes[s] * 0x100]
        blocks = [None] * 4096; liquid = [None] * 4096; anyliq = False
        for g in range(64):
            gx, gz, gy = g >> 4, (g >> 2) & 3, g & 3
            iv = sec[2 * g] | (sec[2 * g + 1] << 8)
            bl, lq = parse_grid(sec, iv)
            for t in range(64):
                tx, tz, ty = t >> 4, (t >> 2) & 3, t & 3
                x, y, z = gx * 4 + tx, gy * 4 + ty, gz * 4 + tz
                i = (y * 16 + z) * 16 + x
                blocks[i] = block_of(bl[t])
                if lq is not None:
                    liquid[i] = block_of(lq[t]); anyliq = True
        sections[s] = (blocks, liquid if anyliq else None)
    p = 0x4C + blen
    for _ in range(4):  # sky light lo/hi, block light lo/hi
        n = struct.unpack_from('>i', d, p)[0]
        p += 4 + (n + 1) * 0x80
    heightmap = d[p:p + 256]; p += 256
    populated = struct.unpack_from('>H', d, p)[0]; p += 2
    biomes = d[p:p + 256]; p += 256
    return dict(version=ver, x=cx, z=cz, last=last, inhabited=inh, sections=sections,
                heightmap=heightmap, populated=populated, biomes=biomes, nbt=d[p:])

def _cts_read(d, p):
    """CompressedTileStorage (v8): returns (list of 32768 ids in java xzy order, new p)."""
    size = struct.unpack_from('>i', d, p)[0]; p += 4
    out = [0] * 32768
    if size <= 0: return out, p
    buf = d[p:p + size]; p += size
    idx = struct.unpack_from('<512H', buf, 0)
    data = buf[1024:]
    for block in range(512):
        iv = idx[block]; t = iv & 3
        bx = (block >> 7) & 3; bz = (block >> 5) & 3; by = block & 31
        if t == 3 and iv & 4:
            vals = [(iv >> 8) & 0xFF] * 64
        elif t == 3:
            o = (iv >> 1) & 0x7FFE
            vals = list(data[o:o + 64])
        else:
            bpt = 1 << t; ntypes = 1 << bpt; o = (iv >> 1) & 0x7FFE
            types = data[o:o + ntypes]; packed = data[o + ntypes:]
            ishift = 3 - t; mbits = 7 >> t; mbytes = 62 >> ishift
            vals = [types[(packed[(tile >> ishift) & mbytes] >> ((tile & mbits) * bpt)) & (ntypes - 1)] for tile in range(64)]
        for tile in range(64):
            x = (bx << 2) | (tile >> 4); z = (bz << 2) | ((tile >> 2) & 3); y = (by << 2) | (tile & 3)
            out[(x << 11) | (z << 7) | y] = vals[tile]
    return out, p

def _sparse_read(d, p):
    """SparseDataStorage (v8): 128 planes of nibbles; returns (list 32768 in xzy order, p)."""
    count = struct.unpack_from('>i', d, p)[0]; p += 4
    buf = d[p:p + count * 128 + 128]; p += count * 128 + 128
    out = [0] * 32768
    for y in range(128):
        pi = buf[y]
        if pi >= 128: continue
        base = 128 + pi * 128
        for pl in range(256):
            v = (buf[base + pl // 2] >> ((pl & 1) * 4)) & 15
            if v: out[(pl << 7) | y] = v  # pl = x*16+z
    return out, p

def parse_chunk_v8(d):
    ver, cx, cz, last = struct.unpack_from('>hiiq', d, 0); p = 18
    inh = 0
    if ver >= 9: inh = struct.unpack_from('>q', d, p)[0]; p += 8
    lb, p = _cts_read(d, p); ub, p = _cts_read(d, p)
    ld, p = _sparse_read(d, p); ud, p = _sparse_read(d, p)
    for _ in range(4):
        n = struct.unpack_from('>i', d, p)[0]; p += 4 + n * 128 + 128
    heightmap = d[p:p + 256]; p += 256
    populated = struct.unpack_from('>H', d, p)[0]; p += 2
    biomes = d[p:p + 256]; p += 256
    sections = {}
    for s in range(16):
        ids, dat = (lb, ld) if s < 8 else (ub, ud)
        y0 = (s & 7) * 16
        blocks = [None] * 4096; nonair = False
        for y in range(16):
            for z in range(16):
                for x in range(16):
                    j = (x << 11) | (z << 7) | (y0 + y)
                    v = (ids[j], dat[j]); blocks[(y * 16 + z) * 16 + x] = v
                    if v[0]: nonair = True
        if nonair: sections[s] = (blocks, None)
    return dict(version=ver, x=cx, z=cz, last=last, inhabited=inh, sections=sections,
                heightmap=heightmap, populated=populated, biomes=biomes, nbt=d[p:])

def parse_any(d):
    ver = struct.unpack_from('>h', d, 0)[0]
    return parse_chunk(d) if ver >= 12 else parse_chunk_v8(d)
