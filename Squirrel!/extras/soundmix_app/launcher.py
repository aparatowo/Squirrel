# launcher.py - the start-up menu: which program starts?  The first entry is the default (Squirrel!) and starts by itself when the countdown
# ends; any key stops the countdown so the others can be picked at leisure.  Logic (Launcher) apart from the hardware (pick), like the app.
#
#   UP / DOWN (w / s)   select          ENTER / SPACE   start the selected one          G0   start the default at once
#   any key             stops the countdown

DEFAULT_WAIT_S = 5

from soundmix_app import theme as TH


class Launcher:
    def __init__(self, labels, default=0, wait_ms=DEFAULT_WAIT_S * 1000, now=0):
        self.labels = list(labels)
        self.sel = default
        self.default = default
        self.wait_ms = wait_ms
        self.started = now
        self.counting = wait_ms > 0
        self.chosen = None
        self.dirty = True
        self._shown = self.remaining_s(now)         # the countdown figure last drawn (the first draw is due anyway: dirty)

    def remaining_s(self, now):
        """Whole seconds left in the countdown (rounded up), or None when it is not running."""
        if not self.counting:
            return None
        left = self.wait_ms - (now - self.started)
        return max(0, (left + 999) // 1000)

    def step(self, action, now):
        """One loop turn: the key action (or None) and the clock in ms.  Returns the index to start, or None to go on."""
        if action:
            if self.counting:                       # the first key only stops the countdown (and is used as well)
                self.counting = False
                self.dirty = True
            old = self.sel
            if action in ("UP", "w"):
                self.sel = (self.sel - 1) % len(self.labels)
            elif action in ("DOWN", "s"):
                self.sel = (self.sel + 1) % len(self.labels)
            elif action in ("ENTER", "SPACE"):
                self.chosen = self.sel
            elif action == "G0":
                self.chosen = self.default
            if self.sel != old:
                self.dirty = True
        elif self.counting and self.remaining_s(now) == 0:
            self.chosen = self.default
        elif self.counting and self.remaining_s(now) != self._shown:
            self.dirty = True                       # the seconds changed: the line under the list is redrawn
        if self.counting:
            self._shown = self.remaining_s(now)
        return self.chosen

    def lines(self, now):
        """[(text, selected)] for the entries and the text of the status line."""
        rows = [(("> " if i == self.sel else "  ") + name + ("  *" if i == self.default else ""), i == self.sel) for i, name in enumerate(self.labels)]
        left = self.remaining_s(now)
        if left is not None:
            status = "%s in %d s - any key stops" % (self.labels[self.default], left)
        else:
            status = "ENTER starts   * = the default"
        return rows, status


# ---- the hardware part ----------------------------------------------------------------------------------------------------------

MARGIN, RIGHT = 4, 232


def pick(labels, default=0, wait_s=DEFAULT_WAIT_S, script=None):
    """Show the menu and return the index of the program to start.  wait_s = 0: no countdown.  script = [(ms, action)] injects keys (a test)."""
    import time
    import M5
    from machine import Pin
    from ports.cardputer_adv import board
    board.begin()
    from M5 import Lcd
    try:                                            # the colours the user picked in Squirrel! (the card may be missing: Squirrel!'s own then)
        if board.make_storage().is_mounted:
            TH.load()
    except Exception:
        pass
    testing = script is not None                    # keys come from `script`, not from the keyboard
    kp = board.make_input() if not testing else None
    if kp is not None:                              # the first reads fail once (a shared I2C bus) and the driver's recovery takes ~1 s:
        for _ in range(4):                          # get that over with before the countdown starts
            kp.get_pressed_action()
            time.sleep_ms(50)
    g0 = Pin(0, Pin.IN, Pin.PULL_UP)
    script = list(script) if script else []
    t0 = time.ticks_ms()
    menu = Launcher(labels, default, wait_s * 1000, 0)
    shown = None
    Lcd.fillScreen(TH.BG)
    while True:
        now = time.ticks_diff(time.ticks_ms(), t0)
        action = None
        if script and now >= script[0][0]:
            action = script.pop(0)[1]
        elif kp is not None:
            action, _mod = kp.get_pressed_action()
        elif testing and not script and not menu.counting:
            return default                           # a test script ended without choosing
        if g0.value() == 0:
            action = "G0"
        chosen = menu.step(action, now)
        if chosen is not None:
            Lcd.fillScreen(TH.BG)
            return chosen
        if menu.dirty:
            rows, status = menu.lines(now)
            state = (tuple(rows), status)
            if state != shown:                      # only what changed is painted: the whole screen is not redrawn
                _draw(Lcd, rows, status, shown)
                shown = state
            menu.dirty = False
        time.sleep_ms(20)


def _draw(Lcd, rows, status, shown):
    old_rows = shown[0] if shown else ()
    if not shown:
        Lcd.setTextSize(2)
        Lcd.setTextColor(TH.ACCENT, TH.BG)
        Lcd.drawString("Start", MARGIN, 4)
    Lcd.setTextSize(2)
    for i, (text, selected) in enumerate(rows):
        if i < len(old_rows) and old_rows[i] == (text, selected):
            continue
        y = 28 + i * 24
        bg = TH.SEL_BG if selected else TH.BG
        Lcd.fillRect(0, y, 240, 22, bg)
        Lcd.setTextColor(TH.ACCENT if selected else TH.FG, bg)
        Lcd.drawString(text[:18], MARGIN, y + 3)
    if not shown or shown[1] != status:
        Lcd.fillRect(0, 118, 240, 17, TH.BG)
        Lcd.setTextSize(1)
        Lcd.setTextColor(TH.DIM, TH.BG)
        Lcd.drawString(status[:38], MARGIN, 124)
