# params.py - every setting of the generator: kind, range, default, label, help
#
# One table (SCHEMA) drives the local test page (the controls are built from it), the validation of presets and saved
# settings, and - later - the device's settings screens and config.txt.  Add a parameter here and it appears everywhere.
#
# Row: (key, kind, group, label, extra, default, help)
#   kind "float"  extra = (min, max)        kind "int"  extra = (min, max)
#   kind "bool"   extra = None              kind "choice"  extra = tuple of options (the value is the option's text)
# Labels are short (the device shows a label and its value on one row).


from .consts import (NOTES, SCALES, MODES, PAD_INSTRUMENTS, LEAD_INSTRUMENTS, TOOLS, QUALITIES,   # noqa: F401
                     TEXTURE_NAMES, TEXTURES, NATURE, lofi_effective)

_MASTER = (
    ("seed",   "int",   "Master", "Seed", (0, 4294967295), 1, "The same seed and settings give the same music. Random seeds can come from the microphone."),
    ("volume", "float", "Master", "Volume", (0.0, 1.0), 0.7, "Master volume."),
    ("tool",   "choice", "Master", "Tool", TOOLS, "music",
     "music: the lo-fi / ambient generator. sounds: the nature sounds (wind, sea, rain, a stream, a fire, birds, crickets, thunder). The two never play together."),
)

_LAYERS = (
    ("amb_on",   "bool",  "Layers", "Music on", None, True, "The ambient music generator."),
    ("amb_level", "float", "Layers", "Music level", (0.0, 1.0), 0.8, ""),
)

