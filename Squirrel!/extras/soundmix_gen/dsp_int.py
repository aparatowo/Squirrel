# dsp_int.py - the integer kernels of the music's chain (plain-Python reference; dsp_viper.py has the same functions as @viper and
# replaces them on the device).  Layout rules are those of noise_int.py: array('h') Q15 blocks, 32-bit state in small arrays, no allocation,
# products under 2^31 (comments say why), stores through variable indices (the viper constant-index store bug: see noise_viper.py).
#
#   buses     array('i')  Q15, the sum of the voices (can exceed 16 bits)
#   mix       dst += src * g >> 10          g in Q10 (1024 = 1.0, at most 8.0)  -> a bus up to 2^17 times 2^13 stays under 2^31
#   reverb    Freeverb-style: four damped combs in parallel, two all-passes in series, int16 delay lines

from array import array

from .noise_int import biquad_py, fill_white_py, gain_py          # noqa: F401  (re-exported: the chain also uses these)

_COMB = (1116, 1188, 1277, 1356)                                  # Freeverb's lengths at 44.1 kHz
_ALLP = (556, 441)


def _c16(v):
    return 32767 if v > 32767 else (-32767 if v < -32767 else v)


# ---- the oscillators: every part of every voice in ONE call ------------------------------------------------------------------------
# rec: array('i') of 8-int records, one per part:  [bus offset, table offset, phase Q16, step Q16, amplitude Q24, amplitude step per sample
# Q24, first sample to render in this block (a note that starts inside it), active].  The kernel renders each active record into
# buses[bus offset + k] from tabs[table offset + ...], advancing its phase and amplitude, so the Python side only touches a voice when its
# amplitude segment ends.  dq: the pitch change of this block (Q16, (factor - 1)): step + step * dq >> 16, computed in integers.

def osc_parts_py(buses, tabs, rec, nrec, n, dq):
    for r in range(nrec):
        b = r * 8
        if rec[b + 7] == 0:
            continue
        bus, tab, ph, inc, a, da, off = rec[b], rec[b + 1], rec[b + 2], rec[b + 3], rec[b + 4], rec[b + 5], rec[b + 6]
        inc = inc + (((inc >> 8) * dq) >> 8)
        for k in range(off, n):
            buses[bus + k] += (tabs[tab + ((ph >> 16) & 1023)] * (a >> 9)) >> 15
            ph = (ph + inc) & 0x3FFFFFF
            a += da
        rec[b + 2], rec[b + 4], rec[b + 6] = ph, a, 0


# ---- buses and mixing ---------------------------------------------------------------------------------------------------------

def zero32_py(buf, n):
    for i in range(n):
        buf[i] = 0


def mix32_py(dst, src, n, g):
    """dst[i] += src[i] * g >> 10 (both array('i'))."""
    for i in range(n):
        dst[i] += (src[i] * g) >> 10


def to16_py(dst, src, n):
    """dst (array('h')) = src (array('i')) clipped to +-32767."""
    for i in range(n):
        v = src[i]
        dst[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)


def add16_py(dst, src, n, g):
    """dst (array('h')) += src (array('i')) * g >> 10, clipped."""
    for i in range(n):
        v = dst[i] + ((src[i] * g) >> 10)
        dst[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)


