# noise_viper.py - the kernels of noise_int.py compiled by MicroPython's @viper (machine code).  MicroPython only: on CPython the
# import of `micropython` fails and noise_int.py keeps its plain versions.  They must give IDENTICAL results, bit for bit
# (tools/device/bench_noise.py checks it on the device).
#
# viper facts these rely on: ptr16 reads are UNSIGNED (so every sample read is sign-extended by hand: (v ^ 0x8000) - 0x8000);
# `uint` shifts are logical; int is a 32-bit machine word, so a ptr32 read of a negative value comes back negative.
#
# A BUG of the viper in this firmware (MicroPython 1.25, UIFlow 2, ESP32-S3), found on the device: storing a constant or an expression
# into ptr32 element k with a CONSTANT index k > 0 (st[1] = 22, st[2] = y + 1) writes a pointer-like garbage value instead.  Element 0, a
# plain local variable stored at k > 0 in some cases, and every store through a VARIABLE index (k = 3; st[k] = v) are fine.  So stores
# below use index variables.  Reads are not affected.  tools/device/bench_noise.py compares viper against plain over many blocks, state
# arrays included - a single call does not show it.

import micropython


@micropython.viper
def fill_white(buf: ptr16, n: int, st: ptr32):
    x = uint(st[0])
    i = 0
    while i < n:
        x = x ^ (x << 13)
        x = x ^ (x >> 17)
        x = x ^ (x << 5)
        buf[i] = int(x >> 16) - 32768
        i += 1
    st[0] = x








@micropython.viper
def biquad(buf: ptr16, n: int, coef: ptr32, st: ptr32):
    # The state lives in `st` and the coefficients are read from `coef` in the loop (not because of a limit on locals: a version with ~20
    # live locals worked too, once the stores used variable indices - the constant-index store was the whole bug).
    k1 = 1                                              # variable indices for the stores: see the note at the top
    k2 = 2
    k3 = 3
    i = 0
    while i < n:
        x = (int(buf[i]) ^ 0x8000) - 0x8000
        y1 = int(st[2])
        y2 = int(st[3])
        a1 = int(coef[3])
        a2 = int(coef[4])
        y = (int(coef[0]) * x >> 6) + (int(coef[1]) * int(st[0]) >> 6) + (int(coef[2]) * int(st[1]) >> 6)
        y -= (a1 * (y1 >> 12) >> 2) + (a1 * (y1 & 4095) >> 14) + (a2 * (y2 >> 12) >> 2) + (a2 * (y2 & 4095) >> 14)
        if y > 8388607:
            y = 8388607
        elif y < -8388352:
            y = -8388352
        x1 = int(st[0])
        st[k1] = x1
        st[0] = x
        st[k3] = y1
        st[k2] = y
        buf[i] = y >> 8
        i += 1


@micropython.viper
def gain(buf: ptr16, n: int, g0: int, dg: int):
    g = g0
    i = 0
    while i < n:
        v = (((int(buf[i]) ^ 0x8000) - 0x8000) * (g >> 4)) >> 12
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        buf[i] = v
        g += dg
        i += 1
