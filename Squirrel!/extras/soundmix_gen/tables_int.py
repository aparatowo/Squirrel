# tables_int.py - wavetables as Q15 arrays, built without a float list (a float table is 20 KB of heap on the device; this is 2 KB)

import math
from array import array

TS = 1024
_cache = {}


def table_q15(name, harmonics):
    """One period of the sum of the given harmonic amplitudes, normalised to a peak of 32767, as array('h') of TS points."""
    t = _cache.get(name)
    if t is None:
        tmp = array("f", [0.0] * TS)                        # 4 KB, freed again
        for h, a in enumerate(harmonics, 1):
            if a:
                w = 2.0 * math.pi * h / TS
                for i in range(TS):
                    tmp[i] += a * math.sin(w * i)
        peak = 0.0
        for i in range(TS):
            v = tmp[i] if tmp[i] >= 0.0 else -tmp[i]
            if v > peak:
                peak = v
        k = 32767.0 / (peak or 1.0)
        t = array("h", [0] * TS)
        for i in range(TS):
            t[i] = int(tmp[i] * k + (0.5 if tmp[i] >= 0.0 else -0.5))
        _cache[name] = t
    return t


_base = None
try:
    from . import tables_viper as _V
except ImportError:                                     # not MicroPython: the plain loops
    _V = None


def _sine_base():
    """One period of a sine in Q15, computed once (1024 calls of math.sin); every harmonic of every table is a lookup in it."""
    global _base
    if _base is None:
        b = array("h", [0] * TS)
        w = 2.0 * math.pi / TS
        for i in range(TS):
            b[i] = int(math.sin(w * i) * 32767.0 + (0.5 if i < TS // 2 else -0.5))
        _base = b
    return _base


def _bits(v):
    n = 0
    while v:
        v >>= 1
        n += 1
    return n


def fill_q15(big, off, harmonics):
    """Build one period into big[off : off + TS] (a slot of one shared array('h'): the batch oscillator kernel indexes a single table array).
    Integers only after the first call: harmonic h of sample i is base[(i * h) & 1023], weighted by an integer amplitude (the weights add up to
    16384, so a sum stays below 2^30).  Two passes - the first finds the peak, the second writes the normalised values - so that no scratch array is
    allocated: a 4 KB block taken while the music plays fragments the small heap of the device (an allocation error when a tool was opened).
    On the device the two passes are viper functions (tables_viper.py, ~2 ms a table: the plain loops took 80-260 ms, longer than the audio queued
    when an instrument changed); on the PC the plain ones below run."""
    base = _sine_base()
    n = len(harmonics)
    total = 0.0
    for a in harmonics:
        total += a if a >= 0.0 else -a
    k0 = 16384.0 / (total or 1.0)
    weights = [int(a * k0 + 0.5) for a in harmonics]
    if _V is not None:
        w = array("i", weights)
        pk = _V.peak(base, w, n) or 1
        sh = _bits(pk) - 16
        if sh < 0:
            sh = 0
        _V.write(big, off, base, w, n, sh, (32767 << 14) // ((pk >> sh) or 1))
        return
    peak = 0
    for i in range(TS):
        acc = 0
        for h in range(n):
            wq = weights[h]
            if wq:
                acc += wq * base[(i * (h + 1)) & 1023]
        a = acc if acc >= 0 else -acc
        if a > peak:
            peak = a
    k = 32767.0 / (peak or 1)
    for i in range(TS):
        acc = 0
        for h in range(n):
            wq = weights[h]
            if wq:
                acc += wq * base[(i * (h + 1)) & 1023]
        big[off + i] = int(acc * k + (0.5 if acc >= 0 else -0.5))


def sine_q15():
    return table_q15("sine", (1.0,))
