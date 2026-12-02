# tilt_logic.py - "Tilt": a ball you roll by tilting the Cardputer.  Collect the dots before the time runs out: every dot adds seconds, every
# fifth one brings another obstacle.  Pure logic (no hardware): the glue (tilt.py) feeds it the accelerometer and draws what it describes.
#
# Calibration: which of the accelerometer's axes is "right" and "up" on the screen is not known in advance (and the device may be held at any angle),
# so the first run asks for three poses - flat, tilted to the right, tilted so that the ball would roll up - and learns offsets, axes and signs.

import math

from soundmix_gen.rng import Rng

W, H = 240, 135
HUD = 16                                            # the top strip of the screen is for text; the arena is below it
MARGIN = 4                                          # the arena stops short of the right edge (the panel cuts the last pixels off)
RIGHT = W - MARGIN
R = 5                                               # the ball
DOT_R = 4
G = 700.0                                           # px/s^2 for a tilt of 1 g
VMAX = 230.0                                        # px/s
FRICTION = 1.1                                      # the speed lost per second (a flat device lets the ball stop)
BOUNCE = 0.55                                       # of the speed kept after a bounce
START_TIME = 20.0
DOT_BONUS = 2.5
MAX_TIME = 30.0
DOTS_PER_LEVEL = 5
MAX_OBSTACLES = 5


def _sign(v):
    return 1 if v >= 0 else -1


class Calibration:
    """Offsets of the three axes and which axes (and signs) mean right and down on the screen."""

    def __init__(self, off=(0.0, 0.0, 0.0), ix=0, sx=1, iy=1, sy=1, play=None):
        self.off, self.ix, self.sx, self.iy, self.sy = tuple(off), ix, sx, iy, sy
        self.play = tuple(play) if play else None      # the reading at the angle the player likes to hold the device at: the games' "no tilt"

    def tilt(self, a):
        """(tx, ty) in g: positive tx = to the right of the screen, positive ty = down the screen - relative to the play angle (the flat pose if none)."""
        base = self.play or self.off
        return (a[self.ix] - base[self.ix]) * self.sx, (a[self.iy] - base[self.iy]) * self.sy

    @staticmethod
    def learn(flat, right, up, least=0.07, play=None):
        """From three readings (x, y, z in g): lying as it is held (flat), tilted to the right, tilted so that a ball would roll to the top.
        None when the poses do not tell two different axes apart (a tilt of less than `least` g, or the same axis twice)."""
        dr = (right[0] - flat[0], right[1] - flat[1])
        du = (up[0] - flat[0], up[1] - flat[1])
        ix = 0 if abs(dr[0]) >= abs(dr[1]) else 1
        iy = 0 if abs(du[0]) >= abs(du[1]) else 1
        if ix == iy or abs(dr[ix]) < least or abs(du[iy]) < least:
            return None
        return Calibration(flat, ix, _sign(dr[ix]), iy, -_sign(du[iy]), play)          # "up" is negative y on the screen

    def set_play(self, a):
        self.play = tuple(a)

    def to_dict(self):
        d = {"off": list(self.off), "ix": self.ix, "sx": self.sx, "iy": self.iy, "sy": self.sy}
        if self.play:
            d["play"] = list(self.play)
        return d

    @staticmethod
    def from_dict(d):
        try:
            c = Calibration(tuple(float(v) for v in d["off"]), int(d["ix"]), int(d["sx"]), int(d["iy"]), int(d["sy"]),
                            tuple(float(v) for v in d["play"]) if d.get("play") else None)
        except (KeyError, TypeError, ValueError):
            return None
        if c.play is not None and len(c.play) != 3:
            c.play = None
        if c.ix not in (0, 1) or c.iy not in (0, 1) or c.ix == c.iy or c.sx not in (-1, 1) or c.sy not in (-1, 1) or len(c.off) != 3:
            return None
        return c


