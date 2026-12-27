/* amirun: runs AmigaDOS command-line programs (hunk executables) on the host, no Amiga system files needed.

   amirun [-a NAME=hostpath]... [-t] program [arguments...]

   A 68000/68020 integer core and the few exec/dos/math library calls the DOOM-FX build tools use. Unknown calls
   and instructions stop the program with a message and exit code 250, they are never ignored.
   Written for the Doom II SNES tools. License: GNU GPL v3. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>
#include <math.h>
#include <time.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#include <direct.h>
#define MKDIR(p) _mkdir(p)
#else
#include <unistd.h>
#include <dirent.h>
#define MKDIR(p) mkdir(p, 0777)
#endif

typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef int8_t s8; typedef int16_t s16; typedef int32_t s32; typedef int64_t s64;

#define MEMSZ   (256u << 20)
#define LIBAREA 0x00F00000u             /* library bases live here; a jump into it is a library call */
#define LIBSTEP 0x00004000u
#define LIBOFS  0x00003000u
#define EXITPC  0x00EFFF00u             /* the program returns to this address when it ends */
#define BACKPC  0x00EFFF10u             /* ... and a hook (RawDoFmt's PutChProc) to this one */
#define HEAP    0x01000000u
#define STACKSZ 0x00200000u

static u8 *M;
static u32 R[16], PC, OPC;
#define D R
#define A (R + 8)
static int fX, fN, fZ, fV, fC, trace;
static u64 steps;

