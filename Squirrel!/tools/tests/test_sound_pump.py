# tools/tests/test_sound_pump.py - Sound & games: the pump keeps the speaker fed and counts the queued time exactly (extras/soundmix_app/pump.py)
#     python3 tools/tests/test_sound_pump.py        (from the folder with squirrel_app.py)
import sys
sys.path.insert(0, "extras")
from soundmix_app.pump import Pump, CHUNK_SAMPLES

_failed = []


def check(name, cond):
    if not cond:
        _failed.append(name)
        print("FAIL", name)


class Clock:
    t = 0                                       # microseconds

    def ms(self):
        return self.t // 1000

    def us(self):
        return self.t

    def diff(self, a, b):
        return a - b


class Speaker:
    def __init__(self):
        self.calls = 0
        self.channels = set()

    def playRaw(self, buf, rate, stereo, repeat, channel):
        self.calls += 1
        self.channels.add(channel)
        return True

    def stop(self):
        pass


class Nature:                                   # the nature synth's shape: its own rate, blocks of 256
    BLOCK = 256
    RATE = 11025

    def render(self, out=None):
        clock.t += 2500                         # rendering takes time on the clock
        return out


clock = Clock()
spk = Speaker()
pump = Pump(Nature(), 22050, spk, clock.ms, clock.us, clock.diff)
check("the source's own rate", (pump.rate, pump.chunk_ms, pump.chunk_rem) == (11025, 185, 2048 * 1000 % 11025))
pump.start()
for _ in range(150 * 1000 // 4):                # 150 s, a tick every 4 ms
    clock.t += 4000
    pump.tick()
exact_ms = pump.seq * CHUNK_SAMPLES * 1000 // 11025
check("chunks were queued", pump.seq > 800)
# 2048 samples at 11025 Hz last 185.76 ms; counted as 185 the pump fell 0.76 ms a chunk behind the speaker and, after ~95 s, Nature had a gap every second
check("the audio time is exact after 150 s", abs(pump.audio_ms - exact_ms) <= 1)
check("the queued time is exact after 150 s", abs(pump.queued_ms - exact_ms) <= 1)
check("no gaps", pump.underruns == 0 and pump.refused == 0)
check("one fixed speaker channel", spk.channels == {0})

print("FAILED: %d" % len(_failed) if _failed else "OK")
sys.exit(1 if _failed else 0)
