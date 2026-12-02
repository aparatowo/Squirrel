# ui_logic.py - the controls of the app's tools, independent of any hardware: which setting is selected, what a key does, what the screen
# shows.  The device glue (sounds_app.py) feeds it key actions and draws its rows; the PC tests feed it the same actions.
#
# Keys (the action names of the Cardputer's keypad driver):
#   TAB                       the next tool (Ambient, Nature, and Loops when the card has some)
#   UP / DOWN  (w / s)        select a setting            LEFT / RIGHT  (a / d)   change it a little      - / =   change it more
#   ENTER                     this setting back to its default       r   everything back to the defaults
#   1 .. 5                    Ambient: the mode          z   Ambient: a surprise (new seed, mode, key, scale, instruments)
#   p / o                     next / previous preset (ready-made, then your own)      [ / ]   volume down / up      n  Ambient: new random seed
#   v                         save the settings as your own preset (named lofi-1 ...; Ambient keeps the seed too)     x   delete it
#   SPACE                     pause / play                           ESC   quit

from soundmix_gen import consts as C
from soundmix_gen import nature_int as NI
from soundmix_gen import params as P
from soundmix_gen.rng import Rng

COARSE = 4                                          # the - / = keys step this many times as far
ALIASES = {"w": "UP", "s": "DOWN", "a": "LEFT", "d": "RIGHT"}

# (key, label, how it steps, step): "choice" cycles, "lin" adds the step, "int" adds an int step, "log" multiplies, "vol" is the speaker volume
# The first three rows of every tool are the same: the volume, a surprise, the preset (a ready-made style / scene / loop).  Everything below them is for those who
# want to tweak.  Kinds: "vol" the speaker volume, "act" an action (LEFT / RIGHT / ENTER do it), "preset" cycles the presets, then "choice" "lin" "int" "log" as before.
HEAD_ROWS = (
    ("@volume", "Volume", "vol", 0.05),
    ("@surprise", "Surprise", "act", None),
)

LOFI_ROWS = HEAD_ROWS + (
    ("@preset", "Style", "preset", None),
    ("amb_mode", "Mode", "choice", None),
    ("amb_key", "Key", "choice", None),
    ("amb_scale", "Scale", "choice", None),
    ("amb_bpm", "Tempo", "int", 2),
    ("amb_chord_len", "Chord s", "log", 1.25),
    ("pad_inst", "Pad", "choice", None),
    ("lead_inst", "Lead", "choice", None),
    ("pad_level", "Pad lvl", "lin", 0.05),
    ("lead_level", "Lead lvl", "lin", 0.05),
    ("bass_level", "Bass lvl", "lin", 0.05),
    ("reverb_mix", "Reverb", "lin", 0.05),
    ("reverb_size", "Rv size", "lin", 0.05),
    ("lofi_texture", "Texture", "choice", None),
    ("lofi_amount", "Wear", "lin", 0.05),
    ("lofi_crackle_level", "Crackle", "lin", 0.05),
    ("lofi_crackle_density", "Dust", "lin", 0.1),
)

MODE_KEYS = {"1": "drift", "2": "drone", "3": "arp", "4": "chords", "5": "music_box"}


def music_presets():
    return [name for name, (_t, values) in P.PRESETS.items() if values.get("tool") == "music"]


