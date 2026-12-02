# lofi_int.py - the lo-fi / ambient music on the device: the composer of ambient.AmbientSource with an integer audio path
#
#   voices   Q15 wavetables (one shared array('h')), Q16 phase, Q24 amplitude, rendered by dsp_int.osc_parts into three int32 buses
#   path     pad bus -> one-pole low-pass -> mix with the lead -> int16 -> reverb -> + bass -> level -> high-pass -> saturation -> bit crush
#            -> low-pass -> crackle -> hiss          (the order of Engine._block, with dsp_int / noise_int kernels; the high-pass is a
#            one-pole like the float engine's, always on)
#   quality  always "lite": 10 voices, one oscillator per pad note, two partials per lead note, no echo (what the device can afford)
#
# The notes, their timing and their random parts come from the very same code and the very same random stream as the float engine
# (the Rng children are handed out in Engine's order), so for one seed the two play the same music and differ only by the arithmetic.
# render() returns BLOCK = 128 samples as array('h') (or fills the caller's buffer): the speaker's volume replaces the engine's volume.
#
# Cost on the device is what shaped it: float operations are slow there (every float is a heap object), so the voices' parts live in
# records that ONE viper call per block renders (dsp_int.osc_parts), and the Python side only recomputes a voice's amplitude line every
# SEG blocks.

import math
from array import array

from . import dsp_int as D
from . import noise_int as NI
from .ambient import AmbientSource, Voice, _PADS
from .consts import CRACKLE_MAX_PER_S, CRACKLE_PEAK, lofi_effective
from .dsp import Biquad
from .rng import Rng
from .tables_int import fill_q15

TRIM = 0.7                                          # the engine's trim of the music layer (it brings it to about -17 dBFS RMS)
_TWO_PI = 6.283185307179586
BLOCK = 128
SEG = 4                                             # a lead note's amplitude line is recomputed every SEG blocks (every block while it attacks)
SEG_LONG = 8                                        # a pad's or the bass's: they change slowly
MAXREC = 48                                         # records (parts of voices) at once: up to 14 voices of at most 3 parts, and fading ones
NTAB = 8                                            # wavetable slots in the shared table array
Q24 = 16777216.0


