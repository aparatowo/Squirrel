# fighter3d_logic.py - game 4, "Fighter 3D": a very simple 3D flight seen from the fighter's nose.  Wireframe solids fly towards you out of the depth;
# tilt the Cardputer to steer (sideways and up / down - so a solid can be passed beside, above or below) and the view banks with you.
#
#   Fn (held)     the yellow cannons, straight ahead (the cross in the middle of the screen) - the fighter starts with them ALONE
#   SPACE (held)  afterburner: faster flight (and more points), while the fuel lasts
#   ENTER         [a red ring gives it] two rockets that home in on the biggest solids (they steer hard); ready again 20 s after a launch
#   Aa            [a blue ring] the shield: the fighter turns blue and nothing hurts it for 10 s; it charges every 30 s
#   OPT           [a green ring] the laser: for 1.5 s a beam along the sight destroys every red and blue solid it touches; it charges for 40 s
#   The weapons are UNLOCKED by points (rockets at 1000, the shield at 2000, the laser at 3000); an unlocked weapon's ring comes every 300 - 400 points
#   until you catch it.
#   red cube      avoid it (bullets stop at it; only a rocket destroys it - and there are few of them)
#   blue pyramid  shoot it (1 - 3 hits: the bigger, the more)       yellow diamond  collect: points       purple ring  collect: clears the screen
#
# Pure logic and geometry, no hardware: step() advances the game, scene() lists what to draw as primitives, already projected, rolled and clipped:
#   ("L", x0, y0, x1, y1, colour) a line     ("C", x, y, r, colour) a circle     ("P", x, y, colour) a dot
# marks() gives the charge of the weapons for the strip at the bottom of the screen.

import math

from soundmix_gen.rng import Rng
from soundmix_app.arcade import (BLAST_TIME, CLEAR_COLOUR, GUN_COLOUR, INVULNERABLE, LASER_COLOUR, LASER_EVERY, LASER_TIME, LASER_WIDTH, RING_EVERY,
                                    ROCKET_COLOUR, ROCKET_EVERY, SHIELD_COLOUR, SHIELD_EVERY, SHIELD_TIME, UNLOCK, circle_prims, clip_line)  # noqa: F401
from soundmix_app.tilt_logic import HUD, H, RIGHT

CX, CY = RIGHT // 2, (HUD + H) // 2                 # the middle of the view
F = 120.0                                           # focal length in pixels: a solid of radius r at depth z has r * F / z pixels
Z_FAR, SHIP_Z, Z_CLIP = 320.0, 6.0, 2.0
SHIP_R = 4.0                                        # (the fighter's size for passing a solid that is already behind it)
HIT_R = 1.0                                         # the fighter's own reach when a solid touches it: what you see is what hits (4 was ~80 px at the moment of impact)
HIT_ROUND = 0.85                                    # the pyramid and the diamond are hit inside this share of their radius (a cube: its whole square)
SPEED, BOOST_SPEED = 90.0, 180.0                    # flight speed (depth units a second)
STEER = 130.0                                       # sideways / vertical speed at a tilt of 1 g
LIMIT_X, LIMIT_Y = 44.0, 26.0                       # how far from the centre line the fighter can go
MAX_ROLL = 0.75                                     # radians (about 43 degrees)
BULLET_SPEED = 360.0
FIRE_EVERY = 0.16
MAX_BULLETS = 12                                    # (two guns: a shot is a pair)
WING = 8.0                                          # the guns sit this far to each side of the sight (and LOW below it) ...
LOW = 3.0
TRACER = 30.0                                       # a bullet is drawn as a streak this long
CONVERGE = 150.0                                    # ... and their bullets cross the line of sight at this depth
TWIST_RATE = 4.0                                    # rad / s of rotation of the tunnel at a sideways tilt of 1 g (tunnel mode)
ROCKET_SPEED = 440.0
ROCKET_TURN = 9.0                                   # how hard a rocket steers (1 / s): the share of the way to the new heading it makes in a second
BOTTOM = H - 15                                     # the picture ends here; below it is the strip of the weapons' marks
TUNNEL_X, TUNNEL_Y = LIMIT_X + 8.0, LIMIT_Y + 8.0   # the walls of the tunnel that shows the frame of the game
TUNNEL_STEP = 70.0                                  # the rings of the tunnel are this far apart
ROCKETS = 2
LIVES = 3
MAX_OBJECTS = 8
HUG_CHANCE = 0.55                                   # the share of the red / blue solids that stick to the walls: the floor, the ceiling, the sides and the corners
FUEL_DRAIN, FUEL_REFILL = 45.0, 14.0                # percent a second

