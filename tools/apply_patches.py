#!/usr/bin/env python3
"""Step 3: after the vanilla --forceUpgrade, put back the console-only blocks listed in patches.json.

usage: apply_patches.py <upgraded world dir> <patches.json>
Handles both palette key styles (id/properties in 26.x, Name/Properties before).
"""
import sys, os, json, struct, zlib, collections, re
sys.path.insert(0, os.path.dirname(__file__))
import nbt

C, L, ST, LA = nbt.COMPOUND, nbt.LIST, nbt.STRING, nbt.LONG_ARRAY
world, pfile = sys.argv[1], sys.argv[2]
patches = json.load(open(pfile))
stats = collections.Counter()


def region_dir(dim):
    for p in (f'dimensions/minecraft/{dim}/region',
              {'overworld': 'region', 'the_nether': 'DIM-1/region', 'the_end': 'DIM1/region'}[dim]):
        if os.path.isdir(os.path.join(world, p)): return os.path.join(world, p)
    return None


def parse_state(s):
    m = re.match(r'([^\[]+)(?:\[(.*)\])?$', s)
    props = dict(kv.split('=') for kv in m.group(2).split(',')) if m.group(2) else {}
    return m.group(1), props


def unpack(data, n_pal):
    if n_pal <= 1 or not data: return [0] * 4096
    bits = max(4, (n_pal - 1).bit_length()); per = 64 // bits; mask = (1 << bits) - 1
    out = []
    for lv in data:
        u = lv & 0xFFFFFFFFFFFFFFFF
        for j in range(per):
            out.append((u >> (j * bits)) & mask)
            if len(out) == 4096: return out
    return out


def pack(idx, n_pal):
    if n_pal <= 1: return []
    bits = max(4, (n_pal - 1).bit_length()); per = 64 // bits
    out = []
    for i in range(0, 4096, per):
        u = 0
        for j, v in enumerate(idx[i:i + per]): u |= v << (j * bits)
        if u >= 1 << 63: u -= 1 << 64
        out.append(u)
    return out


def patch_chunk(tag, plist):
    v = tag[1]
    secs = {s['Y'][1]: s for s in v['sections'][1][1]}
    by_sec = collections.defaultdict(list)
    for p in plist: by_sec[p[1] >> 4].append(p)
    for sy, ps in by_sec.items():
        s = secs.get(sy)
        if s is None: stats['missing section'] += len(ps); continue
        bs = s['block_states'][1]
        pal = bs['palette'][1][1]
        idk, prk = ('id', 'properties') if 'id' in pal[0] else ('Name', 'Properties')
        states = [(e[idk][1], {k: vv[1] for k, vv in e.get(prk, (C, {}))[1].items()}) for e in pal]
        idx = unpack(bs.get('data', (LA, []))[1], len(states))
        for x, y, z, change, wl in ps:
            i = ((y & 15) * 16 + (z & 15)) * 16 + (x & 15)
            name, props = states[idx[i]]
            props = dict(props)
            if change and 'set' in change:
                name, props = parse_state(change['set'])
            elif change and 'rename' in change:
                name = change['rename']
            if wl and 'waterlogged' in props: props['waterlogged'] = 'true'
            elif wl and not change: stats['waterlog flag on block without waterlogged'] += 1
            st = (name, props)
            if st not in states: states.append(st)
            idx[i] = states.index(st); stats['patched'] += 1
        # compact palette
        used = sorted(set(idx)); remap = {o: n for n, o in enumerate(used)}
        states = [states[o] for o in used]; idx = [remap[o] for o in idx]
        newpal = []
        for name, props in states:
            e = {idk: (ST, name)}
            if props: e[prk] = (C, {k: (ST, vv) for k, vv in props.items()})
            newpal.append(e)
        nbs = {'palette': (L, (C, newpal))}
        if len(newpal) > 1: nbs['data'] = (LA, pack(idx, len(newpal)))
        s['block_states'] = (C, nbs)


def process(dim, plist):
    rd = region_dir(dim)
    by_region = collections.defaultdict(lambda: collections.defaultdict(list))
    for p in plist:
        cx, cz = p[0] >> 4, p[2] >> 4
        by_region[(cx >> 5, cz >> 5)][(cx, cz)].append(p)
    for (rx, rz), chunks in by_region.items():
        path = os.path.join(rd, f'r.{rx}.{rz}.mca')
        raw = bytearray(open(path, 'rb').read())
        entries = {}
        for k in range(1024):
            e = struct.unpack_from('>I', raw, 4 * k)[0]
            if not e: continue
            a = (e >> 8) * 4096
            ln, ct = struct.unpack_from('>IB', raw, a)
            entries[k] = (ct, bytes(raw[a + 5:a + 4 + ln]), struct.unpack_from('>I', raw, 4096 + 4 * k)[0])
        for (cx, cz), plist_c in chunks.items():
            k = (cx & 31) + (cz & 31) * 32
            if k not in entries: stats['missing chunk'] += len(plist_c); continue
            ct, blob, ts = entries[k]
            if ct != 2: raise SystemExit(f'unsupported compression {ct}')
            name, tag, _ = nbt.read(zlib.decompress(blob))
            patch_chunk(tag, plist_c)
            entries[k] = (2, zlib.compress(nbt.write(tag, name), 6), ts)
        header = bytearray(8192); body = bytearray(); sector = 2
        for k, (ct, blob, ts) in sorted(entries.items()):
            b = struct.pack('>IB', len(blob) + 1, ct) + blob
            b += bytes((-len(b)) % 4096); n = len(b) // 4096
            struct.pack_into('>I', header, 4 * k, (sector << 8) | n)
            struct.pack_into('>I', header, 4096 + 4 * k, ts)
            body += b; sector += n
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f: f.write(header); f.write(body)
        os.replace(tmp, path)


for dim, key in (('overworld', 'overworld'), ('the_nether', 'nether'), ('the_end', 'end')):
    if patches.get(key): process(dim, patches[key])
print(dict(stats))
