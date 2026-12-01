#!/usr/bin/env python3
"""Step 1: unpacked Minecraft PS Vita (Legacy Console) world -> Java Edition world in the
1.11/1.12 chunk format (DataVersion 922), ready for the vanilla server's --forceUpgrade.

Blocks that 1.12 can't express (aquatic update, stripped logs, wood trapdoors...) are written as a
placeholder and listed in patches.json, which apply_patches.py applies after the upgrade.

usage: to_java.py <unpacked dir> <output world dir> [--tables DIR] [--name "World name"] [--player NAME]
  --tables  folder with mc112_items.json / mc112_blocks.json (tools/fetch_tables.sh downloads them)
  --player  console player whose inventory/position goes into level.dat (default: the first named P_*_<name>.dat)
"""
import sys, os, glob, json, struct, zlib, uuid, collections, time
sys.path.insert(0, os.path.dirname(__file__))
import nbt
from lce import region_chunks, parse_any

C, L, S, I, B, LG, ST, BA, IA, F, D = (nbt.COMPOUND, nbt.LIST, nbt.SHORT, nbt.INT, nbt.BYTE, nbt.LONG,
                                       nbt.STRING, nbt.BYTE_ARRAY, nbt.INT_ARRAY, nbt.FLOAT, nbt.DOUBLE)
DATA_VERSION = 922

