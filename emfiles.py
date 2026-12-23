"""Readers for the game's files (MessagePack and .emtv replays). Reads only, standard library only."""
import struct, re, array, datetime
FIX = re.compile(rb'[\x00-\x7f\xe0-\xff]*')

def load(b, p=0):
    """Decode one MessagePack value. Returns (value, next position)."""
    unpack = struct.unpack_from
    def arr(n, p):
        out = []
        while len(out) < n:
            left = n - len(out)
            if left > 8:                                   # fast path: runs of one-byte integers
                e = FIX.match(b, p, p + left).end()
                if e > p:
                    a = array.array('b'); a.frombytes(b[p:e]); out.extend(a); p = e
                    if len(out) >= n: break
            v, p = dec(p); out.append(v)
        return out, p
    def dic(n, p):
        o = {}
        for _ in range(n):
            k, p = dec(p); v, p = dec(p); o[str(k)] = v
        return o, p
    def dec(p):
        c = b[p]; p += 1
        if c < 0x80: return c, p
        if c >= 0xe0: return c - 256, p
        if c < 0x90: return dic(c & 15, p)
        if c < 0xa0: return arr(c & 15, p)
        if c < 0xc0: n = c & 31; return b[p:p+n].decode('utf8'), p + n
        if c == 0xc0: return None, p
        if c == 0xc2: return False, p
        if c == 0xc3: return True, p
        if c == 0xca: return unpack('>f', b, p)[0], p + 4
        if c == 0xcb: return unpack('>d', b, p)[0], p + 8
        if 0xcc <= c <= 0xcf: n = 1 << (c - 0xcc); return int.from_bytes(b[p:p+n], 'big'), p + n
        if 0xd0 <= c <= 0xd3: n = 1 << (c - 0xd0); return int.from_bytes(b[p:p+n], 'big', signed=True), p + n
        if 0xc4 <= c <= 0xc6: w = 1 << (c - 0xc4); n = int.from_bytes(b[p:p+w], 'big'); p += w; return bytes(b[p:p+n]), p + n
        if 0xc7 <= c <= 0xc9: w = 1 << (c - 0xc7); n = int.from_bytes(b[p:p+w], 'big'); p += w; return ('ext', b[p], bytes(b[p+1:p+1+n])), p + 1 + n
        if 0xd4 <= c <= 0xd8: n = 1 << (c - 0xd4); return ('ext', b[p], bytes(b[p+1:p+1+n])), p + 1 + n
        if 0xd9 <= c <= 0xdb: w = 1 << (c - 0xd9); n = int.from_bytes(b[p:p+w], 'big'); p += w; return b[p:p+n].decode('utf8'), p + n
        if c in (0xdc, 0xdd): w = 2 if c == 0xdc else 4; return arr(int.from_bytes(b[p:p+w], 'big'), p + w)
        if c in (0xde, 0xdf): w = 2 if c == 0xde else 4; return dic(int.from_bytes(b[p:p+w], 'big'), p + w)
        raise ValueError('bad byte %02x at %d' % (c, p - 1))
    return dec(p)

def read(path):
    b = open(path, 'rb').read(); v, p = load(b)
    if p != len(b): raise ValueError('file not fully read: ' + str(path))
    return v

def _lz4(s, n):
    o = bytearray(); i = 0; L = len(s)
    while i < L:
        t = s[i]; i += 1; l = t >> 4
        if l == 15:
            while True:
                x = s[i]; i += 1; l += x
                if x != 255: break
        o += s[i:i+l]; i += l
        if i >= L: break
        off = s[i] | s[i+1] << 8; i += 2; m = t & 15
        if m == 15:
            while True:
                x = s[i]; i += 1; m += x
                if x != 255: break
        m += 4; st = len(o) - off
        if off >= m: o += o[st:st+m]
        else: seg = bytes(o[st:]); o += (seg * (m // off + 1))[:m]
    if len(o) != n: raise ValueError('bad compressed block')
    return bytes(o)

def replay(path):
    """Returns (header, content) of an .emtv replay."""
    b = open(path, 'rb').read(); n = struct.unpack_from('<I', b, 8)[0]
    head = load(b[12:12+n])[0]; arr = load(b, 12 + n + 8)[0]
    raw = arr[0][2]; lens = []; q = 0
    while q < len(raw): v, q = load(raw, q); lens.append(v)
    return head, load(b''.join(_lz4(x, k) for x, k in zip(arr[1:], lens)))[0]

def date(x):
    """The game's dates: ext seconds since 1970, or .NET ticks. None if empty."""
    try:
        if isinstance(x, (tuple, list)):
            s = x[2]
            if len(s) == 4: t = int.from_bytes(s, 'big')
            elif len(s) == 8: t = int.from_bytes(s, 'big') & (2**34 - 1)
            else: return None
        elif isinstance(x, int): t = x / 1e7 - 62135596800
        else: return None
        return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M')
    except (ValueError, OverflowError, OSError): return None