_MUSIC = (
    ("amb_mode",  "choice", "Music", "Mode", MODES, "drift",
     "drift: slow pads that wander. drone: a held root and fifth. arp: arpeggios. chords: lo-fi chord stabs. music_box: sparse melody."),
    ("amb_quality", "choice", "Music", "Quality", QUALITIES, "full",
     "full: up to 24 voices, echo, detuned pads. lite: up to 12 voices, 3 partials a note, one oscillator per pad note, no echo - what the device can afford."),
    ("amb_key",   "choice", "Music", "Key", NOTES, "C", "The root note."),
    ("amb_scale", "choice", "Music", "Scale", tuple(sorted(SCALES)), "minor", "The notes that may be used."),
    ("amb_octave", "int",   "Music", "Octave", (1, 4), 3, "Octave of the chord root (C3 = 130 Hz)."),
    ("amb_chord_len", "float", "Music", "Chord length", (3.0, 60.0), 16.0, "Seconds before the chord changes."),
    ("amb_chord_size", "int", "Music", "Chord notes", (1, 5), 4, "How many notes in a chord (4 or 5 = 7ths and 9ths)."),
    ("amb_wander", "float", "Music", "Wander", (0.0, 1.0), 0.5, "0: the same loop of chords. 1: any chord, big jumps."),
    ("amb_bpm",   "int",   "Music", "Tempo", (30, 140), 60, "Beats per minute for arp, chords and music_box."),
    ("amb_swing", "float", "Music", "Swing", (0.0, 0.5), 0.0, "Delays every second pulse."),
    ("amb_humanize", "float", "Music", "Humanize", (0.0, 1.0), 0.3, "Random timing and loudness of notes."),
    # ---- Pad ----
    ("pad_inst",   "choice", "Pad", "Pad sound", PAD_INSTRUMENTS, "warm", "The instrument of the long chord notes."),
    ("pad_level",  "float", "Pad", "Pad level", (0.0, 1.0), 0.6, ""),
    ("pad_attack", "float", "Pad", "Pad attack", (0.2, 10.0), 3.0, "Seconds a pad note takes to fade in."),
    ("pad_release", "float", "Pad", "Pad release", (0.5, 12.0), 5.0, "Seconds a pad note takes to fade out."),
    ("pad_detune", "float", "Pad", "Pad detune", (0.0, 30.0), 8.0, "Cents between the two oscillators of a note: chorus."),
    ("pad_bright", "float", "Pad", "Pad bright", (0.0, 1.0), 0.5, "Low-pass of the pad: dark to open."),
    # ---- Lead ----
    ("lead_inst",  "choice", "Lead", "Lead sound", LEAD_INSTRUMENTS, "bell", "The instrument of the single notes."),
    ("lead_level", "float", "Lead", "Lead level", (0.0, 1.0), 0.5, ""),
    ("lead_density", "float", "Lead", "Notes per min", (0.0, 60.0), 8.0, "How often a note plays in drift and drone."),
    ("lead_chance", "float", "Lead", "Note chance", (0.0, 1.0), 0.6, "Chance that a pulse plays a note (arp, chords, music_box)."),
    ("lead_octave", "int",  "Lead", "Lead octave", (0, 3), 2, "Octaves above the chord root."),
    ("lead_range", "int",   "Lead", "Lead range", (1, 12), 5, "How far a melody wanders, in scale steps."),
    ("lead_decay", "float", "Lead", "Lead decay", (0.2, 8.0), 2.5, "Seconds a note rings."),
    ("lead_chord_bias", "float", "Lead", "Chord bias", (0.0, 1.0), 0.6, "How strongly notes prefer the notes of the chord."),
    ("bass_level", "float", "Lead", "Bass level", (0.0, 1.0), 0.35, "A soft sine on the chord root, two octaves down."),
    # ---- Space ----
    ("delay_mix",  "float", "Space", "Echo mix", (0.0, 1.0), 0.25, ""),
    ("delay_time", "float", "Space", "Echo time", (100.0, 900.0), 375.0, "Milliseconds."),
    ("delay_fb",   "float", "Space", "Echo repeats", (0.0, 0.9), 0.45, "Feedback."),
    ("delay_tone", "float", "Space", "Echo tone", (0.0, 1.0), 0.4, "Each repeat gets darker; 1 keeps it bright."),
    ("reverb_mix", "float", "Space", "Reverb mix", (0.0, 1.0), 0.35, ""),
    ("reverb_size", "float", "Space", "Reverb size", (0.0, 1.0), 0.7, "Decay time."),
    ("reverb_damp", "float", "Space", "Reverb damp", (0.0, 1.0), 0.5, "How fast the tail loses its highs."),
    # ---- Lo-fi (the whole mix) ----
    ("lofi_texture", "choice", "Lo-fi", "Texture", TEXTURE_NAMES, "custom",
     "custom: use the settings below. clean / dusty / worn: three ready-made sets of imperfections (tone, wobble, saturation, crush, crackle, hiss)."),
    ("lofi_amount", "float", "Lo-fi", "Texture amount", (0.0, 1.0), 1.0, "Level mixer of a texture's imperfections: 0 = none, 1 = the full texture."),
    ("lofi_cutoff", "float", "Lo-fi", "Tone cutoff", (1000.0, 11000.0), 7000.0, "Low-pass of the whole mix, Hz; 11000 = off. (custom texture only)"),
    ("lofi_hp",    "float", "Lo-fi", "Low cut", (20.0, 400.0), 40.0, "High-pass of the whole mix, Hz."),
    ("lofi_wow",   "float", "Lo-fi", "Tape wow", (0.0, 60.0), 6.0, "Slow pitch wobble of the music, cents."),
    ("lofi_wow_rate", "float", "Lo-fi", "Wow speed", (0.1, 3.0), 0.5, "Hz."),
    ("lofi_flutter", "float", "Lo-fi", "Flutter", (0.0, 20.0), 2.0, "Fast random pitch shake, cents."),
    ("lofi_drive", "float", "Lo-fi", "Saturation", (0.0, 1.0), 0.2, "Soft overdrive."),
    ("lofi_bits",  "int",   "Lo-fi", "Bit depth", (4, 16), 16, "Fewer bits: grittier. 16 = off."),
    ("lofi_srr",   "int",   "Lo-fi", "Rate divider", (1, 16), 1, "Sample & hold: lower sample rate. 1 = off."),
    ("lofi_crackle", "float", "Lo-fi", "Crackle amount", (0.0, 1.0), 0.0, "Vinyl pops and dust: how many (custom texture; a texture brings its own)."),
    ("lofi_crackle_level", "float", "Lo-fi", "Crackle loudness", (0.0, 1.0), 0.3, "How loud the pops are, for any texture. 0 = silent."),
    ("lofi_crackle_density", "float", "Lo-fi", "Crackle density", (0.0, 2.0), 0.5, "How often they come, for any texture: 0 = never, 0.5 = the default (sparse), 1 = twice as often."),
    ("lofi_hiss",  "float", "Lo-fi", "Tape hiss", (0.0, 1.0), 0.0, ""),
)

