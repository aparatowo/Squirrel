# dsp.py - filters and effects working on blocks (lists of floats), in place
#
# Plain Python, no numpy: the same code runs on CPython (the local test page) and on MicroPython (the device).  Every
# process() has one tight loop with the state in local variables - the shape that is cheapest on both.
#
# Biquad coefficients: Robert Bristow-Johnson, "Cookbook formulae for audio EQ biquad filter coefficients"
# (public domain reference).

import math


class Biquad:
    """One second-order section (transposed direct form II)."""

    def __init__(self):
        self.b0, self.b1, self.b2, self.a1, self.a2 = 1.0, 0.0, 0.0, 0.0, 0.0
        self.z1 = self.z2 = 0.0
        self.active = False

    def set(self, kind, f0, rate, q=0.707, gain_db=0.0):
        """kind: lowpass highpass bandpass peak lowshelf highshelf.  Keeps the state (no click when it moves)."""
        f0 = max(10.0, min(f0, rate * 0.45))
        w0 = 2.0 * math.pi * f0 / rate
        cw, sw = math.cos(w0), math.sin(w0)
        alpha = sw / (2.0 * max(q, 0.05))
        if kind == "lowpass":
            b0, b1, b2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2
            a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
        elif kind == "highpass":
            b0, b1, b2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2
            a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
        elif kind == "bandpass":                        # constant 0 dB peak gain
            b0, b1, b2 = alpha, 0.0, -alpha
            a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
        else:                                           # the gain-driven types
            A = 10.0 ** (gain_db / 40.0)
            if kind == "peak":
                b0, b1, b2 = 1 + alpha * A, -2 * cw, 1 - alpha * A
                a0, a1, a2 = 1 + alpha / A, -2 * cw, 1 - alpha / A
            else:                                       # shelves, slope S = 1
                beta = 2.0 * math.sqrt(A) * (sw / 2.0) * math.sqrt(2.0)
                if kind == "lowshelf":
                    b0 = A * ((A + 1) - (A - 1) * cw + beta)
                    b1 = 2 * A * ((A - 1) - (A + 1) * cw)
                    b2 = A * ((A + 1) - (A - 1) * cw - beta)
                    a0 = (A + 1) + (A - 1) * cw + beta
                    a1 = -2 * ((A - 1) + (A + 1) * cw)
                    a2 = (A + 1) + (A - 1) * cw - beta
                else:                                   # highshelf
                    b0 = A * ((A + 1) + (A - 1) * cw + beta)
                    b1 = -2 * A * ((A - 1) + (A + 1) * cw)
                    b2 = A * ((A + 1) + (A - 1) * cw - beta)
                    a0 = (A + 1) - (A - 1) * cw + beta
                    a1 = 2 * ((A - 1) - (A + 1) * cw)
                    a2 = (A + 1) - (A - 1) * cw - beta
        self.b0, self.b1, self.b2 = b0 / a0, b1 / a0, b2 / a0
        self.a1, self.a2 = a1 / a0, a2 / a0
        self.active = True

    def bypass(self):
        self.active = False

    def process(self, buf):
        if not self.active:
            return buf
        b0, b1, b2, a1, a2 = self.b0, self.b1, self.b2, self.a1, self.a2
        z1, z2 = self.z1, self.z2
        for i in range(len(buf)):
            x = buf[i]
            y = b0 * x + z1
            z1 = b1 * x - a1 * y + z2
            z2 = b2 * x - a2 * y
            buf[i] = y
        self.z1, self.z2 = z1, z2
        return buf


def onepole_coef(freq, rate):
    """The coefficient `a` of y += a * (x - y): a low-pass at about `freq` Hz."""
    return 1.0 - math.exp(-2.0 * math.pi * min(freq, rate * 0.45) / rate)


class OnePole:
    """A one-pole low-pass (and, from it, a high-pass).  Cheap: two operations per sample."""

    def __init__(self, a=1.0):
        self.a = a
        self.y = 0.0

    def lowpass(self, buf):
        a, y = self.a, self.y
        for i in range(len(buf)):
            y += a * (buf[i] - y)
            buf[i] = y
        self.y = y
        return buf

    def highpass(self, buf):
        a, y = self.a, self.y
        for i in range(len(buf)):
            x = buf[i]
            y += a * (x - y)
            buf[i] = x - y
        self.y = y
        return buf


