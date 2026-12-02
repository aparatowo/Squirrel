# nature_int.py - the nature sounds on the device: wind, sea, rain, a stream, a fire, birds, crickets and thunder, synthesised live in integer arithmetic
#
# The PC's float generator (nature.py) is far too slow for the Cardputer (every float is a heap object).  This is the same idea built from kernels that run as
# machine code (@viper): white noise (noise_int), state-variable filters and one-pole high-passes, the wavetable oscillators (dsp_int.osc_parts), and `blips`
# (nature_viper): a decaying sine as a resonator, y = (c y1 - r2 y2) >> 14, for everything that is a single event - a raindrop, a bubble, a spark, a pebble.
#
#   steady sounds   noise -> a filter (svf / hp1) -> the mixer, with a gain that follows the sound of the moment (once per block)
#   events          a Poisson process drawn from the source's own Rng once per block; each event is one record of the `blips` kernel
#   birds, crickets sines from the oscillator records, their pitch and loudness set once per block
#
# What decided the shape (measured on the device, tools/device/bench_nature.py): the kernels are cheap, the Python around them is not - a float filter design
# costs 0.4 ms, a loop over 128 samples 0.4 ms, a new event 0.14 ms.  So: the source runs at 11025 Hz (the speaker of the Cardputer has little above 5 kHz anyway) in
# blocks of 256 samples (23 ms: the Python of a block is shared by twice as many samples), a filter's coefficient is one lookup in the sine table (no float design),
# the buffers are cleared by kernels, and every layer is built of two to four chains at most.  Several layers play at once (the sum is clipped).
# render() returns the next BLOCK samples as array('h').

import math
from array import array

from . import dsp_int as D
from . import noise_int as NI
from .rng import Rng
from .tables_int import fill_q15, _sine_base

try:
    from . import nature_viper as NV
except ImportError:                                     # not MicroPython: the plain versions below
    NV = None

RATE = 11025
BLOCK = 256
MAXBLIP = 40
MAXOSC = 12
_TWO_PI = 6.283185307179586

LAYERS = ("wind", "sea", "rain", "stream", "fire", "birds", "crickets", "thunder")
SURFACES = ("roof", "leaves", "pavement", "water")
BIRD_KINDS = ("songbird", "dove", "cuckoo", "owl", "mixed")

# what a setting means, with its default (the keys of the Nature tool's screen); a layer is on when its level is above 0
DEFAULTS = {
    "wind_level": 0.0, "wind_force": 0.5, "wind_gust": 0.5,
    "sea_level": 0.0, "sea_period": 8.0, "sea_size": 0.6,
    "rain_level": 0.0, "rain_drops": 0.5, "rain_surface": "roof",
    "stream_level": 0.0, "stream_flow": 0.5,
    "fire_level": 0.0, "fire_crackle": 0.5,
    "birds_level": 0.0, "birds_kind": "songbird", "birds_rate": 8.0,
    "crickets_level": 0.0, "crickets_count": 4,
    "thunder_level": 0.0, "thunder_rate": 2.0, "thunder_distance": 0.6,
}

RANGES = {                                                  # for the Nature screen: the limits of the numeric settings
    "wind_level": (0.0, 1.0), "wind_force": (0.0, 1.0), "wind_gust": (0.0, 1.0),
    "sea_level": (0.0, 1.0), "sea_period": (3.0, 20.0), "sea_size": (0.0, 1.0),
    "rain_level": (0.0, 1.0), "rain_drops": (0.0, 1.0),
    "stream_level": (0.0, 1.0), "stream_flow": (0.0, 1.0),
    "fire_level": (0.0, 1.0), "fire_crackle": (0.0, 1.0),
    "birds_level": (0.0, 1.0), "birds_rate": (0.0, 30.0),
    "crickets_level": (0.0, 1.0), "crickets_count": (1, 8),
    "thunder_level": (0.0, 1.0), "thunder_rate": (0.0, 6.0), "thunder_distance": (0.0, 1.0),
}
OPTIONS = {"rain_surface": SURFACES, "birds_kind": BIRD_KINDS}