RED, BLUE, YELLOW, CLEAR, W_ROCKET, W_SHIELD, W_LASER = range(7)           # CLEAR: the purple ring that clears the screen; W_*: the rings that give a weapon
WEAPON_KINDS = {W_ROCKET: "rocket", W_SHIELD: "shield", W_LASER: "laser"}
TUNNEL_COLOUR = 0x303A66
COLOURS = (0xFF2020, 0x3C8CFF, 0xFFD23C, CLEAR_COLOUR, ROCKET_COLOUR, SHIELD_COLOUR, LASER_COLOUR)
TUNNEL_NEAR = 0x4656A8
ROUND_R = 46.0                                      # tunnel mode: the tunnel is round, this wide ...
ROUND_LIMIT = 40.0                                  # ... and the fighter can go this far from its axis
RING_STEP = 36.0                                    # the rings of the round tunnel are this far apart
WIND = 44.0                                         # how far the far rings wind off the axis (the tunnel is a wormhole)
X, Y, Z, R, KIND, HP, HPMAX, SPIN = range(8)       # an object: [x, y, z, r, kind, hp, hpmax, spin]

_CUBE = ([(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)],
         [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)])
_PYRAMID = ([(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1), (0, 1.3, 0)],
            [(0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (1, 4), (2, 4), (3, 4)])
_OCTA = ([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)],
         [(0, 2), (2, 1), (1, 3), (3, 0), (0, 4), (1, 4), (2, 4), (3, 4), (0, 5), (1, 5), (2, 5), (3, 5)])
SHAPES = {RED: _CUBE, BLUE: _PYRAMID, YELLOW: _OCTA}


def blue_hp(r):
    return 1 + (r > 8.0) + (r > 10.5)                # 1 .. 3 hits: few, the bigger the more