SCHEMA = _MASTER + _LAYERS + _MUSIC
# (the nature settings, params_nature, are the PC's: they stay in the soundmix project - the device plays nature_int and its heap is small)

KEYS = tuple(row[0] for row in SCHEMA)
_BY_KEY = {row[0]: row for row in SCHEMA}


def defaults():
    return {row[0]: row[5] for row in SCHEMA}


def groups():
    """[(group name, [rows])] in the order of the schema."""
    out = []
    for row in SCHEMA:
        if not out or out[-1][0] != row[2]:
            out.append((row[2], []))
        out[-1][1].append(row)
    return out


def clean(key, value):
    """The value coerced to the kind of the parameter and clamped to its range.  Raises KeyError for an unknown key,
    ValueError for a value that cannot be read."""
    row = _BY_KEY[key]
    kind, extra = row[1], row[4]
    if kind == "bool":
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)
    if kind == "choice":
        if value not in extra:
            raise ValueError("%s: %r is not one of %s" % (key, value, ", ".join(extra)))
        return value
    lo, hi = extra
    v = float(value) if kind == "float" else int(float(value))
    return min(hi, max(lo, v))


def validate(params, strict=False):
    """A full, clean parameter dict from a partial one: unknown keys are dropped (or raise when strict), bad values
    fall back to the default (or raise when strict)."""
    out = defaults()
    for k, v in params.items():
        try:
            out[k] = clean(k, v)
        except (KeyError, ValueError, TypeError):
            if strict:
                raise
    return out


def active_layers(p):
    """The layers that really play: the tool decides - music alone, or the nature sounds alone."""
    if p["tool"] == "music":
        return ("amb",) if p["amb_on"] else ()
    return tuple(n for n in NATURE if p[n + "_on"])


# ---------------------------------------------------------------------------------------------------------------------
# Presets: name -> (title, only the values that differ from the defaults).  Layers not listed stay as in the defaults,
# so every preset states its layers explicitly.

_OFF = {"amb_on": False}


def _p(**kw):
    d = dict(_OFF)
    d.update(kw)
    d["tool"] = "music" if kw.get("amb_on") else "sounds"           # the two tools never play together
    return d


