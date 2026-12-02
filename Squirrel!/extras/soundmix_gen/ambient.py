# ambient.py - the ambient music generator
#
# Three layers, all made of additive/wavetable voices (cheap on a small CPU):
#   pad   long chord notes, two slightly detuned oscillators each, slow attack and release
#   lead  single notes (bell, pluck, keys ...), each partial with its own decay
#   bass  a soft sine on the chord root
# A composer decides *what* to play from the settings: the scale and key, a chord progression that wanders as much as
# the user wants, and - depending on the mode - a random trickle of notes (drift, drone), arpeggios (arp), strummed
# chord stabs on a swung beat (chords) or a sparse melody (music_box).  Everything random comes from one Rng.
#
# Control runs once per block (BLOCK samples); notes start at an exact sample inside the block.

import math
import sys

from . import fixed
from .dsp import Delay, OnePole, Reverb, onepole_coef
from .consts import MIX_LEADS, NOTES, SCALES

BLOCK = 128
TS = 1024                                       # wavetable size
TMASK = TS - 1

_tables = {}


def table(name, harmonics):
    """A wavetable of one period: the sum of the given harmonic amplitudes, normalised to a peak of 1."""
    t = _tables.get(name)
    if t is None:
        t = [0.0] * TS
        for h, a in enumerate(harmonics, 1):
            if a:
                w = 2.0 * math.pi * h / TS
                for i in range(TS):
                    t[i] += a * math.sin(w * i)
        peak = max(abs(x) for x in t) or 1.0
        t = [x / peak for x in t]
        _tables[name] = t
    return t


_MP = sys.implementation.name == "micropython"
SINE = None if _MP else table("sine", [1.0])           # a float table is 20 KB of heap on the device: built there only when asked for


def sine_table():
    return SINE if SINE is not None else table("sine", [1.0])

# pad instruments: the harmonics of their wavetable
_PADS = {
    "warm":    [1.0, 0.45, 0.25, 0.12, 0.06, 0.03],
    "glass":   [1.0, 0.0, 0.4, 0.0, 0.3, 0.0, 0.15, 0.0, 0.1],
    "strings": [1.0 / h for h in range(1, 11)],
    "organ":   [1.0, 0.8, 0.6, 0.0, 0.4, 0.0, 0.0, 0.2],
    "choir":   [1.0, 0.5, 0.9, 0.4, 0.7, 0.3, 0.15, 0.1, 0.05],
    "sine":    [1.0],
    "analog":  [1.0 / h for h in range(1, 15)],                                                     # a saw: bright and buzzy
    "brass":   [1.0, 0.9, 0.8, 0.65, 0.5, 0.4, 0.3, 0.2, 0.15, 0.1],
    "cello":   [1.0, 0.7, 0.5, 0.55, 0.35, 0.3, 0.2, 0.15, 0.1, 0.07, 0.05],
    "reed":    [1.0, 0.0, 0.6, 0.0, 0.35, 0.0, 0.2, 0.0, 0.12],                                    # odd harmonics: a clarinet
    "flute":   [1.0, 0.12, 0.05, 0.02],
    "shimmer": [1.0, 0.0, 0.45, 0.0, 0.0, 0.3, 0.0, 0.0, 0.0, 0.2, 0.0, 0.0, 0.0, 0.0, 0.12],     # stacked fifths and octaves
}

