# fighter_logic.py - game 3, "Fighter" (GUNS): a symbolic space fighter on a black screen.  Solids drift down; the pilot (tilting the Cardputer) flies around
# them and shoots.  It starts with ONE white cannon (Fn held); everything else is caught as coloured rings:
#
#   yellow ring   another cannon (the first one makes the single white cannon a double yellow one, each next one adds a cannon)
#   red ring      [unlocked at 1000 points] rockets (ENTER): up to three that CURVE onto the biggest solids - and burst on whatever comes in their way first
#   blue ring     [2000] the shield (Aa): the fighter turns blue and nothing hurts it for 10 s; ready again 30 s after it was switched on
#   green ring    [3000] the laser (OPT): 1.5 s of beams that burn every red and blue solid they touch; ready again 40 s after; each next green ring adds a beam
#   purple ring   clears the screen of red and blue solids
#   red triangle  a hazard (few, and small): fly around it (cannons are stopped by it; only a rocket or a laser destroys it) - touching it hurts
#   blue hexagon  shoot it: the bigger, the more hit points (and the more points when it breaks); touching it hurts as well
#   yellow diamond collect it: points (it drifts down a little slower than the rest)
#   white square with a red cross   a first-aid kit, VERY rare: gives back 25 % of the health
#
# The fighter has HEALTH (a bar at the top of the screen, 100 %), not a few lives: a hit takes 14 - 28 % by the size of the solid.
#
# The cannons (and the lasers) fan out: n of them are laid out by fan(): an odd number has one straight ahead, an even number two; the others sit at equal
# angles to both sides, the fan never wider than 180 degrees (a quarter turn each way) and, with 3 or 4 cannons, only +-30 degrees, so a new cannon
# does not at once shoot sideways.  Pure logic, no hardware: step() advances the game and returns events for sounds; scene() lists what to draw.
#
# Two modes.  The classic one: solids drift down from the top, slowly - everything but the fighter is slow and never gets faster, only more and more of
# it comes with time.  The 360 mode (mode360=True): solids come in from every side towards the fighter, which flies over the whole screen, and the
# weapons reach all round it: 1 cannon ahead, 2 = a parallel pair, 3 = a parallel triple, 4 or more = the pair ahead (the nose is 0 degrees) and the rest
# spread equally round the full 360 degrees (the lasers the same).

import math

from soundmix_gen.rng import Rng
from soundmix_app.arcade import (BLAST_TIME, CLEAR_COLOUR, GUN_COLOUR, INVULNERABLE, LASER_COLOUR, LASER_EVERY, LASER_TIME, LASER_WIDTH, RING_EVERY,
                                    ROCKET_COLOUR, ROCKET_EVERY, SHIELD_COLOUR, SHIELD_EVERY, SHIELD_TIME, UNLOCK, circle_prims, clip_line)  # noqa: F401
from soundmix_app.tilt_logic import H, HUD, RIGHT

SHIP_R = 5
SHIP_SPEED = 150.0                                  # px/s at a tilt of 0.5 g (the tilt gives the speed directly: no inertia)
BOTTOM = H - 15                                     # the picture ends here; below it is the strip of the weapons' marks
SHIP_TOP = HUD + 40                                 # the fighter stays in the lower part of the screen
SHIP_BOTTOM = BOTTOM - SHIP_R - 1
MAX_HEALTH = 100.0                                  # the fighter's health, in percent (the bar at the top of the screen)
HEAL = 25.0                                         # what a first-aid kit gives back
MEDKIT_EVERY = 150.0                                # a first-aid kit comes no more often than this (s), and then only by chance and only if something is missing
MEDKIT_CHANCE = 0.02
YELLOW_SLOWER = 0.8                                 # the yellow diamonds fall at this share of the speed of the others
SOLID_SPEED = (8.0, 19.0)                           # px/s of every solid, ring and diamond: SLOW, and it does not grow with time - only their number does
RING_SPEED = (10.0, 16.0)
MAX_OBJECTS = 24
SPAWN_EVERY = (1.4, 2.4)                            # s between solids at the start; shorter with time (up to 2.5 times)
FIRE_EVERY = 0.14                                   # s between the volleys of the cannons
BULLET_SPEED = 230.0
MAX_GUNS = 11
MAX_LASERS = 7
MAX_BULLETS = 48
ROCKET_TARGETS = 3                                  # rockets in a launch: at the biggest red / blue solids on the screen
ROCKET_SPEED = 200.0
ROCKET_TURN = 3.2                                   # rad / s: how fast a rocket can turn - so it flies in an arc
ROCKET_LIFE = 4.5
FORWARD_GAP = 3.0                                   # an even number of cannons: the two ahead stand this far to each side of the nose
GUN_RING_FROM = 300                                 # the first yellow ring (a cannon) may come from this score

