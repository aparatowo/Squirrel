# sounds_app.py - the app on the Cardputer ADV: the Ambient music (the integer lo-fi generator) and the Nature loops from the SD card, controlled from the keyboard.
#
#   import soundmix_app.sounds_app as a; a.run()           (from the REPL / mpremote; ESC quits)
#   a.run(script=[(1000, "3"), (3000, "SPACE")], seconds=8)  a scripted self-test: no keys needed, prints RESULT lines
#
# The hardware comes from the m5tichy base that is frozen into the firmware: ports.cardputer_adv.board (the M5 module, the TCA8418
# keyboard), the M5 display and speaker.  The logic is in ui_logic.py, the audio feeding in pump.py: both tested on the PC.

import gc
import time

from soundmix_app import theme as TH

RATE = 22050
LOOPS = "/sd/soundmix/loops"
ROWS_SHOWN = 6
ROW_H = 18                                          # 16 px of text + 2 px bar
MARGIN = 4                                          # the left margin; the right one is 8 px: the panel cuts the last pixels off at its edge
RIGHT = 232                                         # nothing is drawn beyond this x



class Screen:
    """Draws the app's screen and remembers what is on it, so that only what changed is painted again (a fillScreen every second made the
    whole screen blink: the same cure as Squirrel!'s ui_renderer, which keeps a cache of what each part shows).

    A full clear happens only when the screen may hold something else: the first draw and a switch of tool (reset()).  Otherwise: the header
    when its text or colour changed; a row when its label, value, bar or selection changed (or the window of rows scrolled); the hint line when
    its text changed.  Nothing changed: nothing is sent to the display."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.blank = False
        self.head = None
        self.rows = {}
        self.hint = None
        self.first = None

    def draw(self, Lcd, ui, cpu, underruns, message):
        if not self.blank:
            Lcd.fillScreen(TH.BG)
            self.blank = True
        Lcd.setTextSize(2)
        head = ui.header(cpu, underruns)[:19]
        state = (head, bool(underruns))
        if state != self.head:
            Lcd.fillRect(0, 0, 240, 18, TH.BG)
            Lcd.setTextColor(TH.WARN if underruns else TH.ACCENT, TH.BG)
            Lcd.drawString(head, MARGIN, 1)
            self.head = state
        rows = ui.rows()
        shown = min(ROWS_SHOWN, len(rows))                  # a tool may have fewer rows than the screen
        first = max(0, min(ui.sel - ROWS_SHOWN // 2, len(rows) - shown))
        if first != self.first:                             # the window scrolled: every row shows something else
            self.rows = {}
            self.first = first
        for k in range(shown):
            label, text, frac, selected = rows[first + k]
            bar = -1 if frac is None else int((RIGHT - MARGIN) * frac)
            state = (label, text, bar, selected)
            if self.rows.get(k) == state:
                continue
            self.rows[k] = state
            y = 18 + k * ROW_H
            bg = TH.SEL_BG if selected else TH.BG
            Lcd.fillRect(0, y, 240, ROW_H, bg)
            Lcd.setTextColor(TH.ACCENT if selected else TH.FG, bg)
            Lcd.drawString(label, MARGIN, y)
            Lcd.drawString(text, RIGHT - 12 * len(text), y)
            if bar >= 0:                                    # a thin bar under the text: bright on the selected row, faint elsewhere
                Lcd.fillRect(MARGIN, y + ROW_H - 2, bar, 2, TH.BAR if selected else TH.BAR_DIM)
        for k in range(shown, ROWS_SHOWN):                  # rows a smaller tool does not have: blank (once)
            if self.rows.get(k) != "blank":
                self.rows[k] = "blank"
                Lcd.fillRect(0, 18 + k * ROW_H, 240, ROW_H, TH.BG)
        hint = message or "TAB tool w/s sel a/d chg z random ESC"
        if hint != self.hint:
            Lcd.fillRect(0, 126, 240, 9, TH.BG)
            Lcd.setTextSize(1)
            Lcd.setTextColor(TH.DIM, TH.BG)
            Lcd.drawString(hint, MARGIN, 127)
            self.hint = hint


def run(script=None, seconds=None, volume=0.25, exit_reset=False, tool=0):
    """Run the app until ESC (or `seconds`).  script = [(ms after start, key action)] injects keys (a self-test).  tool: the one to start with (0 Ambient, 1 Nature)."""
    import M5
    from ports.cardputer_adv import board
    board.begin()                                           # M5.begin(): display, speaker, power
    from M5 import Lcd, Speaker
    kp = board.make_input() if script is None else None
    # The big blocks FIRST, while the heap is whole: the music's 16 KB of wavetables and the pump's four buffers of 4 KB.  Everything imported before them
    # (the 50 KB settings schema, the screens' code) would leave the free memory in pieces, and one of these allocations would fail (MemoryError).
    gc.collect()
    from soundmix_gen import lofi_int as L
    from soundmix_gen import nature_int as NIN
    from soundmix_app.pump import Pump

    class Idle:                                             # what the pump holds until the music exists
        BLOCK = 128
    seed = (time.ticks_us() & 0xFFFFFFF) | 1
    music = L.LofiInt(RATE, seed)
    nature = NIN.NatureInt(NIN.RATE, seed)                  # (7 KB: made now with the other big blocks, not on the first visit to the tool)
    pump = Pump(Idle(), RATE, Speaker, time.ticks_ms, time.ticks_us, time.ticks_diff)
    gc.collect()
    from soundmix_gen import params as P
    from soundmix_app import loops, store
    from soundmix_app.ui_logic import AppUI

    app = AppUI(volume)
    screen = Screen()
    sd_ok = False
    try:
        sd_ok = board.make_storage().is_mounted             # the base's SD driver (it mounts /sd, or finds it mounted)
    except Exception as e:
        print("[SD]", e)
    if sd_ok:
        TH.load()                                           # the colours the user picked in Squirrel!
        for t in app.tools:
            try:
                t.set_user_presets(store.load_all(store.FOLDER, t))
            except Exception as e:                          # a card without our folder is fine: no user presets yet
                print("[PRESETS]", e)
    if sd_ok:
        app.tools[2].set_names(loops.list_loops(LOOPS))
    app.tools[0].seed_rng(seed)
    app.tools[1].seed_rng(seed)
    app.tools[2].seed_rng(seed)
    srcs = [music, nature, None]                            # the loop player is built when first used
    ready = [True, False, False]                            # the tools whose source has its settings (the music got them just below)
    srcs[0].configure(P.validate(app.tools[0].p))

    def apply(src, ui):
        """Give a tool's source its settings (the loop player opens the chosen file).  Returns a message for the screen, or None."""
        if ui.TAG == "LOOP":
            if not ui.p["loop"]:
                src.close()
                return "no loops on the card"
            try:
                src.open(LOOPS + "/" + ui.p["loop"] + ".wav", ui.p["loop"])
            except Exception as e:
                return ("%s" % e)[:38]
            return None
        src.configure(ui.p if ui.TAG == "NATURE" else P.validate(ui.p))
        return None
    Speaker.begin()
    Speaker.setVolumePercentage(volume)
    if kp is not None:                                      # the first reads after the audio chip starts fail once (the I2C bus is shared
        for _ in range(4):                                  # with it) and the keypad driver's recovery blocks for about a second: let that
            kp.get_pressed_action()                         # happen now, before any sound is queued
            time.sleep_ms(50)
    message = None
    if tool in (1, 2) and (tool == 1 or app.tools[2].names):          # opened straight on another tool (Squirrel!'s menu has an entry for each)
        app.current = tool
        if srcs[tool] is None:
            srcs[tool] = loops.LoopPlayer(RATE)
        message = apply(srcs[tool], app.ui)
        ready[tool] = True
        app.ui.take_flags()
        Speaker.setVolumePercentage(app.ui.volume)
    pump.set_source(srcs[app.current])
    pump.start()
    t_start = time.ticks_ms()
    script = list(script) if script else []
    last_draw = -10000
    events = []
    gaps = []                                               # (ms, the last key before it) of every underrun: what caused the gap
    last_under = 0
    last_key = None
    try:
        while not app.quit:
            now = time.ticks_ms()
            elapsed = time.ticks_diff(now, t_start)
            if seconds is not None and elapsed >= seconds * 1000:
                break
            action = None
            if script and elapsed >= script[0][0]:
                action = script.pop(0)[1]
            elif kp is not None:
                action, _mod = kp.get_pressed_action()
            if action:
                last_key = action
                if app.handle(action):
                    events.append((elapsed, action))
                if app.tool_changed:                        # TAB: the other generator
                    app.tool_changed = False
                    screen.reset()                          # another tool: a different screen, cleared once
                    if srcs[app.current] is None:
                        screen.draw(Lcd, app.ui, None, 0, "building...")
                        srcs[app.current] = loops.LoopPlayer(RATE)
                    if not ready[app.current]:
                        message = apply(srcs[app.current], app.ui)
                        ready[app.current] = True
                        app.ui.take_flags()
                    pump.set_source(srcs[app.current])
                    Speaker.setVolumePercentage(app.ui.volume)
                    if app.ui.playing:
                        pump.start()
                ui = app.ui
                src = srcs[app.current]
                params_changed, volume_changed, play_changed = ui.take_flags()
                if ui.reseed:
                    ui.reseed = False
                    seed = (time.ticks_us() & 0xFFFFFFF) | 1
                    src.reset(seed)
                    message = "seed %d" % seed
                if ui.load_seed is not None:                # a user preset of the music: its seed brings back the very same music
                    seed = ui.load_seed
                    ui.load_seed = None
                    src.reset(seed)
                if ui.save_request or ui.delete_request:
                    try:
                        if not sd_ok:
                            message = "no SD card"
                        elif ui.save_request:
                            message = "saved " + store.save(store.FOLDER, ui, seed)
                        else:
                            message = "deleted " + str(store.delete(store.FOLDER, ui))
                    except Exception as e:
                        message = ("%s" % e)[:38]
                    ui.save_request = ui.delete_request = False
                if params_changed:
                    t = time.ticks_us()
                    message = apply(src, ui) or ("configure %d ms" % (time.ticks_diff(time.ticks_us(), t) // 1000))
                if volume_changed:
                    Speaker.setVolumePercentage(ui.volume)
                if play_changed:
                    if ui.playing:
                        pump.start()
                    else:
                        pump.stop()
                    pump.forget_window()
            pump.tick()
            if pump.underruns != last_under:
                last_under = pump.underruns
                gaps.append((elapsed, last_key))
            if app.ui.dirty or time.ticks_diff(now, last_draw) >= 1000:
                screen.draw(Lcd, app.ui, pump.cpu_percent() if pump.running else None, pump.underruns, message)
                app.ui.dirty = False
                last_draw = now
            time.sleep_ms(3)
    except Exception as e:                                  # show what went wrong on the screen, then re-raise for the console
        try:
            Lcd.fillScreen(TH.BG)
            Lcd.setTextSize(1)
            Lcd.setTextColor(TH.WARN, TH.BG)
            Lcd.drawString("soundmix error:", 2, 2)
            Lcd.drawString(("%s: %s" % (type(e).__name__, e))[:38], 2, 14)
        except Exception:
            pass
        raise
    finally:
        pump.stop()
        Speaker.end()
    audio_s = pump.audio_ms / 1000.0
    print("RESULT|app|INFO|ran %.1f s, %d keys handled, tool now %s (%s), %.1f s of audio, UNDERRUNS %d, speaker refused %d, CPU %d %%" % (
        time.ticks_diff(time.ticks_ms(), t_start) / 1000.0, len(events), app.ui.TAG, app.ui.preset or "custom", audio_s, pump.underruns,
        pump.refused, pump.cpu_percent()))
    print("RESULT|app|INFO|SD %s; user presets: %s" % ("ok" if sd_ok else "NOT available", [[n for n, _v in t.user] for t in app.tools]))
    if gaps:
        print("RESULT|app|INFO|the gaps (ms after the start, the key pressed before): %r" % (gaps,))
    print("RESULT|app|INFO|heap free %d" % (gc.collect() or gc.mem_free()))
    if exit_reset:
        import machine
        machine.reset()
    Lcd.fillScreen(TH.BG)
    return app