# ready-made scenes (what the Nature tool's p / o cycle): the settings that differ from DEFAULTS, every layer not named is off
SCENES = (
    ("Calm Sea", {"sea_level": 0.7}),
    ("Stormy Sea", {"sea_level": 0.9, "sea_period": 6.0, "sea_size": 0.95}),
    ("Beach Wind", {"sea_level": 0.6, "wind_level": 0.35, "wind_force": 0.3}),
    ("Soft Wind", {"wind_level": 0.6, "wind_force": 0.35, "wind_gust": 0.4}),
    ("Howling Wind", {"wind_level": 0.8, "wind_force": 0.8, "wind_gust": 0.8}),
    ("Light Rain", {"rain_level": 0.6, "rain_drops": 0.25}),
    ("Leaf Rain", {"rain_level": 0.65, "rain_surface": "leaves", "wind_level": 0.2, "wind_force": 0.25}),
    ("Downpour", {"rain_level": 0.85, "rain_surface": "pavement", "rain_drops": 0.95}),
    ("Puddles", {"rain_level": 0.6, "rain_surface": "water", "rain_drops": 0.35}),
    ("Brook", {"stream_level": 0.7}),
    ("Trickle", {"stream_level": 0.5, "stream_flow": 0.25}),
    ("Campfire", {"fire_level": 0.7}),
    ("Embers", {"fire_level": 0.6, "fire_crackle": 0.25}),
    ("Dawn Chorus", {"birds_level": 0.7, "birds_rate": 22.0, "wind_level": 0.12, "wind_force": 0.2}),
    ("Cuckoo Wood", {"birds_level": 0.7, "birds_kind": "mixed", "birds_rate": 7.0, "wind_level": 0.18, "wind_force": 0.3}),
    ("Owl Night", {"birds_level": 0.6, "birds_kind": "owl", "birds_rate": 3.0, "crickets_level": 0.35, "wind_level": 0.12, "wind_force": 0.2}),
    ("Cricket Night", {"crickets_level": 0.6, "crickets_count": 6}),
    ("Thunderstorm", {"rain_level": 0.6, "rain_drops": 0.8, "thunder_level": 0.7, "thunder_rate": 3.0, "wind_level": 0.3, "wind_force": 0.5}),
    ("Far Thunder", {"thunder_level": 0.7, "thunder_distance": 0.9, "thunder_rate": 1.5, "rain_level": 0.3, "rain_drops": 0.3}),
    ("Forest Dawn", {"stream_level": 0.4, "stream_flow": 0.35, "birds_level": 0.5, "birds_rate": 14.0, "wind_level": 0.15, "wind_force": 0.25}),
)

# the gain of each layer at level 1: measured over 40 s on the PC, every layer alone at about -18 dBFS RMS (the sparse ones - birds, thunder - lower, with the peaks
# kept below full scale)
TRIM = {"wind": 0.38, "sea": 0.23, "rain": 0.34, "stream": 0.16, "fire": 0.21, "birds": 3.0, "crickets": 3.2, "thunder": 0.6}


# ---- kernels (the plain reference; nature_viper.py replaces them on the device) --------------------------------------------------

def blips_py(buf, n, rec, nrec):
    for r in range(nrec):
        b = r * 8
        if rec[b + 7] == 0:
            continue
        delay = rec[b + 6]
        if delay >= n:
            rec[b + 6] = delay - n
            continue
        y1, y2, c, dc, r2, left = rec[b], rec[b + 1], rec[b + 2], rec[b + 3], rec[b + 4], rec[b + 5]
        k = delay
        while k < n and left > 0:
            y = (((c >> 6) * y1) - r2 * y2) >> 14
            y2 = y1
            y1 = y
            v = buf[k] + y
            buf[k] = 32767 if v > 32767 else (-32767 if v < -32767 else v)
            c += dc
            left -= 1
            k += 1
        rec[b], rec[b + 1], rec[b + 2], rec[b + 5], rec[b + 6] = y1, y2, c, left, 0
        if left <= 0:
            rec[b + 7] = 0