# lead instruments: partials (ratio, gain, decay scale, table name or None = sine) and the attack in seconds
_LEADS = {
    "bell":      ([(1.0, 1.0, 1.0, None), (2.76, 0.5, 0.6, None), (5.4, 0.25, 0.35, None), (8.93, 0.12, 0.2, None)], 0.002),
    "pluck":     ([(1.0, 1.0, 1.0, "warm"), (2.0, 0.5, 0.4, None), (3.0, 0.3, 0.25, None)], 0.002),
    "keys":      ([(1.0, 1.0, 1.0, None), (2.0, 0.35, 0.6, None), (4.0, 0.12, 0.3, None), (7.0, 0.08, 0.12, None)], 0.006),
    "music_box": ([(1.0, 1.0, 1.0, None), (4.01, 0.4, 0.3, None), (6.3, 0.22, 0.15, None)], 0.002),
    "sine":      ([(1.0, 1.0, 1.0, None)], 0.01),
    # The first two partials carry the character: the device's lite quality plays only those.
    "harp":      ([(1.0, 1.0, 1.0, "warm"), (2.0, 0.45, 0.5, None), (3.0, 0.3, 0.3, None), (4.0, 0.18, 0.2, None), (5.0, 0.1, 0.12, None)], 0.002),
    "kalimba":   ([(1.0, 1.0, 1.0, None), (5.43, 0.35, 0.18, None), (2.0, 0.12, 0.4, None)], 0.002),
    "marimba":   ([(1.0, 1.0, 0.7, None), (3.9, 0.45, 0.12, None), (9.2, 0.12, 0.05, None)], 0.002),
    "epiano":    ([(1.0, 1.0, 1.0, None), (2.0, 0.45, 0.55, None), (7.0, 0.12, 0.08, None)], 0.004),
    "celesta":   ([(1.0, 1.0, 1.0, None), (4.0, 0.35, 0.25, None), (6.0, 0.12, 0.12, None)], 0.002),
    "vibes":     ([(1.0, 1.0, 1.0, None), (4.0, 0.4, 0.4, None), (10.0, 0.1, 0.1, None)], 0.004),
    "guitar":    ([(1.0, 1.0, 1.0, "warm"), (2.0, 0.6, 0.5, None), (3.0, 0.4, 0.35, None), (4.0, 0.22, 0.25, None), (5.0, 0.12, 0.15, None)], 0.002),
    "flute":     ([(1.0, 1.0, 1.0, None), (2.0, 0.12, 0.8, None), (3.0, 0.04, 0.6, None)], 0.06),
}


def _cents(c):
    return 2.0 ** (c / 1200.0)


