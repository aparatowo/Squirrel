# dsp_viper.py - the kernels of dsp_int.py as @micropython.viper.  MicroPython only; they must give IDENTICAL results to the plain ones,
# state arrays included (tools/device/bench_music.py compares them over many calls).  The rules of noise_viper.py apply: ptr16 reads are
# unsigned (sign-extend by hand), every store into a ptr32 array uses a VARIABLE index (the constant-index store bug of this firmware),
# int is a 32-bit word (every product is commented in dsp_int.py to stay under 2^31: r * r of a 16-bit r overflowed here and not in Python).

import micropython


@micropython.viper
def zero32(buf: ptr32, n: int):
    i = 0
    while i < n:
        buf[i] = 0
        i += 1


@micropython.viper
def mix32(dst: ptr32, src: ptr32, n: int, g: int):
    i = 0
    while i < n:
        dst[i] = int(dst[i]) + ((int(src[i]) * g) >> 10)
        i += 1


@micropython.viper
def to16(dst: ptr16, src: ptr32, n: int):
    i = 0
    while i < n:
        v = int(src[i])
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        dst[i] = v
        i += 1


@micropython.viper
def add16(dst: ptr16, src: ptr32, n: int, g: int):
    i = 0
    while i < n:
        v = ((int(dst[i]) ^ 0x8000) - 0x8000) + ((int(src[i]) * g) >> 10)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        dst[i] = v
        i += 1


@micropython.viper
def hp1(buf: ptr16, n: int, a: int, st: ptr32):
    y = int(st[0])
    i = 0
    while i < n:
        x = (int(buf[i]) ^ 0x8000) - 0x8000
        y += ((((x << 8) - y) >> 6) * a) >> 9
        v = x - (y >> 8)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        buf[i] = v
        i += 1
    st[0] = y


@micropython.viper
def lp32(buf: ptr32, n: int, a: int, st: ptr32):
    y = int(st[0])
    i = 0
    while i < n:
        y += (((int(buf[i]) - y) >> 1) * a) >> 12
        buf[i] = y
        i += 1
    st[0] = y