import argparse
ap = argparse.ArgumentParser()
ap.add_argument('src'); ap.add_argument('out')
ap.add_argument('--tables', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tables'))
ap.add_argument('--name', default='Converted Vita World')
ap.add_argument('--player')
ap.add_argument('--no-border', action='store_true', help="don't put a world border at the console world's edge")
args = ap.parse_args()
src, out, ref = args.src, args.out, args.tables
ITEMS = {x['id']: 'minecraft:' + x['name'] for x in json.load(open(os.path.join(ref, 'mc112_items.json')))}
BLOCKNAMES = {x['id']: 'minecraft:' + x['name'] for x in json.load(open(os.path.join(ref, 'mc112_blocks.json')))}
ITEMS.update({k: v for k, v in BLOCKNAMES.items() if k not in ITEMS})

WOODS = ['oak', 'spruce', 'birch', 'jungle', 'acacia', 'dark_oak']
CORALS = ['tube', 'brain', 'bubble', 'fire', 'horn']

# ---------- console-only blocks ----------
# returns (placeholder (id, data) for the 1.12 chunk, patch or None)
# patch: {"set": "minecraft:x[props]"} or {"rename": "minecraft:x"} (keep the upgraded block's properties)
def console_block(base, data, wl, above):
    water = (9, 0)
    if base == 258:   # kelp (the wiki calls 258 coral block, but in saves it's stacked, aged, underwater kelp)
        top = above != 258
        return water, {'set': f'minecraft:kelp[age={min(data, 25)}]' if top else 'minecraft:kelp_plant'}
    if base == 270:
        st = {0: 'minecraft:seagrass', 1: 'minecraft:tall_seagrass[half=upper]', 2: 'minecraft:tall_seagrass[half=lower]'}.get(data, 'minecraft:seagrass')
        return water, {'set': st}
    if base == 271:
        return water, {'set': f'minecraft:sea_pickle[pickles={(data & 3) + 1},waterlogged={"false" if data & 4 else "true"}]'}
    if base == 272:
        return water, {'set': f'minecraft:bubble_column[drag={"true" if data & 1 else "false"}]'}
    if base == 263:
        t = CORALS[data % 5] if (data & 7) < 5 else 'tube'
        return (water if wl else (0, 0)), {'set': f'minecraft:{"dead_" if data & 8 else ""}{t}_coral[waterlogged={"true" if wl else "false"}]'}
    if base in (264, 265):
        t = CORALS[(data & 7) % 5]
        dead = base == 265
        return (water if wl else (0, 0)), {'set': f'minecraft:{"dead_" if dead else ""}{t}_coral_fan[waterlogged={"true" if wl else "false"}]'}
    if base in (266, 267, 268):
        t = CORALS[((base - 266) * 2 + (data >> 3)) % 5]
        facing = ['south', 'north', 'east', 'west'][data & 3]  # best guess
        return (water if wl else (0, 0)), {'set': f'minecraft:{t}_coral_wall_fan[facing={facing},waterlogged={"true" if wl else "false"}]'}
    if base == 269: return (0, 0), {'set': 'minecraft:dried_kelp_block'}
    if base == 273: return (0, 0), {'set': 'minecraft:blue_ice'}
    if base == 256: return (0, 0), {'set': 'minecraft:conduit[waterlogged=' + ('true' if wl else 'false') + ']'}
    if base == 279: return (0, 0), {'set': f'minecraft:turtle_egg[eggs={(data & 3) + 1},hatch={(data >> 2) & 3}]'}
    if 274 <= base <= 278:  # spruce, birch, jungle, acacia, dark_oak trapdoor; same data as oak trapdoor (96)
        return (96, data), {'rename': f'minecraft:{WOODS[base - 273]}_trapdoor'}
    if 291 <= base <= 293:  # prismarine stairs; same data as oak stairs (53)
        return (53, data), {'rename': ['minecraft:prismarine_stairs', 'minecraft:prismarine_brick_stairs', 'minecraft:dark_prismarine_stairs'][base - 291]}
    if 295 <= base <= 300:  # stripped spruce, birch, jungle, acacia, dark_oak, oak log; axis in bits 2-3 like log (17)
        w = (WOODS[1:] + ['oak'])[base - 295]
        return (17, data & 0xC), {'rename': f'minecraft:stripped_{w}_log'}
    if 301 <= base <= 305:
        w = ['acacia', 'birch', 'dark_oak', 'jungle', 'spruce'][base - 301]
        return (72, data), {'rename': f'minecraft:{w}_pressure_plate'}
    if 306 <= base <= 310:
        w = ['acacia', 'birch', 'dark_oak', 'jungle', 'spruce'][base - 306]
        return (143, data), {'rename': f'minecraft:{w}_button'}
    if base == 311:
        return (0, 0), {'set': 'minecraft:' + ['prismarine', 'prismarine_brick', 'dark_prismarine'][min(data & 7, 2)] + '_slab[type=double]'}
    if base == 312:
        kind = ['prismarine', 'prismarine_brick', 'dark_prismarine'][min(data & 7, 2)]
        return (0, 0), {'set': f'minecraft:{kind}_slab[type={"top" if data & 8 else "bottom"},waterlogged={"true" if wl else "false"}]'}
    if 313 <= base <= 318:
        w = (WOODS[1:] + ['oak'])[base - 313]
        return (17, data & 0xC), {'rename': f'minecraft:{w}_wood'}
    return None, None


# ---------- NBT fixes (console -> Java 1.11) ----------
OLD_IDS = {'Pig': 'pig', 'Cow': 'cow', 'Item': 'item', 'Wolf': 'wolf', 'Sheep': 'sheep', 'Chicken': 'chicken',
           'Chest': 'chest', 'MobSpawner': 'mob_spawner', 'minecraft:fish': 'cod'}

def fix_id(s):
    if s in OLD_IDS: return 'minecraft:' + OLD_IDS[s]
    return s

def uuid_from(s):
    h = s[3:] if s.startswith('ent') else ''
    try: u = uuid.UUID(h)
    except Exception: u = uuid.uuid5(uuid.NAMESPACE_OID, 'lce:' + s)
    v = u.int
    most = (v >> 64) & ((1 << 64) - 1); least = v & ((1 << 64) - 1)
    if most >= 1 << 63: most -= 1 << 64
    if least >= 1 << 63: least -= 1 << 64
    return most, least

stats = collections.Counter()

def fix(tag):
    """recursively fix a compound (entity, tile entity, item, player)."""
    t, v = tag
    if t == L:
        et, items = v
        return (L, (et, [fix((et, it))[1] for it in items]))
    if t != C: return tag
    out = {}
    for k, (tt, vv) in v.items():
        out[k] = fix((tt, vv)) if tt in (C, L) else (tt, vv)
    # items: numeric id -> name
    if 'Count' in out and 'id' in out and out['id'][0] != ST:
        out['id'] = (ST, ITEMS.get(out['id'][1], 'minecraft:stone')); stats['numeric item ids'] += 1
    if 'id' in out and out['id'][0] == ST:
        out['id'] = (ST, fix_id(out['id'][1]))
    # string UUIDs -> UUIDMost/Least
    if 'UUID' in out and out['UUID'][0] == ST:
        m, l = uuid_from(out.pop('UUID')[1]); out['UUIDMost'] = (LG, m); out['UUIDLeast'] = (LG, l)
    # console attributes use numeric IDs; the game recreates defaults
    if 'Attributes' in out and out['Attributes'][1][1] and 'ID' in out['Attributes'][1][1][0]:
        del out['Attributes']
    # signs: plain text -> JSON text
    if out.get('id', (0, ''))[1] == 'minecraft:sign':
        for n in ('Text1', 'Text2', 'Text3', 'Text4'):
            if n in out: out[n] = (ST, json.dumps({'text': out[n][1]}))
    # flower pot: numeric item -> name
    if out.get('id', (0, ''))[1] == 'minecraft:flower_pot' and 'Item' in out and out['Item'][0] == I:
        out['Item'] = (ST, ITEMS.get(out['Item'][1], 'minecraft:air'))
    for k in ('CSnamedByRestricted', 'CScreatedOnHost', 'CSownerUUID', 'CreatedByRestrictedPlayer', 'Censored',
              'Verified', 'CreatedByHost', 'uuid', 'bonus'):
        out.pop(k, None)
    return (C, out)


# ---------- region writing ----------
class RegionSet:
    def __init__(self, folder):
        self.folder = folder; self.regions = collections.defaultdict(dict)

    def add(self, cx, cz, tag):
        data = zlib.compress(nbt.write(tag), 6)
        self.regions[(cx >> 5, cz >> 5)][(cx & 31, cz & 31)] = data

    def save(self):
        os.makedirs(self.folder, exist_ok=True)
        for (rx, rz), chunks in self.regions.items():
            header = bytearray(8192); body = bytearray(); sector = 2
            now = int(time.time())
            for (x, z), data in chunks.items():
                blob = struct.pack('>IB', len(data) + 1, 2) + data
                blob += bytes((-len(blob)) % 4096)
                n = len(blob) // 4096
                i = x + z * 32
                struct.pack_into('>I', header, 4 * i, (sector << 8) | n)
                struct.pack_into('>I', header, 4096 + 4 * i, now)
                body += blob; sector += n
            with open(os.path.join(self.folder, f'r.{rx}.{rz}.mca'), 'wb') as f:
                f.write(header); f.write(body)


def nibbles(vals):
    b = bytearray(2048)
    for i, v in enumerate(vals):
        if v: b[i >> 1] |= (v & 15) << ((i & 1) * 4)
    return b


def convert_chunk(c, patches):
    cx, cz = c['x'], c['z']
    sections = []
    for s, (blocks, liquid) in sorted(c['sections'].items()):
        ids = bytearray(4096); data = [0] * 4096; add = [0] * 4096; any_add = False
        for i, (bid, dv) in enumerate(blocks):
            base = bid & 0x1FF; wl = bool(bid & 0x800)
            if liquid is not None and liquid[i] and liquid[i][0] in (8, 9) and base not in (8, 9):
                wl = True
            if base > 255:
                above = blocks[i + 256][0] & 0x1FF if i + 256 < 4096 else 0
                ph, patch = console_block(base, dv, wl, above)
                x, y, z = i & 15, s * 16 + (i >> 8), (i >> 4) & 15
                if ph is None:
                    stats[f'unknown console block {base}'] += 1; ph = (9, 0) if wl else (0, 0)
                else:
                    stats[f'console block {base}'] += 1
                    patches.append([cx * 16 + x, y, cz * 16 + z, patch, wl])
                bid_, dv = ph
            else:
                bid_ = base
                if wl and base not in (0, 8, 9):
                    x, y, z = i & 15, s * 16 + (i >> 8), (i >> 4) & 15
                    patches.append([cx * 16 + x, y, cz * 16 + z, None, True]); stats['waterlogged'] += 1
            ids[i] = bid_ & 0xFF; data[i] = dv & 15
        sections.append({'Y': (B, s), 'Blocks': (BA, ids), 'Data': (BA, nibbles(data)),
                         'BlockLight': (BA, bytearray(2048)), 'SkyLight': (BA, bytearray(b'\xff' * 2048))})
    name, tag, _ = nbt.read(c['nbt'])
    extra = fix(tag)[1] if tag else {}
    hm = [c['heightmap'][i] for i in range(256)]
    level = {
        'xPos': (I, cx), 'zPos': (I, cz), 'LastUpdate': (LG, c['last']), 'InhabitedTime': (LG, c['inhabited']),
        'TerrainPopulated': (B, 1), 'LightPopulated': (B, 0), 'V': (B, 1),
        'Biomes': (BA, bytearray(c['biomes'])), 'HeightMap': (IA, hm),
        'Sections': (L, (C, sections)),
        'Entities': extra.get('Entities', (L, (C, []))),
        'TileEntities': extra.get('TileEntities', (L, (C, []))),
    }
    return (C, {'DataVersion': (I, DATA_VERSION), 'Level': (C, level)})


def main():
    os.makedirs(out, exist_ok=True)
    patches = {'overworld': [], 'nether': [], 'end': []}
    dims = {'overworld': ('', 'region'), 'nether': ('DIM-1', 'DIM-1/region'), 'end': ('DIM1/', 'DIM1/region')}
    for dim, (prefix, folder) in dims.items():
        rs = RegionSet(os.path.join(out, folder)); n = 0
        files = sorted(glob.glob(os.path.join(src, prefix + 'r.*.mcr')))
        for f in files:
            raw = open(f, 'rb').read()
            if not raw: continue
            for k, d in region_chunks(raw):
                try:
                    c = parse_any(d)
                except Exception as e:
                    stats[f'unreadable chunk ({dim})'] += 1; continue
                rs.add(c['x'], c['z'], convert_chunk(c, patches[dim])); n += 1
        rs.save(); print(f'{dim}: {n} chunks')
    json.dump(patches, open(os.path.join(out, 'patches.json'), 'w'))

    # level.dat (+ the player, singleplayer style)
    _, lvl, _ = nbt.read(open(os.path.join(src, 'level.dat'), 'rb').read())
    data = dict(lvl[1]['Data'][1])
    files = sorted(glob.glob(os.path.join(src, 'P_*.dat')))
    named = [f for f in files if not f.endswith('_.dat')]
    if args.player: named = [f for f in files if f.endswith(f'_{args.player}.dat')]
    if not (named or files): raise SystemExit('no player files found')
    pfile = (named or files)[0]
    print('player:', os.path.basename(pfile))
    _, player, _ = nbt.read(open(pfile, 'rb').read())
    player = fix(player)
    player[1].pop('GamePrivileges', None)
    keep = {k: data[k] for k in ('RandomSeed', 'SpawnX', 'SpawnY', 'SpawnZ', 'Time', 'DayTime', 'GameType', 'Difficulty',
                                 'DifficultyLocked', 'hardcore', 'raining', 'rainTime', 'thundering', 'thunderTime',
                                 'clearWeatherTime', 'MapFeatures', 'allowCommands', 'initialized') if k in data}
    keep.update({
        'DataVersion': (I, DATA_VERSION), 'version': (I, 19133), 'LevelName': (ST, args.name),
        'generatorName': (ST, 'default'), 'generatorVersion': (I, 1), 'LastPlayed': (LG, int(time.time() * 1000)),
        'Player': player,
        'Version': (C, {'Id': (I, DATA_VERSION), 'Name': (ST, '1.11.2'), 'Snapshot': (B, 0)}),
    })
    if not args.no_border:
        # keep the console world's edge as a world border (remove in game with /worldborder set 59999968)
        size = data.get('XZSize', (I, 54))[1] * 16.0
        keep.update({'BorderCenterX': (D, 0.0), 'BorderCenterZ': (D, 0.0), 'BorderSize': (D, size),
                     'BorderWarningBlocks': (D, 5.0), 'BorderDamagePerBlock': (D, 0.2), 'BorderSafeZone': (D, 5.0)})
    with open(os.path.join(out, 'level.dat'), 'wb') as f:
        import gzip
        f.write(gzip.compress(nbt.write((C, {'Data': (C, keep)}))))
    for k, v in sorted(stats.items()): print(f'  {k}: {v}')
    print('patches:', {k: len(v) for k, v in patches.items()})


main()
