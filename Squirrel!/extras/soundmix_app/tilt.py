# tilt.py - the Tilt sub-app on the Cardputer ADV: the accelerometer rolls a ball (tilt_logic.py has the game).  TiltApp is the screen-and-keys
# logic around it (no M5 import: the PC tests drive it with a fake accelerometer and a fake display); run() is the hardware loop.
#
#   First run: three poses are asked for (flat, tilted right, tilted away) to learn the axes; kept in /sd/soundmix/tilt.json with the best score.
#   ENTER starts / goes on     1 / 2 / 3  the game     c  calibrate again     ESC  back to the menu
#   Fighter: tilt flies, Fn (held) is the machine gun, ENTER the rocket.

import json
import os
import time

import math

from soundmix_app import theme as TH

from soundmix_app import fighter3d_logic as F3
from soundmix_app import fighter_logic as FL
from soundmix_app import tilt_logic as T
from soundmix_app.scores import NAME_MAX, Scores

FILE = "/sd/soundmix/tilt.json"
GOOD = 0x00FF00                                     # the dots
WALL = 0x808080
RED, GREEN = 0xFF0000, 0x00B050                     # the fields of Goal
STEPS = (("Lay it FLAT", "screen up, then ENTER"), ("Stand it on its RIGHT edge", "(screen to the left) ENTER"),
         ("Stand it on its LEFT edge", "(screen to the right) ENTER"), ("Stand it on its TOP edge", "(away from the keys) ENTER"),
         ("Stand it on its BOTTOM edge", "(keyboard side down) ENTER"), ("Hold it how you PLAY", "(your neutral angle) ENTER"))
# vibration (the buzzer / vibration motor on G13, hw/buzzer.py): event -> (priority, the buzzer's mode); a stronger signal is not cut off by a weaker one
VIBES = {"shot": (1, "click"), "hit": (1, "click"), "bounce": (1, "click"), "pickup": (2, "click"), "collect": (2, "click"), "break": (3, "short"),
         "rocket": (3, "short"), "weapon": (4, "double"), "unlock": (3, "short"), "heal": (3, "double"), "shield": (3, "short"), "laser": (4, "triple"), "level": (3, "double"), "goal": (4, "short"), "late": (4, "short"), "clear": (4, "triple"), "crash": (5, "double"),
         "over": (6, "long")}
BOOST_VIBE_EVERY = 0.12                             # s between the pulses of the afterburner's rumble
MAX_DT = 0.05                                       # a slow loop turn must not let the ball jump through a wall


BEST_KEYS = {"tilt": "best", "goal": "goal_best", "fighter": "fighter_best", "fighter3d": "fighter3d_best", "fighter3d_t": "fighter3d_t_best",
             "fighter_360": "fighter360_best"}
DEFAULTS = {"best": 0, "goal_best": 0, "fighter_best": 0, "fighter3d_best": 0, "fighter3d_t_best": 0, "fighter360_best": 0, "vibe": True, "twist": False,
            "mode360": False, "volume": 0.3, "mute": False}
GAMES = ("tilt", "goal", "fighter", "fighter3d")      # the four tiles


def load(path):
    """(Calibration or None, {option: value}) from the file; a missing or damaged file is simply 'nothing yet', a damaged value is the default."""
    opts = dict(DEFAULTS)
    cal = None
    try:
        with open(path) as f:
            d = json.load(f)
        cal = T.calibration_from_dict(d.get("cal") or {})
        for k, default in DEFAULTS.items():
            try:
                if k in d:
                    opts[k] = type(default)(d[k])
            except (TypeError, ValueError):
                pass
        opts["volume"] = min(1.0, max(0.0, float(opts["volume"])))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return cal, opts


def save(path, cal, opts):
    folder = path.rsplit("/", 1)[0]
    cur = ""
    for part in folder.strip("/").split("/"):
        cur += "/" + part
        try:
            os.mkdir(cur)
        except OSError:
            pass
    d = dict(opts)
    d["cal"] = cal.to_dict() if cal else None
    with open(path, "w") as f:
        json.dump(d, f)