class Fighter3D:
    def __init__(self, seed=1, twist_mode=False, arsenal=False):
        self.rng = Rng(seed)
        self.best = 0
        self.arsenal = arsenal                       # True: every weapon from the start (tests); the game itself starts with the cannons alone
        self.twist_mode = twist_mode                 # a sideways tilt TURNS THE TUNNEL (a tube game) instead of sliding the fighter sideways
        self.reset()

    def reset(self):
        self.state = "ready"
        self.px = self.py = 0.0                      # where the fighter is, off the centre line
        self.roll = 0.0                              # how far the view is turned (banking, or the tunnel's turn in tunnel mode)
        self.score = 0
        self.lives = LIVES
        self.t = 0.0
        self.dist = 0.0
        self.fuel = 100.0
        self.boosting = False
        self.objects = []
        self.bullets = []                            # [x, y, z]
        self.rockets = []                            # [x, y, z, target object, time left]
        self.blasts = []                             # [x, y, z, r, time left]
        self.stars = [[self.rng.uniform(-70, 70), self.rng.uniform(-45, 45), self.rng.uniform(20, Z_FAR)] for _ in range(14)]
        self.fire_in = 0.0
        self.spawn_in = 0.6
        self.green_in = 15.0
        self.owned = {name: self.arsenal for name, _s in UNLOCK}             # the weapons the fighter has caught (the cannons are always there)
        self.ring_next = {name: score for name, score in UNLOCK}            # the score from which that weapon's ring may come
        self.last_weapon = ""
        self.unlocked = {name for name, _s in UNLOCK if self.arsenal}       # the weapons whose score has been reached (their rings may come)
        self.last_unlock = ""
        self.rocket_in = 0.0
        self.shield_t = 0.0                          # seconds of the shield left (0 = off)
        self.shield_in = 0.0                         # seconds until the shield can be switched on again
        self.laser_t = 0.0                           # seconds of the beam left
        self.laser_in = 0.0                          # seconds until the laser can be fired again
        self.safe = 0.0

    def start(self):
        if self.state != "play":
            self.reset()
            self.state = "play"

    def difficulty(self):
        return min(1.8, 1.0 + self.t / 100.0)

    def speed(self):
        return (BOOST_SPEED if self.boosting else SPEED) * self.difficulty() ** 0.5

    def _place(self, radius, hug=False):
        """A place for a new solid in the tunnel's cross-section: the rectangle, or the disc in tunnel mode.  hug: right on the wall - the floor, the ceiling,
        a side or a corner (the round tunnel: anywhere on its wall) - so that the fighter cannot hide at the edge, in a corner or on the floor."""
        rng = self.rng
        if self.twist_mode:
            a = rng.uniform(0.0, 6.2832)
            d = ROUND_LIMIT if hug else math.sqrt(rng.random()) * (ROUND_LIMIT - 4.0)
            return d * math.cos(a), d * math.sin(a)
        if hug:
            roll = rng.random()
            if roll < 0.2:                                           # a corner
                return (LIMIT_X if rng.random() < 0.5 else -LIMIT_X), (LIMIT_Y if rng.random() < 0.5 else -LIMIT_Y)
            if roll < 0.6:                                           # the floor or the ceiling
                return rng.uniform(-LIMIT_X, LIMIT_X), (LIMIT_Y if rng.random() < 0.5 else -LIMIT_Y)
            return (LIMIT_X if rng.random() < 0.5 else -LIMIT_X), rng.uniform(-LIMIT_Y, LIMIT_Y)       # a side
        return rng.uniform(-LIMIT_X, LIMIT_X) * 0.9, rng.uniform(-LIMIT_Y, LIMIT_Y) * 0.9

    def spawn_weapon_ring(self):
        """A ring that gives a weapon, if one is unlocked, not caught yet, not on the screen and its time has come.  -> True when one was made."""
        for kind, name in WEAPON_KINDS.items():
            unlocked = dict(UNLOCK)[name]
            if self.owned[name] or self.score < unlocked or self.score < self.ring_next[name] or any(o[KIND] == kind for o in self.objects):
                continue
            x, y = self._place(5.5)
            self.objects.append([x, y, Z_FAR, 5.5, kind, 0, 0, self.rng.uniform(0, 6.28)])
            self.ring_next[name] = self.score + self.rng.randint(*RING_EVERY)
            return True
        return False

    def spawn(self):
        if self.spawn_weapon_ring():
            return
        rng = self.rng
        roll = rng.random()
        kind = RED if roll < 0.18 else BLUE if roll < 0.68 else YELLOW if roll < 0.92 else CLEAR
        if kind == CLEAR:
            if self.green_in > 0:
                kind = YELLOW
            else:
                self.green_in = 28.0
        r = rng.uniform(5.0, 12.0) if kind in (RED, BLUE) else rng.uniform(4.5, 6.0)
        hp = blue_hp(r) if kind == BLUE else 0
        x, y = self._place(r, hug=kind in (RED, BLUE) and rng.random() < HUG_CHANCE)
        self.objects.append([x, y, Z_FAR, r, kind, hp, hp, rng.uniform(0, 6.28)])

    def _blast(self, o):
        self.blasts.append([o[X], o[Y], o[Z], o[R], BLAST_TIME])

    def step(self, tx, ty, dt, fire=False, boost=False, rocket=False, shield=False, laser=False):
        """tx, ty: the tilt in g (right, down).  fire / boost: held; rocket / shield / laser: pressed.
        Events: 'shot', 'hit', 'break', 'rocket', 'shield', 'shield_end', 'laser', 'crash', 'pickup', 'clear', 'weapon', 'unlock', 'over'."""
        events = []
        if self.state != "play":
            return events
        self.t += dt
        self.safe = max(0.0, self.safe - dt)
        self.green_in -= dt
        self.rocket_in = max(0.0, self.rocket_in - dt)
        self.shield_in = max(0.0, self.shield_in - dt)
        self.laser_in = max(0.0, self.laser_in - dt)
        if self.shield_t > 0.0:
            self.shield_t = max(0.0, self.shield_t - dt)
            if self.shield_t == 0.0:
                events.append("shield_end")
        self.laser_t = max(0.0, self.laser_t - dt)
        if shield and self.owned["shield"] and self.shield_in <= 0.0 and self.shield_t <= 0.0:       # the blue shield
            self.shield_t, self.shield_in = SHIELD_TIME, SHIELD_EVERY
            events.append("shield")
        if laser and self.owned["laser"] and self.laser_in <= 0.0 and self.laser_t <= 0.0:          # the green laser
            self.laser_t, self.laser_in = LASER_TIME, LASER_EVERY
            events.append("laser")
        self.boosting = bool(boost) and self.fuel > 1.0
        self.fuel = max(0.0, self.fuel - FUEL_DRAIN * dt) if self.boosting else min(100.0, self.fuel + FUEL_REFILL * dt)
        v = self.speed()
        self.dist += v * dt
        self.score += int(self.dist / 12.0) - int((self.dist - v * dt) / 12.0)
        for name, at in UNLOCK:                      # a weapon is unlocked by the score: from now on its ring may come
            if name not in self.unlocked and self.score >= at:
                self.unlocked.add(name)
                self.last_unlock = name
                events.append("unlock")
        # the fighter: sideways follows the tilt like a ball; up / down is a flight stick's, the opposite of a ball (the tilt that would roll a ball
        # down the screen makes the fighter climb) - and the view banks
        if self.twist_mode:                          # tunnel mode: sideways turns the tunnel about the line of sight, up / down moves along the screen's vertical
            self.roll += tx * TWIST_RATE * dt
            self.roll = (self.roll + math.pi) % (2 * math.pi) - math.pi
            sn, cs = math.sin(self.roll), math.cos(self.roll)
            self.px += sn * ty * STEER * dt
            self.py += cs * ty * STEER * dt
            d = math.sqrt(self.px * self.px + self.py * self.py)
            if d > ROUND_LIMIT:                       # the round tunnel's wall
                self.px, self.py = self.px * ROUND_LIMIT / d, self.py * ROUND_LIMIT / d
        else:
            self.px = min(LIMIT_X, max(-LIMIT_X, self.px + tx * STEER * dt))
            self.py = min(LIMIT_Y, max(-LIMIT_Y, self.py + ty * STEER * dt))
            target = max(-MAX_ROLL, min(MAX_ROLL, tx * 2.0 * MAX_ROLL))
            self.roll += (target - self.roll) * min(1.0, 6.0 * dt)
        # the machine gun
        self.fire_in -= dt
        if fire and self.fire_in <= 0.0 and len(self.bullets) <= MAX_BULLETS - 2:
            rx, ry = (math.cos(self.roll), -math.sin(self.roll)) if self.twist_mode else (1.0, 0.0)       # the screen's "right" and "up" in the tunnel's frame
            ux, uy = (math.sin(self.roll), math.cos(self.roll)) if self.twist_mode else (0.0, 1.0)
            for side in (-1.0, 1.0):                  # two guns, one each side and a little below the sight: [x, y, z, offset that closes on the way]
                ox, oy = side * WING * rx - LOW * ux, side * WING * ry - LOW * uy
                self.bullets.append([self.px + ox, self.py + oy, SHIP_Z + 2.0, -ox, -oy])
            self.fire_in = FIRE_EVERY
            events.append("shot")
        # solids appear and fly
        self.spawn_in -= dt
        if self.spawn_in <= 0.0 and len(self.objects) < MAX_OBJECTS:
            self.spawn()
            self.spawn_in = self.rng.uniform(1.0, 1.9) / self.difficulty()
        for o in self.objects:
            o[Z] -= v * dt
            o[SPIN] += dt * (1.2 if o[KIND] != RED else 0.6)
        for s in self.stars:
            s[2] -= v * dt
            if s[2] < Z_CLIP + 1:
                s[0], s[1], s[2] = self.rng.uniform(-70, 70), self.rng.uniform(-45, 45), Z_FAR
        # rockets: two at the biggest solids ahead
        if rocket and self.owned["rocket"] and self.rocket_in <= 0.0:
            targets = sorted([o for o in self.objects if o[KIND] in (RED, BLUE) and o[Z] > SHIP_Z + 12.0], key=lambda o: -o[R])[:ROCKETS]
            if targets:
                self.rocket_in = ROCKET_EVERY
                for n, o in enumerate(targets):
                    self.rockets.append([self.px, self.py, SHIP_Z + 2.0, o, 3.5, (n - 0.5) * 60.0, 0.0, ROCKET_SPEED * 0.6])      # (they leave a little apart)
                events.append("rocket")
        live = []
        for rk in self.rockets:
            o = rk[3]
            rk[4] -= dt
            if o not in self.objects:                # the target is gone (shot, passed): another of the big ones, if any
                big = [p for p in self.objects if p[KIND] in (RED, BLUE) and p[Z] > rk[2]]
                rk[3] = o = max(big, key=lambda p: p[R]) if big else None
            if o is None or rk[4] <= 0.0:
                continue
            dx, dy, dz = o[X] - rk[0], o[Y] - rk[1], o[Z] - rk[2]
            d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
            step = ROCKET_SPEED * dt
            if d <= step + o[R]:                     # it arrives: the solid breaks (any size)
                self.score += 20 + 10 * o[HPMAX]
                self._blast(o)
                self.objects.remove(o)
                events.append("break")
                continue
            k = min(1.0, ROCKET_TURN * dt)           # it steers: the velocity turns towards the target (and speeds up to the full speed)
            rk[5] += (dx / d * ROCKET_SPEED - rk[5]) * k
            rk[6] += (dy / d * ROCKET_SPEED - rk[6]) * k
            rk[7] += (dz / d * ROCKET_SPEED - rk[7]) * k
            rk[0] += rk[5] * dt
            rk[1] += rk[6] * dt
            rk[2] += rk[7] * dt
            live.append(rk)
        self.rockets = live
        # the laser: everything red or blue the beam touches burns (the yellow and green ones are left for you to collect)
        if self.laser_t > 0.0:
            for o in list(self.objects):
                if o[KIND] in (RED, BLUE) and o[Z] > SHIP_Z and abs(o[X] - self.px) < o[R] + LASER_WIDTH and abs(o[Y] - self.py) < o[R] + LASER_WIDTH:
                    self.score += 20 if o[KIND] == RED else 10 * o[HPMAX]
                    self._blast(o)
                    self.objects.remove(o)
                    events.append("break")
        # bullets fly straight ahead; a swept test, because a bullet and a solid close in fast
        alive = []
        for b in self.bullets:
            z0 = b[2]
            b[2] += BULLET_SPEED * dt
            k = (b[2] - z0) / (CONVERGE - SHIP_Z - 2.0)                 # the gun's offset closes as the bullet flies: the lines cross at CONVERGE
            if z0 < CONVERGE:
                b[0] += b[3] * min(k, (CONVERGE - z0) / (CONVERGE - SHIP_Z - 2.0))
                b[1] += b[4] * min(k, (CONVERGE - z0) / (CONVERGE - SHIP_Z - 2.0))
            stopped = False
            for o in self.objects:
                if o[KIND] in (RED, BLUE) and abs(b[0] - o[X]) < o[R] and abs(b[1] - o[Y]) < o[R] and z0 <= o[Z] + o[R] and b[2] >= o[Z] - o[R]:
                    stopped = True
                    if o[KIND] == BLUE:
                        o[HP] -= 1
                        events.append("hit")
                        if o[HP] <= 0:
                            self.score += 10 * o[HPMAX]
                            self._blast(o)
                            self.objects.remove(o)
                            events.append("break")
                    break
            if not stopped and b[2] < Z_FAR:
                alive.append(b)
        self.bullets = alive
        self.blasts = [[b[0], b[1], b[2], b[3], b[4] - dt] for b in self.blasts if b[4] > dt]
        # the solids reach the fighter (or are passed)
        keep = []
        for o in self.objects:
            if o[Z] + o[R] < SHIP_Z - SHIP_R:
                continue                             # behind us
            if abs(o[Z] - SHIP_Z) < o[R] + HIT_R and self._touches(o):
                if o[KIND] == YELLOW:
                    self.score += 50
                    events.append("pickup")
                    continue
                if o[KIND] in WEAPON_KINDS:                 # a ring: the weapon is the fighter's now
                    self.owned[WEAPON_KINDS[o[KIND]]] = True
                    self.last_weapon = WEAPON_KINDS[o[KIND]]
                    self.score += 100
                    events.append("weapon")
                    continue
                if o[KIND] == CLEAR:
                    self.score += 100
                    events.append("clear")
                    for p in keep + self.objects:
                        if p is not o and p[KIND] in (RED, BLUE):
                            self._blast(p)
                            p[KIND] = -1
                    continue
                if self.shield_t > 0.0:                 # the shield takes the blow: the solid breaks up, nothing is lost
                    self._blast(o)
                    events.append("hit")
                    continue
                if self.safe <= 0.0:
                    self.lives -= 1
                    self.safe = INVULNERABLE
                    events.append("crash")
                    self._blast(o)
                    if self.lives <= 0:
                        self.state = "over"
                        self.best = max(self.best, self.score)
                        events.append("over")
                        return events
                    continue                         # the solid you hit breaks up
            keep.append(o)
        self.objects = [o for o in keep if o[KIND] != -1]
        return events


    def _touches(self, o):
        """Does the solid touch the fighter in the plane across the flight?  A cube: its square (as drawn) widened by the fighter's own reach; the
        pyramid and the diamond: a circle a little smaller than their radius - so what looks like a miss is a miss."""
        dx, dy = o[X] - self.px, o[Y] - self.py
        if o[KIND] == RED:
            return abs(dx) < o[R] + HIT_R and abs(dy) < o[R] + HIT_R
        reach = o[R] * HIT_ROUND + HIT_R
        return dx * dx + dy * dy < reach * reach

    def marks(self):
        """The strip at the bottom of the screen: [(letter, colour, charge 0 .. 1, ready, owned)] for the rocket, the shield, the laser and the afterburner.
        A weapon not caught yet is (letter, colour, 0, False, False): the strip shows it as locked."""
        shield = self.shield_t / SHIELD_TIME if self.shield_t > 0.0 else 1.0 - self.shield_in / SHIELD_EVERY       # a draining bar while it works
        laser = self.laser_t / LASER_TIME if self.laser_t > 0.0 else 1.0 - self.laser_in / LASER_EVERY
        own = self.owned
        return [("R", ROCKET_COLOUR, 1.0 - self.rocket_in / ROCKET_EVERY if own["rocket"] else 0.0, own["rocket"] and self.rocket_in <= 0.0, own["rocket"]),
                ("S", SHIELD_COLOUR, shield if own["shield"] else 0.0, own["shield"] and (self.shield_t > 0.0 or self.shield_in <= 0.0), own["shield"]),
                ("L", LASER_COLOUR, laser if own["laser"] else 0.0, own["laser"] and (self.laser_t > 0.0 or self.laser_in <= 0.0), own["laser"]),
                ("B", 0x40E0FF, self.fuel / 100.0, self.fuel > 1.0, True)]