class ToolUI:
    """The controls of one tool.  Subclasses set TAG, ROWS, the base settings, the presets and what the number keys do."""

    TAG = "?"
    ROWS = ()

    def __init__(self, volume=0.25):
        self.defaults = self._base({})
        self.p = dict(self.defaults)
        self.volume = volume
        self.sel = 0
        self.playing = True
        self.quit = False
        self.preset = None                          # the name of the preset in use, until a setting is changed by hand
        self.builtin = self._presets()
        self.user = []                              # [(name, the stored settings)] of the user's own presets (store.py fills it from the SD card)
        self.preset_i = -1
        # what the glue must do after handle():
        self.dirty = True                           # redraw
        self.params_changed = False                 # reconfigure the generator
        self.volume_changed = False                 # tell the speaker
        self.play_changed = False                   # pause / resume the speaker
        self.reseed = False                         # start the music over with a new seed (Ambient)
        self.load_seed = None                       # a loaded user preset carries a seed: the music restarts with it
        self.save_request = False                   # v / x: the glue stores or deletes the user preset
        self.delete_request = False
        self.next_tool = False                      # TAB

    # ---- what a subclass says ---------------------------------------------------------------------------------------------

    def _base(self, values):
        raise NotImplementedError

    def _presets(self):
        return []

    def _number_key(self, action):
        return False

    # ---- keys -------------------------------------------------------------------------------------------------------------

    def handle(self, action):
        """One key action (the keypad driver's string).  Sets the flags the glue reads, and returns True if the key meant something."""
        action = ALIASES.get(action, action)
        if action == "UP":
            self.sel = (self.sel - 1) % len(self.ROWS)
        elif action == "DOWN":
            self.sel = (self.sel + 1) % len(self.ROWS)
        elif action in ("LEFT", "RIGHT", "-", "="):
            self._step(1 if action in ("RIGHT", "=") else -1, COARSE if action in ("-", "=") else 1)
        elif action == "ENTER":
            self._reset_row()
        elif action == "r":
            self.p = dict(self.defaults)
            self.preset = None
            self.params_changed = True
        elif action in ("p", "o"):
            self._next_preset(1 if action == "p" else -1)
        elif action == "v":
            self.save_request = True
        elif action == "x":
            self.delete_request = self.is_user(self.preset)
        elif action in ("[", "]"):
            self._set_volume(self.volume + (0.05 if action == "]" else -0.05))
        elif action == "SPACE":
            self.playing = not self.playing
            self.play_changed = True
        elif action == "TAB":
            self.next_tool = True
        elif action == "ESC":
            self.quit = True
        elif not self._number_key(action):
            return False
        self.dirty = True
        return True

    def _set(self, key, value):
        value = P.clean(key, value)
        if self.p[key] != value:
            self.p[key] = value
            self.preset = None
            self.params_changed = True

    def _set_volume(self, v):
        v = min(1.0, max(0.0, round(v * 20.0) / 20.0))
        if v != self.volume:
            self.volume = v
            self.volume_changed = True

    def _step(self, direction, times):
        key, _label, how, step = self.ROWS[self.sel]
        if how == "vol":
            self._set_volume(self.volume + direction * step * times)
        elif how == "act":
            self._act()
        elif how == "preset":
            self._next_preset(direction)
        elif how == "choice":
            opts = P._BY_KEY[key][4]
            self._set(key, opts[(opts.index(self.p[key]) + direction) % len(opts)])
        elif how == "lin":
            self._set(key, round(self.p[key] + direction * step * times, 3))
        elif how == "int":
            self._set(key, self.p[key] + direction * step * times)
        else:                                       # log
            v = self.p[key]
            for _ in range(times):
                v = v * step if direction > 0 else v / step
            self._set(key, round(v, 2))

    def _reset_row(self):
        key, _label, how, _step = self.ROWS[self.sel]
        if how == "vol":
            self._set_volume(0.25)
        elif how == "act":
            self._act()
        elif how == "preset":
            pass                                    # (r puts everything back)
        else:
            self._set(key, self.defaults[key])

    @property
    def presets(self):
        """The names to cycle through: the ready-made ones, then the user's own."""
        return self.builtin + [name for name, _v in self.user]

    def is_user(self, name):
        return name is not None and any(n == name for n, _v in self.user)

    def _next_preset(self, direction):
        names = self.presets
        if not names:
            return
        if self.preset_i < 0:                       # nothing selected yet: p goes to the first preset, o to the last
            self.preset_i = 0 if direction > 0 else len(names) - 1
        else:
            self.preset_i = (self.preset_i + direction) % len(names)
        name = names[self.preset_i]
        if self.is_user(name):
            values = [v for n, v in self.user if n == name][0]
            self.load_seed = values.get("seed")
        else:
            values = P.PRESETS[name][1]
            self.load_seed = None
        self.p = self._base(values)
        self.preset = name
        self.params_changed = True

    def set_user_presets(self, entries, select=None):
        """The user's presets, as the store found them: [(name, settings)].  `select` makes one of them the current preset."""
        self.user = entries
        names = self.presets
        if select is not None and select in names:
            self.preset = select
            self.preset_i = names.index(select)
        elif self.preset not in names:
            self.preset = None
            self.preset_i = -1
        elif self.preset is not None:
            self.preset_i = names.index(self.preset)
        self.dirty = True

    def next_name(self):
        """'snd-1', 'lofi-1' ...: the first number not used by one of the user's presets of this tool."""
        taken = {n for n, _v in self.user}
        i = 1
        while "%s-%d" % (self.TAG.lower(), i) in taken:
            i += 1
        return "%s-%d" % (self.TAG.lower(), i)

    # ---- what to show -----------------------------------------------------------------------------------------------------

    def _act(self):
        """The Surprise row: a subclass says what it does."""

    def _fraction(self, key, how):
        """0..1 for the bar behind a numeric value (log scale for frequencies)."""
        if how == "vol":
            return self.volume
        if how in ("choice", "act", "preset"):
            return None
        lo, hi = P._BY_KEY[key][4]
        v = self.p[key]
        if how == "log":
            import math
            return min(1.0, max(0.0, math.log(max(v, lo) / lo) / math.log(hi / lo)))
        return min(1.0, max(0.0, (v - lo) / (hi - lo)))

    def _preset_text(self):
        name = self.preset or "custom"
        return (name[6:] if name.startswith("Lo-fi ") else name)[:13]       # (the row has 20 characters: the label, a blank, this)

    def _text(self, key, how):
        if how == "vol":
            return "%d%%" % int(self.volume * 100 + 0.5)
        if how == "act":
            return "ENTER"
        if how == "preset":
            return self._preset_text()
        v = self.p[key]
        if how == "choice":
            return str(v).replace("_", " ")
        if key == "amb_chord_len":
            return "%d s" % int(v + 0.5)
        if how == "int":
            return "%d" % v
        return "%.2f" % v

    def rows(self):
        """[(label, value text, bar fraction or None, selected)] for every setting."""
        out = []
        for i, (key, label, how, _step) in enumerate(self.ROWS):
            out.append((label, self._text(key, how), self._fraction(key, how), i == self.sel))
        return out

    LABEL = None                                    # what the header calls the tool (TAG is the internal name: preset names, logic)

    def header(self, cpu=None, underruns=0):
        """'<tool> <preset> <cpu>%' in 19 characters; II instead of the tool's name while paused."""
        tag = (self.LABEL or self.TAG) if self.playing else "II"
        stats = ""
        if cpu is not None:
            stats = " %d%%" % cpu + ("!" if underruns else "")
        room = 19 - len(tag) - 1 - len(stats)                   # 19 characters of 12 px at x = 2 fit the 240 px screen
        name = self.preset or "custom"
        if name.startswith("Lo-fi "):                           # the tool is called Ambient now: the style's name is not repeated
            name = name[6:]
        return "%s %s%s" % (tag, name[:room], stats)

    def take_flags(self):
        """(params_changed, volume_changed, play_changed): read once, then cleared."""
        f = (self.params_changed, self.volume_changed, self.play_changed)
        self.params_changed = self.volume_changed = self.play_changed = False
        return f


