"""Minimal big-endian NBT reader/writer. Tags are (type, value) tuples so they round-trip exactly."""
import struct, io

END, BYTE, SHORT, INT, LONG, FLOAT, DOUBLE, BYTE_ARRAY, STRING, LIST, COMPOUND, INT_ARRAY, LONG_ARRAY = range(13)


class Reader:
    def __init__(self, data, pos=0):
        self.d = data; self.p = pos

    def take(self, n):
        v = self.d[self.p:self.p + n]; self.p += n
        if len(v) < n: raise EOFError
        return v

    def u(self, fmt):
        n = struct.calcsize(fmt); return struct.unpack('>' + fmt, self.take(n))[0]

    def string(self):
        n = self.u('H'); return self.take(n).decode('utf-8', errors='surrogateescape')

    def payload(self, t):
        if t == BYTE: return self.u('b')
        if t == SHORT: return self.u('h')
        if t == INT: return self.u('i')
        if t == LONG: return self.u('q')
        if t == FLOAT: return self.u('f')
        if t == DOUBLE: return self.u('d')
        if t == BYTE_ARRAY: n = self.u('i'); return bytearray(self.take(n))
        if t == STRING: return self.string()
        if t == LIST:
            et = self.u('B'); n = self.u('i')
            return (et, [self.payload(et) for _ in range(n)])
        if t == COMPOUND:
            out = {}
            while True:
                tt = self.u('B')
                if tt == END: return out
                name = self.string()
                out[name] = (tt, self.payload(tt))
        if t == INT_ARRAY: n = self.u('i'); return list(struct.unpack('>%di' % n, self.take(4 * n)))
        if t == LONG_ARRAY: n = self.u('i'); return list(struct.unpack('>%dq' % n, self.take(8 * n)))
        raise ValueError('bad tag %d' % t)

    def root(self):
        t = self.u('B')
        if t == END: return None, None
        name = self.string()
        return name, (t, self.payload(t))


def read(data, pos=0):
    r = Reader(data, pos)
    name, tag = r.root()
    return name, tag, r.p


class Writer:
    def __init__(self):
        self.b = io.BytesIO()

    def w(self, fmt, v): self.b.write(struct.pack('>' + fmt, v))

    def string(self, s):
        e = s.encode('utf-8', errors='surrogateescape'); self.w('H', len(e)); self.b.write(e)

    def payload(self, t, v):
        if t == BYTE: self.w('b', v)
        elif t == SHORT: self.w('h', v)
        elif t == INT: self.w('i', v)
        elif t == LONG: self.w('q', v)
        elif t == FLOAT: self.w('f', v)
        elif t == DOUBLE: self.w('d', v)
        elif t == BYTE_ARRAY: self.w('i', len(v)); self.b.write(bytes(v))
        elif t == STRING: self.string(v)
        elif t == LIST:
            et, items = v
            if not items and et == END: et = END
            self.w('B', et); self.w('i', len(items))
            for it in items: self.payload(et, it)
        elif t == COMPOUND:
            for name, (tt, vv) in v.items():
                self.w('B', tt); self.string(name); self.payload(tt, vv)
            self.w('B', END)
        elif t == INT_ARRAY: self.w('i', len(v)); self.b.write(struct.pack('>%di' % len(v), *v))
        elif t == LONG_ARRAY: self.w('i', len(v)); self.b.write(struct.pack('>%dq' % len(v), *v))
        else: raise ValueError(t)


def write(tag, name=''):
    w = Writer(); t, v = tag
    w.w('B', t); w.string(name); w.payload(t, v)
    return w.b.getvalue()


def pretty(tag, indent=0, maxlist=6):
    t, v = tag; pad = '  ' * indent
    names = ['End', 'B', 'S', 'I', 'L', 'F', 'D', 'BA', 'Str', 'List', 'C', 'IA', 'LA']
    if t == COMPOUND:
        lines = []
        for k, (tt, vv) in v.items():
            if tt in (COMPOUND, LIST): lines.append(f'{pad}{k} ({names[tt]}):'); lines.append(pretty((tt, vv), indent + 1, maxlist))
            else: lines.append(f'{pad}{k} ({names[tt]}): {short(tt, vv)}')
        return '\n'.join(l for l in lines if l)
    if t == LIST:
        et, items = v; lines = [f'{pad}[{len(items)} x {names[et]}]']
        for it in items[:maxlist]:
            if et in (COMPOUND, LIST): lines.append(f'{pad}-'); lines.append(pretty((et, it), indent + 1, maxlist))
            else: lines.append(f'{pad}- {short(et, it)}')
        return '\n'.join(lines)
    return pad + short(t, v)


def short(t, v):
    if t in (BYTE_ARRAY, INT_ARRAY, LONG_ARRAY): return f'<{len(v)} entries>'
    return repr(v)