class TiltApp:
    def __init__(self, path=FILE, seed=1, scores_path=None):
        self.path = path
        self.scores = Scores(scores_path or path.rsplit("/", 1)[0] + "/scores.json")      # the high scores: on the SD card, next to the settings
        self.name_buf = ""                           # the signature being typed (mode "name")
        self.caps = False                            # Aa pressed: capitals
        self.pending = None                          # (kind, score) waiting for its signature
        self._name_shown = None
        self.cal, opts = load(path)
        self.vibe, self.twist, self.volume, self.muted = opts["vibe"], opts["twist"], opts["volume"], opts["mute"]
        self.mode360 = opts["mode360"]               # the 2D fighter's second mode: solids from every side, the weapons all round
        self._game_tk = "tilt"
        self.audio_changed = True                    # the speaker's volume has to be set (the glue reads and clears this)
        self.flash = ""                              # a short message in the status line (volume, a weapon caught ...), for `flash_t` seconds
        self.flash_t = 0.0
        self.seed = seed
        self.kind = "tilt"                           # the game on offer: tilt (dots), goal, fighter (2D) or fighter3d
        self.best = {k: opts[v] for k, v in BEST_KEYS.items()}
        for k in self.best:                          # the table is the truth; the bests in tilt.json are what older versions kept
            self.best[k] = max(self.best[k], self.scores.best(k))
        self.vibes = []                              # [(priority, mode)] for the glue to give the buzzer (only while the vibration is on)
        self._boost_t = 0.0
        self._learned = None                         # the calibration while its fourth pose is awaited
        self.shield = self.laser = False             # Aa / OPT were pressed in the 3D fighter: the next step uses them
        self.rocket = False                          # ENTER was pressed in the fighter game: the next step fires it
        self._health_shown = None                    # what the health bar shows now
        self._marks_shown = None                     # what the strip of the weapons' marks shows now
        self._f3prev = []                            # the primitives of the 3D fighter's last picture (to be erased)
        self._fprev = []                             # the rectangles the fighter screen drew last time (to be erased)
        self.game = T.Game(seed)
        self.game.best = self.best["tilt"]
        self.poses = []                              # the readings of the calibration so far
        self.mode = "cal" if self.cal is None else "title"        # cal -> title -> play -> over
        self.quit = False
        self.accel = (0.0, 0.0, 0.0)
        self._live = None
        self.sounds = []                             # [(Hz, ms)] for the glue to play
        self.message = ""
        self.full = True                             # the whole screen has to be drawn
        self._shown = None                           # what the cached parts show: (hud text, ball box, dot box, obstacle count, mode)
        self._ball = None
        self._dot = None
        self._drawn_obstacles = 0
        self._layout = None

    def _table_key(self, kind):
        """The key of the table / best of a game: a game's second mode (the 3D fighter's tunnel, the 2D fighter's 360) counts apart from its classic one."""
        if kind == "fighter3d" and self.twist:
            return "fighter3d_t"
        if kind == "fighter" and self.mode360:
            return "fighter_360"
        return kind

    def _tk(self):
        return self._table_key(self.kind)

    def _toggle_mode(self):
        """t: the second mode of the game on offer (3D: the turning tunnel; 2D: 360 degrees); the others have none."""
        if self.kind == "fighter3d":
            self.twist = not self.twist
            self._flash("")
            return "tunnel turns: " + ("on" if self.twist else "off")
        if self.kind == "fighter":
            self.mode360 = not self.mode360
            return "360 mode: " + ("on" if self.mode360 else "off")
        return "this game has no second mode"

    def _flash(self, text, seconds=1.8):
        self.flash, self.flash_t = text, seconds

    def _volume_key(self, action):
        """m = mute, -/+ = the speaker's volume (in any screen but the typing of a signature and the calibration)."""
        if action == "m":
            self.muted = not self.muted
            self._flash("MUTE" if self.muted else "sound on %d%%" % int(self.volume * 100 + 0.5))
        else:
            step = 0.1 if action in ("=", "+") else -0.1
            self.volume = min(1.0, max(0.0, round(self.volume + step, 2)))
            self.muted = False
            self._flash("volume %d%%" % int(self.volume * 100 + 0.5))
        self.audio_changed = True
        self._save()

    def _move_tile(self, action):
        """A key moves the selection on the 2 x 2 tiles of the games (the arrows, wasd); True if the key was one of them."""
        i = GAMES.index(self.kind)
        r, c = divmod(i, 2)
        if action in ("LEFT", "a") and c == 1:
            i -= 1
        elif action in ("RIGHT", "d") and c == 0:
            i += 1
        elif action in ("UP", "w") and r == 1:
            i -= 2
        elif action in ("DOWN", "s") and r == 0:
            i += 2
        elif action not in ("LEFT", "a", "RIGHT", "d", "UP", "w", "DOWN", "s"):
            return False
        self.kind = GAMES[i]
        self.full = True
        return True

    def _today(self):
        """The date for a score ("" while the clock is not set)."""
        try:
            t = time.localtime()
            return "%04d-%02d-%02d" % (t[0], t[1], t[2]) if t[0] >= 2024 else ""
        except Exception:
            return ""

    def _finish(self):
        """The game is over: a new record asks for a signature, any other place in the table is written down with the last name used."""
        kind, score = self._tk(), self.game.score
        place = self.scores.rank(kind, score)
        self.message = ""
        if place == 1:
            self.pending = (kind, score)
            self.name_buf, self.caps, self._name_shown = self.scores.last_name, False, None
            self.mode = "name"
            self.sounds.append((1500, 80))
        else:
            if place is not None:
                self.scores.add(kind, score, None, self._today())
                self.message = "#%d in the table" % place
            self.mode = "over"
        self.full = True
        self._save()

    def _name_key(self, action):
        """Typing the signature of a record: letters, digits, symbols; Aa = capitals; BACKSPACE; ENTER signs; ESC leaves the record unsigned."""
        if action in ("ENTER", "ESC"):
            kind, score = self.pending
            self.scores.add(kind, score, self.name_buf if action == "ENTER" else "", self._today())
            self.pending = None
            self.message = "signed: " + self.name_buf if (action == "ENTER" and self.name_buf) else "record saved"
            self.mode, self.full = "over", True
            self._save()
        elif action == "BACKSPACE":
            self.name_buf = self.name_buf[:-1]
        elif action == "Aa":
            self.caps = not self.caps
        else:
            ch = " " if action == "SPACE" else (action if isinstance(action, str) and len(action) == 1 else "")
            if ch and " " <= ch <= "~" and len(self.name_buf) < NAME_MAX:
                self.name_buf += ch.upper() if self.caps else ch

    def key(self, action, accel):
        if self.mode == "name":
            return self._name_key(action)
        if action in ("m", "-", "_", "=", "+") and self.mode != "cal":      # volume and mute work in every screen
            return self._volume_key(action)
        if self.mode == "hall":                      # the table of the high scores: 1-4 pick another game, anything else goes back
            if action in ("1", "2", "3", "4"):
                self.kind = GAMES[int(action) - 1]
            elif action == "t":                      # the other table of the game (classic / the second mode)
                self._toggle_mode()
                self._save()
            else:
                self.mode = "title"
            self.full = True
            return
        if self.mode == "play" and self.kind in ("fighter", "fighter3d") and action in ("Aa", "OPT"):          # the shield and the laser of the fighters
            if action == "Aa":
                self.shield = True
            else:
                self.laser = True
            return
        if action == "ESC":
            self.quit = True
        elif action == "h" and self.mode in ("title", "over"):
            self.mode, self.full = "hall", True
        elif action in ("1", "2", "3", "4") and self.mode in ("title", "over"):
            self.kind = GAMES[int(action) - 1]
            self.message, self.full = "", True
            self.mode = "title"
        elif self.mode in ("title", "over") and self._move_tile(action):
            self.mode = "title"
        elif action == "v" and self.mode in ("title", "over"):
            self.vibe = not self.vibe
            self.message, self.full = "vibration " + ("on" if self.vibe else "off"), True
            self.mode = "title"
            if self.vibe:
                self.vibes.append(VIBES["crash"])
            self._save()
        elif action == "t" and self.mode in ("title", "over"):                  # the second mode of the game on offer
            self.message, self.full, self.mode = self._toggle_mode(), True, "title"
            self._save()
        elif action == "n" and self.mode in ("title", "over") and self.cal is not None:      # the angle the games are played at: the way it is held now
            self.cal.set_play(accel)
            self.message, self.full, self.mode = "play angle set", True, "title"
            self._save()
        elif action == "c":
            self.poses, self.mode, self.message, self.full = [], "cal", "", True
        elif action in ("ENTER", "SPACE"):
            if self.mode == "cal":
                self.poses.append(tuple(accel))
                if len(self.poses) == 5:                      # flat and the four edges: the axes, their zeros and scales are known
                    cal = T.AngleCalibration.learn(*self.poses)
                    if isinstance(cal, str):
                        self.message = cal[:34]
                        self.poses = []
                        self.sounds.append((300, 200))
                    else:
                        self._learned = cal                       # the sixth pose is the angle the games are played at
                elif len(self.poses) == 6:
                    self._learned.set_play(self.poses[5])
                    self.cal, self.mode, self.message = self._learned, "title", "calibrated"
                    self._save()
                    self.sounds.append((1200, 80))
                self.full = True
            elif self.mode == "play":
                self.rocket = self.kind in ("fighter", "fighter3d")
            elif self.mode in ("title", "over"):
                self.game = self._cls()(self.seed + self.game.rng.u32() % 1000)
                self._game_tk = self._tk()
                self.game.best = self.best[self._game_tk]
                if self.kind == "fighter3d":
                    self.game.twist_mode = self.twist
                elif self.kind == "fighter":
                    self.game.mode360 = self.mode360
                self.game.start()
                self.mode, self.full = "play", True

    def _cls(self):
        return {"tilt": T.Game, "goal": T.Goal, "fighter": FL.Fighter, "fighter3d": F3.Fighter3D}[self.kind]

    def _save(self):
        tk = self._game_tk                           # (the table of the game that was played, not of the mode that is selected now)
        if isinstance(self.game, self._cls()):
            self.best[tk] = max(self.best[tk], self.game.best)
        opts = {v: self.best[k] for k, v in BEST_KEYS.items()}
        opts.update(vibe=self.vibe, twist=self.twist, mode360=self.mode360, volume=self.volume, mute=self.muted)
        try:
            save(self.path, self.cal, opts)
        except OSError as e:
            self.message = ("%s" % e)[:30]

    def step(self, accel, dt, held=()):
        """One loop turn; accel is (x, y, z) in g, held the names of the keys held down (Fn = the machine gun)."""
        self.accel = accel
        if self.flash_t > 0.0:
            self.flash_t = max(0.0, self.flash_t - dt)
        if self.mode != "play":
            return
        tx, ty = self.cal.tilt(accel)
        if self.kind == "fighter":
            events = self.game.step(tx, ty, min(dt, MAX_DT), "FN" in held, self.rocket, self.shield, self.laser)
            self.rocket = self.shield = self.laser = False
        elif self.kind == "fighter3d":
            events = self.game.step(tx, ty, min(dt, MAX_DT), "FN" in held, "SPACE" in held, self.rocket, self.shield, self.laser)
            self.rocket = self.shield = self.laser = False
        else:
            events = self.game.step(tx, ty, min(dt, MAX_DT))
        if self.vibe:
            for ev in events:
                if ev in VIBES:
                    self.vibes.append(VIBES[ev])
            if self.kind == "fighter3d" and self.game.boosting:                # the afterburner's rumble
                self._boost_t += dt
                if self._boost_t >= BOOST_VIBE_EVERY:
                    self._boost_t = 0.0
                    self.vibes.append((1, "click"))
        for ev in events:
            if ev == "shot":
                self.shots = getattr(self, "shots", 0) + 1
                if self.shots % 3 == 0:
                    self.sounds.append((1400, 10))
            elif ev == "hit":
                self.sounds.append((700, 15))
            elif ev == "break":
                self.sounds.append((300, 90))
            elif ev == "rocket":
                self.sounds.append((120, 300))
            elif ev == "weapon":
                self.sounds.append((2200, 70))
                self.sounds.append((2900, 120))
                w = self.game.last_weapon
                text = {"rocket": "ROCKETS", "shield": "SHIELD", "laser": "LASER", "gun": "CANNONS"}.get(w, "weapon")
                if w == "gun":
                    text += " x%d" % self.game.guns
                elif w == "laser" and getattr(self.game, "lasers", 1) > 1:
                    text = "LASERS x%d" % self.game.lasers
                self._flash("got the " + text + "!", 2.5)
            elif ev == "unlock":
                self.sounds.append((1000, 80))
                self._flash({"rocket": "ROCKETS: red ring", "shield": "SHIELD: blue ring", "laser": "LASER: green ring"}.get(self.game.last_unlock, "unlocked"), 3.0)
            elif ev == "heal":
                self.sounds.append((1800, 80))
                self.sounds.append((2400, 120))
                self._flash("+25% health", 2.0)
            elif ev == "shield":
                self.sounds.append((900, 120))
            elif ev == "shield_end":
                self.sounds.append((500, 120))
            elif ev == "laser":
                self.sounds.append((2600, 260))
            elif ev == "pickup":
                self.sounds.append((1700, 50))
            elif ev == "clear":
                self.sounds.append((2400, 220))
            elif ev == "goal":
                self.sounds.append((1800, 150))
            elif ev in ("crash", "late"):
                self.sounds.append((250, 250))
            elif ev == "collect":
                self.sounds.append((1500, 40))
            elif ev == "level":
                self.sounds.append((2000, 120))
            elif ev == "bounce":
                self.sounds.append((220, 25))
            elif ev == "over":
                self.sounds.append((400, 400))
                self._finish()

    # ---- drawing: only what moved is repainted ------------------------------------------------------------------------------------

    def _poly(self, Lcd, x, y, r, n, colour, turn=0.0):
        """The outline of a regular n-gon (r = the distance of the corners from the centre) - symbols are made of lines."""
        pts = [(int(x + r * math.cos(turn + 6.2832 * i / n)), int(y + r * math.sin(turn + 6.2832 * i / n))) for i in range(n)]
        for i in range(n):
            Lcd.drawLine(pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1], colour)

    def _draw_fighter(self, Lcd):
        """The 2D fighter: the last picture's lines are drawn again in the background colour, then the new picture, then the weapons' marks."""
        for p in self._fprev:
            self._prim(Lcd, p, TH.BG)
        prims = FL.scene(self.game)
        for p in prims:
            self._prim(Lcd, p, None)
        self._fprev = prims
        self._draw_marks(Lcd)

    def _draw_3d(self, Lcd):
        """The 3D fighter: the last picture's lines are drawn again in the background colour, then the new picture (a clear of the arena would flash)."""
        for p in self._f3prev:
            self._prim(Lcd, p, TH.BG)
        prims = F3.scene(self.game)
        for p in prims:
            self._prim(Lcd, p, None)
        self._f3prev = prims
        self._draw_marks(Lcd)

    def _draw_health(self, Lcd):
        """The health bar at the right of the top line (2D fighter): 100 px wide, green, yellow below half, red below a quarter; drawn only when it changes."""
        h = max(0.0, self.game.health)
        state = int(h * 0.5 + 0.5)
        if state == self._health_shown:
            return
        self._health_shown = state
        Lcd.fillRect(126, 2, 106, 12, TH.BG)
        Lcd.drawRect(127, 3, 104, 10, TH.DIM)
        if h > 0.0:
            colour = TH.ACCENT if h > 50.0 else TH.WARN if h > 25.0 else 0xFF2020
            Lcd.fillRect(129, 5, int(h), 6, colour)

    def _draw_marks(self, Lcd):
        """The strip at the bottom: how charged the rocket, the shield, the laser and the afterburner are (R S L B; a weapon not caught yet is dim and
        empty), redrawn only when a mark changes."""
        marks = self.game.marks()
        state = tuple((m[0], int(m[2] * 16), m[3], m[4]) for m in marks)
        if state == self._marks_shown:
            return
        self._marks_shown = state
        y = T.H - 13
        for i, (letter, colour, frac, ready, owned) in enumerate(marks):
            x = 4 + i * 57
            Lcd.fillRect(x, y, 56, 13, TH.BG)
            Lcd.setTextColor(colour if ready else TH.DIM, TH.BG)
            Lcd.drawString(letter if owned else "-", x, y)
            Lcd.drawRect(x + 10, y + 4, 41, 6, TH.DIM)
            if owned:
                Lcd.fillRect(x + 11, y + 5, int(frac * 39), 4, colour if ready else TH.DIM)

    @staticmethod
    def _prim(Lcd, p, colour):
        kind = p[0]
        if kind == "L":
            Lcd.drawLine(p[1], p[2], p[3], p[4], p[5] if colour is None else colour)
        elif kind == "C":
            Lcd.drawCircle(p[1], p[2], p[3], p[4] if colour is None else colour)
        else:
            Lcd.drawPixel(p[1], p[2], p[3] if colour is None else colour)

    def _best_line(self, kind=None, limit=30):
        """"best 120 Ann" for a game (the one on offer by default; the 3D fighter's tunnel mode has its own table, shown with a T)."""
        kind = kind or self.kind
        tk = self._table_key(kind)
        rows = self.scores.rows(tk)
        prefix = {"fighter3d_t": "T ", "fighter_360": "360 "}.get(tk, "")
        if rows and rows[0][0] >= self.best[tk]:
            return (prefix + "best %d %s" % (rows[0][0], rows[0][1]))[:limit]
        return (prefix + "best %d" % self.best[tk])[:limit]

    def _draw_tiles(self, Lcd, g):
        """The menu of the games: four tiles (2 x 2) with big names; the selected one is outlined in the accent colour."""
        names = {"tilt": "1 DOTS", "goal": "2 GOAL", "fighter": "3 GUNS", "fighter3d": "4 3D"}
        about = {"tilt": "collect the dots before the time runs out", "goal": "reach the green field, avoid the red",
                 "fighter": "Fn cannons  catch the rings", "fighter3d": "Fn cannons  SPACE boost  catch rings"}
        for i, kind in enumerate(GAMES):
            r, c = divmod(i, 2)
            x, y, w, h = 3 + c * 119, 2 + r * 46, 115, 44
            sel = kind == self.kind
            colour = TH.ACCENT if sel else TH.DIM
            Lcd.drawRect(x, y, w, h, colour)
            if sel:
                Lcd.drawRect(x + 1, y + 1, w - 2, h - 2, colour)
            Lcd.setTextSize(2)
            Lcd.setTextColor(TH.ACCENT if sel else TH.FG, TH.BG)
            Lcd.drawString(names[kind], x + 6, y + 2)
            Lcd.setTextSize(1)
            Lcd.setTextColor(TH.WARN if sel else TH.DIM, TH.BG)
            Lcd.drawString(self._best_line(kind, 18), x + 6, y + 29)
        Lcd.setTextSize(1)
        if self.mode == "over":
            status = ("GAME OVER  score %d  %s" % (g.score if isinstance(g, self._cls()) else 0, self.message))[:38]
            colour = TH.ACCENT
        else:
            status = (self.message or about[self.kind])[:38]
            colour = TH.WARN if self.message else TH.DIM
        for text, y, col in ((status, 94, colour), ("ENTER play  h scores  m mute  -/+ vol", 107, TH.FG), ("c calib  n angle  v vibe  t mode  ESC", 120, TH.DIM)):
            Lcd.setTextColor(col, TH.BG)
            Lcd.drawString(text, T.MARGIN, y)

    def _fields(self):
        """[(x, y, w, h, colour)] of the goal game's fields (none in the dots game: its obstacles are drawn as they appear)."""
        g = self.game
        if self.kind != "goal" or not isinstance(g, T.Goal):
            return []
        return [(int(x), int(y), int(w), int(h), RED) for x, y, w, h in g.reds] + [tuple(int(v) for v in g.green) + (GREEN,)]

    def _text(self, Lcd, lines):
        Lcd.setTextSize(1)
        for (colour, text, y) in lines:
            Lcd.setTextColor(colour, TH.BG)
            Lcd.drawString(text, T.MARGIN + 2, y)

    def draw(self, Lcd):
        g = self.game
        if self.full:
            Lcd.fillScreen(TH.BG)
            self._shown, self._ball, self._dot, self._drawn_obstacles, self._layout = None, None, None, 0, None
            self._fprev = []
            self._f3prev = []
            self._marks_shown = None
            self._health_shown = None
            self._f3prev = []
            if self.mode == "cal":
                n = len(self.poses)
                lines = [(TH.ACCENT, "Calibration %d/6" % (n + 1), 30), (TH.FG, STEPS[n][0], 54), (TH.DIM, STEPS[n][1], 72)]
                if self.message:
                    lines.append((TH.WARN, self.message, 100))
                self._text(Lcd, lines)
            elif self.mode == "name":
                kind, score = self.pending
                self._text(Lcd, [(TH.ACCENT, "NEW RECORD!  %d" % score, 12), (TH.FG, "Sign with your name (%d max):" % NAME_MAX, 36),
                                 (TH.DIM, "ENTER sign   ESC unsigned   Aa caps", 100)])
                self._name_shown = None
            elif self.mode == "hall":
                tk = self._tk()
                rows = self.scores.rows(tk)
                title = {"tilt": "DOTS", "goal": "GOAL", "fighter": "GUNS", "fighter3d": "3D", "fighter3d_t": "3D TUNNEL", "fighter_360": "GUNS 360"}[tk]
                lines = [(TH.ACCENT, "HIGH SCORES  " + title, 4)]
                for i, (score, who, day) in enumerate(rows[:8]):
                    lines.append((TH.FG if i else TH.WARN, ("%2d %5d  %s" % (i + 1, score, who or "---"))[:38], 20 + i * 12))
                if not rows:
                    lines.append((TH.DIM, "no scores yet", 30))
                lines.append((TH.DIM, "1-4 game  t mode  other: back", 122))
                self._text(Lcd, lines)
            elif self.mode in ("title", "over"):
                self._draw_tiles(Lcd, g)
            elif self.kind not in ("fighter", "fighter3d"):             # (the fighters fly in empty black space)
                Lcd.drawRect(0, T.HUD - 1, T.RIGHT, T.H - T.HUD + 1, WALL)
            self.full = False
            self._live = None
            if self.mode not in ("play", "cal", "name"):
                return
        if self.mode == "name":                                          # the signature as it is typed, with a cursor
            text = self.name_buf + "_"
            if text != self._name_shown:
                Lcd.setTextColor(TH.FG, TH.BG)
                Lcd.drawString(("%-24s" % text), T.MARGIN + 2, 64)
                self._name_shown = text
            return
        if self.mode == "cal":                                           # the live readout: tilt it and watch the numbers move
            live = "x %5.2f  y %5.2f  z %5.2f" % self.accel
            if live != self._live:
                Lcd.setTextColor(TH.DIM, TH.BG)
                Lcd.drawString(live, T.MARGIN + 2, 120)
                self._live = live
        if self.mode != "play":
            return
        if self.kind == "fighter3d":
            hud = "score %d  lives %d  best %d" % (g.score, g.lives, max(g.best, g.score))         # (the weapons are the marks at the bottom)
        elif self.kind == "fighter":
            rk = "READY" if g.rocket_in <= 0 else "%2ds" % (int(g.rocket_in) + 1)
            hud = "score %d  guns %d" % (g.score, g.guns)                  # (the health is the bar at the right)
        elif self.kind == "goal":
            hud = "score %d  lives %d  time %d  best %d" % (g.score, g.lives, int(g.time_left + 0.99), max(g.best, g.score))
        else:
            hud = "score %d  level %d  time %d  best %d" % (g.score, g.level, int(g.time_left + 0.99), max(g.best, g.score))
        if self.kind == "fighter":                                           # the left part of the top line is text, the right part the health bar
            if self.flash_t > 0.0:
                hud = self.flash
            hud = "%-20s" % hud[:20]
        elif self.flash_t > 0.0:
            hud = ("%-22s" % hud[:22]) + self.flash
        if hud != self._shown:
            Lcd.setTextColor(TH.FG, TH.BG)
            Lcd.drawString(hud if self.kind == "fighter" else ("%-38s" % hud), T.MARGIN, 2)
            self._shown = hud
        if self.kind == "fighter":
            self._draw_health(Lcd)
        if self.kind == "fighter":
            self._draw_fighter(Lcd)
            return
        if self.kind == "fighter3d":
            self._draw_3d(Lcd)
            return
        fields = self._fields()
        if self.kind == "goal" and self._layout != g.layout:            # a new level: the arena is cleared and the fields drawn once
            Lcd.fillRect(1, T.HUD, T.RIGHT - 2, T.H - T.HUD - 1, TH.BG)
            for x, y, w, h, colour in fields:
                Lcd.fillRect(x, y, w, h, colour)
            self._layout, self._ball = g.layout, None
        while self._drawn_obstacles < len(g.obstacles):
            ox, oy, ow, oh = g.obstacles[self._drawn_obstacles]
            Lcd.fillRect(int(ox), int(oy), int(ow), int(oh), WALL)
            self._drawn_obstacles += 1
        if self.kind == "tilt":
            dot = (int(g.dot[0]), int(g.dot[1]))
            if dot != self._dot:
                if self._dot:
                    Lcd.fillCircle(self._dot[0], self._dot[1], T.DOT_R, TH.BG)
                Lcd.fillCircle(dot[0], dot[1], T.DOT_R, GOOD)
                self._dot = dot
        ball = (int(g.x), int(g.y))
        if ball != self._ball:
            if self._ball:
                bx, by = self._ball
                Lcd.fillCircle(bx, by, T.R, TH.BG)
                for x, y, w, h, colour in fields:                       # the erasing must not bite a field
                    if bx + T.R >= x and bx - T.R <= x + w and by + T.R >= y and by - T.R <= y + h:
                        Lcd.fillRect(x, y, w, h, colour)
                if self.kind == "tilt" and (bx - self._dot[0]) ** 2 + (by - self._dot[1]) ** 2 < (T.R + T.DOT_R + 2) ** 2:
                    Lcd.fillCircle(self._dot[0], self._dot[1], T.DOT_R, GOOD)
            Lcd.fillCircle(ball[0], ball[1], T.R, 0xFFFFFF if self.kind == "goal" else TH.ACCENT)
            self._ball = ball


