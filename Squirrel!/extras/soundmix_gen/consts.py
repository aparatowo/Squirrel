# consts.py - the small constants shared by the generator and the device (notes, scales, mode and instrument names, lo-fi textures).
# Kept apart from params.py, whose schema with its help texts costs ~50 KB of heap on the device.

NOTES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# scale name -> semitone steps of one octave
SCALES = {
    "major":      (0, 2, 4, 5, 7, 9, 11),
    "minor":      (0, 2, 3, 5, 7, 8, 10),
    "dorian":     (0, 2, 3, 5, 7, 9, 10),
    "lydian":     (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "phrygian":   (0, 1, 3, 5, 7, 8, 10),
    "pentatonic": (0, 2, 4, 7, 9),
    "minor_pent": (0, 3, 5, 7, 10),
    "whole_tone": (0, 2, 4, 6, 8, 10),
}

MODES = ("drift", "drone", "arp", "chords", "music_box")
PAD_INSTRUMENTS = ("warm", "glass", "strings", "organ", "choir", "sine", "analog", "brass", "cello", "reed", "flute", "shimmer")
LEAD_INSTRUMENTS = ("bell", "pluck", "keys", "music_box", "sine", "harp", "kalimba", "marimba", "epiano", "celesta", "vibes", "guitar", "flute", "mix")
MIX_LEADS = ("harp", "kalimba", "epiano", "vibes", "bell", "marimba")      # the instruments "mix" picks from, a new one for every note
BIRD_KINDS = ("songbird", "dove", "cuckoo", "owl", "mixed")
RAIN_SURFACES = ("roof", "leaves", "pavement", "water")
NATURE = ("wind", "sea", "rain", "stream", "fire", "birds", "crickets", "thunder")      # the layers of the "sounds" tool
TOOLS = ("music", "sounds")
QUALITIES = ("full", "lite")
TEXTURE_NAMES = ("custom", "clean", "dusty", "worn")

CRACKLE_MAX_PER_S = 3.0                      # pops a second at crackle 1.0 and density 1.0 (it was 8: far too busy)
CRACKLE_PEAK = 0.07                          # the biggest pop, of full scale, at crackle loudness 1.0 (it was 0.12)

# The lo-fi imperfections of the three textures (used when lofi_texture is not "custom"); lofi_amount scales them from
# "none" (0) to this much (1).  Keys are the lofi_* settings they stand in for.
TEXTURES = {
    "clean": dict(cutoff=8500.0, wow=2.0, flutter=0.5, drive=0.1, bits=16, srr=1, crackle=0.0, hiss=0.0),
    "dusty": dict(cutoff=6000.0, wow=8.0, flutter=2.0, drive=0.2, bits=14, srr=1, crackle=0.25, hiss=0.05),
    "worn":  dict(cutoff=4200.0, wow=20.0, flutter=6.0, drive=0.35, bits=11, srr=2, crackle=0.5, hiss=0.15),
}


def lofi_effective(p):
    """The lo-fi settings the engine really uses: the lofi_* values themselves ("custom"), or one of the three textures
    scaled by lofi_amount.  A dict with cutoff, hp, wow, wow_rate, flutter, drive, bits, srr, crackle, hiss; the crackle's loudness and
    density (crackle_level, crackle_density) are the user's own controls and apply to a texture as well."""
    tex = p["lofi_texture"]
    if tex == "custom":
        return dict(cutoff=p["lofi_cutoff"], hp=p["lofi_hp"], wow=p["lofi_wow"], wow_rate=p["lofi_wow_rate"],
                    flutter=p["lofi_flutter"], drive=p["lofi_drive"], bits=p["lofi_bits"], srr=p["lofi_srr"],
                    crackle=p["lofi_crackle"], hiss=p["lofi_hiss"], crackle_level=p["lofi_crackle_level"], crackle_density=p["lofi_crackle_density"])
    t, a = TEXTURES[tex], p["lofi_amount"]
    return dict(cutoff=11000.0 - (11000.0 - t["cutoff"]) * a, hp=p["lofi_hp"], wow=t["wow"] * a, wow_rate=p["lofi_wow_rate"],
                flutter=t["flutter"] * a, drive=t["drive"] * a, bits=16 - int((16 - t["bits"]) * a + 0.5),
                srr=1 + int((t["srr"] - 1) * a + 0.5), crackle=t["crackle"] * a, hiss=t["hiss"] * a,
                crackle_level=p["lofi_crackle_level"], crackle_density=p["lofi_crackle_density"])
