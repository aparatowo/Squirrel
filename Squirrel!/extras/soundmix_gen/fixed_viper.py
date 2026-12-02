# fixed_viper.py - fixed.osc_add compiled by MicroPython's @viper (machine code).  MicroPython only: on CPython the
# import of `micropython` fails and fixed.py keeps its plain version.
#
# Same arithmetic as fixed.osc_add_py, bit for bit (the device test compares the two):
#   buf  array('i')  Q15 bus,  tab  array('h')  Q15 wavetable,  ph, inc  Q16 table units,  a, da  Q24 amplitude
# viper's ptr16 reads are unsigned, so the table value is sign-extended by hand.

import micropython


@micropython.viper
def osc_add(buf: ptr32, tab: ptr16, ph: int, inc: int, a: int, da: int, off: int, n: int) -> int:
    k = off
    while k < n:
        t = int(tab[(ph >> 16) & 1023])
        t = (t ^ 0x8000) - 0x8000
        buf[k] = int(buf[k]) + ((t * (a >> 9)) >> 15)
        ph = (ph + inc) & 0x3FFFFFF
        a += da
        k += 1
    return ph


@micropython.viper
def osc_add_pm(buf: ptr32, tab: ptr16, ph: int, inc: int, dq: int, a: int, da: int, off: int, n: int) -> int:
    inc = inc + (((inc >> 8) * dq) >> 8)
    k = off
    while k < n:
        t = int(tab[(ph >> 16) & 1023])
        t = (t ^ 0x8000) - 0x8000
        buf[k] = int(buf[k]) + ((t * (a >> 9)) >> 15)
        ph = (ph + inc) & 0x3FFFFFF
        a += da
        k += 1
    return ph
