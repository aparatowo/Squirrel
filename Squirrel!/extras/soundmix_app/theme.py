# theme.py - the colours of the app: Squirrel!'s (black background, orange text, green accent, yellow warning, red error), and - when the SD card is
# there - the ones the user picked in Squirrel! (Personalize -> Display), read from its config.txt.  Modules use TH.BG, TH.FG ... at draw time, so
# load() (after the SD is mounted) takes effect on the next paint.

PALETTE = {"black": 0x000000, "white": 0xFFFFFF, "red": 0xFF0000, "green": 0x00FF00, "blue": 0x0000FF, "yellow": 0xFFFF00,
           "cyan": 0x00FFFF, "magenta": 0xFF00FF, "gray": 0x808080, "darkgray": 0x444444, "lightgray": 0xD3D3D3, "orange": 0xFFA500,
           "lightgreen": 0x90EE90}
SQUIRREL_CONFIG = "/sd/Squirrel/config.txt"
_SETTINGS = (("BG", "COLOR_BG"), ("FG", "COLOR_FG"), ("ACCENT", "COLOR_ACCENT"), ("WARN", "COLOR_WARNING"), ("ERR", "COLOR_ERROR"))

BG, FG, ACCENT, WARN, ERR = 0x000000, 0xFFA500, 0x00FF00, 0xFFFF00, 0xFF0000
DIM = BAR = BAR_DIM = SEL_BG = 0


def scale(colour, k):
    """The colour k times as bright (0 .. 1)."""
    return (int(((colour >> 16) & 255) * k) << 16) | (int(((colour >> 8) & 255) * k) << 8) | int((colour & 255) * k)


def _derive():
    global DIM, BAR, BAR_DIM, SEL_BG
    DIM = scale(FG, 0.6)                    # hints, the unimportant
    BAR = ACCENT                            # the value bar of the selected row
    BAR_DIM = scale(FG, 0.3)                # ... of the others
    SEL_BG = BG                             # the selection is shown by the accent colour, as in Squirrel!'s lists


def load(path=SQUIRREL_CONFIG):
    """Take over the colours from Squirrel!'s config.txt (names such as orange); anything missing or unknown stays as it is.  True if the file was read."""
    values = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and line[0] != "#" and "=" in line:
                    k, _sep, v = line.partition("=")
                    values[k.strip()] = v.strip().lower()
    except OSError:
        _derive()
        return False
    g = globals()
    for attr, key in _SETTINGS:
        colour = PALETTE.get(values.get(key, ""))
        if colour is not None:
            g[attr] = colour
    _derive()
    return True


_derive()
