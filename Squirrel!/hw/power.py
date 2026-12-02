# power.py - memory and energy
#
# MEMORY.  collect() runs the garbage collector; the app calls it right before a rarely used screen is imported
# (compiling a module needs a large contiguous block, and the heap is fragmented by then) and when a screen is
# given back.  PowerManager also collects every 30 s while the device is otherwise idle, and sets a GC threshold so
# that the collector runs early and often in small steps instead of rarely and late.
#
# ENERGY (everything here is off by default or harmless; see POWER_SAVE / POWER_SLEEP):
#   * start(motion_off): the motion sensor is not used - the board switches it off (on the Cardputer the BMI270's
#     accelerometer, gyroscope and temperature, drivers/bmi270.py).
#   * while the screen is dimmed and nothing is going on: the CPU runs slower (the port's slow_cpu_hz, 80 MHz instead
#     of 240 on the Cardputer), and the main loop pauses 50 ms instead of 20.
#   * POWER_SLEEP light / deep (experimental): while the screen is dimmed and nothing is going on, the chip light-sleeps
#     for ~0.8 s at a time; the port's wake pins (Cardputer: G0 and the keyboard controller's INT line, GPIO 11) wake
#     it at once.  The USB console (Thonny) disconnects in light sleep, hence it is off by default.
# Wi-Fi and Bluetooth are already powered down by radio.py unless a network task runs.

import gc
import time
from boot_log import log, trace

_FAST_HZ_DEFAULT = 240_000_000
_GC_EVERY_MS = 30_000
LOW_HEAP = 30_000             # free bytes after a collection below which a line is written to the log


def room(low=40_000):
    """Collect now if the free heap is below `low` - for loops that read a long file while the Bluetooth radio works: the collector is off then
    (ble/peripheral.radio_gc) and the garbage of every line stays; a Cardputer used for weeks ran a sync out of memory on its statistics."""
    try:
        if gc.mem_free() < low:
            gc.collect()
    except AttributeError:                            # CPython (the tests)
        pass


def collect():
    """Collect garbage; returns the free bytes afterwards (0 if the platform cannot say)."""
    gc.collect()
    try:
        return gc.mem_free()
    except Exception:
        return 0