def acc16_py(dst, src, n, g):
    for i in range(n):
        dst[i] += (src[i] * g) >> 10


def to16c_py(dst, src, n):
    for i in range(n):
        v = src[i]
        dst[i] = 32767 if v > 32767 else (-32767 if v < -32767 else v)


def zero16_py(buf, n):
    for i in range(n):
        buf[i] = 0


def svf_py(buf, n, f, q, st, mode):
    low, band = st[0], st[1]
    for i in range(n):
        x = buf[i] << 4
        high = x - low - ((q * (band >> 5)) >> 9)
        band += (f * (high >> 5)) >> 10
        low += (f * (band >> 5)) >> 10
        y = low if mode == 0 else (((q * (band >> 5)) >> 9) if mode == 1 else high)
        y >>= 4
        buf[i] = 32767 if y > 32767 else (-32767 if y < -32767 else y)
    st[0], st[1] = low, band


blips, acc16, to16c, zero16, svf = blips_py, acc16_py, to16c_py, zero16_py, svf_py
if NV is not None:
    blips, acc16, to16c, zero16, svf = NV.blips, NV.acc16, NV.to16c, NV.zero16, NV.svf


class Wander:
    """A smooth random control in [0, 1]: a new target `hz` times a second, a glide towards it; one step per block."""

    def __init__(self, rng, hz):
        self.rng, self.v, self.target, self.left = rng, 0.5, 0.5, 0
        self.period = max(1, int(RATE / BLOCK / max(hz, 0.01)))
        self.glide = 1.0 - math.exp(-3.0 / self.period)

    def step(self):
        if self.left <= 0:
            self.target = self.rng.random()
            self.left = max(1, int(self.period * self.rng.uniform(0.5, 1.5)))
        self.left -= 1
        self.v += self.glide * (self.target - self.v)
        return self.v