class Keys:
    """Which keys are held down.  The keyboard driver reports presses only (and holds Fn as a toggle), but the machine gun has to fire for as long as
    Fn is held, so the controller's event queue (press = bit 7 set, release = clear) is read here, with the driver's own I2C object and recovery."""

    def __init__(self, kp, keymap):
        self.kp = kp
        self.names = keymap.MAP_NAV
        self.held = set()

    def poll(self):
        """The names of the keys pressed since the last call (and self.held brought up to date)."""
        pressed = []
        kp = self.kp
        for _ in range(8):
            try:
                v = kp.i2c.readfrom_mem(kp.addr, 0x04, 1)[0]
            except Exception:
                kp._recover()
                break
            if v == 0:
                break
            name = self.names.get(v & 0x7F)
            if name is None:
                continue
            if v & 0x80:
                self.held.add(name)
                pressed.append(name)
            else:
                self.held.discard(name)
        return pressed


def run(seconds=None, script=None, path=None):
    """The hardware loop.  script = [(ms, key)] and seconds are for self-tests."""
    import M5
    from ports.cardputer_adv import board
    board.begin()
    from M5 import Lcd, Speaker
    from soundmix_app.imu import Imu
    kp = board.make_input() if script is None else None
    from ports.cardputer_adv import keymap
    Speaker.begin()
    Speaker.setVolumePercentage(0.3)
    if kp is not None:                                      # the first reads after the audio chip starts fail once (shared I2C bus): get that over now
        for _ in range(4):
            kp.get_pressed_action()
            time.sleep_ms(50)
    import port_config
    from hw.buzzer import buzzer                            # the buzzer / vibration motor on G13 (the base's hw/buzzer.py), if the device has one
    try:
        board.begin_buzzer(buzzer, None)
    except Exception as e:
        print("[BUZZER]", e)
    imu = Imu(board.i2c() if kp is not None else board.open_i2c(port_config.INPUT_BUS))                                  # the keyboard's own I2C object (M5.Imu would break the keyboard)
    sd = False
    try:
        sd = board.make_storage().is_mounted
        if sd:
            TH.load()
    except Exception as e:
        print("[SD]", e)
    app = TiltApp(path or (FILE if sd else "/flash/tilt.json"), (time.ticks_us() & 0xFFFFFFF) | 1)
    Speaker.setVolumePercentage(0.0 if app.muted else app.volume)
    app.audio_changed = False
    keys = Keys(kp, keymap) if kp is not None else None
    held = keys.held if keys else set()                      # (a script holds a key with "+FN" and lets go with "-FN")
    script = list(script) if script else []
    t0 = last = time.ticks_ms()
    frames = 0
    vibe_pri = 0
    try:
        while not app.quit:
            now = time.ticks_ms()
            if seconds is not None and time.ticks_diff(now, t0) >= seconds * 1000:
                break
            actions = []
            if script and time.ticks_diff(now, t0) >= script[0][0]:
                a = script.pop(0)[1]
                if a[0] == "+":
                    held.add(a[1:])
                elif a[0] == "-":
                    held.discard(a[1:])
                else:
                    actions.append(a)
            elif keys is not None:
                actions = keys.poll()
            imu.i2c = board.i2c() or imu.i2c                    # the keyboard driver reopens the bus after an error: follow it
            accel = imu.read()
            for action in actions:
                app.key(action, accel)
            app.step(accel, time.ticks_diff(now, last) / 1000.0, held)
            last = now
            buzzer.tick()
            if app.vibes:
                if not buzzer.busy:
                    vibe_pri = 0                                    # the last signal has ended
                best = max(app.vibes)
                app.vibes = []
                if buzzer.available and best[0] >= vibe_pri:
                    buzzer.play(best[1])
                    vibe_pri = best[0]
            if app.audio_changed:                           # m = mute, -/+ = volume: the speaker follows
                app.audio_changed = False
                Speaker.setVolumePercentage(0.0 if app.muted else app.volume)
            while app.sounds:
                hz, ms = app.sounds.pop(0)
                if not app.muted:
                    Speaker.tone(hz, ms)
            app.draw(Lcd)
            frames += 1
            time.sleep_ms(8)
    finally:
        try:
            buzzer.off()
        except Exception:
            pass
        imu.off()
        Speaker.end()
        Lcd.fillScreen(TH.BG)
    secs = max(1, time.ticks_diff(time.ticks_ms(), t0)) / 1000.0
    print("RESULT|tilt|INFO|%.1f s, %.0f frames/s, mode %s, score %d, SD %s" % (secs, frames / secs, app.mode, app.game.score, "ok" if sd else "no"))
    return app