class PowerManager:
    def __init__(self, cfg, dimmer, busy, machine=None, keypad=None, now_ms=None, wake_pins=(), slow_hz=80_000_000,
                 arm_wake=None, before_sleep=None, light_sleep=True):
        self._cfg = cfg
        self._wake_pins = wake_pins       # GPIOs that end a light sleep (active low)
        self._arm_wake = arm_wake         # the board's own way to set the light-sleep wake sources (else: the pins)
        self._before_sleep = before_sleep  # () -> False when the sleep must wait (the speaker is switched off there)
        self._light_sleep = light_sleep   # False: the port must not light-sleep at all ([power_mgmt] light_sleep), whatever
                                          # config.txt says (an older firmware may have left POWER_SLEEP = light there)
        self._slow_hz = slow_hz
        self._dimmer = dimmer
        self._busy = busy                 # function: True while something needs the CPU at full speed
        self._mp = machine
        self._keypad = keypad
        self._now = now_ms or time.ticks_ms
        self._fast = _FAST_HZ_DEFAULT
        self.slow = False
        self._last_gc = self._now()
        self._last_tick = -1000
        self._armed = False
        self._sleep_broken = False
        self.sleeps = 0
        self.clock_fixes = 0
        self._sleeping_since = None       # the sleeps of this dimmed spell: (count before it, ticks) - logged once

    def start(self, motion_off=None):
        """Once, at start-up.  motion_off() switches the motion sensor off and returns its I2C address (or None)."""
        free = collect()
        try:
            gc.threshold(free // 4 + gc.mem_alloc())      # collect after every quarter of the free heap that is used
        except Exception:
            pass
        if self._mp is not None:
            try:
                self._fast = self._mp.freq()
                if self._fast < _FAST_HZ_DEFAULT:                 # a soft restart keeps the slow CPU of a dimmed screen: the whole app then ran at 80 MHz, and a
                    self._mp.freq(_FAST_HZ_DEFAULT)               # Bluetooth sync at that speed lost its connection (2026-12-02)
                    self._fast = _FAST_HZ_DEFAULT
            except Exception:
                pass
        try:
            addr = motion_off() if motion_off is not None else None
        except Exception:
            addr = None
        log(f"[POWER] start-up: free heap {free} bytes, CPU {self._fast // 1000000} MHz, "
            f"IMU {'off (0x%02x)' % addr if addr else 'not reached'}")

    # ---- the main loop asks ----
    def dimmed_and_quiet(self):
        return bool(self._cfg.get("POWER_SAVE") and self._dimmer.dimmed and not self._busy())

    def pause_ms(self):
        return 50 if self.dimmed_and_quiet() else 20

    def tick(self):
        now = self._now()
        if time.ticks_diff(now, self._last_tick) < 1000:
            return
        self._last_tick = now
        slow = self.dimmed_and_quiet()
        if slow != self.slow and self._mp is not None:
            try:
                self._mp.freq(self._slow_hz if slow else self._fast)
                self.slow = slow
                trace(f"[POWER] CPU {(self._slow_hz if slow else self._fast) // 1000000} MHz")
            except Exception as e:
                log(f"[POWER] cannot change the CPU frequency: {e}")
                self.slow = slow
        if time.ticks_diff(now, self._last_gc) >= _GC_EVERY_MS and not self._busy():
            self._last_gc = now
            free = collect()
            if free and free < LOW_HEAP:
                log(f"[MEM] low: only {free} bytes free after a collection")

    def _repair_clock(self, wall_ns, ticks_before):
        """After a light sleep the wall clock must show: the time before + the time the TICK counter measured.

        Measured on the device: ticks_ms() runs through a light sleep (5006 ms for a 5000 ms sleep), time.time() did NOT
        (it came back 3 s EARLIER).  Everything that is scheduled by the time of day (cuckoo, routines, dates) reads the wall
        clock, so it is set right from the reliable counter.  Never raises: a clock that cannot be corrected is only logged."""
        try:
            expected = wall_ns + time.ticks_diff(self._now(), ticks_before) * 1000000
            error_ms = (time.time_ns() - expected) // 1000000
            if abs(error_ms) < 100:
                return
            seconds, rest = divmod(expected, 1000000000)
            t = time.localtime(seconds)
            if t[0] < 2024:                      # the clock was never set: nothing to keep right
                return
            self._mp.RTC().datetime((t[0], t[1], t[2], t[6], t[3], t[4], t[5], rest // 1000))
            self.clock_fixes += 1
            if self.clock_fixes <= 3 or self.clock_fixes % 100 == 0:
                log(f"[POWER] wall clock was {error_ms} ms off after a light sleep: corrected (#{self.clock_fixes})")
        except Exception as e:
            if self.clock_fixes == 0:
                self.clock_fixes = -1            # say it once
                log(f"[POWER] cannot correct the clock after a light sleep: {type(e).__name__}: {e}")

    def _arm_pins(self):
        """The wake pins (active low) as the chip's wake sources: the first through ext0, the others through ext1.
        Pin.irq(wake=...) has only ext0: a second pin failed with "no resources" and light sleep was never used.
        ext1 with WAKEUP_ALL_LOW wakes on ANY of its pins going low on an ESP32-S3 (on a classic ESP32 only when all
        are low - the watch has its own arm_wake).  Measured on the Cardputer ADV: G0 and a key wake it in ~1 s, and
        both are read as before afterwards."""
        import esp32
        Pin = self._mp.Pin
        pins = []
        for number in self._wake_pins:
            try:
                pins.append(Pin(number, Pin.IN, Pin.PULL_UP))
            except (ValueError, OSError):               # GPIO34-39 of a classic ESP32 have no pull-ups
                pins.append(Pin(number, Pin.IN))
        esp32.wake_on_ext0(pins[0], esp32.WAKEUP_ALL_LOW)
        if len(pins) > 1:
            esp32.wake_on_ext1(tuple(pins[1:]), esp32.WAKEUP_ALL_LOW)

    def _pins_digital(self):
        """After a light sleep: the wake pins as plain inputs with their pull-up again (ext0 / ext1 leave a pad on the
        RTC, where the digital pull-up does not act: a button pin floated and read as pressed)."""
        if self._arm_wake is not None:
            return                       # the board armed its own sources (the watch): its pins are pulled up on the board
        Pin = self._mp.Pin
        for number in self._wake_pins:
            try:
                Pin(number, Pin.IN, Pin.PULL_UP)
            except (ValueError, OSError):
                pass

    def maybe_sleep(self):
        """Light-sleep for a moment if allowed.  Returns True if it did."""
        if not self._dimmer.dimmed and self._sleeping_since is not None:
            n, t = self._sleeping_since
            self._sleeping_since = None
            log(f"[POWER] light sleep: {self.sleeps - n} sleeps in {time.ticks_diff(self._now(), t) // 1000} s")
        if (self._mp is None or self._sleep_broken or not self._light_sleep or self._cfg.get("POWER_SLEEP") == "off"
                or not self._dimmer.dimmed or self._busy()):
            return False
        if self._cfg.get("DIM_BRIGHTNESS") > 0:
            return False                 # the back-light's PWM stops in a light sleep: a dimmed screen would flicker
        try:
            if not self._armed and self._arm_wake is not None:
                self._arm_wake()
                self._armed = True
            if not self._armed and self._wake_pins:
                self._arm_pins()
                self._armed = True
            if self._before_sleep is not None and not self._before_sleep():
                return False
            if self._keypad is not None:
                self._keypad.acknowledge()
            wall_before, ticks_before = time.time_ns(), self._now()
            if self._sleeping_since is None:
                self._sleeping_since = (self.sleeps, self._now())
                log("[POWER] light sleep begins")
            self._mp.lightsleep(800)
            self._pins_digital()
            self.sleeps += 1
            self._repair_clock(wall_before, ticks_before)
            return True
        except Exception as e:
            self._sleep_broken = True
            log(f"[POWER] light sleep unavailable: {type(e).__name__}: {e}")
            return False