class VoiceInt(Voice):
    """A voice whose parts live in records of LofiInt.rec: the batch kernel renders them all in one call per block, advancing their phase
    and amplitude itself.  This object only does the slow, float part once per SEG blocks: where the amplitude is going (the envelope of
    the voice times the decay of each part) as a straight line segment, and writes it into the records.  Float operations are costly on
    the device (every float is a heap object), so a block in which nothing changes costs this voice almost nothing.

    Parts (from the composer): [table offset, phase, step (table units), gain, decay per sample]; here the phase and step become integers
    (Q16 table units) and two more fields follow: the decay over SEG blocks and over one block."""

    __slots__ = ("owner", "recs", "seg", "segn", "dec_seg", "rel_seg", "off0", "dying", "first")

    def __init__(self, owner, bus, parts, att_s, dec_per_s, rel_s, gain, delay, rate):
        Voice.__init__(self, bus, parts, att_s, dec_per_s, rel_s, gain, delay, rate)
        self.owner = owner
        self.recs = None
        self.seg = 0
        self.dying = False
        self.segn = SEG if bus == "lead" else SEG_LONG
        self.dec_seg = self.dec ** (BLOCK * self.segn)
        self.rel_seg = self.rel ** (BLOCK * self.segn)
        for p in parts:
            p[1] = int(p[1] * 65536.0) & 0x3FFFFFF            # 1024 table points << 16
            p[2] = int(p[2] * 65536.0 + 0.5)
            p.append(p[4] ** (BLOCK * self.segn))

    def _activate(self, off):
        o = self.owner
        rec = o.rec
        busoff = 0 if self.bus == "pad" else (BLOCK if self.bus == "lead" else 2 * BLOCK)
        self.recs = []
        for p in self.parts:
            idx = o.alloc()
            self.recs.append(idx)
            if idx >= 0:
                b = idx * 8
                rec[b] = busoff
                rec[b + 1] = p[0]
                rec[b + 2] = p[1]
                rec[b + 3] = p[2]
                rec[b + 4] = 0
                rec[b + 5] = 0
                rec[b + 6] = off
                rec[b + 7] = 1
        self.first = True
        self.off0 = off

    def _refresh(self, n):
        """Where the amplitude goes over the next span of samples, as a line: written into the records."""
        st = self.stage
        # a segment of SEG blocks, except in the first block of a note (it may start inside it) and while a SHORT attack is still going on
        # (a lead note's 2-6 ms attack needs the amplitude line recomputed every block; a pad's 3 s attack does not)
        full = not self.first and (st != 0 or self.att * self.segn * n < 0.25)
        span = (self.segn * n if full else (n - self.off0 if self.first else n))
        a0 = self.amp
        if st == 0:
            a1 = a0 + self.att * span
            if a1 >= 1.0:
                a1 = 1.0
                self.stage = 1
        elif st == 1:
            a1 = a0 * (self.dec_seg if span == self.segn * n else self.dec ** span)
        else:
            a1 = a0 * (self.rel_seg if span == self.segn * n else self.rel ** span)
        self.amp = a1
        rec = self.owner.rec
        k = self.gain * Q24
        parts = self.parts
        recs = self.recs
        for i in range(len(parts)):
            p = parts[i]
            idx = recs[i]
            g0 = p[3]
            g1 = g0 * (p[5] if span == self.segn * n else p[4] ** span)
            p[3] = g1
            if idx >= 0:
                s0 = int(a0 * g0 * k)
                s1 = int(a1 * g1 * k)
                b = idx * 8
                rec[b + 4] = s0
                rec[b + 5] = (s1 - s0) // span
        self.seg = self.segn if full else 1
        self.first = False
        if st != 0 and a1 < 1e-4:
            self.dying = True

    def tick(self, n):
        """Called once per block.  False when the voice is over (its records are freed)."""
        if self.delay >= n:
            self.delay -= n
            return True
        if self.recs is None:
            off = self.delay
            self.delay = 0
            self._activate(off)
        if self.seg <= 0:
            if self.dying:
                self.free()
                return False
            self._refresh(n)
        self.seg -= 1
        return True

    def free(self):
        if self.recs is not None:
            self.owner.release(self.recs)
            self.recs = None
        self.dying = True