class LofiUI(ToolUI):
    TAG = "LOFI"
    LABEL = "AMBIENT"
    ROWS = LOFI_ROWS

    def _base(self, values):
        v = {"tool": "music", "amb_on": True, "amb_level": 1.0, "amb_quality": "lite", "volume": 1.0}
        v.update(values)
        v["tool"], v["amb_on"], v["amb_quality"], v["amb_level"] = "music", True, "lite", 1.0     # always the device's music
        return P.validate(v)

    def _presets(self):
        return music_presets()

    def _number_key(self, action):
        if action in MODE_KEYS:
            self._set("amb_mode", MODE_KEYS[action])
            return True
        if action == "n":
            self.reseed = True
            return True
        if action == "z":
            self.surprise()
            return True
        return False

    def seed_rng(self, n):
        """Where the surprises come from (the glue gives it the clock; the tests a number)."""
        self._rng = Rng(n or 1)

    def _act(self):
        self.surprise()

    def surprise(self):
        """z: a new seed, mode, key, scale and instruments, as the test page's Surprise button does (the tempo and the rest stay)."""
        if getattr(self, "_rng", None) is None:
            self._rng = Rng(7)
        r = self._rng
        self.p.update(amb_mode=r.choice(C.MODES), amb_key=r.choice(C.NOTES), amb_scale=r.choice(tuple(sorted(C.SCALES))),
                      pad_inst=r.choice(C.PAD_INSTRUMENTS), lead_inst=r.choice(C.LEAD_INSTRUMENTS))
        self.preset = None
        self.reseed = True
        self.params_changed = True
        self.dirty = True