def midi_hz(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


class Voice:
    """One note: an envelope and a few partials.  parts = [[table, phase, inc, gain, gain_per_sample], ...]"""

    __slots__ = ("parts", "amp", "stage", "att", "dec", "rel", "gain", "delay", "bus")

    def __init__(self, bus, parts, att_s, dec_per_s, rel_s, gain, delay, rate):
        self.bus = bus
        self.parts = parts
        self.amp = 0.0
        self.stage = 0                                  # 0 attack, 1 hold / decay, 2 release
        self.att = 1.0 / max(1.0, att_s * rate)
        self.dec = dec_per_s ** (1.0 / rate)
        self.rel = (10.0 ** (-4.0 / max(0.05, rel_s))) ** (1.0 / rate)       # -80 dB over rel_s seconds
        self.gain = gain
        self.delay = delay

    def release(self):
        if self.stage < 2:
            self.stage = 2

    def _advance(self, n):
        """Move the envelope over one block.  (first sample, samples, amp at the start, amp at the end), or None while
        the note still waits for its start."""
        off = self.delay
        if off >= n:
            self.delay = off - n
            return None
        self.delay = 0
        m = n - off
        a0 = self.amp
        st = self.stage
        if st == 0:
            a1 = a0 + self.att * m
            if a1 >= 1.0:
                a1 = 1.0
                self.stage = 1
        elif st == 1:
            a1 = a0 * self.dec ** m
        else:
            a1 = a0 * self.rel ** m
        self.amp = a1
        return off, m, a0, a1

    def alive(self):
        return not (self.stage > 0 and self.amp < 1e-4)

    def render(self, buf, n, pm):
        """Add n samples into buf (floats).  False when the note has died.  The reference implementation."""
        adv = self._advance(n)
        if adv is None:
            return True
        off, m, a0, a1 = adv
        for part in self.parts:
            tab, ph, inc, g, gps = part
            g1 = g * gps ** m
            s0 = a0 * g * self.gain
            ds = (a1 * g1 * self.gain - s0) / m
            inc *= pm
            for k in range(off, n):
                buf[k] += tab[int(ph) & TMASK] * s0
                ph += inc
                s0 += ds
            part[1] = ph % TS
            part[3] = g1
        return self.alive()

    def render_fixed(self, bus, n, pm):
        """The same into an integer bus (fixed.py): the control math stays float, the per-sample loop is all ints."""
        adv = self._advance(n)
        if adv is None:
            return True
        off, m, a0, a1 = adv
        for part in self.parts:
            tab, ph, inc, g, gps = part
            g1 = g * gps ** m
            s0 = a0 * g * self.gain
            s1 = a1 * g1 * self.gain
            ph = fixed.osc_add(bus, fixed.int_table(tab), int(ph * 65536.0) & fixed.PHASE_MASK, int(inc * pm * 65536.0 + 0.5),
                               int(s0 * fixed.Q24), int((s1 - s0) * fixed.Q24 / m), off, n)
            part[1] = ph / 65536.0
            part[3] = g1
        return self.alive()


class AmbientSource:
    voice_class = Voice                                 # the device's subclass uses a cheaper voice (lofi_int.VoiceInt)

    def __init__(self, rate, rng, fixed_point=False):
        self._init_state(rate, rng)
        self.fixed_point = fixed_point                  # voices rendered by the integer loop (fixed.py)
        self.delay = Delay(rate)
        self.reverb = Reverb(rate)
        self.pad_lp = OnePole(0.1)

    def _init_state(self, rate, rng):
        """The composer's state (no float effects: the device's subclass builds its own integer ones)."""
        self.rate, self.rng = rate, rng
        self.p = None
        self.voices = []
        self.t = 0                                      # samples since the start
        self.chord_at = 0                               # sample of the next chord change
        self.deg = 0                                    # root degree of the current chord
        self.cycle_i = 0
        self.chord = [0, 2, 4, 6]                       # degrees of the current chord
        self.mel = 3                                    # the melody's current degree
        self.pulse_at = 0
        self.pulse_i = 0
        self.arp_i = 0
        self.arp_dir = 1
        self.shape = None                               # what the harmony depends on: a change restarts the chord
        self.first = True
        self.lite = False
        self.scale = SCALES["minor"]
        self.root = 48
        self.pad_buf = self.lead_buf = self.bass_buf = None

    # ---- settings --------------------------------------------------------------------------------------------------

    # ---- the wavetables: float lists here, Q15 arrays in the device's subclass (lofi_int.py) ----------------------------

    def _sine(self):
        return sine_table()

    def _pad_table(self, name):
        return table("pad_" + name, _PADS[name])

    def configure(self, p):
        self._configure_music(p)
        self.delay.set(p["delay_time"], p["delay_fb"], 0.0 if self.lite else p["delay_mix"], p["delay_tone"])
        self.reverb.set(p["reverb_mix"], p["reverb_size"], p["reverb_damp"])
        self.pad_lp.a = onepole_coef(250.0 + 5500.0 * p["pad_bright"] ** 2, self.rate)

    def _configure_music(self, p):
        self.p = p
        self.scale = SCALES[p["amb_scale"]]
        self.root = 12 * (p["amb_octave"] + 1) + NOTES.index(p["amb_key"])
        shape = (p["amb_mode"], p["amb_key"], p["amb_scale"], p["amb_octave"], p["amb_chord_size"])
        if shape != self.shape:
            self.shape = shape
            self.chord_at = self.t                      # a new chord at the next block
            self.pulse_at = self.t
            self.pulse_i = 0
            self.cycle_i = 0
            self.deg = 0
            self.first = True
        self.lite = p["amb_quality"] == "lite"          # what the device can afford: few voices, no echo

    # ---- harmony ---------------------------------------------------------------------------------------------------

    def _midi(self, degree):
        """The MIDI note of a scale degree counted from the key's root (negative = below)."""
        L = len(self.scale)
        octave, idx = divmod(degree, L)
        return self.root + 12 * octave + self.scale[idx]

    def _next_root(self):
        p, rng = self.p, self.rng
        L = len(self.scale)
        w = p["amb_wander"]
        if p["amb_mode"] == "drone":
            return 0
        if rng.random() < w:
            reach = 1 if w < 0.34 else (2 if w < 0.67 else 4)
            step = rng.choice([s for s in range(-reach, reach + 1) if s])
            return (self.deg + step) % L
        cycle = (1, 4, 0, 5) if p["amb_mode"] == "chords" else (0, 5, 3, 4)
        self.cycle_i = (self.cycle_i + 1) % len(cycle)
        return cycle[self.cycle_i] % L

    def _chord_degrees(self, root):
        p = self.p
        size = p["amb_chord_size"]
        if p["amb_mode"] == "drone":
            L = len(self.scale)
            fifth = self.scale.index(7) if 7 in self.scale else (L * 4) // 7
            color = self.rng.choice([1, 2, min(5, L - 1)])
            return [0, fifth, L, color + L, fifth + L][:max(size, 2)]
        return [root + 2 * i for i in range(size)]

    MAX_VOICES = 24
    MAX_VOICES_LITE = 12                            # measured on the device: 47-69 % of real time with 3 partials (10 voices, 2 partials: 45-55 %)
    LITE_PARTS = 3                                  # partials a lead note has in lite (the instruments list the characteristic ones first)

    def _start_voice(self, voice):
        """Add a voice, making room first if the CPU budget is used up: drop the oldest lead note, else the oldest
        voice that is already fading out.  A new lead note with no room to make is skipped.  False = not started."""
        limit = self.MAX_VOICES_LITE if self.lite else self.MAX_VOICES
        while len(self.voices) >= limit:
            victim = None
            for v in self.voices:
                if v.bus == "lead":
                    victim = v
                    break
            if victim is None:
                for v in self.voices:
                    if v.stage == 2:
                        victim = v
                        break
            if victim is None:
                if voice.bus == "lead":
                    return False
                break                                   # a pad or bass note of the new chord always gets in
            self.voices.remove(victim)
        self.voices.append(voice)
        return True

    def _pad_voice(self, midi, gain, delay=0):
        p, rate = self.p, self.rate
        tab = self._pad_table(p["pad_inst"])
        f = midi_hz(midi) * TS / rate
        drift = 1.0 + (self.rng.random() - 0.5) * 0.0006                 # each note a hair different
        release = p["pad_release"]
        if self.lite:                                   # one oscillator (no detuned pair), a shorter tail
            parts = [[tab, self.rng.random() * TS, f * drift, 1.0, 1.0]]
            release = min(release, 2.5)
        else:
            d = _cents(p["pad_detune"] / 2.0)
            parts = [[tab, self.rng.random() * TS, f * drift / d, 0.5, 1.0], [tab, self.rng.random() * TS, f * drift * d, 0.5, 1.0]]
        return self.voice_class("pad", parts, p["pad_attack"], 1.0, release, gain, delay, rate)

    def _lead_voice(self, midi, vel, delay=0, octave_shift=0):
        p, rate = self.p, self.rate
        name = p["lead_inst"]
        if name == "mix":                               # an ensemble: every note takes another instrument
            name = MIX_LEADS[int(self.rng.random() * len(MIX_LEADS)) % len(MIX_LEADS)]
        spec, att = _LEADS[name]
        if self.lite:
            spec = spec[:self.LITE_PARTS]               # the first partials only
        life = p["lead_decay"]
        f0 = midi_hz(midi + 12 * octave_shift) * TS / rate
        parts = []
        for ratio, g, dscale, tname in spec:
            f = f0 * ratio
            if f * rate / TS > rate * 0.45:             # above Nyquist: it would alias
                continue
            tab = self._pad_table(tname) if tname else self._sine()
            # the partial's own decay: -60 dB over life * dscale seconds (the voice's envelope decays more slowly)
            parts.append([tab, self.rng.random() * TS if tname else 0.0, f, g, (10.0 ** (-3.0 / (life * dscale))) ** (1.0 / rate)])
        return self.voice_class("lead", parts, att, 1.0, 0.25, vel, delay, rate)

    def _new_chord(self, t_off):
        p, rng, rate = self.p, self.rng, self.rate
        for v in self.voices:
            if v.bus in ("pad", "bass"):
                v.release()
        if self.first:
            self.first = False                          # the very first chord is the key's own
        else:
            self.deg = self._next_root()
        self.chord = self._chord_degrees(self.deg)
        pad_notes = self.chord[:3] if self.lite else self.chord          # lite: three notes of the chord are enough
        pad_gain = 0.55 / math.sqrt(max(1, len(pad_notes)))
        for i, d in enumerate(pad_notes):
            self._start_voice(self._pad_voice(self._midi(d), pad_gain * (1.0 - 0.06 * i), delay=t_off))
        tab = self._sine()
        bass_midi = self._midi(self.chord[0]) - 24
        f = midi_hz(bass_midi) * TS / rate
        parts = [[tab, 0.0, f, 1.0, 1.0]] if self.lite else [[tab, 0.0, f, 1.0, 1.0], [tab, 0.0, f * 2.0, 0.12, 1.0]]
        bass = self.voice_class("bass", parts, p["pad_attack"] * 0.5, 1.0, min(p["pad_release"], 2.5) if self.lite else p["pad_release"], 0.5, t_off, rate)
        self._start_voice(bass)
        if p["amb_mode"] == "chords":
            self.pulse_i = 0                            # the bar starts with the chord
            self.pulse_at = max(self.pulse_at, self.t + t_off)

    # ---- notes -----------------------------------------------------------------------------------------------------

    def _melody_degree(self):
        p, rng = self.p, self.rng
        L = len(self.scale)
        rng_steps = p["lead_range"]
        d = self.mel + rng.choice((-2, -1, -1, 0, 1, 1, 2))
        d = min(rng_steps, max(0, d))
        if rng.random() < p["lead_chord_bias"]:         # lean to the nearest chord tone
            tones = set(c % L for c in self.chord)
            for dist in (0, 1, -1, 2, -2):
                c = d + dist
                if 0 <= c <= rng_steps and c % L in tones:
                    d = c
                    break
        self.mel = d
        return d

    def _vel(self):
        h = self.p["amb_humanize"]
        return (1.0 - 0.5 * h * self.rng.random()) * 0.5

    def _play_melody(self, off):
        shift = self.p["lead_octave"] - 1               # root is already in `amb_octave`; the lead sits above it
        self._start_voice(self._lead_voice(self._midi(self._melody_degree()), self._vel(), off, shift))

    def _random_notes(self, n):
        """drift / drone: a Poisson trickle of melody notes."""
        p, rng = self.p, self.rng
        lam = p["lead_density"] / 60.0 * n / self.rate
        if rng.random() < lam:
            self._play_melody(rng.randint(0, n - 1))

    _CHORD_STABS = (0.95, 0.0, 0.0, 0.35, 0.5, 0.0, 0.3, 0.0)           # chance per eighth note of a bar

    def _pulses(self, n):
        """arp / chords / music_box: notes on a grid of beats."""
        p, rng, rate = self.p, self.rng, self.rate
        mode = p["amb_mode"]
        beat = 60.0 / p["amb_bpm"]
        step = beat if mode == "music_box" else beat / 2.0
        end = self.t + n
        while self.pulse_at < end:
            at = self.pulse_at
            i = self.pulse_i
            self.pulse_i += 1
            swing = p["amb_swing"] * step * rate if i % 2 else 0.0
            jitter = (rng.random() - 0.5) * 2.0 * p["amb_humanize"] * 0.03 * rate
            off = min(n - 1, max(0, int(at - self.t + swing + jitter)))
            chance = p["lead_chance"]
            if mode == "arp":
                if rng.random() < chance:
                    tones = self.chord
                    self.arp_i += self.arp_dir
                    if self.arp_i >= len(tones) - 1 or self.arp_i <= 0:
                        self.arp_i = min(len(tones) - 1, max(0, self.arp_i))
                        self.arp_dir = -self.arp_dir if rng.random() < 0.7 else self.arp_dir
                    shift = p["lead_octave"] - 1
                    self._start_voice(self._lead_voice(self._midi(tones[self.arp_i]), self._vel(), off, shift))
            elif mode == "chords":
                if rng.random() < self._CHORD_STABS[i % 8] * (0.4 + 0.6 * chance):
                    shift = max(0, p["lead_octave"] - 2)
                    for k, d in enumerate(self.chord):           # a strum: each note a little later than the last
                        stagger = int(rate * (0.012 + 0.02 * rng.random()) * k)
                        self._start_voice(self._lead_voice(self._midi(d), self._vel() * 0.7, min(n - 1, off + stagger), shift))
            else:                                       # music_box
                if rng.random() < chance:
                    self._play_melody(off)
            self.pulse_at += step * rate
        return

    # ---- rendering -------------------------------------------------------------------------------------------------

    def _compose(self, n):
        """What to play in the next block of n samples: a new chord when it is due, notes (voices are added to self.voices)."""
        p, rate = self.p, self.rate
        if self.t >= self.chord_at:
            self._new_chord(0)
            self.chord_at = self.t + int(rate * p["amb_chord_len"] * self.rng.uniform(0.85, 1.15))
        if p["amb_mode"] in ("drift", "drone"):
            self._random_notes(n)
        else:
            self._pulses(n)

    def render(self, n, pm=1.0):
        p = self.p
        self._compose(n)
        keep = []
        if self.fixed_point:
            buses = {"pad": fixed.new_bus(n), "lead": fixed.new_bus(n), "bass": fixed.new_bus(n)}
            for v in self.voices:
                if v.render_fixed(buses[v.bus], n, pm):
                    keep.append(v)
            pad, lead, bass = (fixed.to_float(buses[k], n) for k in ("pad", "lead", "bass"))
        else:
            pad = [0.0] * n
            lead = [0.0] * n
            bass = [0.0] * n
            for v in self.voices:
                b = pad if v.bus == "pad" else (lead if v.bus == "lead" else bass)
                if v.render(b, n, pm):
                    keep.append(v)
        self.voices = keep
        self.t += n
        self.pad_lp.lowpass(pad)
        pg, lg, bg = p["pad_level"], p["lead_level"], p["bass_level"] * 0.6
        mix = [pad[i] * pg + lead[i] * lg for i in range(n)]
        self.delay.process(mix)
        self.reverb.process(mix)
        for i in range(n):
            mix[i] += bass[i] * bg
        return mix
