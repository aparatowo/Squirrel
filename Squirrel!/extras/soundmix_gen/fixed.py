# fixed.py - the oscillator loop in integer arithmetic: the shape that MicroPython's @viper compiles to machine code
#
# The float Voice.render in ambient.py is the reference (readable, tested).  This is the same computation with ints only:
#
#   wavetable   array('h')  Q15   (+-32767 = +-1.0), 1024 points
#   phase       int         Q16   table position: (ph >> 16) is the index, the low 16 bits are the fraction
#   amplitude   int         Q24   accumulated; the multiply uses its top 15 bits (a >> 9, Q15)
#   bus         array('i')  Q15   the sum of the voices; 32768 = 1.0
#
# The product tab * amp is at most 2^15 * 2^15 = 2^30: it fits MicroPython's 31-bit small ints and viper's 32-bit int,
# so no step allocates or overflows.  Only the control rate (once per block) touches floats.
#
# osc_add_py is the plain version (the PC tests hold it against the float reference); on MicroPython osc_add is the
# @viper version of fixed_viper.py, which must give identical results (tools/device/bench_device.py checks it).

from array import array

TS = 1024
PHASE_MASK = (TS << 16) - 1
Q24 = 1 << 24

_itables = {}


def int_table(tab):
    """The Q15 array('h') of a float wavetable (cached: the float tables live as long as the program)."""
    if isinstance(tab, array):                          # already an array('h'): the device builds its tables as Q15 from the start
        return tab                                      # (not hasattr(.., "typecode"): MicroPython arrays do not have it)
    key = id(tab)
    t = _itables.get(key)
    if t is None:
        t = array("h", [max(-32767, min(32767, int(round(v * 32767.0)))) for v in tab])
        _itables[key] = (t, tab)                         # keep `tab` alive so its id is never reused
        return t
    return t[0]


def osc_add_py(buf, tab, ph, inc, a, da, off, n):
    """Add one oscillator into buf[off:n].  ph, inc: Q16 table units; a, da: Q24 amplitude and its step per sample.
    Returns the phase after the last sample."""
    for k in range(off, n):
        buf[k] += (tab[(ph >> 16) & 1023] * (a >> 9)) >> 15
        ph = (ph + inc) & PHASE_MASK
        a += da
    return ph


def osc_add_pm_py(buf, tab, ph, inc, dq, a, da, off, n):
    """osc_add with a pitch change: the step is inc + inc * dq / 65536 (dq = (pitch factor - 1) in Q16, a few percent at most), computed
    here in integers: (inc >> 8) < 2^15 times |dq| < 2^12 stays under 2^27."""
    inc = inc + (((inc >> 8) * dq) >> 8)
    for k in range(off, n):
        buf[k] += (tab[(ph >> 16) & 1023] * (a >> 9)) >> 15
        ph = (ph + inc) & PHASE_MASK
        a += da
    return ph


osc_add = osc_add_py
osc_add_pm = osc_add_pm_py
try:                                                    # on MicroPython: the same loop compiled to machine code
    from .fixed_viper import osc_add, osc_add_pm
except ImportError:
    pass


def new_bus(n):
    return array("i", bytes(4 * n))


def to_float(bus, n, scale=1.0 / 32768.0):
    return [bus[i] * scale for i in range(n)]
