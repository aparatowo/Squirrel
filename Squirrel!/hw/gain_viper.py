# hw/gain_viper.py - the playback boost's gain loop as a viper function (about 20 times faster than hw/gain.py's plain one); see hw/gain.py.
# (viper on this firmware: a ptr16 read is unsigned, so the sign is restored by hand; the product stays far below 2^31: 32767 * 4096.)
import micropython


@micropython.viper
def gain16(buf, n: int, g: int):
    p = ptr16(buf)
    for i in range(n):
        v = int(p[i])
        if v > 32767:
            v -= 65536
        v = (v * g) >> 8
        if v > 20000:
            v = 20000 + ((v - 20000) >> 2)
        elif v < -20000:
            v = -(20000 + ((-v - 20000) >> 2))
        if v > 32767:
            v = 32767
        elif v < -32768:
            v = -32768
        p[i] = v & 0xFFFF
