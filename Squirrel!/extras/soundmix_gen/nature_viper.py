# nature_viper.py - the kernels of nature_int.py compiled by MicroPython's @viper.  MicroPython only; the same rules as noise_viper.py: ptr16 reads are
# unsigned (sign-extended by hand), every store goes through a variable index (the constant-index store bug), products stay below 2^31.

import micropython


@micropython.viper
def blips(buf: ptr16, n: int, rec: ptr32, nrec: int):
    """Decaying sine blips added into buf: records of 8 ints [y1, y2, c (Q20: 2 r cos w), dc (Q20 per sample: a glide), r2 (Q14: r squared), samples left,
    delay (samples before it starts in this block), active].  y = (c y1 - r2 y2) >> 14."""
    r = 0
    while r < nrec:
        b = r * 8
        if int(rec[b + 7]) != 0:
            delay = int(rec[b + 6])
            if delay >= n:
                rec[b + 6] = delay - n
            else:
                y1 = int(rec[b])
                y2 = int(rec[b + 1])
                c = int(rec[b + 2])
                dc = int(rec[b + 3])
                r2 = int(rec[b + 4])
                left = int(rec[b + 5])
                k = delay
                while k < n and left > 0:
                    y = (((c >> 6) * y1) - r2 * y2) >> 14
                    y2 = y1
                    y1 = y
                    v = ((int(buf[k]) ^ 0x8000) - 0x8000) + y
                    if v > 32767:
                        v = 32767
                    elif v < -32767:
                        v = -32767
                    buf[k] = v
                    c += dc
                    left -= 1
                    k += 1
                rec[b] = y1
                rec[b + 1] = y2
                rec[b + 2] = c
                rec[b + 5] = left
                rec[b + 6] = 0
                if left <= 0:
                    rec[b + 7] = 0
        r += 1


@micropython.viper
def acc16(dst: ptr32, src: ptr16, n: int, g: int):
    """dst[i] += src[i] * g >> 10 (src: int16, dst: int32; g in Q10, at most 8.0)."""
    i = 0
    while i < n:
        s = (int(src[i]) ^ 0x8000) - 0x8000
        dst[i] = int(dst[i]) + ((s * g) >> 10)
        i += 1


@micropython.viper
def to16c(dst: ptr16, src: ptr32, n: int):
    """dst = src clipped to +-32767 (the sum of the layers)."""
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
def zero16(buf: ptr16, n: int):
    i = 0
    while i < n:
        buf[i] = 0
        i += 1


@micropython.viper
def svf(buf: ptr16, n: int, f: int, q: int, st: ptr32, mode: int):
    """A state-variable filter (Chamberlin) in place: f = 2 sin(pi fc / fs) in Q15 (at most 32767: fc below about fs / 6), q = 1 / Q in Q14,
    st = [low, band] (Q4: the samples are shifted left by 4 inside); mode 0 low-pass, 1 band-pass (peak gain 1), 2 high-pass.  Products stay below 2^30."""
    low = int(st[0])
    band = int(st[1])
    i = 0
    while i < n:
        x = ((int(buf[i]) ^ 0x8000) - 0x8000) << 4
        high = x - low - ((q * (band >> 5)) >> 9)
        band += (f * (high >> 5)) >> 10
        low += (f * (band >> 5)) >> 10
        if mode == 0:
            y = low
        elif mode == 1:
            y = (q * (band >> 5)) >> 9
        else:
            y = high
        y >>= 4
        if y > 32767:
            y = 32767
        elif y < -32767:
            y = -32767
        buf[i] = y
        i += 1
    k = 1
    st[0] = low
    st[k] = band                       # a variable index: the constant-index store bug of this firmware (noise_viper.py)