class AngleCalibration:
    """The calibration from SIX poses: lying flat, then standing on each of the four edges - right, left, top, bottom - and finally held the way the
    player likes to play.  Standing on an edge puts gravity along one axis of the screen, once each way, so the poses give for each axis which sensor
    axis it is, its sign, its zero and its scale (1 g exactly): a real reference, whatever the sensor's mounting and its errors.

    The tilt is then an ANGLE: the unit gravity vector in the screen's frame gives a roll (the right edge going down) and a pitch (the bottom edge going
    down), each as the arcsine of the gravity along that edge; the games read the sine of how far each is from the play angle - so it does not matter at what angle the device is held, nor how far it is
    tilted (raw g readings saturate and mix the axes when it is held tilted)."""

    def __init__(self, ix, sx, ox, kx, iy, sy, oy, ky, roll0=0.0, pitch0=0.0):
        self.ix, self.sx, self.ox, self.kx = ix, sx, ox, kx
        self.iy, self.sy, self.oy, self.ky = iy, sy, oy, ky
        self.roll0, self.pitch0 = roll0, pitch0
        self.has_play = bool(roll0 or pitch0)

    def screen(self, a):
        """The gravity vector in the screen's frame (xs: towards the right edge, ys: towards the bottom edge, zs: out of the screen), unit length."""
        xs = (a[self.ix] - self.ox) * self.kx * self.sx
        ys = (a[self.iy] - self.oy) * self.ky * self.sy
        n = math.sqrt(xs * xs + ys * ys)
        if n > 1.0:                                  # (noise: a little more than 1 g)
            xs, ys = xs / n, ys / n
        return xs, ys, math.sqrt(max(0.0, 1.0 - xs * xs - ys * ys))

    def angles(self, a):
        """(roll, pitch) in radians: how far the screen's right / bottom edge is below the horizontal - the arcsine of the gravity along it (no
        singularity when the device stands on an edge, unlike atan2 of the components)."""
        xs, ys, _zs = self.screen(a)
        return math.asin(max(-1.0, min(1.0, xs))), math.asin(max(-1.0, min(1.0, ys)))

    def tilt(self, a):
        """(tx, ty): positive tx = to the right of the screen, positive ty = down the screen - the sine of the roll / pitch from the play angle."""
        roll, pitch = self.angles(a)
        return math.sin(roll - self.roll0), math.sin(pitch - self.pitch0)

    @property
    def play(self):
        return (self.roll0, self.pitch0) if self.has_play else None

    def set_play(self, a):
        """The angle the games are played at: the way the device is held now."""
        self.roll0, self.pitch0 = self.angles(a)
        self.has_play = True

    @staticmethod
    def learn(flat, right, left, top, bottom, least=0.6):
        """From the readings (x, y, z in g) of the five first poses: an AngleCalibration, or a string saying what was wrong."""
        dr = [right[i] - left[i] for i in range(3)]
        dt = [bottom[i] - top[i] for i in range(3)]
        ix = 0 if abs(dr[0]) >= abs(dr[1]) else 1
        if abs(dr[2]) > abs(dr[ix]):
            return "right/left: stand it on its edges"
        iy = 0 if abs(dt[0]) >= abs(dt[1]) else 1
        if abs(dt[2]) > abs(dt[iy]):
            return "top/bottom: stand it on its edges"
        if abs(dr[ix]) < 2 * least:
            return "right and left: too little change"
        if abs(dt[iy]) < 2 * least:
            return "top and bottom: too little change"
        if ix == iy:
            return "both pairs on the same axis"
        cal = AngleCalibration(ix, 1 if dr[ix] > 0 else -1, (right[ix] + left[ix]) / 2.0, 2.0 / abs(dr[ix]),
                               iy, 1 if dt[iy] > 0 else -1, (bottom[iy] + top[iy]) / 2.0, 2.0 / abs(dt[iy]))
        xs, ys, _zs = cal.screen(flat)
        if abs(xs) > 0.35 or abs(ys) > 0.35:
            return "lay it flat (it reads %d deg off)" % int(max(abs(math.degrees(math.asin(min(1.0, abs(xs))))), abs(math.degrees(math.asin(min(1.0, abs(ys)))))))
        return cal

    def to_dict(self):
        return {"v": 2, "ix": self.ix, "sx": self.sx, "ox": self.ox, "kx": self.kx, "iy": self.iy, "sy": self.sy, "oy": self.oy, "ky": self.ky,
                "roll0": self.roll0, "pitch0": self.pitch0, "play": self.has_play}

    @staticmethod
    def from_dict(d):
        try:
            c = AngleCalibration(int(d["ix"]), int(d["sx"]), float(d["ox"]), float(d["kx"]), int(d["iy"]), int(d["sy"]), float(d["oy"]), float(d["ky"]),
                                 float(d.get("roll0", 0.0)), float(d.get("pitch0", 0.0)))
        except (KeyError, TypeError, ValueError):
            return None
        if c.ix not in (0, 1) or c.iy not in (0, 1) or c.ix == c.iy or c.sx not in (-1, 1) or c.sy not in (-1, 1) or c.kx <= 0 or c.ky <= 0:
            return None
        c.has_play = bool(d.get("play", c.roll0 or c.pitch0))
        return c


def calibration_from_dict(d):
    """The calibration stored in tilt.json: the six-pose one (version 2), or the older three-pose one."""
    if not d:
        return None
    return AngleCalibration.from_dict(d) if d.get("v") == 2 else Calibration.from_dict(d)


