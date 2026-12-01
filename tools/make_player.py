#!/usr/bin/env python3
"""Gives a Java account the converted console player (inventory, XP, position) on a server.

Dedicated servers ignore the singleplayer Player in level.dat, so this writes it to
players/data/<uuid>.dat in the old format; the server upgrades it when that player joins.

usage: make_player.py <converted 1.11 world> <upgraded world> <account uuid>
"""
import sys, os, gzip, uuid
sys.path.insert(0, os.path.dirname(__file__))
import nbt

old, new, acct = sys.argv[1], sys.argv[2], str(uuid.UUID(sys.argv[3]))
_, t, _ = nbt.read(gzip.decompress(open(os.path.join(old, 'level.dat'), 'rb').read()))
p = dict(t[1]['Data'][1]['Player'][1])
u = uuid.UUID(acct).int
s64 = lambda x: x - (1 << 64) if x >= 1 << 63 else x
p['UUIDMost'] = (nbt.LONG, s64(u >> 64)); p['UUIDLeast'] = (nbt.LONG, s64(u & ((1 << 64) - 1)))
p['DataVersion'] = (nbt.INT, 922)
os.makedirs(os.path.join(new, 'players', 'data'), exist_ok=True)
out = os.path.join(new, 'players', 'data', acct + '.dat')
open(out, 'wb').write(gzip.compress(nbt.write((nbt.COMPOUND, p))))
print('wrote', out)