def hp1_py(buf, n, a, st):
    """A one-pole high-pass over an array('h'), as dsp.OnePole.highpass: y tracks the input slowly, out = x - y.  a: Q15 (up to ~0.11 =
    400 Hz at 22 kHz).  y carries 8 fraction bits (st = array('i', [y << 8])): without them a slow filter (20 Hz: a = 0.0057) would
    not move for differences under 175 LSB and leave a DC error.  ((x << 8) - y) >> 6 is under 2^18, times a under 2^12: under 2^30."""
    y = st[0]
    for i in range(n):
        x = buf[i]
        y += ((((x << 8) - y) >> 6) * a) >> 9
        v = x - (y >> 8)
        buf[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
    st[0] = y


def lp32_py(buf, n, a, st):
    """A one-pole low-pass over an array('i') bus: y += (x - y) * a, a in Q13 (8192 = 1.0).  The bus is under 2^18, so ((x - y) >> 1) * a < 2^30."""
    y = st[0]
    for i in range(n):
        y += (((buf[i] - y) >> 1) * a) >> 12
        buf[i] = y
    st[0] = y


# ---- the lo-fi colouring ------------------------------------------------------------------------------------------------------

def soft_clip_py(buf, n, k):
    """x / (1 + k |x|) in Q15 with k in Q10 (drive * 3 * 1024): a gentle saturation.  (x << 15) stays under 2^30."""
    for i in range(n):
        x = buf[i]
        a = x if x >= 0 else -x
        buf[i] = (x << 15) // (32768 + ((k * a) >> 10)) if x >= 0 else -(((-x) << 15) // (32768 + ((k * a) >> 10)))


def crush_py(buf, n, shift, hold, st):
    """Fewer bits (drop `shift` low bits, rounded) and a lower sample rate (hold each value `hold` samples).  st = array('i', [held, counter])."""
    held, cnt = st[0], st[1]
    half = (1 << shift) >> 1
    for i in range(n):
        if cnt <= 0:
            v = buf[i]
            v = ((v + half) >> shift) << shift
            held = 32767 if v > 32767 else (-32767 if v < -32767 else v)
            cnt = hold
        cnt -= 1
        buf[i] = held
    st[0], st[1] = held, cnt


def hiss_py(buf, n, st, g):
    """Adds white noise * g >> 15 (Q15 gain).  st = array('I', [xorshift32 state])."""
    x = st[0]
    for i in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        v = buf[i] + ((((x >> 16) - 32768) * g) >> 15)
        buf[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
    st[0] = x


# ---- fused passes: the same arithmetic as the separate kernels, one loop (every viper call has a fixed cost on the device) -----------

def mixdown_py(buf, pad, lead, n, gp, gl, a, st):
    """lp32(pad) + pad * gp + lead * gl -> int16 clip, in one pass.  gp, gl: Q10;  a: Q13;  st = array('i', [y])."""
    y = st[0]
    for i in range(n):
        y += (((pad[i] - y) >> 1) * a) >> 12
        v = ((y * gp) >> 10) + ((lead[i] * gl) >> 10)
        buf[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
    st[0] = y


def master1_py(buf, bass, n, gb, g0, dg, ahp, st):
    """add16(bass * gb) -> gain ramp (g0 += dg per sample, Q16) -> hp1(ahp), each stage clipped to 16 bits as when run apart."""
    g = g0
    y = st[0]
    for i in range(n):
        v = buf[i] + ((bass[i] * gb) >> 10)
        v = 32767 if v > 32767 else (-32767 if v < -32767 else v)
        v = (v * (g >> 4)) >> 12
        v = 32767 if v > 32767 else (-32767 if v < -32767 else v)
        g += dg
        y += ((((v << 8) - y) >> 6) * ahp) >> 9
        v = v - (y >> 8)
        buf[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
    st[0] = y


def shape_py(buf, n, k, shift, hold, st):
    """soft_clip (if k > 0) then crush (if shift > 0 or hold > 1), sample by sample.  st = array('i', [held, counter])."""
    held, cnt = st[0], st[1]
    half = (1 << shift) >> 1
    for i in range(n):
        x = buf[i]
        if k > 0:
            a = x if x >= 0 else -x
            x = (x << 15) // (32768 + ((k * a) >> 10)) if x >= 0 else -(((-x) << 15) // (32768 + ((k * a) >> 10)))
        if shift > 0 or hold > 1:
            if cnt <= 0:
                v = ((x + half) >> shift) << shift
                held = 32767 if v > 32767 else (-32767 if v < -32767 else v)
                cnt = hold
            cnt -= 1
            x = held
        buf[i] = x
    st[0], st[1] = held, cnt


def crackle_py(buf, n, st, bs, prob, scale):
    """Vinyl dust.  A pop starts at a sample with probability prob / 2^24; its size is r^3 of a random r times scale (Q15: 0.12 * level), its
    sign random, and it is not one click but a burst: the following samples carry noise of the same size, shrinking by a random factor of
    0.5 .. 0.9 per sample (a few to ~60 samples: under 3 ms, soft or sharp).  A new pop replaces a burst still going on; the burst continues into the next
    block.  st = array('I', [xorshift32 state]); bs = array('i', [the burst's current size, its decay (Q15)])."""
    x = st[0]
    amp, dec = bs[0], bs[1]
    for i in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        if amp > 0:                                  # the burst of an earlier pop: noise, shrinking
            v = buf[i] + (amp if (x >> 5) & 1 else -amp)
            buf[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
            amp = (amp * dec) >> 15
            if amp < 8:
                amp = 0
        if (x >> 8) < prob:                          # a new pop
            x ^= (x << 13) & 0xFFFFFFFF
            x ^= x >> 17
            x ^= (x << 5) & 0xFFFFFFFF
            r = (x >> 17) & 0x7FFF                   # 15 bits: r * r stays under 2^30 (16 bits would overflow viper's 32-bit int)
            amp = (((((r * r) >> 15) * r) >> 15) * scale) >> 15
            dec = 16384 + ((((x >> 3) & 0x7FFF) * 13107) >> 15)
            if amp >= 8:
                v = buf[i] + (amp if x & 1 else -amp)
                buf[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
                amp = (amp * dec) >> 15
                if amp < 8:
                    amp = 0
            else:
                amp = 0
    st[0] = x
    bs[0], bs[1] = amp, dec


# ---- the reverb ---------------------------------------------------------------------------------------------------------------
# rv = array('i'): [0..5] line lengths, [6..11] positions, [12..15] the combs' low-pass states, [16] feedback, [17] damping (both Q15),
# [18] mix (Q15), [19..24] where each line starts inside `lines`.   All six passes work on a whole block.

def comb_py(buf, acc, n, rv, lines, c, first):
    """One damped comb: acc[i] (+)= the delay line's output; the input is buf >> 2."""
    p, base, ln, s = rv[6 + c], rv[19 + c], rv[c], rv[12 + c]
    fb, d = rv[16], rv[17]
    k = 32768 - d
    for i in range(n):
        o = lines[base + p]
        s = (o * k + s * d) >> 15                       # a convex mix of two 16-bit values: under 2^30
        v = (buf[i] >> 2) + ((s * fb) >> 15)
        lines[base + p] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
        p += 1
        if p >= ln:
            p = 0
        acc[i] = o if first else acc[i] + o
    rv[6 + c], rv[12 + c] = p, s


def allpass_py(acc, n, rv, lines, c):
    """One all-pass (g = 0.5) over acc, in place."""
    p, base, ln = rv[6 + c], rv[19 + c], rv[c]
    for i in range(n):
        o = lines[base + p]
        y = acc[i]
        v = y + (o >> 1)
        lines[base + p] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
        acc[i] = o - y
        p += 1
        if p >= ln:
            p = 0
    rv[6 + c] = p


def reverb_out_py(buf, acc, n, mix):
    """buf[i] += acc[i] * mix >> 15 (clipped)."""
    for i in range(n):
        v = buf[i] + ((acc[i] * mix) >> 15)
        buf[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)


class ReverbInt:
    def __init__(self, rate):
        k = rate / 44100.0
        lens = [max(8, int(n * k)) for n in _COMB + _ALLP]
        self.lines = array("h", [0] * sum(lens))
        self.rv = array("i", [0] * 25)
        base = 0
        for i, ln in enumerate(lens):
            self.rv[i] = ln
            self.rv[19 + i] = base
            base += ln
        self.acc = array("i", [0] * 256)
        self.on = False

    def set(self, mix, size, damp):
        """The same mapping as dsp.Reverb: size -> feedback 0.70..0.97, damp -> 0.15..0.85."""
        rv = self.rv
        rv[16] = int((0.70 + 0.27 * max(0.0, min(1.0, size))) * 32768)
        rv[17] = int((0.15 + 0.7 * max(0.0, min(1.0, damp))) * 32768)
        rv[18] = int(max(0.0, min(1.0, mix)) * 32768)
        self.on = mix > 0.0

    def process(self, buf, n):
        if not self.on:
            return
        acc, rv, lines = self.acc, self.rv, self.lines
        for c in range(4):
            comb(buf, acc, n, rv, lines, c, 1 if c == 0 else 0)
        allpass(acc, n, rv, lines, 4)
        allpass(acc, n, rv, lines, 5)
        reverb_out(buf, acc, n, rv[18])


# the functions in use: the plain ones, or the compiled ones on the device
zero32, mix32, to16, add16, soft_clip, crush, hiss, lp32, hp1 = zero32_py, mix32_py, to16_py, add16_py, soft_clip_py, crush_py, hiss_py, lp32_py, hp1_py
comb, allpass, reverb_out = comb_py, allpass_py, reverb_out_py
osc_parts = osc_parts_py
mixdown, master1, shape, crackle = mixdown_py, master1_py, shape_py, crackle_py
try:
    from . import dsp_viper as _v
    zero32, mix32, to16, add16, soft_clip, crush, hiss, lp32, hp1 = _v.zero32, _v.mix32, _v.to16, _v.add16, _v.soft_clip, _v.crush, _v.hiss, _v.lp32, _v.hp1
    comb, allpass, reverb_out = _v.comb, _v.allpass, _v.reverb_out
    osc_parts = _v.osc_parts
    mixdown, master1, shape, crackle = _v.mixdown, _v.master1, _v.shape, _v.crackle
    COMPILED = True
except ImportError:
    COMPILED = False