class Game:
    """The state of a game.  step() advances it by dt seconds for a tilt and returns the events of that step."""

    def __init__(self, seed=1):
        self.rng = Rng(seed)
        self.best = 0
        self.reset()

    def reset(self):
        self.state = "ready"                        # ready -> play -> over
        self.x, self.y = W / 2.0, (HUD + H) / 2.0
        self.vx = self.vy = 0.0
        self.score = 0
        self.level = 1
        self.time_left = START_TIME
        self.obstacles = []                         # [(x, y, w, h)]
        self.dot = (0, 0)
        self.new_dot()

    def start(self):
        if self.state != "play":
            self.reset()
            self.state = "play"

    # ---- placing things ---------------------------------------------------------------------------------------------------------

    def _free(self, x, y, radius, clear=0):
        """Is a circle at (x, y) inside the arena and clear of every obstacle (by `clear` pixels)?"""
        if x - radius < 0 or x + radius > RIGHT or y - radius < HUD or y + radius > H:
            return False
        for ox, oy, ow, oh in self.obstacles:
            if x + radius + clear > ox and x - radius - clear < ox + ow and y + radius + clear > oy and y - radius - clear < oy + oh:
                return False
        return True

    def new_dot(self):
        rng = self.rng
        for _ in range(60):
            x = rng.uniform(DOT_R + 6, RIGHT - DOT_R - 6)
            y = rng.uniform(HUD + DOT_R + 6, H - DOT_R - 6)
            far = (x - self.x) ** 2 + (y - self.y) ** 2 > 60 * 60
            if far and self._free(x, y, DOT_R, 3):
                self.dot = (x, y)
                return
        self.dot = (RIGHT / 2.0, (HUD + H) / 2.0 + 30)           # a crowded arena: a fixed fallback (never hidden: obstacles keep clear of it)

    def add_obstacle(self):
        rng = self.rng
        for _ in range(60):
            w, h = rng.randint(10, 34), rng.randint(10, 34)
            x, y = rng.uniform(6, RIGHT - w - 6), rng.uniform(HUD + 6, H - h - 6)
            near_ball = x - 24 < self.x < x + w + 24 and y - 24 < self.y < y + h + 24
            near_dot = x - 14 < self.dot[0] < x + w + 14 and y - 14 < self.dot[1] < y + h + 14
            overlaps = any(x < ox + ow + 8 and x + w + 8 > ox and y < oy + oh + 8 and y + h + 8 > oy for ox, oy, ow, oh in self.obstacles)
            if not (near_ball or near_dot or overlaps):
                self.obstacles.append((x, y, w, h))
                return True
        return False

    # ---- the physics ------------------------------------------------------------------------------------------------------------

    def step(self, tx, ty, dt):
        """tx, ty: the tilt in g (right, down).  dt: seconds (the glue limits it).  Returns a list of events:
        'bounce' (a wall or an obstacle was hit hard enough to be heard), 'collect', 'level', 'over'."""
        events = []
        if self.state != "play":
            return events
        self.time_left -= dt
        if self.time_left <= 0.0:
            self.time_left = 0.0
            self.state = "over"
            self.best = max(self.best, self.score)
            return ["over"]
        f = 1.0 - FRICTION * dt
        self.vx = (self.vx + tx * G * dt) * (f if f > 0 else 0.0)
        self.vy = (self.vy + ty * G * dt) * (f if f > 0 else 0.0)
        speed2 = self.vx * self.vx + self.vy * self.vy
        if speed2 > VMAX * VMAX:
            k = VMAX / speed2 ** 0.5
            self.vx, self.vy = self.vx * k, self.vy * k
        hit = 0.0
        # x first, then y: each against the walls and the obstacles
        self.x += self.vx * dt
        hit = max(hit, self._collide(True))
        self.y += self.vy * dt
        hit = max(hit, self._collide(False))
        if hit > 60.0:
            events.append("bounce")
        if (self.x - self.dot[0]) ** 2 + (self.y - self.dot[1]) ** 2 < (R + DOT_R) ** 2:
            self.score += 1
            self.time_left = min(MAX_TIME, self.time_left + DOT_BONUS)
            events.append("collect")
            if self.score % DOTS_PER_LEVEL == 0:
                self.level += 1
                if len(self.obstacles) < MAX_OBSTACLES:
                    self.add_obstacle()
                events.append("level")
            self.new_dot()
        return events

    def _collide(self, horizontal):
        """Keep the ball inside the arena and out of the obstacles after a move along one axis; returns the speed it hit with."""
        hit = 0.0
        if horizontal:
            if self.x - R < 0:
                self.x, hit, self.vx = R, -self.vx, -self.vx * BOUNCE
            elif self.x + R > RIGHT:
                self.x, hit, self.vx = RIGHT - R, self.vx, -self.vx * BOUNCE
        else:
            if self.y - R < HUD:
                self.y, hit, self.vy = HUD + R, -self.vy, -self.vy * BOUNCE
            elif self.y + R > H:
                self.y, hit, self.vy = H - R, self.vy, -self.vy * BOUNCE
        for ox, oy, ow, oh in self.obstacles:
            if self.x + R > ox and self.x - R < ox + ow and self.y + R > oy and self.y - R < oy + oh:
                if horizontal:
                    hit = max(hit, abs(self.vx))
                    self.x = ox - R if self.vx > 0 else ox + ow + R
                    self.vx = -self.vx * BOUNCE
                else:
                    hit = max(hit, abs(self.vy))
                    self.y = oy - R if self.vy > 0 else oy + oh + R
                    self.vy = -self.vy * BOUNCE
        return hit