@micropython.viper
def soft_clip(buf: ptr16, n: int, k: int):
    i = 0
    while i < n:
        x = (int(buf[i]) ^ 0x8000) - 0x8000
        a = x
        if x < 0:
            a = -x
        d = 32768 + ((k * a) >> 10)
        if x >= 0:
            buf[i] = (x << 15) // d
        else:
            buf[i] = -((a << 15) // d)
        i += 1


@micropython.viper
def crush(buf: ptr16, n: int, shift: int, hold: int, st: ptr32):
    k1 = 1                                              # a variable index for the store: see the note at the top
    held = int(st[0])
    cnt = int(st[1])
    half = (1 << shift) >> 1
    i = 0
    while i < n:
        if cnt <= 0:
            v = (((int(buf[i]) ^ 0x8000) - 0x8000) + half) >> shift
            v = v << shift
            if v > 32767:
                v = 32767
            elif v < -32767:
                v = -32767
            held = v
            cnt = hold
        cnt -= 1
        buf[i] = held
        i += 1
    st[0] = held
    st[k1] = cnt


@micropython.viper
def hiss(buf: ptr16, n: int, st: ptr32, g: int):
    x = uint(st[0])
    i = 0
    while i < n:
        x = x ^ (x << 13)
        x = x ^ (x >> 17)
        x = x ^ (x << 5)
        v = ((int(buf[i]) ^ 0x8000) - 0x8000) + (((int(x >> 16) - 32768) * g) >> 15)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        buf[i] = v
        i += 1
    st[0] = x


@micropython.viper
def comb(buf: ptr16, acc: ptr32, n: int, rv: ptr32, lines: ptr16, c: int, first: int):
    kp = 6 + c                                          # variable indices into rv, for the loads and the stores
    ks = 12 + c
    p = int(rv[kp])
    base = int(rv[19 + c])
    ln = int(rv[c])
    s = int(rv[ks])
    fb = int(rv[16])
    d = int(rv[17])
    k = 32768 - d
    i = 0
    while i < n:
        o = ((int(lines[base + p]) ^ 0x8000) - 0x8000)
        s = (o * k + s * d) >> 15
        v = (((int(buf[i]) ^ 0x8000) - 0x8000) >> 2) + ((s * fb) >> 15)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        lines[base + p] = v
        p += 1
        if p >= ln:
            p = 0
        if first != 0:
            acc[i] = o
        else:
            acc[i] = int(acc[i]) + o
        i += 1
    rv[kp] = p
    rv[ks] = s


@micropython.viper
def allpass(acc: ptr32, n: int, rv: ptr32, lines: ptr16, c: int):
    kp = 6 + c
    p = int(rv[kp])
    base = int(rv[19 + c])
    ln = int(rv[c])
    i = 0
    while i < n:
        o = ((int(lines[base + p]) ^ 0x8000) - 0x8000)
        y = int(acc[i])
        v = y + (o >> 1)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        lines[base + p] = v
        acc[i] = o - y
        p += 1
        if p >= ln:
            p = 0
        i += 1
    rv[kp] = p


@micropython.viper
def reverb_out(buf: ptr16, acc: ptr32, n: int, mix: int):
    i = 0
    while i < n:
        v = ((int(buf[i]) ^ 0x8000) - 0x8000) + ((int(acc[i]) * mix) >> 15)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        buf[i] = v
        i += 1


@micropython.viper
def osc_parts(buses: ptr32, tabs: ptr16, rec: ptr32, nrec: int, n: int, dq: int):
    # one record at a time, the record's fields read where they are used (many live locals are risky in viper); the stores into `rec` use
    # variable indices (the constant-index store bug)
    r = 0
    while r < nrec:
        b = r * 8
        if int(rec[b + 7]) != 0:
            bus = int(rec[b])
            tab = int(rec[b + 1])
            ph = int(rec[b + 2])
            inc = int(rec[b + 3])
            a = int(rec[b + 4])
            da = int(rec[b + 5])
            k = int(rec[b + 6])
            inc = inc + (((inc >> 8) * dq) >> 8)
            while k < n:
                t = int(tabs[tab + ((ph >> 16) & 1023)])
                t = (t ^ 0x8000) - 0x8000
                buses[bus + k] = int(buses[bus + k]) + ((t * (a >> 9)) >> 15)
                ph = (ph + inc) & 0x3FFFFFF
                a += da
                k += 1
            rec[b + 2] = ph
            rec[b + 4] = a
            rec[b + 6] = 0
        r += 1


@micropython.viper
def mixdown(buf: ptr16, pad: ptr32, lead: ptr32, n: int, gp: int, gl: int, a: int, st: ptr32):
    y = int(st[0])
    i = 0
    while i < n:
        y += (((int(pad[i]) - y) >> 1) * a) >> 12
        v = ((y * gp) >> 10) + ((int(lead[i]) * gl) >> 10)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        buf[i] = v
        i += 1
    st[0] = y


@micropython.viper
def master1(buf: ptr16, bass: ptr32, n: int, gb: int, g0: int, dg: int, ahp: int, st: ptr32):
    g = g0
    y = int(st[0])
    i = 0
    while i < n:
        v = ((int(buf[i]) ^ 0x8000) - 0x8000) + ((int(bass[i]) * gb) >> 10)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        v = (v * (g >> 4)) >> 12
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        g += dg
        y += ((((v << 8) - y) >> 6) * ahp) >> 9
        v = v - (y >> 8)
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        buf[i] = v
        i += 1
    st[0] = y


@micropython.viper
def shape(buf: ptr16, n: int, k: int, shift: int, hold: int, st: ptr32):
    k1 = 1                                              # a variable index for the store: see the note at the top
    held = int(st[0])
    cnt = int(st[1])
    half = (1 << shift) >> 1
    i = 0
    while i < n:
        x = (int(buf[i]) ^ 0x8000) - 0x8000
        if k > 0:
            a = x
            if x < 0:
                a = -x
            d = 32768 + ((k * a) >> 10)
            if x >= 0:
                x = (x << 15) // d
            else:
                x = -((a << 15) // d)
        if shift > 0 or hold > 1:
            if cnt <= 0:
                v = ((x + half) >> shift) << shift
                if v > 32767:
                    v = 32767
                elif v < -32767:
                    v = -32767
                held = v
                cnt = hold
            cnt -= 1
            x = held
        buf[i] = x
        i += 1
    st[0] = held
    st[k1] = cnt


@micropython.viper
def crackle(buf: ptr16, n: int, st: ptr32, bs: ptr32, prob: int, scale: int):
    k1 = 1                                              # a variable index for the store: see the note at the top
    x = uint(st[0])
    amp = int(bs[0])
    dec = int(bs[1])
    i = 0
    while i < n:
        x = x ^ (x << 13)
        x = x ^ (x >> 17)
        x = x ^ (x << 5)
        if amp > 0:
            v = ((int(buf[i]) ^ 0x8000) - 0x8000)
            if (int(x >> 5) & 1) != 0:
                v = v + amp
            else:
                v = v - amp
            if v > 32767:
                v = 32767
            elif v < -32767:
                v = -32767
            buf[i] = v
            amp = (amp * dec) >> 15
            if amp < 8:
                amp = 0
        if int(x >> 8) < prob:
            x = x ^ (x << 13)
            x = x ^ (x >> 17)
            x = x ^ (x << 5)
            r = int(x >> 17) & 0x7FFF
            amp = (((((r * r) >> 15) * r) >> 15) * scale) >> 15
            dec = 16384 + ((((int(x >> 3) & 0x7FFF) * 13107) >> 15))
            if amp >= 8:
                v = ((int(buf[i]) ^ 0x8000) - 0x8000)
                if (int(x) & 1) != 0:
                    v = v + amp
                else:
                    v = v - amp
                if v > 32767:
                    v = 32767
                elif v < -32767:
                    v = -32767
                buf[i] = v
                amp = (amp * dec) >> 15
                if amp < 8:
                    amp = 0
            else:
                amp = 0
        i += 1
    st[0] = x
    bs[0] = amp
    bs[k1] = dec
