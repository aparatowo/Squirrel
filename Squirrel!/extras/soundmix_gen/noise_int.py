# noise_int.py - the integer kernels of the device's audio path: white noise (the crackle and the hiss of the lo-fi chain), the biquad and the gain
#
# Kernels work on array('h') blocks (Q15: +-32767 = +-1.0), take every state in small arrays, and allocate nothing: the shape that
# MicroPython's @viper compiles to machine code (noise_viper.py has the same functions, bit for bit, and replaces the ones below
# when it can be imported).  Control math (filter coefficients, gains) runs once per block in plain Python.
#
#   white   xorshift32, the top 16 bits - the very stream of rng.Rng.fill (int16 = floor(x * 32768))
#   biquad  direct form I, coefficients Q14, a Q23 feedback state split in two halves so that nothing overflows 32 bits
#
# (The noise generator that stood here - pink, brown, blue, violet with an equaliser - is gone; the music needs only these.)

import math
from array import array

from .dsp import Biquad

BLOCK = 256

_M = 0xFFFFFFFF


# ---- kernels (plain Python reference; noise_viper.py overrides them on the device) ---------------------------------------------

def fill_white_py(buf, n, st):
    """White noise into buf[:n]; st = array('I', [xorshift32 state])."""
    x = st[0]
    for i in range(n):
        x ^= (x << 13) & _M
        x ^= x >> 17
        x ^= (x << 5) & _M
        buf[i] = (x >> 16) - 32768
    st[0] = x








def biquad_py(buf, n, coef, st):
    """Direct form I.  coef = array('i', [b0, b1, b2, a1, a2]) in Q14; st = array('i', [x1, x2, y1, y2]).

    The feedback state y is kept in Q23 (8 bits more than the 16-bit output): with the truncation inside the recursion, a low-frequency
    filter (a 120 Hz shelf at 22 kHz) would otherwise be buried in its own rounding noise.  a * y does not fit 32 bits, so y is split in
    two 12-bit halves (y = h * 4096 + l) and the two partial products are added: every product stays under 2^28."""
    b0, b1, b2, a1, a2 = coef[0], coef[1], coef[2], coef[3], coef[4]
    x1, x2, y1, y2 = st[0], st[1], st[2], st[3]
    for i in range(n):
        x = buf[i]
        h1 = y1 >> 12
        l1 = y1 & 4095
        h2 = y2 >> 12
        l2 = y2 & 4095
        y = (b0 * x >> 6) + (b1 * x1 >> 6) + (b2 * x2 >> 6) - ((a1 * h1 >> 2) + (a1 * l1 >> 14)) - ((a2 * h2 >> 2) + (a2 * l2 >> 14))
        if y > 8388607:                                 # +32767 after >> 8
            y = 8388607
        elif y < -8388352:                              # -32767 after >> 8 (not -32768: the range stays symmetric)
            y = -8388352
        x2 = x1
        x1 = x
        y2 = y1
        y1 = y
        buf[i] = y >> 8
    st[0], st[1], st[2], st[3] = x1, x2, y1, y2


def gain_py(buf, n, g0, dg):
    """buf[i] *= g, with g ramping from g0 by dg per sample (Q16: 65536 = 1.0, at most 8.0), clipped to 16 bits."""
    g = g0
    for i in range(n):
        v = (buf[i] * (g >> 4)) >> 12                         # the multiply uses Q12 (<= 2^15): the product stays under 2^30
        if v > 32767:
            v = 32767
        elif v < -32767:
            v = -32767
        buf[i] = v
        g += dg


# the functions in use: the plain ones, or the compiled ones on the device
fill_white, biquad, gain = fill_white_py, biquad_py, gain_py
try:
    from . import noise_viper as _v
    fill_white, biquad, gain = _v.fill_white, _v.biquad, _v.gain
    COMPILED = True
except ImportError:                                     # not MicroPython (or no viper): the plain versions
    COMPILED = False
