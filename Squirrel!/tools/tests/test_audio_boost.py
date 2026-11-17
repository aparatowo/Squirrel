# tools/tests/test_audio_boost.py - the playback boost (hw/gain.py) and the recorder's limits (length, silence) against a fake microphone
import io
import os
import struct
import sys
import tempfile
import time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
time.ticks_ms = lambda: int(time.time() * 1000)             # (MicroPython's clock calls)
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b
import nuts
from hw import gain

_failed = []


def check(name, cond):
    if not cond:
        _failed.append(name)
        print("FAIL", name)


def samples(buf):
    return list(struct.unpack("<%dh" % (len(buf) // 2), bytes(buf)))


def pcm(values):
    return bytearray(struct.pack("<%dh" % len(values), *values))


# the gain
check("gain 1 leaves it alone", gain.gain_q8("off", 100) == 256)
check("a fixed gain", gain.gain_q8("x4", 100) == 1024 and gain.gain_q8("x2", 1) == 512)
check("auto: a quiet recording is boosted a lot, capped", gain.gain_q8("auto", 1000) == int(gain.MAX_GAIN * 256) or gain.gain_q8("auto", 1000) > 256 * 10)
check("auto: a loud one is not touched", gain.gain_q8("auto", 32000) == 256)
check("auto never attenuates", gain.gain_q8("auto", 20000) == 256)
check("a silent file does not get an enormous gain", gain.gain_q8("auto", 0) == int(gain.MAX_GAIN * 256))

buf = pcm([1000, -1000, 0, 10, -10])
gain.apply(buf, len(buf), 1024)                         # x4
check("x4", samples(buf) == [4000, -4000, 0, 40, -40])
buf = pcm([10000, -10000])
gain.apply(buf, len(buf), 4 * 256)
check("a loud peak is bent, not cut off, and not wrapped", 20000 < samples(buf)[0] < 32767 and samples(buf)[1] == -samples(buf)[0])
buf = pcm([32767, -32768])
gain.apply(buf, len(buf), 16 * 256)
check("never beyond the 16-bit range", samples(buf) == [32767, -32768])
buf = pcm([100, 200, 300])
gain.apply(buf, 4, 512)                                 # only the first two samples
check("only the given length", samples(buf) == [200, 400, 300])

# the scan
header = bytes(44)
data = pcm([0] * 6000 + [1216, -900] + [0] * 6000)
f = io.BytesIO(header + bytes(data))
check("the scan finds a peak in a window", gain.scan_peak(f, 44, len(header) + len(data)) == 1216)
quiet = pcm([int(1200 * ((i % 40) - 20) / 20) for i in range(24000)])
f = io.BytesIO(header + bytes(quiet))
peak = gain.scan_peak(f, 44, 44 + len(quiet))
check("the scan sees a steady quiet signal", 900 < peak <= 1200)
check("and gives it a good gain", gain.gain_q8("auto", peak) > 256 * 10)
check("an empty data part", gain.scan_peak(io.BytesIO(header), 44, 44) == 0)

# the recorder: the length limit and the silent take
from appconfig import cfg
from hw.audio_manager import AudioManager, CHUNK_BYTES


class FakeMic:
    def __init__(self, level):
        self.level = level

    def config(self, *a, **kw):
        return 128

    def begin(self):
        pass

    def end(self):
        pass

    def isRecording(self):
        return 0                                            # a chunk is ready as soon as it is queued

    def record(self, buf, rate, stereo):
        buf[:] = struct.pack("<h", self.level) * (len(buf) // 2)


class FakeSpeaker:
    def begin(self):
        pass

    def end(self):
        pass

    def setVolumePercentage(self, v):
        pass


def take(level, max_s):
    cfg.set("RECORD_MAX_S", max_s)
    audio = AudioManager(lambda: (FakeMic(level), FakeSpeaker()))
    path = os.path.join(tempfile.mkdtemp(), "t.wav")
    check("recording starts", audio.start_recording(path))
    for _ in range(200):
        audio.tick()
        if not audio.is_recording():
            break
    return audio, path


audio, path = take(2000, 2)
check("the length limit stops the take by itself", not audio.is_recording() and audio.limit_hit)
check("... and keeps it", os.path.exists(path) and audio.discarded is None)
size = os.path.getsize(path) - 44
check("... at about the limit", 2 * 16000 <= size <= 2 * 16000 + 2 * CHUNK_BYTES)
check("the header says the real length", struct.unpack("<I", open(path, "rb").read(44)[40:44])[0] == size)
audio, path = take(0, 2)
check("a silent take is not kept", not os.path.exists(path) and audio.discarded == "silent")
audio, path = take(2000, 0)
for _ in range(60):
    audio.tick()
check("no limit (0): it just goes on", audio.is_recording() and not audio.limit_hit)
check("... and a stop by hand keeps it", audio.stop_recording() and audio.discarded is None and os.path.exists(path))
cfg.set("RECORD_MAX_S", nuts.RECORD_MAX_S)
check("the defaults", nuts.RECORD_MAX_S == 120 and nuts.RECORD_SILENT_PEAK == 300 and cfg.get("AUDIO_PLAY_BOOST") == "auto")

print("FAILED: %s" % ", ".join(_failed) if _failed else "OK")
sys.exit(1 if _failed else 0)
