# pump.py - keeps the speaker fed with the generator's blocks, without blocking the caller for long.
#
# tick() is called from the main loop of the app (every few milliseconds, between keys and screen updates): when less than `lookahead_ms`
# of audio is queued it renders one or two chunks (2048 samples = 93 ms at 22050 Hz) and hands them to Speaker.playRaw.  Chunks rotate over
# NBUF buffers, so a queued chunk is never overwritten.  It counts the things that could go wrong: the queue running dry (a gap), the
# speaker refusing a chunk, and how long rendering took (the CPU load).
#
# One FIXED speaker channel (0): playRaw() with the default channel (-1) takes any channel that is free, and M5's speaker mixes the channels
# *together* - a second chunk queued while the first is playing would start at once, on top of it, instead of after it (overlapping chunks:
# a click at the start of each one, sums that clip, a drone that crackles).  On one channel the speaker plays the current chunk and holds exactly one
# next; a third call waits until the current one ends.  So no more than two chunks are ever in flight: the look-ahead is a chunk and a little.

from array import array

CHUNK_SAMPLES = 2048                                # 93 ms at 22050 Hz
NBUF = 4
LOOKAHEAD_EXTRA_MS = 12                             # feed the next chunk when less than a chunk and this much is queued: the speaker's one free slot is then
                                                    # taken within a few ms of the current chunk's end (it waits for that, so a longer look-ahead would block)


class Pump:
    def __init__(self, src, rate, speaker, ticks_ms, ticks_us, diff, lookahead_ms=None, channel=0):
        """ticks_ms / ticks_us / diff: time.ticks_ms, time.ticks_us, time.ticks_diff on the device (a fake clock in the tests)."""
        self.rate, self.base_rate, self.speaker = rate, rate, speaker
        self.ms, self.us, self.diff = ticks_ms, ticks_us, diff
        self.chunk = CHUNK_SAMPLES
        self.lookahead_ms = lookahead_ms
        self._timing(rate)
        self.channel = channel
        self.bufs = [array("h", bytes(2 * CHUNK_SAMPLES)) for _ in range(NBUF)]
        self.set_source(src)
        self.seq = 0
        self.running = False
        self.underruns = 0
        self.refused = 0
        self.render_us = 0
        self.audio_ms = 0
        self.window_us = 0                          # the same, for the last few seconds only (what the screen shows)
        self.window_ms = 0

    def set_source(self, src):
        """Play another generator (a tool switch): its block size may differ (LofiInt 128, the loop player 4096).  The speaker's queue is dropped."""
        self.src = src
        rate = getattr(src, "RATE", None) or self.base_rate     # a source may run at its own rate (the nature synth: 11025 Hz): the chunk then lasts longer
        if rate != self.rate:
            self.rate = rate
            self._timing(rate)
        self.block = src.BLOCK
        self.blocks = CHUNK_SAMPLES // self.block
        self.views = [[memoryview(b)[i * self.block:(i + 1) * self.block] for i in range(self.blocks)] for b in self.bufs]
        self.t0 = None
        self.queued_ms = 0
        self._rem = 0
        self.forget_window()
        if getattr(self, "running", False):
            self.speaker.stop()

    def _timing(self, rate):
        """A chunk lasts chunk_ms whole milliseconds and chunk_rem / rate of one more: 2048 samples at 11025 Hz are 185.76 ms, not 185.  The pump counts
        the queued time with that remainder (_rem), in integers (no float to allocate on every chunk); counted as 185, the queue it believed in fell
        0.76 ms a chunk behind the speaker, and after ~95 s the pump fed too late and too much at once: a gap every second (Nature, measured 2026-12-02)."""
        self.chunk_ms = self.chunk * 1000 // rate
        self.chunk_rem = self.chunk * 1000 % rate
        self.lookahead = self.lookahead_ms if self.lookahead_ms is not None else self.chunk_ms + LOOKAHEAD_EXTRA_MS
        self._rem = 0
        self._audio_rem = 0

    def start(self):
        self.running = True
        self.t0 = None
        self.queued_ms = 0
        self._rem = 0

    def stop(self):
        self.running = False
        self.speaker.stop()
        self.t0 = None

    def cpu_percent(self):
        if self.window_ms <= 0:
            return 0
        return int(self.window_us / 10.0 / self.window_ms + 0.5)

    def forget_window(self):
        self.window_us = self.window_ms = 0

    def tick(self):
        if not self.running:
            return
        now = self.ms()
        ahead = 0
        if self.t0 is not None:
            elapsed = self.diff(now, self.t0)
            ahead = self.queued_ms - elapsed
            if ahead <= 0:                          # everything queued has been played: an audible gap
                self.underruns += 1
                self.queued_ms = elapsed
                self._rem = 0
                ahead = 0
        fed = 0
        while ahead < self.lookahead and fed < 2:
            i = self.seq % NBUF
            t = self.us()
            for v in self.views[i]:
                self.src.render(v)
            dt = self.diff(self.us(), t)
            if self.speaker.playRaw(self.bufs[i], self.rate, False, 1, self.channel) is False:
                self.refused += 1
                break
            self.render_us += dt
            self.window_us += dt
            self.window_ms += self.chunk_ms
            self.audio_ms += self.chunk_ms
            self._audio_rem += self.chunk_rem
            if self._audio_rem >= self.rate:
                self._audio_rem -= self.rate
                self.audio_ms += 1
            self.seq += 1
            self.queued_ms += self.chunk_ms
            ahead += self.chunk_ms
            self._rem += self.chunk_rem
            if self._rem >= self.rate:                  # the milliseconds the whole-ms chunk_ms leaves out add up to one more
                self._rem -= self.rate
                self.queued_ms += 1
                ahead += 1
            fed += 1
            if self.t0 is None:
                self.t0 = self.ms()
        if self.window_ms > 8000:                   # the screen's CPU figure covers about the last 4-8 seconds
            self.window_us //= 2
            self.window_ms //= 2
