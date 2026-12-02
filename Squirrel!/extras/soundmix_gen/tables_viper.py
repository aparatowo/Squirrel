# tables_viper.py - the wavetable builder of tables_int.fill_q15 compiled by MicroPython's @viper.  MicroPython only: on CPython the import of
# `micropython` fails and tables_int keeps its plain loops.  Same numbers, bit for bit (tests/test_dsp_int.py checks the plain ones against the float
# tables; tools/device/bench_tables.py checks viper against plain on the device).
#
# viper facts: ptr16 reads are UNSIGNED (the sine base is signed: sign-extended by hand); int is a 32-bit machine word, so every product here stays below
# 2^30 (the weights add up to 16384, the base is at most 32767; the normalising multiply is a 16-bit value times a Q14 factor); stores go through
# variable indices (the viper bug of this firmware with constant indices: see noise_viper.py).

import micropython


@micropython.viper
def peak(base: ptr16, w: ptr32, n: int) -> int:
    """The largest |sum over h of w[h] * base[(i * (h + 1)) & 1023]| over one period."""
    best = 0
    for i in range(1024):
        acc = 0
        for h in range(n):
            wq = int(w[h])
            if wq != 0:
                b = int(base[(i * (h + 1)) & 1023])
                b = (b ^ 0x8000) - 0x8000
                acc += wq * b
        if acc < 0:
            acc = -acc
        if acc > best:
            best = acc
    return best


@micropython.viper
def write(big: ptr16, off: int, base: ptr16, w: ptr32, n: int, sh: int, m: int):
    """big[off + i] = ((sum >> sh) * m) >> 14, rounded, clipped to +-32767: the sum normalised to a peak of 32767 (m = 32767 * 2^14 / (peak >> sh))."""
    for i in range(1024):
        acc = 0
        for h in range(n):
            wq = int(w[h])
            if wq != 0:
                b = int(base[(i * (h + 1)) & 1023])
                b = (b ^ 0x8000) - 0x8000
                acc += wq * b
        v = ((acc >> sh) * m + 8192) >> 14
        if v > 32767:
            v = 32767
        if v < -32767:
            v = -32767
        k = off + i
        big[k] = v