class Delay:
    """A feedback delay (echo) with a low-passed feedback path - each repeat is darker, like a tape echo."""

    def __init__(self, rate, max_ms=1000):
        self.rate = rate
        self.size = int(rate * max_ms / 1000) + 2
        self.line = [0.0] * self.size
        self.pos = 0
        self.lp = 0.0
        self.time = int(rate * 0.375)
        self.fb = 0.4
        self.mix = 0.0
        self.damp = 0.5

    def set(self, time_ms, fb, mix, tone):
        self.time = max(1, min(self.size - 1, int(self.rate * time_ms / 1000.0)))
        self.fb = max(0.0, min(0.95, fb))
        self.mix = mix
        self.damp = onepole_coef(500.0 + 7000.0 * tone, self.rate)

    def process(self, buf):
        if self.mix <= 0.0:
            return buf
        line, size, pos, lp = self.line, self.size, self.pos, self.lp
        time, fb, mix, damp = self.time, self.fb, self.mix, self.damp
        for i in range(len(buf)):
            x = buf[i]
            rp = pos - time
            if rp < 0:
                rp += size
            d = line[rp]
            lp += damp * (d - lp)
            line[pos] = x + lp * fb
            pos += 1
            if pos >= size:
                pos = 0
            buf[i] = x + d * mix
        self.pos, self.lp = pos, lp
        return buf


class Reverb:
    """A small Schroeder/Freeverb-style reverb: four damped combs in parallel, two all-passes in series.
    Delay lengths are the classic Freeverb ones (tuned for 44.1 kHz), scaled to the sample rate."""

    _COMBS = (1116, 1188, 1277, 1356)
    _ALLPASS = (556, 441)

    def __init__(self, rate):
        k = rate / 44100.0
        self.comb = [[[0.0] * max(8, int(n * k)), 0, 0.0] for n in self._COMBS]       # [line, pos, lp state]
        self.allp = [[[0.0] * max(8, int(n * k)), 0] for n in self._ALLPASS]
        self.fb = 0.8
        self.damp = 0.3
        self.mix = 0.0

    def set(self, mix, size, damp):
        self.mix = mix
        self.fb = 0.70 + 0.27 * max(0.0, min(1.0, size))                # feedback = decay time
        self.damp = 0.15 + 0.7 * max(0.0, min(1.0, damp))               # 0.15 bright ... 0.85 dark (more lp pole)

    def process(self, buf):
        if self.mix <= 0.0:
            return buf
        fb, damp, mix = self.fb, self.damp, self.mix
        c0, c1, c2, c3 = self.comb
        l0, p0, s0 = c0
        l1, p1, s1 = c1
        l2, p2, s2 = c2
        l3, p3, s3 = c3
        n0, n1, n2, n3 = len(l0), len(l1), len(l2), len(l3)
        (a0, q0), (a1, q1) = self.allp
        m0, m1 = len(a0), len(a1)
        k = 1.0 - damp
        for i in range(len(buf)):
            x = buf[i]
            xi = x * 0.25
            o = l0[p0]; s0 = o * k + s0 * damp; l0[p0] = xi + s0 * fb; p0 += 1
            if p0 >= n0: p0 = 0
            y = o
            o = l1[p1]; s1 = o * k + s1 * damp; l1[p1] = xi + s1 * fb; p1 += 1
            if p1 >= n1: p1 = 0
            y += o
            o = l2[p2]; s2 = o * k + s2 * damp; l2[p2] = xi + s2 * fb; p2 += 1
            if p2 >= n2: p2 = 0
            y += o
            o = l3[p3]; s3 = o * k + s3 * damp; l3[p3] = xi + s3 * fb; p3 += 1
            if p3 >= n3: p3 = 0
            y += o
            o = a0[q0]; a0[q0] = y + o * 0.5; y = o - y; q0 += 1                  # all-pass (g = 0.5)
            if q0 >= m0: q0 = 0
            o = a1[q1]; a1[q1] = y + o * 0.5; y = o - y; q1 += 1
            if q1 >= m1: q1 = 0
            buf[i] = x + y * mix
        c0[1], c0[2], c1[1], c1[2], c2[1], c2[2], c3[1], c3[2] = p0, s0, p1, s1, p2, s2, p3, s3
        self.allp[0][1], self.allp[1][1] = q0, q1
        return buf


def soft_clip(buf, drive):
    """x / (1 + k|x|): a gentle saturation (drive 0..1); never leaves [-1, 1] for |x| <= 1 input and keeps headroom."""
    k = drive * 3.0
    for i in range(len(buf)):
        x = buf[i]
        buf[i] = x / (1.0 + k * (x if x >= 0.0 else -x))
    return buf


def bit_crush(buf, bits, hold, state):
    """Fewer bits and/or a lower sample rate (sample & hold every `hold` samples).  `state` = [held, counter]."""
    steps = float(1 << (bits - 1)) if bits < 16 else 0.0
    held, cnt = state
    for i in range(len(buf)):
        if cnt <= 0:
            x = buf[i]
            if steps:
                x = int(x * steps + (0.5 if x >= 0 else -0.5)) / steps
            held = x
            cnt = hold
        cnt -= 1
        buf[i] = held
    state[0], state[1] = held, cnt
    return buf