class LofiInt(AmbientSource):
    BLOCK = BLOCK

    def voice_class(self, bus, parts, att_s, dec_per_s, rel_s, gain, delay, rate):
        return VoiceInt(self, bus, parts, att_s, dec_per_s, rel_s, gain, delay, rate)

    def __init__(self, rate, seed=1):
        root = Rng(seed)
        composer = root.child()                     # Engine's order: the music, noise, wind, sea, rain, then the master chain
        for _ in range(4):
            root.child()
        self.master = root.child()                  # the flutter only; the noise sources follow, as in Engine
        crackle_rng = root.child()
        hiss_rng = root.child()
        self._init_state(rate, composer)
        n = self.BLOCK
        self.buses = array("i", [0] * (3 * n))      # pad, lead, bass one after the other: the batch kernel fills all three
        mv = memoryview(self.buses)
        self.pad, self.lead, self.bass = mv[0:n], mv[n:2 * n], mv[2 * n:3 * n]
        self.mixb = array("i", [0] * n)
        self.tabs = array("h", bytes(2 * NTAB * 1024))            # (not [0] * 8192: that temporary list alone is 32 KB of the device heap)
        self.tab_off = {}
        self.rec = array("i", [0] * (8 * MAXREC))
        self.free_recs = list(range(MAXREC))
        self.nrec = 0
        self.buf = array("h", [0] * n)
        self.pad_st = array("i", [0])
        self.pad_a = 8192
        self.rev = D.ReverbInt(rate)
        self.helper = Biquad()
        self.hp_st = array("i", [0])                # the master high-pass: a one-pole, always on (as the float engine's)
        self.hp_a = 0
        self.lp = (array("i", [0] * 5), array("i", [0] * 4))
        self.lp_on = False
        self.crush_st = array("i", [0, 0])
        self.hiss_st = array("I", [hiss_rng.s])                    # the noise sources are kernels with their own xorshift state
        self.crackle_st = array("I", [crackle_rng.s])
        self.crackle_bs = array("i", [0, 16384])                      # the burst going on: its size and its decay
        self.crack_prob = 0
        self.crack_scale = 0
        self.dq = 0
        self.pm_i = 0
        self.wow_ph = 0.0
        self.flutter = 0.0
        self.flutter_to = 0.0
        self.g_prev = 0
        self.level = 0.0
        self.g_pad = self.g_lead = self.g_bass = 0
        self.lo = None

    def reset(self, seed):
        """Start the music over from its first chord with a new seed, reusing the arrays (the wavetables alone are 16 KB of heap)."""
        settings = self.p
        for v in list(self.voices):
            v.free()
        root = Rng(seed)
        composer = root.child()
        for _ in range(4):
            root.child()
        self.master = root.child()
        crackle_rng = root.child()
        hiss_rng = root.child()
        self._init_state(self.rate, composer)
        for i in range(len(self.rec)):
            self.rec[i] = 0
        self.free_recs = list(range(MAXREC))
        self.nrec = 0
        rv = self.rev.rv
        for i in range(6, 16):                      # the reverb's positions and filter states; the delay lines are cleared too
            rv[i] = 0
        lines = self.rev.lines
        for i in range(len(lines)):
            lines[i] = 0
        for arr in (self.pad_st, self.hp_st, self.crush_st):
            for i in range(len(arr)):
                arr[i] = 0
        for i in range(len(self.lp[1])):
            self.lp[1][i] = 0
        self.hiss_st[0] = hiss_rng.s
        self.crackle_st[0] = crackle_rng.s
        self.crackle_bs[0], self.crackle_bs[1] = 0, 16384
        self.g_prev = 0
        self.wow_ph = self.flutter = self.flutter_to = 0.0
        self.pm_i = 0
        self.dq = 0
        if settings is not None:
            self.configure(settings)

    # ---- records and wavetables -------------------------------------------------------------------------------------------

    def alloc(self):
        if not self.free_recs:
            return -1
        i = min(self.free_recs)
        self.free_recs.remove(i)
        if i + 1 > self.nrec:
            self.nrec = i + 1
        return i

    def release(self, recs):
        for i in recs:
            if i >= 0:
                self.rec[i * 8 + 7] = 0
                self.free_recs.append(i)

    def _tab(self, name, harmonics):
        off = self.tab_off.get(name)
        if off is None:
            off = len(self.tab_off) * 1024
            fill_q15(self.tabs, off, harmonics)
            self.tab_off[name] = off
        return off

    def _sine(self):
        return self._tab("sine", (1.0,))

    def _pad_table(self, name):
        return self._tab("pad_" + name, _PADS[name])

    def _start_voice(self, voice):
        before = list(self.voices)
        ok = AmbientSource._start_voice(self, voice)
        for v in before:                            # the voices the cap threw out give their records back
            if v not in self.voices:
                v.free()
        return ok

    # ---- settings ---------------------------------------------------------------------------------------------------------

    def _set_biquad(self, slot, kind, f0):
        h = self.helper
        h.set(kind, f0, self.rate, 0.707)
        c = slot[0]
        c[0], c[1], c[2], c[3], c[4] = (int(round(v * 16384.0)) for v in (h.b0, h.b1, h.b2, h.a1, h.a2))

    def configure(self, p):
        """p: the full settings dict (params.validate).  Only the music and the lo-fi settings are used; quality is always lite."""
        self._configure_music(p)
        self.lite = True
        self.rev.set(p["reverb_mix"], p["reverb_size"], p["reverb_damp"])
        fc = 250.0 + 5500.0 * p["pad_bright"] ** 2
        self.pad_a = max(1, min(8192, int((1.0 - math.exp(-_TWO_PI * min(fc, self.rate * 0.45) / self.rate)) * 8192.0)))
        lo = self.lo = lofi_effective(p)
        self.hp_a = max(1, min(4000, int((1.0 - math.exp(-_TWO_PI * lo["hp"] / self.rate)) * 32768.0)))
        self.lp_on = lo["cutoff"] < 10900.0
        if self.lp_on:
            self._set_biquad(self.lp, "lowpass", lo["cutoff"])
        self.crack_prob = int(lo["crackle"] * lo["crackle_density"] * CRACKLE_MAX_PER_S / self.rate * 16777216.0)       # pops per sample, Q24
        self.crack_scale = int(CRACKLE_PEAK * lo["crackle_level"] * 32768.0)                                  # the biggest pop
        self.g_pad = int(p["pad_level"] * 1024)
        self.g_lead = int(p["lead_level"] * 1024)
        self.g_bass = int(p["bass_level"] * 0.6 * 1024)
        self.level = p["amb_level"] * TRIM

    # ---- rendering --------------------------------------------------------------------------------------------------------

    def _pitch(self, n):
        """Tape wow and flutter: the pitch factor for the next n samples (Engine._block computes it every block; here it is done every
        4 blocks - it is a handful of float operations, which are slow on the device, and the pitch moves by a fraction of a cent between)."""
        lo = self.lo
        self.wow_ph += _TWO_PI * lo["wow_rate"] * n / self.rate
        if self.wow_ph > _TWO_PI:
            self.wow_ph -= _TWO_PI
            self.flutter_to = self.master.random() * 2.0 - 1.0
        self.flutter += min(1.0, 0.15 * n / BLOCK) * (self.flutter_to - self.flutter)
        return 2.0 ** ((lo["wow"] * math.sin(self.wow_ph) + lo["flutter"] * self.flutter) / 1200.0)

    def render(self, out=None):
        n = BLOCK
        buf = self.buf if out is None else out
        lo = self.lo
        self._compose(n)
        D.zero32(self.buses, 3 * n)
        if self.pm_i <= 0:
            self.dq = int((self._pitch(4 * n) - 1.0) * 65536.0)
            self.pm_i = 4
        self.pm_i -= 1
        keep = []
        for v in self.voices:
            if v.seg > 0 and v.recs is not None:        # its amplitude line is still valid: nothing to do for this block
                v.seg -= 1
                keep.append(v)
            elif v.tick(n):
                keep.append(v)
        self.voices = keep
        D.osc_parts(self.buses, self.tabs, self.rec, self.nrec, n, self.dq)
        self.t += n
        D.mixdown(buf, self.pad, self.lead, n, self.g_pad, self.g_lead, self.pad_a, self.pad_st)
        self.rev.process(buf, n)
        g = int(min(self.level * 65536.0, 524287.0))
        D.master1(buf, self.bass, n, self.g_bass, self.g_prev, (g - self.g_prev) // n, self.hp_a, self.hp_st)
        self.g_prev = g
        k = int(lo["drive"] * 3.0 * 1024.0)
        shift = 16 - lo["bits"]
        if k > 0 or shift > 0 or lo["srr"] > 1:
            D.shape(buf, n, k, shift, lo["srr"], self.crush_st)
        if self.crack_prob > 0 and self.crack_scale > 0:      # before the tone filter, which takes the edge off the pops
            D.crackle(buf, n, self.crackle_st, self.crackle_bs, self.crack_prob, self.crack_scale)
        if self.lp_on:
            NI.biquad(buf, n, self.lp[0], self.lp[1])
        if lo["hiss"] > 0.0:
            D.hiss(buf, n, self.hiss_st, int(lo["hiss"] * 0.04 * 32768.0))
        return buf