NATURE_ROWS = HEAD_ROWS + (
    ("@preset", "Scene", "preset", None),
    ("wind_level", "Wind", "lin", 0.05), ("wind_force", "Force", "lin", 0.05), ("wind_gust", "Gusts", "lin", 0.05),
    ("sea_level", "Sea", "lin", 0.05), ("sea_period", "Wave s", "log", 1.2), ("sea_size", "Wave", "lin", 0.05),
    ("rain_level", "Rain", "lin", 0.05), ("rain_drops", "Drops", "lin", 0.05), ("rain_surface", "Surface", "choice", None),
    ("stream_level", "Stream", "lin", 0.05), ("stream_flow", "Flow", "lin", 0.05),
    ("fire_level", "Fire", "lin", 0.05), ("fire_crackle", "Crackle", "lin", 0.05),
    ("birds_level", "Birds", "lin", 0.05), ("birds_kind", "Bird", "choice", None), ("birds_rate", "Calls", "log", 1.25),
    ("crickets_level", "Cricket", "lin", 0.05), ("crickets_count", "Count", "int", 1),
    ("thunder_level", "Thunder", "lin", 0.05), ("thunder_rate", "Claps", "lin", 0.5), ("thunder_distance", "Far", "lin", 0.05),
)


class NatureUI(ToolUI):
    """The nature sounds, synthesised live (nature_int.py): a mixer of eight layers, each with its level and a few settings, and ready-made scenes (p / o).
    The settings are the generator's own (nature_int.DEFAULTS), not params.SCHEMA: the device does not carry that."""

    TAG = "NATURE"
    LABEL = "NATURE"
    ROWS = NATURE_ROWS

    def __init__(self, volume=0.25):
        ToolUI.__init__(self, volume)
        self._next_preset(1)                        # it opens on the first scene, playing: an empty mixer is silence, and silence is not a start
        self.defaults = dict(self.p)                # (r goes back to it)
        self.params_changed = False

    def _base(self, values):
        v = dict(NI.DEFAULTS)
        v.update(values)
        return v

    def _presets(self):
        return [name for name, _v in NI.SCENES]

    def _number_key(self, action):
        if action == "n":
            self.reseed = True
            return True
        if action == "z":
            self.surprise()
            return True
        return False

    def seed_rng(self, n):
        self._rng = Rng(n or 1)

    def surprise(self):
        """z: one to three layers at random levels (and a random surface / bird)."""
        if getattr(self, "_rng", None) is None:
            self._rng = Rng(7)
        r = self._rng
        v = dict(NI.DEFAULTS)                 # every layer off, then one to three on
        for _ in range(1 + int(r.random() * 3)):
            v[r.choice(NI.LAYERS) + "_level"] = round(0.35 + 0.5 * r.random(), 2)
        v["rain_surface"] = r.choice(NI.SURFACES)
        v["birds_kind"] = r.choice(NI.BIRD_KINDS)
        self.p = v
        self.preset = None
        self.reseed = True
        self.params_changed = True
        self.dirty = True

    def _set(self, key, value):
        if key in NI.RANGES:
            lo, hi = NI.RANGES[key]
            value = min(hi, max(lo, value))
            if isinstance(lo, int):
                value = int(value)
        if self.p[key] != value:
            self.p[key] = value
            self.preset = None
            self.params_changed = True

    def _step(self, direction, times):
        key, _label, how, step = self.ROWS[self.sel]
        if how == "choice":
            opts = NI.OPTIONS[key]
            self._set(key, opts[(opts.index(self.p[key]) + direction) % len(opts)])
        else:
            ToolUI._step(self, direction, times)

    def _next_preset(self, direction):
        names = self.presets
        self.preset_i = (self.preset_i + direction) % len(names) if self.preset_i >= 0 else (0 if direction > 0 else len(names) - 1)
        name = names[self.preset_i]
        self.p = self._base([v for n, v in NI.SCENES if n == name][0])
        self.preset = name
        self.params_changed = True

    def _act(self):
        self.surprise()

    def _fraction(self, key, how):
        if how == "vol":
            return self.volume
        if how in ("choice", "act", "preset"):
            return None
        lo, hi = NI.RANGES[key]
        v = self.p[key]
        if how == "log":
            import math
            return min(1.0, max(0.0, math.log(max(v, 0.01) / max(lo, 0.01)) / math.log(hi / max(lo, 0.01)))) if lo > 0 else min(1.0, v / hi)
        return min(1.0, max(0.0, (v - lo) / (hi - lo)))

    def _text(self, key, how):
        if how == "vol":
            return "%d%%" % int(self.volume * 100 + 0.5)
        if how == "act":
            return "ENTER"
        if how == "preset":
            return self._preset_text()
        v = self.p[key]
        if how == "choice":
            return str(v)
        if how == "int":
            return "%d" % v
        return "%.2f" % v

    def active_layers(self):
        return [n for n in NI.LAYERS if self.p[n + "_level"] > 0.0]


