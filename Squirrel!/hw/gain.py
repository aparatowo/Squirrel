# hw/gain.py - the playback boost of voice notes: a recording made quietly (far from the microphone, a low gain) played back as it is stays quiet,
# whatever the speaker's volume.  The boost is a software gain on every chunk before it goes to the speaker:
#   "off"          as recorded
#   "auto"         a gain that brings the recording's loudest part to a good level (never lower than 1, at most 16)
#   "x2" "x4" "x8" a fixed gain
# The level of "auto" comes from a few dozen short windows spread over the file (a quick look, not a pass over the whole file).  The gain loop is a
# viper function (hw/gain_viper.py) where there is one; this module has the same in plain Python.  Peaks above 20000 are bent, not cut off.

try:
    from hw.gain_viper import gain16 as _fast
except Exception:                       # no viper (the PC tests, a port without it): the plain loop below
    _fast = None

TARGET_PEAK = 26000                     # of 32767: where the loudest part of the recording should end up
SAFETY = 1.5                            # the windows can miss the loudest moment: assume it is this much louder than what they saw
MAX_GAIN = 16.0
WINDOWS = 40
WINDOW_BYTES = 256
KNEE = 20000


def scan_peak(f, data_start, size):
    """The largest |sample| seen in WINDOWS short windows spread over the data of a 16-bit WAV file (f is open; its position is not kept)."""
    span = size - data_start
    if span < 2:
        return 0
    step = max(WINDOW_BYTES, span // WINDOWS) & ~1
    buf = bytearray(WINDOW_BYTES)
    peak = 0
    pos = data_start
    while pos < size:
        f.seek(pos)
        n = f.readinto(buf)
        if not n:
            break
        for i in range(0, n - 1, 2):
            v = buf[i] | (buf[i + 1] << 8)
            if v >= 32768:
                v -= 65536
            if v < 0:
                v = -v
            if v > peak:
                peak = v
        pos += step
    return peak


def gain_q8(mode, peak):
    """The gain as a Q8 integer (256 = 1.0) for a boost setting and the recording's peak."""
    if mode == "auto":
        g = TARGET_PEAK / max(1.0, peak * SAFETY)
    elif isinstance(mode, str) and mode[:1] == "x":
        try:
            g = float(mode[1:])
        except ValueError:
            g = 1.0
    else:
        g = 1.0
    g = max(1.0, min(MAX_GAIN, g))
    return int(g * 256)


def _plain(buf, n, g):
    """The gain loop in Python: n samples of the little-endian 16-bit data in buf."""
    for i in range(0, n * 2, 2):
        v = buf[i] | (buf[i + 1] << 8)
        if v >= 32768:
            v -= 65536
        v = (v * g) >> 8
        if v > KNEE:
            v = KNEE + ((v - KNEE) >> 2)
        elif v < -KNEE:
            v = -(KNEE + ((-v - KNEE) >> 2))
        if v > 32767:
            v = 32767
        elif v < -32768:
            v = -32768
        v &= 0xFFFF
        buf[i] = v & 255
        buf[i + 1] = v >> 8


def apply(buf, nbytes, g):
    """Boost the first nbytes of buf (16-bit samples) by the Q8 gain g."""
    if g <= 256 or nbytes < 2:
        return
    n = nbytes // 2
    if _fast is not None:
        _fast(buf, n, g)
    else:
        _plain(buf, n, g)