static void die(const char *f, ...)
{
    va_list v; va_start(v, f);
    fflush(stdout);
    fprintf(stderr, "\namirun: "); vfprintf(stderr, f, v); va_end(v);
    fprintf(stderr, " (at $%08X)\n", OPC);
    exit(250);
}
static u8 *mem(u32 a, u32 n) { if (a < 4 || a > MEMSZ - n) die("bad address $%08X", a); return M + a; }
static u32 r8(u32 a) { return *mem(a, 1); }
static u32 r16(u32 a) { u8 *p = mem(a, 2); return p[0] << 8 | p[1]; }
static u32 r32(u32 a) { u8 *p = mem(a, 4); return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static void w8(u32 a, u32 v) { *mem(a, 1) = v; }
static void w16(u32 a, u32 v) { u8 *p = mem(a, 2); p[0] = v >> 8; p[1] = v; }
static void w32(u32 a, u32 v) { u8 *p = mem(a, 4); p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static u32 rd(u32 a, int s) { return s == 4 ? r32(a) : s == 2 ? r16(a) : r8(a); }
static void wr(u32 a, u32 v, int s) { if (s == 4) w32(a, v); else if (s == 2) w16(a, v); else w8(a, v); }
static u32 f16(void) { u32 v = r16(PC); PC += 2; return v; }
static u32 f32(void) { u32 v = r32(PC); PC += 4; return v; }

static u32 msk(int s) { return s == 4 ? 0xFFFFFFFFu : s == 2 ? 0xFFFF : 0xFF; }
static u32 top(int s) { return s == 4 ? 0x80000000u : s == 2 ? 0x8000 : 0x80; }
static u32 ext(u32 v, int s) { return s == 4 ? v : s == 2 ? (u32)(s32)(s16)v : (u32)(s32)(s8)v; }

/* ---- effective addresses ---- */
typedef struct { int k; u32 a; } EA;    /* k: 0 Dn, 1 An, 2 memory, 3 immediate */

static u32 indexed(u32 base)
{
    u32 x = f16(), xn = R[x >> 12];
    if (!(x & 0x800)) xn = (u32)(s32)(s16)xn;
    xn <<= x >> 9 & 3;
    if (!(x & 0x100)) return base + xn + (u32)(s32)(s8)x;
    if (x & 0x80) base = 0;
    if (x & 0x40) xn = 0;
    u32 bd = (x >> 4 & 3) == 2 ? (u32)(s32)(s16)f16() : (x >> 4 & 3) == 3 ? f32() : 0;
    int i = x & 7;
    if (!i) return base + bd + xn;
    u32 od = (i & 3) == 2 ? (u32)(s32)(s16)f16() : (i & 3) == 3 ? f32() : 0;
    return i & 4 ? r32(base + bd) + xn + od : r32(base + bd + xn) + od;
}
static EA ea(int m, int r, int s)
{
    EA e = {2, 0}; u32 p; int st = s == 1 && r == 7 ? 2 : s;
    switch (m) {
    case 0: e.k = 0; e.a = r; break;
    case 1: e.k = 1; e.a = r; break;
    case 2: e.a = A[r]; break;
    case 3: e.a = A[r]; A[r] += st; break;
    case 4: A[r] -= st; e.a = A[r]; break;
    case 5: p = A[r]; e.a = p + (u32)(s32)(s16)f16(); break;
    case 6: e.a = indexed(A[r]); break;
    default:
        switch (r) {
        case 0: e.a = (u32)(s32)(s16)f16(); break;
        case 1: e.a = f32(); break;
        case 2: p = PC; e.a = p + (u32)(s32)(s16)f16(); break;
        case 3: e.a = indexed(PC); break;
        case 4: e.k = 3; e.a = s == 4 ? f32() : s == 2 ? f16() : f16() & 0xFF; break;
        default: die("addressing mode %d,%d", m, r);
        }
    }
    return e;
}
static u32 get(EA e, int s) { return e.k == 2 ? rd(e.a, s) : e.k == 3 ? e.a : R[e.k * 8 + e.a] & msk(s); }
static void put(EA e, u32 v, int s)
{
    if (e.k == 2) wr(e.a, v, s);
    else if (e.k == 0) D[e.a] = (D[e.a] & ~msk(s)) | (v & msk(s));
    else die("write to a register or constant that can't be written");
}

/* ---- arithmetic ---- */
static u32 logic(u32 v, int s) { v &= msk(s); fN = (v & top(s)) != 0; fZ = !v; fV = fC = 0; return v; }
static u32 add(u32 a, u32 b, int s, int x)
{
    u32 m = msk(s); a &= m; b &= m; u64 t = (u64)a + b + x; u32 r = (u32)t & m;
    fC = fX = t > m; fV = ((~(a ^ b) & (r ^ b)) & top(s)) != 0; fN = (r & top(s)) != 0; fZ = !r;
    return r;
}
static u32 sub(u32 a, u32 b, int s, int x)              /* b - a - x */
{
    u32 m = msk(s); a &= m; b &= m; u32 r = (b - a - x) & m;
    fC = fX = (u64)a + x > b; fV = (((a ^ b) & (r ^ b)) & top(s)) != 0; fN = (r & top(s)) != 0; fZ = !r;
    return r;
}
static void cmp(u32 a, u32 b, int s) { int x = fX; sub(a, b, s, 0); fX = x; }
static int cond(int c)
{
    int r;
    switch (c >> 1) {
    case 0: r = 1; break;
    case 1: r = !fC && !fZ; break;
    case 2: r = !fC; break;
    case 3: r = !fZ; break;
    case 4: r = !fV; break;
    case 5: r = !fN; break;
    case 6: r = fN == fV; break;
    default: r = fN == fV && !fZ;
    }
    return r ^ (c & 1);
}
static u32 getccr(void) { return fX << 4 | fN << 3 | fZ << 2 | fV << 1 | fC; }
static void setccr(u32 v) { fX = v >> 4 & 1; fN = v >> 3 & 1; fZ = v >> 2 & 1; fV = v >> 1 & 1; fC = v & 1; }
static void push(u32 v) { A[7] -= 4; w32(A[7], v); }
static u32 pop(void) { u32 v = r32(A[7]); A[7] += 4; return v; }

static u32 shift(int kind, int left, u32 v, int n, int s)       /* 0 arithmetic, 1 logical, 2 with X, 3 rotate */
{
    int bits = s * 8, i, sign; u32 m = msk(s), t = top(s);
    v &= m; fV = 0; fC = kind == 2 ? fX : 0;
    for (i = 0; i < n; i++) {
        if (left) {
            int o = (v & t) != 0;
            u32 w = v << 1 & m;
            if (kind == 2) { w |= fX; fX = o; } else if (kind == 3) w |= o; else fX = o;
            if (kind == 0 && ((w ^ v) & t)) fV = 1;
            v = w; fC = o;
        } else {
            int o = v & 1; sign = (v & t) != 0;
            u32 w = v >> 1;
            if (kind == 0) { if (sign) w |= t; fX = o; }
            else if (kind == 2) { if (fX) w |= t; fX = o; }
            else if (kind == 3) { if (o) w |= t; }
            else fX = o;
            v = w; fC = o;
        }
    }
    (void)bits;
    fN = (v & t) != 0; fZ = !v;
    return v;
}
static void bitfield(u32 op)
{
    u32 x = f16(), kind = op >> 8 & 7, dn = x >> 12 & 7;
    s32 o = x & 0x800 ? (s32)D[x >> 6 & 7] : (s32)(x >> 6 & 31);
    int w = (((x & 0x20 ? D[x & 7] : x) - 1) & 31) + 1, i;
    u32 v = 0, n; int reg = (op >> 3 & 7) == 0; EA e = {0, 0}; u32 base = 0;
    if (!reg) { e = ea(op >> 3 & 7, op & 7, 1); base = e.a + (u32)(o >> 3); o &= 7; }
    #define BIT(i) (reg ? D[op & 7] >> (31 - ((o + (i)) & 31)) & 1 : r8(base + (u32)((o + (i)) >> 3)) >> (7 - ((o + (i)) & 7)) & 1)
    for (i = 0; i < w; i++) v = v << 1 | BIT(i);
    fN = v >> (w - 1) & 1; fZ = !v; fV = fC = 0;
    u32 full = w == 32 ? 0xFFFFFFFFu : (1u << w) - 1;
    switch (kind) {
    case 0: return;                                                     /* bftst */
    case 1: D[dn] = v; return;                                          /* bfextu */
    case 3: D[dn] = fN ? v | ~full : v; return;                         /* bfexts */
    case 5: for (i = 0; i < w && !(v >> (w - 1 - i) & 1); i++); 
            D[dn] = (x & 0x800 ? D[x >> 6 & 7] : (x >> 6 & 31)) + i; return;    /* bfffo */
    case 2: n = ~v; break;
    case 4: n = 0; break;
    case 6: n = full; break;
    default: n = D[dn] & full; fN = n >> (w - 1) & 1; fZ = !n;
    }
    for (i = 0; i < w; i++) {
        int b = n >> (w - 1 - i) & 1;
        if (reg) { int p = 31 - ((o + i) & 31); D[op & 7] = (D[op & 7] & ~(1u << p)) | (u32)b << p; }
        else { u32 a = base + (u32)((o + i) >> 3); int p = 7 - ((o + i) & 7); w8(a, (r8(a) & ~(1u << p)) | b << p); }
    }
}
static u32 abcd(u32 a, u32 b)
{
    int l = (a & 15) + (b & 15) + fX, t = (a & 0xF0) + (b & 0xF0) + (l > 9 ? l + 6 : l);
    fC = fX = t > 0x9F; if (fC) t += 0x60;
    if (t & 0xFF) fZ = 0;
    return t & 0xFF;
}
static u32 sbcd(u32 a, u32 b)                                           /* b - a */
{
    int l = (int)(b & 15) - (int)(a & 15) - fX, t = (int)(b & 0xF0) - (int)(a & 0xF0) + (l < 0 ? l - 6 : l);
    fC = fX = (int)b - (int)a - fX < 0; if (t < 0) t -= 0x60;
    if (t & 0xFF) fZ = 0;
    return t & 0xFF;
}

static void movem(u32 op)
{
    u32 list = f16(); int s = op & 0x40 ? 4 : 2, m = op >> 3 & 7, r = op & 7, i;
    if (!(op & 0x400)) {
        if (m == 4) {
            u32 a = A[r];
            for (i = 0; i < 16; i++) if (list >> i & 1) { a -= s; wr(a, R[15 - i], s); }
            A[r] = a;
        } else { u32 a = ea(m, r, s).a; for (i = 0; i < 16; i++) if (list >> i & 1) { wr(a, R[i], s); a += s; } }
    } else {
        u32 a = m == 3 ? A[r] : ea(m, r, s).a;
        for (i = 0; i < 16; i++) if (list >> i & 1) { R[i] = ext(rd(a, s), s); a += s; }
        if (m == 3) A[r] = a;
    }
}

static void libcall(u32 pc);

static void step(void)
{
    u32 op, v, w; int m, r, n, s; EA e;
    OPC = PC; op = f16();
    m = op >> 3 & 7; r = op & 7; n = op >> 9 & 7; s = 1 << (op >> 6 & 3);
    switch (op >> 12) {
    case 0:
        if (op & 0x100 && m == 1) {                                     /* movep */
            u32 a = A[r] + (u32)(s32)(s16)f16(); int l = op & 0x40 ? 4 : 2, i;
            if (op & 0x80) for (i = 0; i < l; i++) w8(a + 2 * i, D[n] >> 8 * (l - 1 - i));
            else { for (v = 0, i = 0; i < l; i++) v = v << 8 | r8(a + 2 * i); if (l == 4) D[n] = v; else D[n] = (D[n] & 0xFFFF0000u) | v; }
            return;
        }
        if (op & 0x100 || n == 4) {                                     /* btst bchg bclr bset */
            u32 b = op & 0x100 ? D[n] : f16(); s = m ? 1 : 4; b &= m ? 7 : 31;
            e = ea(m, r, s); v = get(e, s); fZ = !(v >> b & 1);
            switch (op >> 6 & 3) { case 0: return; case 1: v ^= 1u << b; break; case 2: v &= ~(1u << b); break; default: v |= 1u << b; }
            put(e, v, s); return;
        }
        if (s == 8 || n == 7) break;
        v = s == 4 ? f32() : s == 2 ? f16() : f16() & 0xFF;
        if ((op & 0x3F) == 0x3C) {                                      /* to CCR */
            w = getccr(); setccr(n == 0 ? w | v : n == 1 ? w & v : w ^ v); return;
        }
        e = ea(m, r, s); w = get(e, s);
        switch (n) {
        case 0: put(e, logic(w | v, s), s); return;
        case 1: put(e, logic(w & v, s), s); return;
        case 2: put(e, sub(v, w, s, 0), s); return;
        case 3: put(e, add(v, w, s, 0), s); return;
        case 5: put(e, logic(w ^ v, s), s); return;
        case 6: cmp(v, w, s); return;
        }
        break;
    case 1: case 2: case 3:
        s = op >> 12 == 1 ? 1 : op >> 12 == 3 ? 2 : 4;
        v = get(ea(m, r, s), s); m = op >> 6 & 7;
        if (m == 1) { A[n] = ext(v, s); return; }
        e = ea(m, n, s); put(e, v, s); logic(v, s); return;
    case 4:
        if ((op & 0x1C0) == 0x1C0) {
            if (!m) { D[r] = (u32)(s32)(s8)D[r]; logic(D[r], 4); return; }      /* extb.l */
            A[n] = ea(m, r, 4).a; return;                               /* lea */
        }
        if (op & 0x100) break;
        switch (op >> 8 & 15) {
        case 0: if (s == 8) { put(ea(m, r, 2), getccr(), 2); return; }
            e = ea(m, r, s); { int z = fZ; v = sub(get(e, s), 0, s, fX); fZ = fZ && z; } put(e, v, s); return;
        case 2: if (s == 8) { put(ea(m, r, 2), getccr(), 2); return; }
            e = ea(m, r, s); put(e, logic(0, s), s); return;
        case 4: if (s == 8) { setccr(get(ea(m, r, 2), 2)); return; }
            e = ea(m, r, s); put(e, sub(get(e, s), 0, s, 0), s); return;
        case 6: if (s == 8) break;
            e = ea(m, r, s); put(e, logic(~get(e, s), s), s); return;
        case 8:
            if (s == 1 && m == 1) { u32 d = f32(); push(A[r]); A[r] = A[7]; A[7] += d; return; }
            if (s == 1) { e = ea(m, r, 1); put(e, sbcd(get(e, 1), 0), 1); return; }
            if (s == 2 && !m) { D[r] = D[r] >> 16 | D[r] << 16; logic(D[r], 4); return; }
            if (s == 2) { v = ea(m, r, 4).a; push(v); return; }
            if (!m) { if (s == 4) { v = (u32)(s32)(s8)D[r]; D[r] = (D[r] & 0xFFFF0000u) | (v & 0xFFFF); logic(v, 2); }
                      else { D[r] = (u32)(s32)(s16)D[r]; logic(D[r], 4); } return; }
            movem(op); return;
        case 10: if (op == 0x4AFC) break;
            if (s == 8) { e = ea(m, r, 1); v = get(e, 1); logic(v, 1); put(e, v | 0x80, 1); return; }
            e = ea(m, r, s); logic(get(e, s), s); return;
        case 12:
            if (s >= 4) { movem(op); return; }
            { u32 x = f16(); int dl = x >> 12 & 7, dh = x & 7; v = get(ea(m, r, 4), 4);
              if (s == 1) {                                             /* mulu.l muls.l */
                u64 p = x & 0x800 ? (u64)((s64)(s32)v * (s32)D[dl]) : (u64)v * D[dl];
                if (x & 0x400) { D[dh] = p >> 32; D[dl] = (u32)p; fN = p >> 63; fZ = !p; fV = 0; }
                else { D[dl] = (u32)p; fN = (u32)p >> 31; fZ = !(u32)p;
                       fV = x & 0x800 ? (s64)p != (s32)(u32)p : (p >> 32) != 0; }
                fC = 0;
              } else {                                                  /* divu.l divs.l */
                if (!v) die("division by zero");
                fC = 0;
                if (x & 0x800) {
                    s64 a = x & 0x400 ? (s64)((u64)D[dh] << 32 | D[dl]) : (s32)D[dl], q = a / (s32)v, t = a % (s32)v;
                    if (q != (s32)q) { fV = 1; return; }
                    D[dh] = (u32)t; D[dl] = (u32)q;
                } else {
                    u64 a = x & 0x400 ? (u64)D[dh] << 32 | D[dl] : D[dl], q = a / v, t = a % v;
                    if (q >> 32) { fV = 1; return; }
                    D[dh] = (u32)t; D[dl] = (u32)q;
                }
                fV = 0; fN = D[dl] >> 31; fZ = !D[dl];
              }
              return; }
        case 14:
            if ((op & 0xC0) == 0x80) { v = ea(m, r, 4).a; push(PC); PC = v; return; }
            if ((op & 0xC0) == 0xC0) { PC = ea(m, r, 4).a; return; }
            if ((op & 0xFFF8) == 0x4E50) { v = (u32)(s32)(s16)f16(); push(A[r]); A[r] = A[7]; A[7] += v; return; }
            if ((op & 0xFFF8) == 0x4E58) { A[7] = A[r]; v = pop(); A[r] = v; return; }
            if (op == 0x4E71) return;
            if (op == 0x4E75) { PC = pop(); return; }
            if (op == 0x4E74) { v = (u32)(s32)(s16)f16(); PC = pop(); A[7] += v; return; }
            if (op == 0x4E77) { setccr(r16(A[7])); A[7] += 2; PC = pop(); return; }
        }
        break;
    case 5:
        if (s == 8) {
            if (m == 1) { v = PC; w = f16(); if (!cond(op >> 8 & 15)) { D[r] = (D[r] & 0xFFFF0000u) | ((D[r] - 1) & 0xFFFF);
                          if ((D[r] & 0xFFFF) != 0xFFFF) PC = v + (u32)(s32)(s16)w; } return; }
            if (m == 7 && r > 1) break;
            e = ea(m, r, 1); put(e, cond(op >> 8 & 15) ? 0xFF : 0, 1); return;
        }
        if (!n) n = 8;
        if (m == 1) { if (op & 0x100) A[r] -= n; else A[r] += n; return; }
        e = ea(m, r, s); v = get(e, s); put(e, op & 0x100 ? sub(n, v, s, 0) : add(n, v, s, 0), s); return;
    case 6:
        v = PC; w = (u32)(s32)(s8)op; if ((op & 0xFF) == 0) w = (u32)(s32)(s16)f16(); else if ((op & 0xFF) == 0xFF) w = f32();
        n = op >> 8 & 15;
        if (n == 1) { push(PC); PC = v + w; } else if (n == 0 || cond(n)) PC = v + w;
        return;
    case 7: if (op & 0x100) break; D[n] = (u32)(s32)(s8)op; logic(D[n], 4); return;
    case 8:
        if (s == 8) {                                                   /* divu.w divs.w */
            v = get(ea(m, r, 2), 2); if (!v) die("division by zero"); fC = 0;
            if (op & 0x100) { s64 a = (s32)D[n]; s64 q = a / (s16)v, t = a % (s16)v; if (q != (s16)q) { fV = 1; return; }
                              D[n] = (u32)(t & 0xFFFF) << 16 | (u32)(q & 0xFFFF); }
            else { u32 q = D[n] / v, t = D[n] % v; if (q >> 16) { fV = 1; return; } D[n] = t << 16 | q; }
            fV = 0; fN = D[n] >> 15 & 1; fZ = !(D[n] & 0xFFFF); return;
        }
        if (op & 0x100 && m < 2) {
            if (s != 1) break;                                          /* pack unpk */
            if (m) { u32 a = r8(ea(4, r, 1).a); e = ea(4, n, 1); put(e, sbcd(a, get(e, 1)), 1); }
            else D[n] = (D[n] & ~0xFFu) | sbcd(D[r] & 0xFF, D[n] & 0xFF);
            return;
        }
        e = ea(m, r, s); v = get(e, s);
        if (op & 0x100) put(e, logic(v | D[n], s), s); else { e.k = 0; e.a = n; put(e, logic(v | D[n], s), s); }
        return;
    case 9: case 13: {
        int isadd = op >> 12 == 13;
        if (s == 8) { s = op & 0x100 ? 4 : 2; v = ext(get(ea(m, r, s), s), s); if (isadd) A[n] += v; else A[n] -= v; return; }
        if (op & 0x100 && m < 2) {                                      /* addx subx */
            int z = fZ; EA d = {0, (u32)n}, q = {0, (u32)r};
            if (m) { q = ea(4, r, s); v = get(q, s); d = ea(4, n, s); } else v = get(q, s);
            w = get(d, s); w = isadd ? add(v, w, s, fX) : sub(v, w, s, fX); fZ = fZ && z; put(d, w, s); return;
        }
        e = ea(m, r, s); v = get(e, s);
        if (op & 0x100) w = D[n]; else { w = v; v = D[n]; e.k = 0; e.a = n; }
        put(e, isadd ? add(w, v, s, 0) : sub(w, v, s, 0), s); return; }
    case 11:
        if (s == 8) { s = op & 0x100 ? 4 : 2; v = ext(get(ea(m, r, s), s), s); cmp(v, A[n], 4); return; }
        if (op & 0x100) {
            if (m == 1) { v = get(ea(3, r, s), s); w = get(ea(3, n, s), s); cmp(v, w, s); return; }
            e = ea(m, r, s); put(e, logic(get(e, s) ^ D[n], s), s); return;
        }
        cmp(get(ea(m, r, s), s), D[n], s); return;
    case 12:
        if (s == 8) { v = get(ea(m, r, 2), 2);
            D[n] = op & 0x100 ? (u32)((s32)(s16)v * (s32)(s16)D[n]) : v * (D[n] & 0xFFFF); logic(D[n], 4); return; }
        if (op & 0x100 && m < 2) {
            if (s == 1) {
                if (m) { u32 a = r8(ea(4, r, 1).a); e = ea(4, n, 1); put(e, abcd(a, get(e, 1)), 1); }
                else D[n] = (D[n] & ~0xFFu) | abcd(D[r] & 0xFF, D[n] & 0xFF);
                return;
            }
            if (s == 2 && !m) { v = D[n]; D[n] = D[r]; D[r] = v; return; }
            if (s == 2) { v = A[n]; A[n] = A[r]; A[r] = v; return; }
            if (s == 4 && m == 1) { v = D[n]; D[n] = A[r]; A[r] = v; return; }
            break;
        }
        e = ea(m, r, s); v = get(e, s);
        if (op & 0x100) put(e, logic(v & D[n], s), s); else { e.k = 0; e.a = n; put(e, logic(v & D[n], s), s); }
        return;
    case 14:
        if (s == 8) {
            if (op & 0x800) { bitfield(op); return; }
            e = ea(m, r, 2); put(e, shift(n, op >> 8 & 1, get(e, 2), 1, 2), 2); return;
        }
        n = op & 0x20 ? (int)(D[n] & 63) : n ? n : 8;
        e.k = 0; e.a = r; put(e, shift(m & 3, op >> 8 & 1, D[r], n, s), s); return;
    }
    PC = OPC; die("instruction $%04X is not supported", op);
}

static u32 run_until(u32 stop)
{
    for (;;) {
        if (PC == stop) return D[0];
        if (PC >= LIBAREA && PC < LIBAREA + 32 * LIBSTEP) { OPC = r32(A[7]); libcall(PC); PC = pop(); continue; }
        if (PC == EXITPC) return D[0];
        step(); steps++;
    }
}

/* ---- memory ---- */
static u32 brk_ = HEAP;
#define NFREE 256
static struct { u32 a, n; } fre[NFREE];
static u32 allocmem(u32 n)
{
    int i; u32 a;
    n = (n + 15) & ~15u; if (!n) n = 16;
    for (i = 0; i < NFREE; i++) if (fre[i].n >= n) { a = fre[i].a; fre[i].a += n; fre[i].n -= n; memset(M + a, 0, n); return a; }
    if (n > MEMSZ - brk_ - 4096) return 0;
    a = brk_; brk_ += n; return a;
}
static void freemem(u32 a, u32 n)
{
    int i, b = 0; if (!a) return; n = (n + 15) & ~15u;
    for (i = 0; i < NFREE; i++) if (fre[i].n && fre[i].a + fre[i].n == a) { fre[i].n += n; return; }
    for (i = 0; i < NFREE; i++) if (fre[i].n < fre[b].n) b = i;
    if (fre[b].n < n) { fre[b].a = a; fre[b].n = n; }
}

/* ---- files ---- */
#define NFILE 256
static struct { FILE *f; int kind; char *path; int last; } files[NFILE];       /* kind 1 file, 2 console, 3 NIL:, 4 lock */
static struct { char *name, *path; } assigns[64];
static int nassign, ioerr;

static char *cstr(u32 a) { char *p = (char *)mem(a, 1); return p; }
static int same(const char *a, const char *b, size_t n)
{
    size_t i; for (i = 0; i < n; i++) if ((a[i] | 32) != (b[i] | 32)) return 0; return 1;
}
#ifndef _WIN32
static void fixcase(char *p)            /* AmigaDOS names ignore case */
{
    struct stat st; char *s = p + (*p == '/');
    if (!stat(p, &st)) return;
    while (*s) {
        char *e = strchr(s, '/'), c = 0; if (e) { c = *e; *e = 0; }
        if (stat(p, &st)) {
            char dir[1024]; size_t n = s - p; memcpy(dir, p, n); dir[n] = 0; if (!n) strcpy(dir, ".");
            DIR *d = opendir(dir); struct dirent *t;
            if (d) { while ((t = readdir(d))) if (!strcasecmp(t->d_name, s)) { memcpy(s, t->d_name, strlen(s)); break; } closedir(d); }
        }
        if (!e) break;
        *e = c; s = e + 1;
    }
}
#endif
static char *hostpath(const char *p)
{
    char out[2048]; const char *c = strchr(p, ':'); int i; size_t n;
    out[0] = 0;
    if (c) {
        for (i = 0; i < nassign; i++) if (strlen(assigns[i].name) == (size_t)(c - p) && same(assigns[i].name, p, c - p)) break;
        if (i == nassign) die("%.*s: is not assigned (%s)", (int)(c - p), p, p);
        strcpy(out, assigns[i].path); p = c + 1; if (*p) strcat(out, "/");
    }
    n = strlen(out);
    while (*p && n < 2000) {
        if (*p == '/' && (!n || out[n - 1] == '/')) { out[n++] = '.'; out[n++] = '.'; }         /* "//": one folder up */
        out[n++] = *p++;
    }
    if (!n) out[n++] = '.';
    if (n > 1 && out[n - 1] == '.' && out[n - 2] != '.' && out[n - 2] != '/') { strcpy(out + n - 1, "%2E"); n += 2; }  /* "RL.": Windows drops the dot */
    if (n > 1 && out[n - 1] == '/') n--;
    out[n] = 0;
#ifndef _WIN32
    fixcase(out);
#endif
    return strdup(out);
}
static u32 newfile(FILE *f, int kind, char *path)
{
    int i; for (i = 1; i < NFILE; i++) if (!files[i].kind) { files[i].f = f; files[i].kind = kind; files[i].path = path; files[i].last = 0; return i; }
    die("too many open files"); return 0;
}
static u32 dosopen(const char *n, u32 mode)
{
    char *p; FILE *f; struct stat st;
    if (same(n, "NIL:", 5)) return newfile(0, 3, 0);
    if (!strcmp(n, "*") || same(n, "CONSOLE:", 9) || same(n, "CON:", 4) || same(n, "RAW:", 4)) return newfile(stdout, 2, 0);
    p = hostpath(n);
    if (!stat(p, &st) && (st.st_mode & S_IFDIR)) { ioerr = 212; free(p); return 0; }
    f = fopen(p, mode == 1006 ? "wb+" : "rb+");
    if (!f && mode == 1005) f = fopen(p, "rb");
    if (!f && mode == 1004) f = fopen(p, "wb+");
    if (trace) fprintf(stderr, "[open %s (%s) %u: %s]\n", n, p, mode, f ? "ok" : "no");
    if (!f) { ioerr = 205; free(p); return 0; }
    ioerr = 0; return newfile(f, 1, p);
}
static int fh(u32 h) { if (!h || h >= NFILE || !files[h].kind) die("bad file handle $%X", h); return h; }

/* ---- text ---- */
static u32 doc_fmt(u32 fmt, u32 args, void (*out)(int, void *), void *ctx, int longs)
{
    int c;
    while ((c = r8(fmt++))) {
        if (c != '%') { out(c, ctx); continue; }
        int left = 0, zero = 0, width = 0, lim = -1, lng = longs, n, i, len, neg = 0; char b[32], *s = b; u32 v;
        if (r8(fmt) == '-') { left = 1; fmt++; }
        if (r8(fmt) == '0') { zero = 1; fmt++; }
        while ((c = r8(fmt)) >= '0' && c <= '9') { width = width * 10 + c - '0'; fmt++; }
        if (c == '.') { lim = 0; fmt++; while ((c = r8(fmt)) >= '0' && c <= '9') { lim = lim * 10 + c - '0'; fmt++; } }
        if (c == 'l') { lng = 1; fmt++; }
        c = r8(fmt++);
        switch (c) {
        case 'd': case 'D': case 'u': case 'U': case 'x': case 'X':
            if (lng) { v = r32(args); args += 4; } else { v = r16(args); args += 2; if (c == 'd') v = (u32)(s32)(s16)v; }
            if ((c | 32) == 'd') { if ((s32)v < 0) { neg = 1; v = -v; } sprintf(b, "%s%u", neg ? "-" : "", v); }
            else sprintf(b, (c | 32) == 'u' ? "%u" : "%X", v);
            break;
        case 's': v = r32(args); args += 4; s = v ? cstr(v) : ""; break;
        case 'b': v = r32(args); args += 4; s = v ? cstr(v * 4 + 1) : ""; if (v) { if (lim < 0 || lim > (int)r8(v * 4)) lim = r8(v * 4); } break;
        case 'c': if (lng) { v = r32(args); args += 4; } else { v = r16(args); args += 2; } b[0] = v; b[1] = 0; break;
        default: out(c, ctx); continue;
        }
        len = strlen(s); if ((c == 's' || c == 'b') && lim >= 0 && len > lim) len = lim;
        n = width - len;
        if (!left) for (i = 0; i < n; i++) out(zero ? '0' : ' ', ctx);
        for (i = 0; i < len; i++) out((u8)s[i], ctx);
        if (left) for (i = 0; i < n; i++) out(' ', ctx);
    }
    return args;
}
struct hook { u32 proc, data; };
static void hookout(int c, void *p)
{
    struct hook *h = p; u32 save[16], pc = PC; memcpy(save, R, sizeof R);
    D[0] = c; A[3] = h->data; push(BACKPC); PC = h->proc; run_until(BACKPC);
    h->data = A[3]; memcpy(R, save, sizeof R); PC = pc;
}
static void fileout(int c, void *p) { u32 h = *(u32 *)p; if (files[h].f) fputc(c, files[h].f); }

/* ---- libraries ---- */
static const char *libs[] = {"exec.library", "dos.library", "mathieeedoubbas.library", "mathieeedoubtrans.library",
    "utility.library", "graphics.library", "intuition.library", "asl.library", "icon.library", "timer.device", 0};
static u32 libbase(int i) { return LIBAREA + i * LIBSTEP + LIBOFS; }
static u32 openlib(const char *n)
{
    int i; for (i = 0; libs[i]; i++) if (!strcmp(n, libs[i])) return libbase(i);
    if (trace) fprintf(stderr, "[no %s]\n", n);
    return 0;
}
static double getd(int r) { u64 q = (u64)D[r] << 32 | D[r + 1]; double d; memcpy(&d, &q, 8); return d; }
static void setd(double d) { u64 q; memcpy(&q, &d, 8); D[0] = q >> 32; D[1] = (u32)q; fN = q >> 63; fZ = !(q << 1); fV = fC = 0; }
static u32 task, hin, hout, curdir;

static void stamp(u32 a)                /* days since 1978, minutes, ticks */
{
    time_t t = time(0); struct tm *l = localtime(&t); struct tm b = {0}; b.tm_year = 78; b.tm_mday = 1; b.tm_hour = 12;
    struct tm d = *l; d.tm_hour = 12; d.tm_min = d.tm_sec = 0;
    w32(a, (u32)((mktime(&d) - mktime(&b) + 43200) / 86400)); w32(a + 4, l->tm_hour * 60 + l->tm_min); w32(a + 8, l->tm_sec * 50);
}

static void libcall(u32 pc)
{
    int k = (pc - LIBAREA) / LIBSTEP, o = (int)(libbase(k) - pc); u32 v, h, n; char *p; struct stat st; long at;
    if (trace > 1) fprintf(stderr, "[%s -%d d0=%X d1=%X a0=%X a1=%X]\n", libs[k], o, D[0], D[1], A[0], A[1]);
    #define RET(x) do { D[0] = (x); return; } while (0)
    switch (k) {
    case 0:
        switch (o) {
        case 132: case 138: case 120: case 126: case 636: return;
        case 198: RET(allocmem(D[0]));
        case 210: freemem(A[1], D[0]); return;
        case 684: v = allocmem(D[0] + 16); if (v) { w32(v + 12, D[0] + 16); v += 16; } RET(v);
        case 690: if (A[1]) freemem(A[1] - 16, r32(A[1] - 4)); return;
        case 216: RET(MEMSZ - brk_ - 65536);
        case 222: { u32 l = A[0], c = r16(l + 14), i, m = allocmem(16 + 8 * c); w16(m + 14, c);
            for (i = 0; i < c; i++) { n = r32(l + 20 + 8 * i); v = allocmem(n); if (!v) RET(0x80000000u); w32(m + 16 + 8 * i, v); w32(m + 20 + 8 * i, n); } RET(m); }
        case 228: { u32 l = A[0], c = r16(l + 14), i; for (i = 0; i < c; i++) freemem(r32(l + 16 + 8 * i), r32(l + 20 + 8 * i)); return; }
        case 294: RET(A[1] ? 0 : task);
        case 306: RET(0);
        case 330: RET(20);
        case 336: case 300: case 354: case 360: return;
        case 372: RET(0);
        case 408: case 552: RET(openlib(cstr(A[1])));
        case 414: return;
        case 444: RET(0);                                               /* OpenDevice: timer.device */
        case 450: case 456: RET(0);
        case 522: { struct hook c = {A[2], A[3]}; u32 a0 = A[0], a1 = A[1]; v = doc_fmt(a0, a1, hookout, &c, 0); hookout(0, &c); RET(v); }
        case 534: RET(5);
        case 624: case 630: if (D[0]) { mem(A[0], D[0]); mem(A[1], D[0]); memmove(M + A[1], M + A[0], D[0]); } return;
        }
        break;
    case 1:
        switch (o) {
        case 30: RET(dosopen(cstr(D[1]), D[2]));
        case 36: h = D[1]; if (!h) RET(0); fh(h); if (files[h].kind == 1) { fclose(files[h].f); free(files[h].path); }
            if (h != hin && h != hout) files[h].kind = 0; RET((u32)-1);
        case 42: h = fh(D[1]); if (files[h].kind != 1 || !D[3]) RET(0); mem(D[2], D[3]);
            if (files[h].last == 2) fseek(files[h].f, 0, SEEK_CUR); files[h].last = 1; RET((u32)fread(M + D[2], 1, D[3], files[h].f));
        case 48: h = fh(D[1]); if (files[h].kind == 3) RET(D[3]); if (!D[3]) RET(0); mem(D[2], D[3]);
            if (files[h].last == 1) fseek(files[h].f, 0, SEEK_CUR); files[h].last = 2; RET((u32)fwrite(M + D[2], 1, D[3], files[h].f));
        case 54: RET(hin);
        case 60: RET(hout);
        case 66: h = fh(D[1]); if (files[h].kind != 1) RET((u32)-1); at = ftell(files[h].f); fseek(files[h].f, 0, SEEK_END); { long end = ftell(files[h].f), to =
            D[3] == 0xFFFFFFFFu ? (long)(s32)D[2] : D[3] == 1 ? end + (s32)D[2] : at + (s32)D[2];
            if (to < 0 || to > end) { fseek(files[h].f, at, SEEK_SET); ioerr = 219; RET((u32)-1); } fseek(files[h].f, to, SEEK_SET); } files[h].last = 0; RET((u32)at);
        case 72: p = hostpath(cstr(D[1])); v = remove(p) == 0; ioerr = v ? 0 : 205; free(p); RET(v ? (u32)-1 : 0);
        case 78: { char *q = hostpath(cstr(D[2])); p = hostpath(cstr(D[1])); v = rename(p, q) == 0; free(p); free(q); RET(v ? (u32)-1 : 0); }
        case 84: p = hostpath(cstr(D[1])); if (stat(p, &st)) { ioerr = 205; free(p); RET(0); } RET(newfile(0, 4, p));
        case 90: if (D[1]) { h = fh(D[1]); free(files[h].path); files[h].kind = 0; } return;
        case 102: h = fh(D[1]); if (stat(files[h].path, &st)) RET(0); v = D[2]; memset(mem(v, 260), 0, 260);
            w32(v + 4, st.st_mode & S_IFDIR ? 2 : (u32)-3); p = strrchr(files[h].path, '/'); strncpy(cstr(v + 8), p ? p + 1 : files[h].path, 100);
            w32(v + 120, r32(v + 4)); w32(v + 124, (u32)st.st_size); w32(v + 128, (u32)(st.st_size / 512 + 1)); stamp(v + 132); RET((u32)-1);
        case 120: p = hostpath(cstr(D[1])); if (MKDIR(p)) { ioerr = 203; free(p); RET(0); } RET(newfile(0, 4, p));
        case 126: v = curdir; curdir = D[1]; RET(v);
        case 132: RET(ioerr);
        case 144: fflush(0); exit((int)D[1]);
        case 192: stamp(D[1]); RET(D[1]);
        case 198: return;
        case 216: RET(0);
        case 354: h = fh(D[1]); doc_fmt(D[2], D[3], fileout, &h, 0); RET(1);
        case 360: RET((u32)fflush(files[fh(D[1])].f ? files[D[1]].f : stdout) == 0 ? (u32)-1 : 0);
        case 204: RET(0);                                               /* WaitForChar */
        case 426: RET((u32)-1);                                         /* SetMode */
        case 462: v = ioerr; ioerr = D[1]; RET(v);
        case 948: fputs(cstr(D[1]), stdout); RET(0);
        case 954: h = hout; doc_fmt(D[1], D[2], fileout, &h, 0); RET(1);
        }
        break;
    case 2:
        switch (o) {
        case 30: { double d = getd(0); RET(d >= 2147483647.0 ? 0x7FFFFFFFu : d <= -2147483648.0 ? 0x80000000u : (u32)(s32)d); }
        case 36: setd((double)(s32)D[0]); return;
        case 42: { double x = getd(0), y = getd(2); v = x > y ? 1 : x < y ? (u32)-1 : 0; logic(v, 4); RET(v); }
        case 48: { double x = getd(0); v = x > 0 ? 1 : x < 0 ? (u32)-1 : 0; logic(v, 4); RET(v); }
        case 54: setd(fabs(getd(0))); return;
        case 60: setd(-getd(0)); return;
        case 66: setd(getd(0) + getd(2)); return;
        case 72: setd(getd(0) - getd(2)); return;
        case 78: setd(getd(0) * getd(2)); return;
        case 84: setd(getd(0) / getd(2)); return;
        case 90: setd(floor(getd(0))); return;
        case 96: setd(ceil(getd(0))); return;
        }
        break;
    case 3:
        switch (o) {
        case 30: setd(atan(getd(0))); return;
        case 36: setd(sin(getd(0))); return;
        case 42: setd(cos(getd(0))); return;
        case 48: setd(tan(getd(0))); return;
        case 78: setd(exp(getd(0))); return;
        case 84: setd(log(getd(0))); return;
        case 90: setd(pow(getd(2), getd(0))); return;
        case 96: setd(sqrt(getd(0))); return;
        case 114: setd(asin(getd(0))); return;
        case 120: setd(acos(getd(0))); return;
        case 126: setd(log10(getd(0))); return;
        }
        break;
    /* The tools show pictures of their work. The screens here are dummies: drawing does nothing, reading pixels back
       is not supported. */
    case 5:
        switch (o) {
        case 192: case 198: case 222: case 228: case 240: case 246: case 270: case 306: case 342: case 348: case 354: case 882: case 924: case 60:
        case 30: case 606: case 636: case 366: case 372: case 378: case 288: case 834: return;
        case 594: RET(A[0]);                                            /* UCopperListInit */
        case 918: v = allocmem(64); n = (D[0] + 15) / 16 * 2; w16(v, n); w16(v + 2, D[1]); M[v + 5] = D[2];
            for (h = 0; h < D[2] && h < 8; h++) w32(v + 8 + 4 * h, allocmem(n * D[1])); RET(v);
        }
        break;
    case 6:
        switch (o) {
        case 198: case 612: {                                           /* OpenScreen, OpenScreenTagList */
            u32 a = A[0], w = r16(a + 4), l = r16(a + 6), d = r16(a + 8); if (w > 4096) w = 640; if (l > 4096) l = 512; if (d > 8) d = 8;
            v = allocmem(512); w16(v + 12, w); w16(v + 14, l); w32(v + 84 + 4, v + 184); n = (w + 15) / 16 * 2;
            w16(v + 184, n); w16(v + 186, l); M[v + 189] = d;           /* the tools decode pictures in its bitplanes */
            for (h = 0; h < d; h++) w32(v + 192 + 4 * h, allocmem(n * l + 65536)); RET(v); }
        case 204: case 606: h = r32(A[0] + 30); if (!h) die("a window without a screen");       /* OpenWindow */
            v = allocmem(512); w16(v + 8, r16(h + 12)); w16(v + 10, r16(h + 14)); w32(v + 46, h); w32(v + 50, h + 84); w32(v + 86, v + 400); RET(v);
        case 66: case 72: RET((u32)-1);
        case 54: case 60: case 96: case 108: case 114: case 216: case 222: case 330: case 378: case 384: case 390: case 150: case 246: case 252: case 264: case 270: RET((u32)-1);
        }
        break;
    case 7: if (o == 48) RET(allocmem(256)); if (o == 54) return; break;        /* a file requester, never shown */
    }
    die("%s call -%d is not supported (d0=$%X d1=$%X a0=$%X a1=$%X)", libs[k] ? libs[k] : "?", o, D[0], D[1], A[0], A[1]);
}

/* ---- loader ---- */
static u32 load(const char *path)
{
    FILE *f = fopen(path, "rb"); u8 *b; long n, i = 0; u32 t, c, k, h = 0, base[256], size[256], cnt, a, z;
    if (!f) die("can't open %s", path);
    fseek(f, 0, SEEK_END); n = ftell(f); rewind(f); b = malloc(n + 8); memset(b, 0, n + 8);
    if (fread(b, 1, n, f) != (size_t)n) die("can't read %s", path);
    fclose(f);
    #define L() (i += 4, i > n + 4 ? (die("%s is cut short", path), 0u) : (u32)b[i-4] << 24 | b[i-3] << 16 | b[i-2] << 8 | b[i-1])
    if (L() != 0x3F3) die("%s is not an Amiga program", path);
    while ((c = L())) i += 4 * c;
    cnt = L(); a = L(); z = L(); if (cnt > 256 || z - a + 1 > 256) die("too many hunks");
    for (k = 0; k <= z - a; k++) { size[k] = L(); if ((size[k] >> 30) == 3) i += 4; size[k] = (size[k] & 0x3FFFFFFF) * 4;
        base[k] = allocmem(size[k] + 8) + 8; w32(base[k] - 8, size[k] + 8); if (k) w32(base[k - 1] - 4, (base[k] - 4) >> 2); }
    for (h = 0; h <= z - a && i < n;) {
        t = L() & 0x3FFFFFFF;
        switch (t) {
        case 0x3E9: case 0x3EA: c = L() * 4; memcpy(mem(base[h], c), b + i, c); i += c; break;
        case 0x3EB: L(); break;
        case 0x3EC: while ((c = L())) { u32 d = L(); while (c--) { u32 q = base[h] + L(); w32(q, r32(q) + base[d]); } } break;
        case 0x3F7: case 0x3FC:
            for (;;) { c = b[i] << 8 | b[i + 1]; i += 2; if (!c) break; u32 d = b[i] << 8 | b[i + 1]; i += 2;
                       while (c--) { u32 q = base[h] + (b[i] << 8 | b[i + 1]); i += 2; w32(q, r32(q) + base[d]); } }
            i = (i + 3) & ~3L; break;
        case 0x3F0: while ((c = L())) i += 4 * (c & 0xFFFFFF) + 4; break;
        case 0x3F1: c = L(); i += 4 * c; break;
        case 0x3F2: h++; break;
        default: die("hunk $%X in %s", t, path);
        }
    }
    free(b); return base[0];
}

int main(int argc, char **argv)
{
    int i = 1, k; u32 seg, line, cli, stack, n; char buf[8192] = "", *q;
#ifdef _WIN32
    _setmode(1, _O_BINARY); _setmode(2, _O_BINARY);
#endif
    for (; i < argc && argv[i][0] == '-'; i++) {
        if (!strcmp(argv[i], "-t")) trace++;
        else if (!strcmp(argv[i], "-a") && i + 1 < argc) { q = strchr(argv[++i], '='); if (!q || nassign == 64) die("-a NAME=path"); *q = 0;
            assigns[nassign].name = argv[i]; assigns[nassign++].path = q + 1; }
        else die("option %s", argv[i]);
    }
    if (i >= argc) { fprintf(stderr, "amirun [-a NAME=path]... [-t] program [arguments...]\n"); return 2; }
    M = calloc(MEMSZ, 1); if (!M) die("not enough memory");
    for (k = 0; libs[k]; k++) { w16(libbase(k) + 20, 40); w16(libbase(k) + 22, 1); M[libbase(k) + 8] = 9; w16(libbase(k) + 16, 0x2F00); }
    seg = load(argv[i]);
    for (k = i + 1; k < argc; k++) { if (strlen(buf) + strlen(argv[k]) + 5 > sizeof buf) die("command line too long");
        if (k > i + 1) strcat(buf, " ");
        if (strchr(argv[k], ' ') || !argv[k][0]) { strcat(buf, "\""); strcat(buf, argv[k]); strcat(buf, "\""); } else strcat(buf, argv[k]); }
    strcat(buf, "\n"); n = strlen(buf); line = allocmem(n + 1); memcpy(M + line, buf, n + 1);
    hin = newfile(0, 3, 0); hout = newfile(stdout, 2, 0);
    stack = allocmem(STACKSZ); task = allocmem(512); cli = allocmem(128);
    M[task + 8] = 13; w32(task + 58, stack); w32(task + 62, stack + STACKSZ);
    w32(task + 128, 0); w32(task + 132, STACKSZ); w32(task + 156, hin); w32(task + 160, hout); w32(task + 172, cli >> 2); w32(task + 204, line);
    q = strrchr(argv[i], '/'); q = q ? q + 1 : argv[i]; { u32 nm = allocmem(256); M[nm] = strlen(q); strcpy((char *)M + nm + 1, q); w32(cli + 16, nm >> 2); }
    w32(cli + 52, STACKSZ / 4); w32(cli + 60, (seg - 4) >> 2);
    w32(4, 0); M[4] = libbase(0) >> 24; M[5] = libbase(0) >> 16; M[6] = libbase(0) >> 8; M[7] = (u8)libbase(0);
    w32(libbase(0) + 276, task); w16(libbase(0) + 296, 3);
    A[7] = stack + STACKSZ - 256; w32(A[7] + 4, STACKSZ); w32(A[7], EXITPC);
    A[0] = line; D[0] = n; PC = seg;
    n = run_until(EXITPC);
    fflush(0);
    if (trace) fprintf(stderr, "[%llu instructions, result %d]\n", (unsigned long long)steps, (int)n);
    return n > 249 ? 249 : (int)n;
}
