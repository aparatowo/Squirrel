# loops.py - plays a seamless WAV loop from the SD card as a source for the audio pump (the wind and sea loops of tools/make_loops.py).
#
# The file is a plain 44-byte-header 16-bit mono WAV; its first sample follows its last (the seam was built into it), so wrapping is just seeking
# back to the first data byte - done INSIDE a block, so no sample is added or lost.  render(out) fills `out`, a memoryview of BLOCK samples (or an
# array('h')), straight from the file: file.readinto() takes the buffer's bytes.  With the SD at 1 MHz, 2 KB per block is ~18 ms (of the 46 ms
# of audio it carries).

import os

BLOCK = 1024                                        # samples per render(): 2 KB per read, 46 ms at 22050 Hz
DATA_AT = 44


class LoopError(Exception):
    pass


def list_loops(folder):
    """The names (without .wav) of the loops in the folder, sorted; [] if there is no such folder."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return sorted(n[:-4] for n in names if n.endswith(".wav") and not n.startswith("."))


class LoopPlayer:
    BLOCK = BLOCK

    def __init__(self, rate=22050):
        self.rate = rate
        self.f = None
        self.size = 0
        self.left = 0
        self.name = None
        self.wraps = 0

    def open(self, path, name=None):
        """Open a loop (closing the previous one).  Raises LoopError for anything but a plain 16-bit mono WAV at this player's rate."""
        self.close()
        f = open(path, "rb")
        hdr = f.read(44)
        if len(hdr) < 44 or hdr[:4] != b"RIFF" or hdr[8:12] != b"WAVE" or hdr[36:40] != b"data":
            f.close()
            raise LoopError("not a plain WAV")
        rate = int.from_bytes(hdr[24:28], "little")
        bits = int.from_bytes(hdr[34:36], "little")
        chans = int.from_bytes(hdr[22:24], "little")
        size = int.from_bytes(hdr[40:44], "little")
        if chans != 1 or bits != 16 or rate != self.rate or size < 2 * BLOCK or size % 2:
            f.close()
            raise LoopError("need 16-bit mono %d Hz" % self.rate)
        self.f, self.size, self.left, self.name, self.wraps = f, size, size, name, 0

    def close(self):
        if self.f is not None:
            self.f.close()
            self.f = None

    def seconds(self):
        return self.size / (2.0 * self.rate)

    def configure(self, p):
        """The app's calls: p = {"loop": name}; open that loop when it changed."""
        raise NotImplementedError("set by the app: it knows the folder")

    def render(self, out):
        """Fill `out` (BLOCK samples) with the next samples of the loop; wrap to the start of the data inside the block."""
        f = self.f
        if f is None:
            for i in range(BLOCK):
                out[i] = 0
            return out
        pos = 0                                     # in samples
        while pos < BLOCK:
            want = min(BLOCK - pos, self.left >> 1)
            n = f.readinto(out[pos:pos + want])     # bytes
            if not n:
                raise LoopError("short read")
            pos += n >> 1
            self.left -= n
            if self.left <= 0:
                f.seek(DATA_AT)
                self.left = self.size
                self.wraps += 1
        return out