PRESETS = {
    # ---- music ----
    "Deep Drift": ("Slow minor pads, a bell now and then, lots of reverb", _p(
        amb_on=True, amb_mode="drift", amb_key="D", amb_scale="minor", amb_chord_len=20, pad_attack=5, pad_release=7,
        lead_density=5, reverb_mix=0.5, reverb_size=0.85, lofi_hiss=0.05)),
    "Night Drone": ("A held root and fifth, a dark choir", _p(
        amb_on=True, amb_mode="drone", amb_key="A", amb_scale="phrygian", amb_octave=2, pad_inst="choir", pad_bright=0.3,
        amb_chord_size=3, amb_chord_len=30, lead_density=3, bass_level=0.5, reverb_mix=0.55, lofi_cutoff=4500)),
    "Glass Garden": ("Bright pads, sparkling bells, major lydian", _p(
        amb_on=True, amb_mode="drift", amb_key="F", amb_scale="lydian", pad_inst="glass", pad_bright=0.7, amb_octave=3,
        lead_density=16, lead_decay=4, lead_octave=3, delay_mix=0.35, reverb_mix=0.45)),
    "Lo-fi Keys": ("Dusty chord stabs with vinyl crackle, 72 bpm", _p(
        amb_on=True, amb_mode="chords", amb_key="E", amb_scale="dorian", amb_bpm=72, amb_chord_len=10, amb_swing=0.18,
        amb_chord_size=4, lead_inst="keys", lead_level=0.7, lead_chance=0.55, pad_level=0.3, pad_inst="warm", bass_level=0.4,
        delay_mix=0.15, reverb_mix=0.25, lofi_cutoff=4200, lofi_wow=14, lofi_flutter=4, lofi_drive=0.35, lofi_bits=12,
        lofi_crackle=0.5, lofi_hiss=0.1)),
    "Music Box": ("A sparse, lonely melody", _p(
        amb_on=True, amb_mode="music_box", amb_key="G", amb_scale="pentatonic", amb_bpm=50, amb_chord_len=24,
        lead_inst="music_box", lead_level=0.8, lead_chance=0.35, lead_decay=3, pad_level=0.25, bass_level=0.2,
        delay_mix=0.3, reverb_mix=0.4, lofi_wow=10, lofi_crackle=0.2)),
    "Slow Arp": ("A soft arpeggio over warm pads", _p(
        amb_on=True, amb_mode="arp", amb_key="C", amb_scale="major", amb_bpm=84, amb_chord_len=12, amb_chord_size=4,
        lead_inst="pluck", lead_chance=0.8, lead_decay=1.2, pad_level=0.4, delay_mix=0.35, delay_time=450,
        reverb_mix=0.35, lofi_cutoff=6000)),
    "Cassette Dream": ("Warbly strings and tape hiss", _p(
        amb_on=True, amb_mode="drift", amb_key="A#", amb_scale="mixolydian", pad_inst="strings", pad_bright=0.4,
        lead_inst="sine", lead_density=7, lofi_cutoff=3800, lofi_wow=28, lofi_wow_rate=0.7, lofi_flutter=8,
        lofi_drive=0.4, lofi_bits=10, lofi_srr=2, lofi_hiss=0.35, lofi_crackle=0.15)),
    "Rhodes Night": ("An electric piano over cello pads, slow and late", _p(
        amb_on=True, amb_mode="chords", amb_key="D", amb_scale="dorian", amb_bpm=64, amb_chord_len=12, amb_swing=0.12, amb_chord_size=4,
        lead_inst="epiano", lead_level=0.65, lead_chance=0.5, lead_decay=3, pad_inst="cello", pad_level=0.35, pad_bright=0.35, bass_level=0.4,
        delay_mix=0.2, reverb_mix=0.3, lofi_texture="dusty")),
    "Kalimba Rain": ("Kalimba drops over a shimmering pad", _p(
        amb_on=True, amb_mode="music_box", amb_key="E", amb_scale="minor_pent", amb_bpm=56, amb_chord_len=20, lead_inst="kalimba",
        lead_level=0.8, lead_chance=0.45, lead_decay=2.2, pad_inst="shimmer", pad_level=0.3, pad_attack=4, bass_level=0.25,
        delay_mix=0.3, delay_time=480, reverb_mix=0.45, lofi_texture="clean")),
    "Harp Meadow": ("A harp over a flute pad, major pentatonic", _p(
        amb_on=True, amb_mode="arp", amb_key="G", amb_scale="pentatonic", amb_bpm=70, amb_chord_len=14, amb_chord_size=3,
        lead_inst="harp", lead_level=0.7, lead_chance=0.7, lead_decay=3, pad_inst="flute", pad_level=0.45, pad_bright=0.6,
        delay_mix=0.25, reverb_mix=0.45, reverb_size=0.8)),
    "Vibes Lounge": ("Vibraphone and warm brass chords, a late-night lounge", _p(
        amb_on=True, amb_mode="chords", amb_key="F", amb_scale="mixolydian", amb_bpm=76, amb_chord_len=12, amb_swing=0.2, amb_chord_size=5,
        lead_inst="vibes", lead_level=0.65, lead_chance=0.5, lead_decay=3.5, pad_inst="brass", pad_level=0.25, pad_bright=0.3, bass_level=0.45,
        delay_mix=0.2, reverb_mix=0.35, lofi_texture="dusty")),
    "Marimba Walk": ("A marimba arpeggio over clarinet-like pads", _p(
        amb_on=True, amb_mode="arp", amb_key="A", amb_scale="dorian", amb_bpm=92, amb_chord_len=10, lead_inst="marimba", lead_level=0.75,
        lead_chance=0.8, lead_decay=1.4, pad_inst="reed", pad_level=0.3, pad_bright=0.4, delay_mix=0.25, reverb_mix=0.3)),
    "Guitar Dusk": ("A nylon-guitar arpeggio and cello pads", _p(
        amb_on=True, amb_mode="arp", amb_key="E", amb_scale="minor", amb_bpm=66, amb_chord_len=14, amb_chord_size=4, lead_inst="guitar",
        lead_level=0.7, lead_chance=0.75, lead_decay=2.5, pad_inst="cello", pad_level=0.4, pad_bright=0.35, delay_mix=0.2, reverb_mix=0.4,
        lofi_texture="dusty")),
    "Ensemble": ("A different instrument for every note: harp, kalimba, piano, vibes, bell, marimba", _p(
        amb_on=True, amb_mode="drift", amb_key="C", amb_scale="lydian", lead_inst="mix", lead_density=14, lead_decay=3, lead_level=0.6,
        pad_inst="shimmer", pad_level=0.5, delay_mix=0.3, reverb_mix=0.45)),
    "Analog Haze": ("A buzzy analog pad that opens and closes, a flute on top", _p(
        amb_on=True, amb_mode="drone", amb_key="G", amb_scale="minor", amb_octave=2, pad_inst="analog", pad_bright=0.25, pad_detune=14,
        pad_attack=6, lead_inst="flute", lead_density=6, lead_level=0.55, lead_octave=3, bass_level=0.4, reverb_mix=0.5, lofi_texture="worn")),
    # ---- mixes ----
    # ---- lite: what the device can afford (8 voices, no echo, one of three lo-fi textures) ----
    "Lo-fi Clean": ("Lite chord stabs, hardly any wear", _p(
        amb_on=True, amb_mode="chords", amb_quality="lite", amb_key="E", amb_scale="dorian", amb_bpm=72, amb_chord_len=10,
        amb_swing=0.15, lead_inst="keys", lead_chance=0.5, pad_level=0.3, bass_level=0.4, delay_mix=0.0, reverb_mix=0.3,
        lofi_texture="clean")),
    "Lo-fi Dusty": ("Lite chord stabs, a little crackle and wobble", _p(
        amb_on=True, amb_mode="chords", amb_quality="lite", amb_key="E", amb_scale="dorian", amb_bpm=72, amb_chord_len=10,
        amb_swing=0.15, lead_inst="keys", lead_chance=0.5, pad_level=0.3, bass_level=0.4, delay_mix=0.0, reverb_mix=0.3,
        lofi_texture="dusty")),
    "Lo-fi Worn": ("Lite chord stabs on a worn tape: crackle, hiss, crush", _p(
        amb_on=True, amb_mode="chords", amb_quality="lite", amb_key="E", amb_scale="dorian", amb_bpm=72, amb_chord_len=10,
        amb_swing=0.15, lead_inst="keys", lead_chance=0.5, pad_level=0.3, bass_level=0.4, delay_mix=0.0, reverb_mix=0.3,
        lofi_texture="worn")),
}



PRESETS_SLUGS = tuple("".join(c if c in "abcdefghijklmnopqrstuvwxyz0123456789-_" else "-" for c in n.lower()).strip("-") for n in PRESETS)


def preset(name):
    """The full parameter dict of a preset (defaults + the preset's values)."""
    return validate(PRESETS[name][1])