# ---- the picture ----------------------------------------------------------------------------------------------------------------

def _roller(roll):
    c, s = math.cos(roll), math.sin(roll)

    def rot(dx, dy):
        """A point relative to the middle of the view, turned the way the world turns when the fighter banks to the right."""
        return CX + dx * c + dy * s, CY - dx * s + dy * c
    return rot


def scene(g):
    """[primitive] to draw now: stars, the horizon, the tunnel (the frame of the game), solids, bullets, rockets, the laser, rings of explosions, the fixed nose of the fighter."""
    out = []
    rot = _roller(g.roll)
    box = (1, HUD + 1, RIGHT - 1, BOTTOM)

    def line(x0, y0, x1, y1, colour):
        c = clip_line(x0, y0, x1, y1, *box)
        if c is not None:
            out.append(("L", c[0], c[1], c[2], c[3], colour))

    def proj(x, y, z):
        k = F / z
        return rot((x - g.px) * k, -(y - g.py) * k)

    for s in g.stars:                                # stars: dots that stream past (a dot, no line)
        if s[2] > Z_CLIP:
            x, y = proj(*s)
            if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                out.append(("P", int(x), int(y), 0x707070 if s[2] > 120 else 0xC0C0C0))
    if g.twist_mode:
        # tunnel mode: a ROUND tunnel that winds - rings that shrink into the distance, their centres swinging off the axis the further away they are
        # (a wormhole: the path ahead bends), with no horizon at all
        ph = g.dist * 0.02
        for k in range(int(Z_FAR / RING_STEP) + 1):
            z = k * RING_STEP - g.dist % RING_STEP + RING_STEP
            if Z_CLIP + 2.0 < z <= Z_FAR:
                bend = WIND * z / Z_FAR
                ox, oy = bend * math.sin(0.021 * z + ph), bend * math.cos(0.015 * z + ph * 0.7)
                cx, cy = proj(ox, oy, z)
                out.extend(circle_prims(cx, cy, ROUND_R * F / z, TUNNEL_NEAR if z < 130.0 else TUNNEL_COLOUR, box))
    else:
        hx0, hy0 = rot(-150, g.py * 2.0)             # the horizon, a little lower when we climb
        hx1, hy1 = rot(150, g.py * 2.0)
        line(hx0, hy0, hx1, hy1, 0x404040)
        # the tunnel: four edges along the flight and rings that stream towards us - the walls the fighter cannot cross, seen in perspective
        corners = ((-TUNNEL_X, -TUNNEL_Y), (TUNNEL_X, -TUNNEL_Y), (TUNNEL_X, TUNNEL_Y), (-TUNNEL_X, TUNNEL_Y))
        for cx, cy in corners:
            a, b = proj(cx, cy, Z_FAR), proj(cx, cy, Z_CLIP + 2.0)
            line(a[0], a[1], b[0], b[1], TUNNEL_COLOUR)
        for k in range(int(Z_FAR / TUNNEL_STEP) + 1):
            z = k * TUNNEL_STEP - g.dist % TUNNEL_STEP + TUNNEL_STEP
            if Z_CLIP + 2.0 < z <= Z_FAR:
                ring = [proj(cx, cy, z) for cx, cy in corners]
                for i in range(4):
                    line(ring[i][0], ring[i][1], ring[(i + 1) % 4][0], ring[(i + 1) % 4][1], TUNNEL_COLOUR)
    for o in sorted(g.objects, key=lambda p: -p[Z]):
        if o[Z] < Z_CLIP + o[R] * 0.3:
            continue
        col = COLOURS[o[KIND]]
        if o[KIND] == CLEAR or o[KIND] in WEAPON_KINDS:
            x, y = proj(o[X], o[Y], o[Z])
            rr = int(o[R] * F / o[Z])
            if rr >= 1:
                out.extend(circle_prims(x, y, rr, col, box))
                if o[KIND] == CLEAR:                  # the purple ring has a cross; a weapon's ring has a second, smaller ring inside
                    line(x - rr, y, x + rr, y, col)
                    line(x, y - rr, x, y + rr, col)
                else:
                    out.extend(circle_prims(x, y, rr * 0.55, col, box))
            continue
        verts, edges = SHAPES[o[KIND]]
        c, s = math.cos(o[SPIN]), math.sin(o[SPIN])
        pts = []
        for vx, vy, vz in verts:                     # turn the solid about its upright axis, scale, project
            wx, wz = vx * c + vz * s, -vx * s + vz * c
            z = o[Z] + wz * o[R]
            pts.append(proj(o[X] + wx * o[R], o[Y] + vy * o[R], z) if z > Z_CLIP else None)
        for a, b in edges:
            if pts[a] is not None and pts[b] is not None:
                line(pts[a][0], pts[a][1], pts[b][0], pts[b][1], col)
    for b in g.bullets:
        x0, y0 = proj(b[0], b[1], b[2])
        x1, y1 = proj(b[0], b[1], b[2] + TRACER)
        line(x0, y0, x1, y1, GUN_COLOUR)
    for rk in g.rockets:
        x, y = proj(rk[0], rk[1], max(rk[2], Z_CLIP))
        tx, ty = proj(rk[0] - rk[5] * 0.04, rk[1] - rk[6] * 0.04, max(rk[2] - rk[7] * 0.04, Z_CLIP))       # a short trail behind it
        line(tx, ty, x, y, ROCKET_COLOUR)
        line(x - 3, y, x + 3, y, ROCKET_COLOUR)
        line(x, y - 3, x, y + 3, ROCKET_COLOUR)
    for bl in g.blasts:
        if bl[2] > Z_CLIP:
            x, y = proj(bl[0], bl[1], bl[2])
            rr = int((bl[3] + (BLAST_TIME - bl[4]) * 40.0) * F / bl[2])
            if rr >= 2 and box[1] + rr < y < box[3] - rr and box[0] + rr < x < box[2] - rr:
                out.append(("C", int(x), int(y), rr, 0xFFA040))
    if g.laser_t > 0.0:                              # the laser: a green beam from the nose to the sight, and a flare there
        for dx in (-7, 0, 7):
            line(CX + dx, BOTTOM - 20, CX, CY, LASER_COLOUR)
        out.append(("C", CX, CY, 3 + int(g.laser_t * 10) % 3, LASER_COLOUR))
    if g.safe <= 0.0 or int(g.safe * 10) % 2:        # the fighter's own nose and the sight: fixed on the screen, they do not bank (blue under the shield)
        body = SHIELD_COLOUR if g.shield_t > 0.0 else 0xB0B0B0
        line(CX - 14, BOTTOM - 1, CX - 3, BOTTOM - 20, body)
        line(CX + 14, BOTTOM - 1, CX + 3, BOTTOM - 20, body)
        line(CX - 3, BOTTOM - 20, CX + 3, BOTTOM - 20, body)
        flash = g.fire_in > FIRE_EVERY - 0.05
        for side in (-1, 1):                          # the two yellow cannons at the sides of the nose (a flash at the muzzle when they fire)
            line(CX + side * 24, BOTTOM - 1, CX + side * 20, BOTTOM - 13, GUN_COLOUR)
            line(CX + side * 25, BOTTOM - 1, CX + side * 21, BOTTOM - 13, GUN_COLOUR)
            if flash:
                out.append(("C", CX + side * 20, BOTTOM - 15, 3, GUN_COLOUR))
        if g.shield_t > 0.0 and (g.shield_t > 2.0 or int(g.shield_t * 6) % 2):      # a bubble round the sight; it blinks in the last 2 s
            out.append(("C", CX, CY, 14, SHIELD_COLOUR))
        line(CX - 5, CY, CX - 2, CY, 0x90FF90)
        line(CX + 2, CY, CX + 5, CY, 0x90FF90)
        line(CX, CY - 5, CX, CY - 2, 0x90FF90)
        line(CX, CY + 2, CX, CY + 5, 0x90FF90)
    return out
