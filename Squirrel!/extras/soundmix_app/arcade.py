# arcade.py - what the two fighter games (fighter_logic, fighter3d_logic) share: the weapons' timings, the colours of the rings, the geometry helpers
# that keep a picture inside its box.  Pure logic, no hardware.

import math

SHIELD_TIME, SHIELD_EVERY = 10.0, 30.0              # the shield works 10 s and is ready again 30 s after it was switched on
LASER_TIME, LASER_EVERY = 1.5, 40.0                 # the laser burns 1.5 s and is ready again 40 s after it was fired
LASER_WIDTH = 2.0                                   # the beam's reach beside the sight (added to a solid's radius)
BLAST_TIME = 0.35
INVULNERABLE = 1.5                                  # s after a hit
ROCKET_EVERY = 20.0                                 # s until the rockets are ready again
UNLOCK = (("rocket", 1000), ("shield", 2000), ("laser", 3000))      # (weapon, the score that unlocks it): from then on its ring comes
RING_EVERY = (300, 400)                             # a ring comes every 300 - 400 points until it is caught
GUN_COLOUR, SHIELD_COLOUR, LASER_COLOUR, ROCKET_COLOUR, CLEAR_COLOUR = 0xFFD23C, 0x3C8CFF, 0x2FFF70, 0xFF3030, 0xB050FF


def clip_line(x0, y0, x1, y1, xmin, ymin, xmax, ymax):
    """The part of a line inside the rectangle (Liang-Barsky) as ints, or None."""
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if p == 0:
            if q < 0:
                return None
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return None
                t0 = max(t0, t)
            else:
                if t < t0:
                    return None
                t1 = min(t1, t)
    return int(x0 + t0 * dx), int(y0 + t0 * dy), int(x0 + t1 * dx), int(y0 + t1 * dy)


def circle_prims(x, y, r, colour, box, segments=None):
    """A circle as primitives that stay inside `box`: one native circle when it fits, else a polygon whose lines are clipped (a big ring near the fighter
    would otherwise be drawn over the text strip and the marks)."""
    r = int(r)
    if r < 1:
        return []
    if x - r >= box[0] and x + r <= box[2] and y - r >= box[1] and y + r <= box[3]:
        return [("C", int(x), int(y), r, colour)]
    n = segments or (10 if r < 60 else 14)
    out = []
    pts = [(x + r * math.cos(6.2832 * i / n), y + r * math.sin(6.2832 * i / n)) for i in range(n)]
    for i in range(n):
        c = clip_line(pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1], *box)
        if c is not None:
            out.append(("L", c[0], c[1], c[2], c[3], colour))
    return out