RED, BLUE, YELLOW, CLEAR, W_GUN, W_ROCKET, W_SHIELD, W_LASER, MEDKIT = range(9)
WEAPON_KINDS = {W_GUN: "gun", W_ROCKET: "rocket", W_SHIELD: "shield", W_LASER: "laser"}
WHITE = 0xFFFFFF
COLOURS = (0xFF2020, 0x3C8CFF, 0xFFD23C, CLEAR_COLOUR, GUN_COLOUR, ROCKET_COLOUR, SHIELD_COLOUR, LASER_COLOUR, 0xFFFFFF)
# an object: [x, y, r, kind, hp, hp_max, vx, vy]
X, Y, R, KIND, HP, HPMAX, VX, VY = range(8)


def damage(o_r):
    """What touching a solid of radius r takes from the health (percent): 14 for the smallest, 28 for the biggest."""
    return 8.0 + 0.9 * o_r


def blue_hp(r):
    return 1 + int(r) // 4                           # r 6 -> 2 hits ... r 22 -> 6 hits


def fan(n):
    """[(angle in degrees, sideways offset in px)] of n cannons (or lasers): 0 = straight ahead, negative = to the left.  An odd n has one ahead, an even n two
    (side by side); the rest sit in pairs at equal angles, the outermost at 30 degrees for each pair (3 or 4: just +-30) and never beyond 90 (a 180 degree fan)."""
    n = max(1, int(n))
    if n == 1:
        return [(0.0, 0.0)]
    pairs = (n - 1) // 2 if n % 2 else (n - 2) // 2
    out = [(0.0, 0.0)] if n % 2 else [(0.0, -FORWARD_GAP), (0.0, FORWARD_GAP)]
    if pairs:
        widest = min(90.0, 30.0 * pairs)
        for j in range(1, pairs + 1):
            a = widest * j / pairs
            out = [(-a, 0.0)] + out + [(a, 0.0)]
    return out


def fan360(n):
    """The 360 mode's layout: 1 straight ahead, 2 a parallel pair, 3 a parallel triple; 4 or more: the pair ahead (0 degrees = the nose) and the other n - 2
    spread equally all round (a half step off the nose: 1 behind, 2 at the sides ...).  [(angle in degrees, sideways offset in px)], angles -180 .. 180."""
    n = max(1, int(n))
    if n == 1:
        return [(0.0, 0.0)]
    if n == 2:
        return [(0.0, -FORWARD_GAP), (0.0, FORWARD_GAP)]
    if n == 3:
        return [(0.0, -2.0 * FORWARD_GAP), (0.0, 0.0), (0.0, 2.0 * FORWARD_GAP)]
    k = n - 2
    out = [(0.0, -FORWARD_GAP), (0.0, FORWARD_GAP)]
    for j in range(k):
        a = (j + 0.5) * 360.0 / k
        out.append((a - 360.0 if a > 180.0 else a, 0.0))
    return sorted(out)


