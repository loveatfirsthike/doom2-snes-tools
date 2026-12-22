"""Optimal packer for the engine's RL format (comp.a UnPackRL): same stream format as snes_music.pack_rl,
but the cheapest split into matches and literals instead of a greedy one. The music data gets smaller and
unpacks to exactly the same bytes, which leaves cartridge room for sounds."""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'heretic'))
import snes_music as sm  # noqa: E402

CLASSES = ((256, 2), (512, 3), (1024, 4), (4096, 5))       # offsets below N may copy this many bytes (last: 5-260)


def _matches(a):
    """Per offset class: longest match ending at each byte, and its offset."""
    n = len(a)
    idx = np.arange(n)
    out, best, off_ = [], np.zeros(n, np.int32), np.zeros(n, np.int32)
    lo = 1
    for hi, _ in CLASSES:
        for off in range(lo, min(hi, n)):
            eq = a[:n - off] == a[off:]
            if not eq.any():
                continue
            last = np.maximum.accumulate(np.where(eq, -1, idx[:n - off]))
            run = idx[:n - off] - last
            up = run > best[:n - off]
            best[:n - off][up] = run[up]
            off_[:n - off][up] = off
        lo = hi
        out.append((np.minimum(best, 260), off_.copy()))
    return out


def pack(data):
    n = len(data)
    a = np.frombuffer(data, np.uint8)
    m = _matches(a)
    ml = [x[0].tolist() for x in m]
    cost = np.full(n + 1, 1 << 40, np.int64)
    cost[0] = 0
    tok = [None] * (n + 1)
    lit = np.array([5 + 8 * k for k in range(1, 9)] + [11 + 8 * k for k in range(9, 265)])
    for d in range(1, n + 1):
        k = min(d, 264)
        c = cost[d - k:d][::-1] + lit[:k]
        j = int(c.argmin())
        b, t = int(c[j]), ('l', j + 1)
        for cl, (L, bits) in enumerate(((2, 10), (3, 12), (4, 13))):
            if ml[cl][d - 1] >= L and cost[d - L] + bits < b:
                b, t = int(cost[d - L]) + bits, ('m', L, cl)
        L = min(ml[3][d - 1], d)
        if L >= 5:
            c = cost[d - L:d - 4]
            j = int(c.argmin())
            if c[j] + 23 < b:
                b, t = int(c[j]) + 23, ('m', L - j, 3)
        cost[d], tok[d] = b, t
    bits = []

    def put(v, w):
        bits.extend((v >> i) & 1 for i in range(w - 1, -1, -1))
    d = n
    while d:
        t = tok[d]
        if t[0] == 'l':
            k = t[1]
            put(7, 3) if k >= 9 else put(0, 2)
            put(k - 9, 8) if k >= 9 else put(k - 1, 3)
            for i in range(d - 1, d - 1 - k, -1):
                put(data[i], 8)
        else:
            k, off = t[1], int(m[t[2]][1][d - 1])
            if t[2] == 0:
                put(1, 2), put(off, 8)
            elif t[2] < 3:
                put(3 + t[2], 3), put(off, 8 + t[2])
            else:
                put(6, 3), put(k - 5, 8), put(off, 12)
        d -= k
    words, k = [], min(15, len(bits))
    words.append((1 << k) | sum(b << i for i, b in enumerate(bits[:k])))
    for j in range(k, len(bits), 16):
        words.append(sum(b << i for i, b in enumerate(bits[j:j + 16])))
    out = b''.join(struct.pack('<H', w) for w in reversed(words))
    assert sm.unpack_rl(out, n) == data
    return out


def pack_all(chunks):
    """{raw bytes: packed} in parallel (one process per spare core)."""
    from concurrent.futures import ProcessPoolExecutor
    todo = sorted(set(chunks), key=len, reverse=True)
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as ex:
        return dict(zip(todo, ex.map(pack, todo, chunksize=1)))