class NatureInt:
    """The device's nature source: BLOCK = 256 samples a render() at RATE = 11025 Hz."""

    BLOCK = BLOCK
    RATE = RATE

    def __init__(self, rate=RATE, seed=1):
        self.rng = Rng(seed)
        self.sine = _sine_base()                          # one period of a sine in Q15 (2 KB, shared)
        self.tab = array("h", bytes(2048))                  # (arrays are made from bytes(): a [0] * n list would be a transient 4 KB block on a fragmented heap)
        fill_q15(self.tab, 0, (1.0,))
        self.noise_st = [array("I", [(seed * 2654435761 + 40503 * (k + 1)) & 0xFFFFFFFF or 1]) for k in range(5)]
        self.buf = array("h", bytes(2 * BLOCK))
        self.mix = array("i", bytes(4 * BLOCK))              # the sum of the layers
        self.out = array("h", bytes(2 * BLOCK))
        self.bus = array("i", bytes(4 * BLOCK))              # the oscillators' (birds, crickets)
        self.rec = array("i", bytes(32 * MAXBLIP))      # the blips
        self.orec = array("i", bytes(32 * MAXOSC))      # the oscillators
        self.free_blips = list(range(MAXBLIP))
        self.hp_st = {}                                   # state of the one-pole high-passes
        self.svf_st = {}                                  # state of the state-variable filters
        self.p = dict(DEFAULTS)
        self.blk = 0
        self.w = {}                                       # the wanders
        self.s = {}                                       # the state of each layer
        self.level = {}
        self.configure({})

    # ---- helpers ----------------------------------------------------------------------------------------------------------

    def _noise(self, k):
        NI.fill_white(self.buf, BLOCK, self.noise_st[k])
        return self.buf

    def _svf(self, name, mode, fc, q=0.7):
        """The noise in self.buf through a state-variable filter: fc Hz (below ~fs / 6 = 1800 Hz it is exact, up to ~3 kHz it only drifts a little), quality q."""
        st = self.svf_st.get(name)
        if st is None:
            st = self.svf_st[name] = array("i", [0, 0])
        f = 2 * self.sine[int(fc * 512.0 / RATE) & 1023]
        svf(self.buf, BLOCK, 32767 if f > 32767 else f, int(16384.0 / q), st, mode)

    def _hp(self, name, fc):
        st = self.hp_st.get(name)
        if st is None:
            st = self.hp_st[name] = array("i", [0])
        D.hp1(self.buf, BLOCK, int((1.0 - math.exp(-_TWO_PI * fc / RATE)) * 32768.0), st)

    def _add(self, layer, g):
        """Add self.buf to the mix with the gain g (the layer's level and trim are applied here); g may be up to 8."""
        v = int(self.level[layer] * TRIM[layer] * g * 1024.0)
        acc16(self.mix, self.buf, BLOCK, 8191 if v > 8191 else v)

    def _wander(self, name, hz):
        w = self.w.get(name)
        if w is None:
            w = self.w[name] = Wander(self.rng, hz)
        return w

    def _blip(self, freq, decay_s, amp, delay=0, rise=0.0):
        """One event: a damped sine of `freq` Hz that rings down by 60 dB in decay_s seconds, first sample `amp` (0..1) of full scale."""
        if not self.free_blips:
            return
        freq = min(freq, RATE * 0.45)
        n_life = max(8, int(decay_s * RATE))
        r = math.exp(-6.907755 / n_life)
        ph = freq * 1024.0 / RATE
        i = int(ph) & 1023
        s = self.sine
        c = int(2.0 * r * s[(i + 256) & 1023] * 32.0)               # 2 r cos w in Q20 (the table is Q15)
        dc = 0
        if rise:
            ie = int(min(ph * (1.0 + rise), 1023.0 * 0.45 * 2)) & 1023
            dc = (int(2.0 * r * s[(ie + 256) & 1023] * 32.0) - c) // n_life
        idx = self.free_blips.pop()
        b = idx * 8
        rec = self.rec
        rec[b] = int(amp * s[i])
        rec[b + 1] = 0
        rec[b + 2] = c
        rec[b + 3] = dc
        rec[b + 4] = int(r * r * 16384.0)
        rec[b + 5] = n_life
        rec[b + 6] = delay
        rec[b + 7] = 1

    def _play_blips(self):
        """Clear self.buf, add every live blip into it, and give the finished records back."""
        zero16(self.buf, BLOCK)
        blips(self.buf, BLOCK, self.rec, MAXBLIP)
        rec = self.rec
        free = self.free_blips
        for idx in range(MAXBLIP):
            if rec[idx * 8 + 7] == 0 and idx not in free:
                free.append(idx)

    def _events(self, per_second):
        """How many events fall into this block (a Poisson process: the integer part, then a coin for the rest)."""
        e = per_second * BLOCK / RATE
        k = int(e)
        if self.rng.random() < e - k:
            k += 1
        return k

    # ---- settings ---------------------------------------------------------------------------------------------------------

    def configure(self, p):
        q = self.p
        for k in DEFAULTS:
            if k in p:
                q[k] = p[k]
        self.level = {n: q[n + "_level"] for n in LAYERS}
        self.active = [n for n in LAYERS if self.level[n] > 0.0]

    def reset(self, seed):
        self.rng = Rng(seed)
        self.s = {}
        self.w = {}
        self.free_blips = list(range(MAXBLIP))
        for i in range(0, len(self.rec), 8):
            self.rec[i + 7] = 0
        for i in range(0, len(self.orec), 8):
            self.orec[i + 7] = 0

    # ---- the layers: each adds its sound to self.mix --------------------------------------------------------------------------

    def _wind(self):
        p = self.p
        force = p["wind_force"] + p["wind_gust"] * (self._wander("wind", 0.15).step() - 0.5) * 1.2
        force = min(1.0, max(0.0, force))
        centre = 600.0 * (0.55 + 0.9 * force)
        amp = (force ** 1.6) * 3.0
        d = self._wander("wd", 0.3).step()
        self._noise(0)                                    # two whistling voices that drift apart
        self._svf("w0", 1, centre * (0.8 + 0.4 * d), 2.5)
        self._add("wind", amp)
        self._noise(1)
        self._svf("w1", 1, min(centre * 1.51 * (1.2 - 0.4 * d), 2400.0), 3.0)
        self._add("wind", amp * 0.6)
        self._noise(2)                                    # the rumble
        self._svf("wr", 0, 60.0 + 140.0 * p["wind_force"], 0.7)
        self._add("wind", 6.0 * (force ** 1.3))
        rush = self._wander("wl", 2.0).step()             # leaves: a high hiss in the rushes
        self._noise(3)
        self._hp("wl", 2200.0)
        self._add("wind", 1.0 * (force ** 1.5) * rush * rush * 3.0)

    def _sea(self):
        p, rng = self.p, self.rng
        s = self.s.setdefault("sea", {"t": rng.random() * 4.0, "len": p["sea_period"], "size": 0.7})
        s["t"] += BLOCK / RATE
        if s["t"] >= s["len"]:
            s["t"] -= s["len"]
            s["len"] = max(1.5, p["sea_period"] * (1.0 + 0.3 * rng.uniform(-0.5, 0.5)))
            s["size"] = 1.0 - 0.3 * rng.random() * 0.8
        x = s["t"] / s["len"]
        if x < 0.38:
            e = x / 0.38
            e = e * e * (3.0 - 2.0 * e)
        else:
            e = (1.0 - (x - 0.38) / 0.62) ** 2.2
        wave = e * s["size"] * (0.25 + 0.75 * p["sea_size"])
        self._noise(0)                                    # the body of the wave (and the wash between the waves): a low-pass that opens on the crest
        self._svf("sm", 0, 250.0 + 1700.0 * (0.15 + 0.85 * wave), 0.8)
        self._add("sea", (0.5 + 2.0 * wave) * 2.0)
        self._noise(1)                                    # the deep rumble
        self._svf("sd", 0, 90.0, 0.7)
        self._add("sea", 6.0 * (0.5 + 0.8 * wave))
        near = max(0.0, 1.0 - abs(x - 0.38) / 0.12)       # the foam, and the break of the wave at the crest
        self._noise(2)
        self._hp("sf", 1500.0)
        self._add("sea", 0.5 * (wave ** 3) + 1.5 * near * near * s["size"] * p["sea_size"])
        if x > 0.42:                                      # shingle on the retreat
            for _ in range(self._events(160.0 * ((1.0 - x) / 0.58) ** 1.5)):
                self._blip(1400.0 + 2600.0 * rng.random(), 0.004 + 0.006 * rng.random(), 0.1 + 0.3 * rng.random(), int(rng.random() * BLOCK))
            self._play_blips()
            self._add("sea", 1.0)

    def _rain(self):
        p, rng = self.p, self.rng
        surf = p["rain_surface"]
        lo, hi, ring, clicks, hp = {"roof": (1500.0, 5200.0, 0.006, 0.15, 500.0), "leaves": (700.0, 2600.0, 0.012, 0.55, 300.0),
                                    "pavement": (2500.0, 7000.0, 0.003, 0.7, 700.0), "water": (500.0, 2200.0, 0.030, 0.0, 250.0)}[surf]
        d = p["rain_drops"]
        k = 1.0 + (self._wander("rain", 0.05).step() - 0.5) * 0.5
        self._noise(0)                                    # the hiss
        self._hp("rh", hp)
        self._add("rain", 0.7 * (0.2 + 0.8 * d) * k)
        self._noise(1)                                    # the roar
        self._svf("rr", 0, 300.0, 0.7)
        self._add("rain", 5.0 * d * d * k)
        rise = 0.9 if surf == "water" else 0.0
        for _ in range(self._events(260.0 * d * k)):      # the drops
            size = rng.random() ** 2
            delay = int(rng.random() * BLOCK)
            if rng.random() < clicks:
                self._blip(lo + (hi - lo) * rng.random(), 0.0015 + 0.002 * rng.random(), 0.15 + 0.8 * size, delay)
            else:
                self._blip(lo + (hi - lo) * rng.random() * 0.8, ring * (0.5 + size), 0.15 + 0.7 * size, delay, rise)
        self._play_blips()
        self._add("rain", 3.0)

    def _stream(self):
        p, rng = self.p, self.rng
        f = p["stream_flow"] * (0.8 + 0.4 * self._wander("stream", 0.15).step())
        self._noise(0)
        self._svf("tb", 1, 900.0 + 1500.0 * f, 0.9)
        self._add("stream", 3.0 * f)
        self._noise(1)
        self._svf("tr", 0, 180.0 + 300.0 * f, 0.7)
        self._add("stream", 4.0 * f)
        for _ in range(self._events(100.0 * (0.3 + f))):  # bubbles that glide up in pitch
            fq = 1200.0 * (0.35 + 1.9 * rng.random() ** 1.5)
            self._blip(fq, 0.012 + 0.04 * rng.random() * (900.0 / max(fq, 300.0)), 0.1 + 0.4 * rng.random(), int(rng.random() * BLOCK), 0.5 + 1.2 * rng.random())
        self._play_blips()
        self._add("stream", 1.0)

    def _fire(self):
        p, rng = self.p, self.rng
        c = p["fire_crackle"]
        b = 0.6 + 0.8 * self._wander("fire", 0.3).step()
        self._noise(0)
        self._svf("fr", 0, 220.0, 0.7)
        self._add("fire", 5.0 * b)
        self._noise(1)
        self._hp("fh", 3500.0)
        self._add("fire", 0.25 * c * b)
        for _ in range(self._events(70.0 * c * (0.7 + 0.3 * b))):          # crackles: very short ringing sparks of every colour
            self._blip(1200.0 + 3700.0 * rng.random(), 0.0015 + 0.005 * rng.random(), (0.05 + 0.6 * rng.random() ** 3) * (0.4 + c), int(rng.random() * BLOCK))
        for _ in range(self._events(2.0 * c)):                              # a pop
            self._blip(700.0 + 1800.0 * rng.random(), 0.012 + 0.02 * rng.random(), 0.3 + 0.4 * rng.random(), int(rng.random() * BLOCK))
        self._play_blips()
        self._add("fire", 1.0)

    # ---- birds and crickets: sines from the oscillator records ------------------------------------------------------------------

    def _osc(self, freq, amp0, amp1, phase=0):
        """Start an oscillator record (Q16 phase, step in table units, amplitude Q24 gliding): its index, or -1."""
        o = self.orec
        for idx in range(MAXOSC):
            if o[idx * 8 + 7] == 0:
                b = idx * 8
                o[b], o[b + 1], o[b + 2] = 0, 0, phase
                o[b + 3] = int(freq * 1024.0 / RATE * 65536.0)
                o[b + 4] = int(amp0 * 16777216.0)
                o[b + 5] = int((amp1 - amp0) / BLOCK * 16777216.0)
                o[b + 6], o[b + 7] = 0, 1
                return idx
        return -1

    def _render_oscs(self, layer, g):
        D.zero32(self.bus, BLOCK)
        D.osc_parts(self.bus, self.tab, self.orec, MAXOSC, BLOCK, 0)
        D.mix32(self.mix, self.bus, BLOCK, int(self.level[layer] * TRIM[layer] * g * 1024.0))

    def _birds(self):
        p, rng = self.p, self.rng
        s = self.s.setdefault("birds", {"notes": [], "next": int(RATE * 1.0)})
        s["next"] -= BLOCK
        if s["next"] <= 0 and p["birds_rate"] > 0.0:
            length = self._schedule_call(s["notes"])
            s["next"] = length + int(RATE * 60.0 / p["birds_rate"] * rng.uniform(0.3, 1.7))
        o = self.orec
        keep = []
        for nt in s["notes"]:                              # [delay, left, length, f0, f1, amp, vibrato, oscillator index]
            delay, left, length, f0, f1, amp, vib = nt[0], nt[1], nt[2], nt[3], nt[4], nt[5], nt[6]
            if delay >= BLOCK:
                nt[0] = delay - BLOCK
                keep.append(nt)
                continue
            x0 = 1.0 - left / length
            m = min(BLOCK - delay, left)
            x1 = x0 + m / length
            e0 = math.sin(math.pi * min(x0, 1.0)) ** 0.6
            e1 = math.sin(math.pi * x1) ** 0.6 if x1 < 1.0 else 0.0
            xm = (x0 + x1) * 0.5
            f = f0 + (f1 - f0) * xm
            if vib:
                f *= 1.0 + 0.01 * math.sin(_TWO_PI * vib * xm * length / RATE)
            idx = nt[7]
            if idx < 0:
                idx = nt[7] = self._osc(f, e0 * amp, e1 * amp, int(rng.random() * 1024) << 16)
                if idx >= 0 and delay:
                    o[idx * 8 + 6] = delay
            elif idx >= 0:
                b = idx * 8
                o[b + 3] = int(f * 1024.0 / RATE * 65536.0)
                o[b + 4] = int(e0 * amp * 16777216.0)
                o[b + 5] = int((e1 - e0) * amp / BLOCK * 16777216.0)
            nt[0], nt[1] = 0, left - m
            if nt[1] > 0:
                keep.append(nt)
            elif idx >= 0:
                o[idx * 8 + 7] = 0                         # the note is over: its oscillator is free
        s["notes"] = keep
        self._render_oscs("birds", 0.3)

    def _schedule_call(self, notes):
        """One call of a bird: its notes are queued (with the delays that space them), the length of the whole call in samples is returned."""
        p, rng = self.p, self.rng
        kind = p["birds_kind"]
        if kind == "mixed":
            kind = rng.choice(("songbird", "songbird", "songbird", "dove", "cuckoo", "owl"))
        t = 0

        def note(at, seconds, f0, f1, amp, vib=0.0):
            n = int(seconds * RATE)
            notes.append([at, n, n, f0, f1, amp, vib, -1])
            return at + n
        if kind == "songbird":
            base = 2800.0 * rng.uniform(0.7, 1.3)
            for _ in range(rng.randint(3, 7)):
                f0 = base * rng.uniform(0.8, 1.25)
                f1 = f0 * rng.choice((0.6, 0.75, 1.3, 1.6, 1.0))
                if rng.random() < 0.25:
                    for _k in range(rng.randint(3, 5)):
                        t = note(t, 0.025, f0, f0 * 1.15, rng.uniform(0.5, 1.0)) + int(RATE * 0.015)
                else:
                    t = note(t, rng.uniform(0.04, 0.13), f0, f1, rng.uniform(0.5, 1.0)) + int(RATE * rng.uniform(0.04, 0.16))
        elif kind == "dove":
            base = 490.0
            t = note(t, 0.18, base * 0.9, base, 0.6) + int(RATE * 0.12)
            for _ in range(3):
                t = note(t, 0.3, base, base * 0.92, 0.9, 5.0) + int(RATE * 0.12)
        elif kind == "cuckoo":
            base = 700.0
            t = note(t, 0.32, base * 1.25, base * 1.2, 0.9) + int(RATE * 0.1)
            t = note(t, 0.45, base, base * 0.97, 0.9)
        else:
            base = 350.0
            t = note(t, 0.4, base * 1.1, base, 0.9) + int(RATE * 0.25)
            t = note(t, 0.28, base, base * 0.9, 0.7) + int(RATE * 0.14)
            t = note(t, 0.6, base * 0.95, base * 0.85, 0.8)
        return t

    def _crickets(self):
        p, rng = self.p, self.rng
        n = max(1, min(8, int(p["crickets_count"])))
        s = self.s.get("crickets")
        if s is None or len(s) != n:
            for c in (s or ()):
                if c["idx"] >= 0:
                    self.orec[c["idx"] * 8 + 7] = 0
            s = self.s["crickets"] = [{"t": rng.random() * 2.0, "f": rng.uniform(0.93, 1.07), "v": rng.uniform(0.85, 1.15), "g": rng.uniform(0.6, 1.0),
                                       "chirps": rng.randint(3, 5), "idx": -1} for _ in range(n)]
        o = self.orec
        for c in s:
            cycle = 1.0 / (1.6 * c["v"])
            pulse = 1.0 / (32.0 * c["v"])
            burst = pulse * c["chirps"]
            t0 = c["t"]
            t1 = t0 + BLOCK / RATE
            c["t"] = t1 - cycle if t1 >= cycle else t1
            e0 = math.sin(math.pi * ((t0 % pulse) / pulse)) ** 2 if t0 < burst else 0.0
            e1 = math.sin(math.pi * ((t1 % pulse) / pulse)) ** 2 if t1 < burst else 0.0
            amp = c["g"] * 0.12
            if c["idx"] < 0:
                c["idx"] = self._osc(4300.0 * c["f"], e0 * amp, e1 * amp, int(rng.random() * 1024) << 16)
            else:
                b = c["idx"] * 8
                o[b + 4] = int(e0 * amp * 16777216.0)
                o[b + 5] = int((e1 - e0) * amp / BLOCK * 16777216.0)
        self._render_oscs("crickets", 1.0)

    def _thunder(self):
        p, rng = self.p, self.rng
        s = self.s.setdefault("thunder", {"claps": [], "next": int(RATE * 2.0)})
        far = p["thunder_distance"]
        if p["thunder_rate"] > 0.0:
            s["next"] -= BLOCK
            if s["next"] <= 0:
                length = RATE * (3.0 + 7.0 * far + 4.0 * rng.random())
                surges = [(rng.uniform(0.03, 0.8) if k else 0.04, rng.uniform(0.06, 0.2), rng.uniform(0.35, 1.0) * (0.7 ** k)) for k in range(rng.randint(2, 5))]
                s["claps"].append([0, length, int(RATE * far * 1.5 * rng.random()), surges])
                s["next"] = int(RATE * 60.0 / p["thunder_rate"] * rng.uniform(0.4, 1.6))
        if not s["claps"]:
            return
        env = 0.0
        crack = 0.0
        keep = []
        for cl in s["claps"]:
            age, length, delay, surges = cl
            if delay >= BLOCK:
                cl[2] = delay - BLOCK
                keep.append(cl)
                continue
            x = age / length
            e = 0.0
            for centre, width, height in surges:
                d = (x - centre) / width
                if -3.0 < d < 3.0:
                    e += height * math.exp(-0.5 * d * d)
            env += e * (1.0 - x) ** 1.3
            if x < 0.06:
                crack += (1.0 - far) * math.exp(-x * 90.0)
            cl[0] = age + BLOCK - delay
            cl[2] = 0
            if cl[0] < length:
                keep.append(cl)
        s["claps"] = keep
        self._noise(0)
        self._svf("ha", 0, 300.0 - 200.0 * far, 0.7)
        self._add("thunder", min(env, 3.0) * 6.0 * (1.0 - 0.6 * far))
        if crack > 0.01:
            self._noise(1)
            self._svf("hc", 1, 1500.0 - 900.0 * far, 0.8)
            self._add("thunder", min(crack, 1.5) * 1.6)

    # ---- the block ----------------------------------------------------------------------------------------------------------

    def render(self, out=None):
        D.zero32(self.mix, BLOCK)
        for name in self.active:
            getattr(self, "_" + name)()
        self.blk += 1
        out = self.out if out is None else out
        to16c(out, self.mix, BLOCK)
        return out