class Fighter:
    def __init__(self, seed=1, arsenal=False, mode360=False):
        self.rng = Rng(seed)
        self.best = 0
        self.mode360 = mode360                       # solids come from every side and the weapons reach all round (see fan360)
        self.arsenal = arsenal                       # True: the rocket, the shield and the laser from the start (tests); the game starts with one white cannon
        self.reset()

    def reset(self):
        self.state = "ready"
        self.x, self.y = (RIGHT / 2.0, (HUD + BOTTOM) / 2.0) if self.mode360 else (RIGHT / 2.0, SHIP_BOTTOM - 6.0)
        self.score = 0
        self.health = MAX_HEALTH
        self.medkit_in = 40.0                        # no first-aid kit sooner than this
        self.t = 0.0
        self.objects = []
        self.bullets = []                            # [x, y, vx, vy]
        self.rockets = []                            # [x, y, heading (rad, 0 = up), target, time left]
        self.fire_in = 0.0
        self.spawn_in = 1.0
        self.green_in = 12.0                         # no purple (clearing) ring sooner than this
        self.safe = 0.0                              # invulnerable for this many seconds
        self.blasts = []                             # [x, y, r, time left]: the rings of explosions
        self.guns = 1
        self.lasers = 1
        self.owned = {"rocket": self.arsenal, "shield": self.arsenal, "laser": self.arsenal}
        self.unlocked = {name for name, _s in UNLOCK if self.arsenal}
        self.ring_next = {"gun": GUN_RING_FROM, "rocket": 1000, "shield": 2000, "laser": 3000}
        self.last_weapon = ""
        self.last_unlock = ""
        self.rocket_in = 0.0                         # seconds until the rockets are ready (0 = ready)
        self.shield_t = self.shield_in = 0.0
        self.laser_t = self.laser_in = 0.0

    def start(self):
        if self.state != "play":
            self.reset()
            self.state = "play"

    def difficulty(self):
        """How many solids come (not how fast they are): 1 at the start, 2.5 after a minute and a half."""
        return min(2.5, 1.0 + self.t / 60.0)

    def fan(self, n):
        return fan360(n) if self.mode360 else fan(n)

    def _arrive(self, r, speed):
        """A solid's start and velocity.  Classic: at the top, drifting down.  360 mode: just outside one of the four edges, aimed at the fighter (with a
        little scatter), so they close in from every side.  -> (x, y, vx, vy)"""
        rng = self.rng
        if not self.mode360:
            return rng.uniform(r + 2, RIGHT - r - 2), HUD + r + 1, rng.uniform(-4.0, 4.0), speed
        side = rng.randint(0, 3)
        if side == 0:
            x, y = rng.uniform(0, RIGHT), HUD - r - 2
        elif side == 1:
            x, y = rng.uniform(0, RIGHT), BOTTOM + r + 2
        elif side == 2:
            x, y = -r - 2, rng.uniform(HUD, BOTTOM)
        else:
            x, y = RIGHT + r + 2, rng.uniform(HUD, BOTTOM)
        tx, ty = self.x + rng.uniform(-40.0, 40.0), self.y + rng.uniform(-30.0, 30.0)
        d = math.hypot(tx - x, ty - y) or 1.0
        return x, y, (tx - x) / d * speed, (ty - y) / d * speed

    # ---- the rings and the solids -------------------------------------------------------------------------------------------------

    def _ring_due(self, name):
        """May the ring of this weapon come now?"""
        if self.score < self.ring_next[name] or any(WEAPON_KINDS.get(o[KIND]) == name for o in self.objects):
            return False
        if name == "gun":
            return self.guns < MAX_GUNS
        if name == "laser":
            return "laser" in self.unlocked and (not self.owned["laser"] or self.lasers < MAX_LASERS)
        return name in self.unlocked and not self.owned[name]

    def spawn_ring(self):
        for kind, name in WEAPON_KINDS.items():
            if self._ring_due(name):
                x, y, vx, vy = self._arrive(6, self.rng.uniform(*RING_SPEED))
                self.objects.append([x, y, 6, kind, 0, 0, vx, vy])
                self.ring_next[name] = self.score + self.rng.randint(*RING_EVERY)
                return True
        return False

    def spawn(self):
        if self.spawn_ring():
            return
        rng = self.rng
        roll = rng.random()
        kind = RED if roll < 0.04 else BLUE if roll < 0.56 else YELLOW if roll < 0.90 else CLEAR      # red solids are RARE
        if kind == CLEAR:
            if self.green_in > 0:
                kind = YELLOW
            else:
                self.green_in = 25.0
        if self.medkit_in <= 0.0 and self.health < MAX_HEALTH and rng.random() < MEDKIT_CHANCE:       # VERY rare, and only when it is of use
            kind = MEDKIT
            self.medkit_in = MEDKIT_EVERY
        r = rng.randint(4, 9) if kind == RED else rng.randint(7, 22) if kind == BLUE else rng.randint(5, 7)      # (the red ones are small)
        speed = rng.uniform(*SOLID_SPEED) * (YELLOW_SLOWER if kind == YELLOW else 1.0)
        x, y, vx, vy = self._arrive(r, speed)
        self.objects.append([x, y, r, kind, blue_hp(r) if kind == BLUE else 0, blue_hp(r) if kind == BLUE else 0, vx, vy])

    def _burst(self, o, events):
        """A red or blue solid is destroyed (by a rocket, a laser, ...): points, a ring of explosion, gone."""
        self.score += 10 * o[HPMAX] if o[KIND] == BLUE else 20
        self.blasts.append([o[X], o[Y], o[R], BLAST_TIME])
        o[KIND] = -1
        events.append("break")

    # ---- one step -----------------------------------------------------------------------------------------------------------------

    def step(self, tx, ty, dt, fire=False, rocket=False, shield=False, laser=False):
        """tx, ty: the tilt in g (right, down).  fire: Fn is held.  rocket / shield / laser: ENTER / Aa / OPT were pressed.
        Events: 'shot', 'hit', 'break', 'rocket', 'shield', 'shield_end', 'laser', 'weapon', 'unlock', 'crash', 'pickup', 'heal', 'clear', 'over'."""
        events = []
        if self.state != "play":
            return events
        self.t += dt
        self.safe = max(0.0, self.safe - dt)
        self.green_in -= dt
        self.medkit_in -= dt
        self.rocket_in = max(0.0, self.rocket_in - dt)
        self.shield_in = max(0.0, self.shield_in - dt)
        self.laser_in = max(0.0, self.laser_in - dt)
        self.laser_t = max(0.0, self.laser_t - dt)
        if self.shield_t > 0.0:
            self.shield_t = max(0.0, self.shield_t - dt)
            if self.shield_t == 0.0:
                events.append("shield_end")
        self.blasts = [[b[0], b[1], b[2], b[3] - dt] for b in self.blasts if b[3] > dt]
        for name, at in UNLOCK:                      # a weapon is unlocked by the score: its ring may come from now on
            if name not in self.unlocked and self.score >= at:
                self.unlocked.add(name)
                self.last_unlock = name
                events.append("unlock")
        # the ship
        k = SHIP_SPEED / 0.5
        self.x = min(RIGHT - SHIP_R, max(SHIP_R, self.x + tx * k * dt))
        self.y = min(SHIP_BOTTOM, max(HUD + SHIP_R + 2 if self.mode360 else SHIP_TOP, self.y + ty * k * dt))
        # the cannons: a volley from every one of them
        self.fire_in -= dt
        if fire and self.fire_in <= 0.0 and len(self.bullets) <= MAX_BULLETS - self.guns:
            for ang, off in self.fan(self.guns):
                a = math.radians(ang)
                self.bullets.append([self.x + off + math.sin(a) * (SHIP_R + 2), self.y - math.cos(a) * (SHIP_R + 2), BULLET_SPEED * math.sin(a), -BULLET_SPEED * math.cos(a)])
            self.fire_in = FIRE_EVERY
            events.append("shot")
        # the shield and the laser
        if shield and self.owned["shield"] and self.shield_in <= 0.0 and self.shield_t <= 0.0:
            self.shield_t, self.shield_in = SHIELD_TIME, SHIELD_EVERY
            events.append("shield")
        if laser and self.owned["laser"] and self.laser_in <= 0.0 and self.laser_t <= 0.0:
            self.laser_t, self.laser_in = LASER_TIME, LASER_EVERY
            events.append("laser")
        # the rockets: a launch sends up to three, in an arc, at the biggest red / blue solids
        if rocket and self.owned["rocket"] and self.rocket_in <= 0.0:
            targets = sorted([o for o in self.objects if o[KIND] in (RED, BLUE)], key=lambda o: -o[R])[:ROCKET_TARGETS]
            if targets:
                self.rocket_in = ROCKET_EVERY
                for n, o in enumerate(targets):
                    spread = (n - (len(targets) - 1) / 2.0) * 0.9           # they leave fanned out, then curve in
                    self.rockets.append([self.x, self.y - SHIP_R, spread, o, ROCKET_LIFE])
                events.append("rocket")
        live = []
        for rk in self.rockets:
            rk[4] -= dt
            if rk[3] not in self.objects or rk[3][KIND] not in (RED, BLUE):            # the target is gone: the biggest one left
                left = [p for p in self.objects if p[KIND] in (RED, BLUE)]
                rk[3] = max(left, key=lambda p: p[R]) if left else None
            if rk[3] is not None:
                want = math.atan2(rk[3][X] - rk[0], -(rk[3][Y] - rk[1]))          # the heading to it (0 = up, clockwise)
                diff = (want - rk[2] + math.pi) % (2 * math.pi) - math.pi
                rk[2] += max(-ROCKET_TURN * dt, min(ROCKET_TURN * dt, diff))        # it can only turn so fast: an arc
            rk[0] += ROCKET_SPEED * math.sin(rk[2]) * dt
            rk[1] -= ROCKET_SPEED * math.cos(rk[2]) * dt
            hit = None
            for o in self.objects:                   # whatever red or blue gets in its way is what it bursts on - not only its own target
                if o[KIND] in (RED, BLUE) and (o[X] - rk[0]) ** 2 + (o[Y] - rk[1]) ** 2 < (o[R] + 3.0) ** 2:
                    hit = o
                    break
            if hit is not None:
                self._burst(hit, events)
                continue
            if rk[4] > 0.0 and -10 < rk[0] < RIGHT + 10 and HUD - 10 < rk[1] < BOTTOM + 10:
                live.append(rk)
        self.rockets = live
        # the lasers: every red or blue solid on a beam burns
        if self.laser_t > 0.0:
            for ang, off in self.fan(self.lasers):
                a = math.radians(ang)
                dx, dy = math.sin(a), -math.cos(a)
                ox, oy = self.x + off + dx * SHIP_R, self.y + dy * SHIP_R
                for o in self.objects:
                    if o[KIND] in (RED, BLUE):
                        t = (o[X] - ox) * dx + (o[Y] - oy) * dy             # along the beam
                        d = abs((o[X] - ox) * dy - (o[Y] - oy) * dx)         # across it
                        if t > 0.0 and d < o[R] + LASER_WIDTH:
                            self._burst(o, events)
        # spawning
        self.spawn_in -= dt
        if self.spawn_in <= 0.0:
            if len(self.objects) < MAX_OBJECTS:
                self.spawn()
            self.spawn_in = self.rng.uniform(*SPAWN_EVERY) / self.difficulty()
        # the bullets
        alive = []
        for b in self.bullets:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[1] < HUD + 6 or b[0] < 1 or b[0] > RIGHT - 1 or b[1] > BOTTOM:
                continue
            stopped = False
            for o in self.objects:
                if o[KIND] in (RED, BLUE) and (b[0] - o[X]) ** 2 + (b[1] - o[Y]) ** 2 < o[R] * o[R]:
                    stopped = True
                    if o[KIND] == BLUE:
                        o[HP] -= 1
                        events.append("hit")
                        if o[HP] <= 0:
                            self._burst(o, events)
                    break
            if not stopped:
                alive.append(b)
        self.bullets = alive
        # the solids
        keep = []
        for o in self.objects:
            if o[KIND] == -1 or (o[KIND] == BLUE and o[HP] <= 0):
                continue
            o[X] += o[VX] * dt
            o[Y] += o[VY] * dt
            if self.mode360:
                if o[X] < -40 - o[R] or o[X] > RIGHT + 40 + o[R] or o[Y] < HUD - 40 - o[R] or o[Y] > BOTTOM + 40 + o[R]:
                    continue                          # it has passed and gone far off the screen
            else:
                if o[X] < o[R] or o[X] > RIGHT - o[R]:
                    o[VX] = -o[VX]
                if o[Y] - o[R] > BOTTOM:
                    continue
            reach = o[R] + SHIP_R
            if (o[X] - self.x) ** 2 + (o[Y] - self.y) ** 2 < reach * reach:
                if o[KIND] == YELLOW:
                    self.score += 50
                    events.append("pickup")
                    continue
                if o[KIND] == MEDKIT:                                # a first-aid kit: a quarter of the health back
                    self.health = min(MAX_HEALTH, self.health + HEAL)
                    events.append("heal")
                    continue
                if o[KIND] in WEAPON_KINDS:                          # a ring: a cannon more, or a weapon
                    name = WEAPON_KINDS[o[KIND]]
                    if name == "gun":
                        self.guns = min(MAX_GUNS, self.guns + 1)
                    elif name == "laser" and self.owned["laser"]:
                        self.lasers = min(MAX_LASERS, self.lasers + 1)
                    else:
                        self.owned[name] = True
                    self.last_weapon = name
                    self.score += 100
                    events.append("weapon")
                    continue
                if o[KIND] == CLEAR:
                    self.score += 100
                    events.append("clear")
                    for p in self.objects:
                        if p[KIND] in (RED, BLUE) and p is not o:
                            self.blasts.append([p[X], p[Y], p[R], BLAST_TIME])
                            p[HP] = 0
                            p[KIND] = -1             # marked as gone
                    continue
                if self.shield_t > 0.0:                              # the shield takes the blow: the solid breaks up, nothing is lost
                    self.blasts.append([o[X], o[Y], o[R], BLAST_TIME])
                    events.append("hit")
                    continue
                if self.safe <= 0.0:
                    self.health -= damage(o[R])
                    self.safe = INVULNERABLE
                    events.append("crash")
                    if self.health <= 0.0:
                        self.health = 0.0
                        self.state = "over"
                        self.best = max(self.best, self.score)
                        events.append("over")
                        self.objects = keep + [o]
                        return events
                    continue                          # the solid you hit is destroyed
            keep.append(o)
        self.objects = [o for o in keep if o[KIND] != -1]
        return events

    def marks(self):
        """The strip at the bottom: [(letter, colour, charge 0 .. 1, ready, owned)] for the cannons, the rocket, the shield and the laser (a weapon not caught
        yet is (letter, colour, 0, False, False): the strip shows it as locked)."""
        shield = self.shield_t / SHIELD_TIME if self.shield_t > 0.0 else 1.0 - self.shield_in / SHIELD_EVERY
        laser = self.laser_t / LASER_TIME if self.laser_t > 0.0 else 1.0 - self.laser_in / LASER_EVERY
        own = self.owned
        return [("G", WHITE if self.guns == 1 else GUN_COLOUR, self.guns / float(MAX_GUNS), True, True),
                ("R", ROCKET_COLOUR, 1.0 - self.rocket_in / ROCKET_EVERY if own["rocket"] else 0.0, own["rocket"] and self.rocket_in <= 0.0, own["rocket"]),
                ("S", SHIELD_COLOUR, shield if own["shield"] else 0.0, own["shield"] and (self.shield_t > 0.0 or self.shield_in <= 0.0), own["shield"]),
                ("L", LASER_COLOUR, laser if own["laser"] else 0.0, own["laser"] and (self.laser_t > 0.0 or self.laser_in <= 0.0), own["laser"])]