class LoopsUI(ToolUI):
    """The pre-rendered nature loops on the SD card (wind, sea, rain, a stream, a fire, birds, crickets, thunder): pick one, set the volume.  The names come
    from the card (set_names)."""

    TAG = "LOOP"
    LABEL = "LOOPS"
    ROWS = HEAD_ROWS + (("loop", "Loop", "choice", None),)

    def __init__(self, volume=0.25):
        self.names = []
        ToolUI.__init__(self, volume)

    def _base(self, values):
        return {"loop": values.get("loop") or (self.names[0] if self.names else "")}

    def set_names(self, names):
        self.names = list(names)
        if self.p.get("loop") not in self.names:
            self.p["loop"] = names[0] if names else ""
            self.params_changed = bool(names)
        self.defaults = dict(self.p)
        self.dirty = True

    def _step(self, direction, times):
        if self.ROWS[self.sel][2] != "choice":
            return ToolUI._step(self, direction, times)
        self._cycle(direction)

    def _act(self):
        """Surprise: a loop picked at random."""
        if self.names:
            if getattr(self, "_rng", None) is None:
                self._rng = Rng(11)
            self.p["loop"] = self._rng.choice(self.names)
            self.params_changed = True

    def seed_rng(self, n):
        self._rng = Rng(n or 1)

    def _cycle(self, direction):
        if self.names:
            i = self.names.index(self.p["loop"]) if self.p["loop"] in self.names else -1
            self.p["loop"] = self.names[(i + direction) % len(self.names)]
            self.params_changed = True

    def _next_preset(self, direction):              # p / o: the next / previous loop
        self._cycle(direction)

    def _set(self, key, value):
        self.p[key] = value
        self.params_changed = True

    def _reset_row(self):
        how = self.ROWS[self.sel][2]
        if how == "vol":
            self._set_volume(0.25)
        elif how == "act":
            self._act()

    def _fraction(self, key, how):
        return self.volume if how == "vol" else None

    def _text(self, key, how):
        if how == "vol":
            return "%d%%" % int(self.volume * 100 + 0.5)
        if how == "act":
            return "ENTER"
        return self.p["loop"] or "no loops"

    def handle(self, action):
        if ALIASES.get(action, action) == "z":       # the same key as the other tools' surprise
            self._act()
            self.dirty = True
            return True
        return ToolUI.handle(self, action)

    def header(self, cpu=None, underruns=0):
        tag = (self.LABEL or self.TAG) if self.playing else "II"
        stats = ""
        if cpu is not None:
            stats = " %d%%" % cpu + ("!" if underruns else "")
        return "%s %s%s" % (tag, (self.p["loop"] or "no loops")[:19 - len(tag) - 1 - len(stats)], stats)


class AppUI:
    """All the tools; TAB switches.  Delegates to the current tool's controls."""

    def __init__(self, volume=0.25):
        self.tools = [LofiUI(volume), NatureUI(volume), LoopsUI(volume)]
        self.current = 0
        self.tool_changed = False

    @property
    def ui(self):
        return self.tools[self.current]

    @property
    def quit(self):
        return any(t.quit for t in self.tools)

    def handle(self, action):
        ui = self.ui
        ok = ui.handle(action)
        if ui.next_tool:
            ui.next_tool = False
            self.current = (self.current + 1) % len(self.tools)
            if self.ui.TAG == "LOOP" and not self.ui.names:            # no loops on the card: the Loops tool is not offered
                self.current = (self.current + 1) % len(self.tools)
            self.tool_changed = True
            self.ui.dirty = True
        return ok