# ---- game 2: Goal ---------------------------------------------------------------------------------------------------------------

LIVES = 3
GREEN_W, GREEN_H = 30, 26
GAP = 14                                            # the least space between fields and walls: the ball (10 px) always fits through
START = (18.0, H - 18.0)                            # the ball starts in the bottom-left corner of every level


def level_time(level):
    return max(12.0, 32.0 - 2.0 * level)


class Goal(Game):
    """Roll the ball into the green field without touching a red one.  A red field costs a life (the ball goes back to the start), so does
    running out of time; every green field brings a level with more red ones.  Same physics as Game (walls bounce), no obstacles."""

    def reset(self):
        self.state = "ready"
        self.score = 0
        self.level = 1
        self.lives = LIVES
        self.obstacles = []
        self.reds = []
        self.green = (0, 0, GREEN_W, GREEN_H)
        self.layout = 0                             # counts the layouts: the screen redraws the arena when it changes
        self.build_level()

    def _spot(self, w, h, taken, avoid_start, far_from=None):
        rng = self.rng
        for _ in range(80):
            x = rng.uniform(GAP, RIGHT - w - GAP)
            y = rng.uniform(HUD + GAP, H - h - GAP)
            if avoid_start and abs(x + w / 2.0 - START[0]) < 34 + w / 2.0 and abs(y + h / 2.0 - START[1]) < 34 + h / 2.0:
                continue
            if far_from and (x + w / 2.0 - far_from[0]) ** 2 + (y + h / 2.0 - far_from[1]) ** 2 < 110 * 110:
                continue
            if any(x < ox + ow + GAP and x + w + GAP > ox and y < oy + oh + GAP and y + h + GAP > oy for ox, oy, ow, oh in taken):
                continue
            return (x, y, w, h)
        return None

    def build_level(self):
        self.x, self.y = START
        self.vx = self.vy = 0.0
        self.time_left = level_time(self.level)
        self.layout += 1
        for _ in range(20):                         # (a crowded random layout is rare: try again)
            green = self._spot(GREEN_W, GREEN_H, [], True, START)
            if green is None:
                continue
            reds = []
            for _i in range(min(2 + self.level, 9)):
                r = self._spot(self.rng.randint(14, 40), self.rng.randint(14, 40), reds + [green], True)
                if r is not None:
                    reds.append(r)
            self.green, self.reds = green, reds
            return

    def _lose_life(self, events, why):
        self.lives -= 1
        events.append(why)
        if self.lives <= 0:
            self.state = "over"
            self.best = max(self.best, self.score)
            events.append("over")
        else:
            self.x, self.y = START
            self.vx = self.vy = 0.0
            self.time_left = level_time(self.level)

    def step(self, tx, ty, dt):
        """Events: 'bounce', 'crash' (a red field), 'late' (out of time), 'goal', 'over'."""
        events = []
        if self.state != "play":
            return events
        self.time_left -= dt
        if self.time_left <= 0.0:
            self._lose_life(events, "late")
            return events
        f = 1.0 - FRICTION * dt
        f = f if f > 0 else 0.0
        self.vx = (self.vx + tx * G * dt) * f
        self.vy = (self.vy + ty * G * dt) * f
        speed2 = self.vx * self.vx + self.vy * self.vy
        if speed2 > VMAX * VMAX:
            k = VMAX / speed2 ** 0.5
            self.vx, self.vy = self.vx * k, self.vy * k
        self.x += self.vx * dt
        hit = self._collide(True)
        self.y += self.vy * dt
        hit = max(hit, self._collide(False))
        if hit > 60.0:
            events.append("bounce")
        for rx, ry, rw, rh in self.reds:
            if self.x + R > rx and self.x - R < rx + rw and self.y + R > ry and self.y - R < ry + rh:
                self._lose_life(events, "crash")
                return events
        gx, gy, gw, gh = self.green
        if gx < self.x < gx + gw and gy < self.y < gy + gh:                   # the ball's centre inside the green field
            self.score += 1
            self.level += 1
            events.append("goal")
            self.build_level()
        return events