# ---- the picture ----------------------------------------------------------------------------------------------------------------

def _poly(out, x, y, r, n, colour, box, turn=0.0):
    """The outline of a regular n-gon as clipped lines (symbols are made of lines)."""
    pts = [(x + r * math.cos(turn + 6.2832 * i / n), y + r * math.sin(turn + 6.2832 * i / n)) for i in range(n)]
    for i in range(n):
        c = clip_line(pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1], *box)
        if c is not None:
            out.append(("L", c[0], c[1], c[2], c[3], colour))


def scene(g):
    """[primitive] to draw now, already clipped to the picture: ("L", x0, y0, x1, y1, colour) a line, ("C", x, y, r, colour) a circle."""
    out = []
    box = (1, HUD + 1, RIGHT - 1, BOTTOM)

    def line(x0, y0, x1, y1, colour):
        c = clip_line(x0, y0, x1, y1, *box)
        if c is not None:
            out.append(("L", c[0], c[1], c[2], c[3], colour))

    for o in g.objects:
        x, y, r, kind = o[X], o[Y], o[R], o[KIND]
        col = COLOURS[kind] if kind >= 0 else 0
        if kind == RED:                                              # a triangle pointing down (a bigger one has a second inside)
            _poly(out, x, y, r, 3, col, box, 1.5708)
            if r > 12:
                _poly(out, x, y, r - 4, 3, col, box, 1.5708)
        elif kind == BLUE:                                           # a hexagon; the inner one shrinks with the hit points
            _poly(out, x, y, r, 6, col, box)
            if o[HPMAX] > 0 and o[HP] > 0:
                _poly(out, x, y, max(2.0, r * o[HP] / o[HPMAX] * 0.7), 6, col, box)
        elif kind == YELLOW:
            _poly(out, x, y, r, 4, col, box)
        elif kind == MEDKIT:                                         # a white square with a red cross
            for x0, y0, x1, y1 in ((x - r, y - r, x + r, y - r), (x + r, y - r, x + r, y + r), (x + r, y + r, x - r, y + r), (x - r, y + r, x - r, y - r)):
                line(x0, y0, x1, y1, col)
            line(x - r + 2, y, x + r - 2, y, 0xFF2020)
            line(x, y - r + 2, x, y + r - 2, 0xFF2020)
        elif kind == CLEAR:                                          # the purple ring has a cross
            out.extend(circle_prims(x, y, r, col, box))
            line(x - r, y, x + r, y, col)
            line(x, y - r, x, y + r, col)
        elif kind in WEAPON_KINDS:                                   # a weapon's ring: a ring with a smaller one inside
            out.extend(circle_prims(x, y, r, col, box))
            out.extend(circle_prims(x, y, r * 0.55, col, box))
    for b in g.bullets:                                              # a streak along the line of flight
        line(b[0], b[1], b[0] - b[2] * 0.03, b[1] - b[3] * 0.03, GUN_COLOUR if g.guns > 1 else WHITE)
    for rk in g.rockets:                                             # a red cross and a trail behind it
        sx, sy = math.sin(rk[2]), -math.cos(rk[2])
        line(rk[0] - sx * 7, rk[1] - sy * 7, rk[0], rk[1], ROCKET_COLOUR)
        line(rk[0] - 3, rk[1], rk[0] + 3, rk[1], ROCKET_COLOUR)
        line(rk[0], rk[1] - 3, rk[0], rk[1] + 3, ROCKET_COLOUR)
    if g.laser_t > 0.0:                                              # the lasers: beams from the nose to the edge of the picture
        for ang, off in g.fan(g.lasers):
            a = math.radians(ang)
            ox, oy = g.x + off + math.sin(a) * SHIP_R, g.y - math.cos(a) * SHIP_R
            line(ox, oy, ox + math.sin(a) * 400, oy - math.cos(a) * 400, LASER_COLOUR)
    for bx, by, br, left in g.blasts:
        rr = int(br + (BLAST_TIME - left) * 70)
        out.extend(circle_prims(bx, by, rr, 0xFFA040 if left > 0.15 else 0xA05020, box))
    if g.safe <= 0.0 or int(g.safe * 10) % 2:                        # the ship: blue under the shield
        body = SHIELD_COLOUR if g.shield_t > 0.0 else WHITE
        sx, sy = int(g.x), int(g.y)
        line(sx, sy - 6, sx - 5, sy + 5, body)
        line(sx, sy - 6, sx + 5, sy + 5, body)
        line(sx - 5, sy + 5, sx + 5, sy + 5, body)
        line(sx, sy - 1, sx, sy + 3, SHIELD_COLOUR)
        if g.shield_t > 0.0 and (g.shield_t > 2.0 or int(g.shield_t * 6) % 2):
            out.extend(circle_prims(sx, sy, 12, SHIELD_COLOUR, box))
    return out
