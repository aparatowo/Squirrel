# rng.py - a small deterministic random generator (xorshift32), the same sequence on CPython and MicroPython
#
# The whole generator takes its randomness from one Rng, so a seed gives the same music every time.  The seed can come
# from anywhere: a number typed by the user, the clock, or noise from the microphone (seed_from_bytes).
#
# Device note: MicroPython small ints are 31-bit, so the 32-bit state becomes a long int there.  It works, but fill()
# is the hot loop and the one to replace (viper, or os.urandom) when the generator moves to the device.

_MASK = 0xFFFFFFFF
_TO_UNIT = 1.0 / 4294967296.0


class Rng:
    def __init__(self, seed=1):
        self.s = (seed & _MASK) or 0x9E3779B9           # xorshift must never hold 0

    def u32(self):
        x = self.s
        x ^= (x << 13) & _MASK
        x ^= x >> 17
        x ^= (x << 5) & _MASK
        self.s = x
        return x

    def random(self):
        """A float in [0, 1)."""
        return self.u32() * _TO_UNIT

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def randint(self, a, b):
        """An int in [a, b], both ends included."""
        return a + int(self.random() * (b - a + 1))

    def chance(self, p):
        return self.random() < p

    def choice(self, seq):
        return seq[int(self.random() * len(seq))]

    def fill(self, n):
        """A list of n floats in [-1, 1) - white noise.  The hot loop of the noise sources."""
        out = [0.0] * n
        x = self.s
        for i in range(n):
            x ^= (x << 13) & 0xFFFFFFFF
            x ^= x >> 17
            x ^= (x << 5) & 0xFFFFFFFF
            out[i] = x * 4.656612873077393e-10 - 1.0
        self.s = x
        return out

    def child(self):
        """A new Rng seeded from this one: independent streams for independent parts of the engine."""
        return Rng(mix(self.u32(), 0x85EBCA6B))


def mix(a, b):
    """Mix two 32-bit numbers into one (a murmur3-style finaliser)."""
    h = (a ^ ((b * 0x9E3779B1) & _MASK)) & _MASK
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & _MASK
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & _MASK
    h ^= h >> 16
    return h


def seed_from_bytes(data):
    """A 32-bit seed from any bytes - e.g. microphone samples (the low bits of 16-bit PCM carry the real noise).
    FNV-1a, then a finaliser so that similar inputs give unrelated seeds."""
    h = 0x811C9DC5
    for b in data:
        h ^= b
        h = (h * 0x01000193) & _MASK
    return mix(h, len(data)) or 1
