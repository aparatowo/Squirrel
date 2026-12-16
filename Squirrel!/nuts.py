# nuts.py - the colours and the constants of the Squirrel! app
#
# Two kinds of constants live here:
#   * constants of the app (colours, limits, file names);
#   * DEFAULTS of user settings: the ones listed in appconfig_schema.py.  They create
#     /sd/Squirrel/config.txt when it is missing and are what a reset restores; the running
#     program reads the live values through appconfig.cfg, not from here.
# Hardware facts (pins, I2C addresses, key maps, the screen size) are the port's: ports/<port>/port.toml, read through
# port_config (generated from it by build_firmware.py) - and the key maps are in ports/<port>/keymap.py.
# Colours are 0xRRGGBB, as M5.Lcd takes them (a display driver of another port converts them to what its display needs).
# (They used to be looked up as Lcd.COLOR_<NAME>; M5.Lcd has no such attributes - its colours are Lcd.COLOR.<NAME> -
# so these very values were always the ones in use.)
class Colors:
    BLACK       = 0x000000
    WHITE       = 0xFFFFFF
    RED         = 0xFF0000
    GREEN       = 0x00FF00
    BLUE        = 0x0000FF
    YELLOW      = 0xFFFF00
    CYAN        = 0x00FFFF
    MAGENTA     = 0xFF00FF
    GRAY        = 0x808080
    DARKGRAY    = 0x444444
    LIGHTGRAY   = 0xD3D3D3
    ORANGE      = 0xFFA500
    LIGHTGREEN  = 0x90EE90

class Fonts:
    FONT_SMALL  = 1
    FONT_MEDIUM = 2
    FONT_LARGE  = 3

# Colours a user can pick by name (config.txt stores the name, not a number).
PALETTE = ("black", "white", "red", "green", "blue", "yellow", "cyan", "magenta",
           "gray", "darkgray", "lightgray", "orange", "lightgreen")

def named_color(name: str) -> int:
    return getattr(Colors, name.upper())

# Default colour names (user settings)
COLOR_BG      = "black"
COLOR_FG      = "orange"
COLOR_ACCENT  = "green"
COLOR_WARNING = "yellow"
COLOR_ERROR   = "red"
# The mark in the corner while typing: "aa" normally, Aa with shift, FN, and OPT / CTRL / ALT.
# "text" = the same colour as the text itself.
COLOR_KEY_NORMAL = "text"
COLOR_KEY_SHIFT  = "blue"
COLOR_KEY_FN     = "cyan"
COLOR_KEY_OPT    = "lightgreen"

# The renderer keeps this dict and updates BG/FG/ACCENT/WARNING/ERROR in place when the
# colour settings change, so every screen picks the new colours up on its next redraw.
THEME = {
    "BG":          named_color(COLOR_BG),
    "FG":          named_color(COLOR_FG),
    "HEADER_BG":   Colors.BLACK,
    "HEADER_FG":   Colors.ORANGE,
    "PANEL_BG":    Colors.DARKGRAY,
    "ACCENT":      named_color(COLOR_ACCENT),
    "SUCCESS":     Colors.GREEN,
    "WARNING":     named_color(COLOR_WARNING),
    "ERROR":       named_color(COLOR_ERROR),
    # marks of the keyboard mode shown while typing; kept in step with the COLOR_KEY_* settings by the renderer
    "KEY_NORMAL":  named_color(COLOR_FG),
    "KEY_SHIFT":   Colors.BLUE,
    "KEY_FN":      Colors.CYAN,
    "KEY_OPT":     Colors.LIGHTGREEN,
}

FONTS_THEME = {
    "CLOCK_DATE":   Fonts.FONT_SMALL,
    "CLOCK_FOOTER": Fonts.FONT_SMALL,
    "MENU_HEADER":  Fonts.FONT_SMALL,
    "MENU_ITEM":    Fonts.FONT_SMALL,
    "ALERT":        Fonts.FONT_SMALL,
}

from port_config import STORAGE_BASE_DIR as BASE_DIR      # /sd/Squirrel on the Cardputer

TODO_MAX_CHARS = 160
TODO_TITLE_MAX_LEN = 20

NOTE_TITLE_MAX_LEN = 20
NOTE_BODY_MAX_CHARS = 1000

import port_config as _port
# the text under the clock: each port has its own (port.toml [display] clock_footer); it is the device's motto, so it
# is never translated (ui_renderer draws it as it is)
CLOCK_FOOTER_TEXT = getattr(_port, "DISPLAY_CLOCK_FOOTER", "no need to go nuts")
CLOCK_DATE_OFFSET_X = 0
CLOCK_DATE_OFFSET_Y = 7
CLOCK_TIME_OFFSET_X = -5
CLOCK_TIME_OFFSET_Y = 10
# 10:00 - 19:59 moved by this (the leading '1' is only its right side; half its empty part centres it); 0 = off
CLOCK_ONE_OFFSET_X = -10 if _port.DISPLAY_HEIGHT < 200 else -16        # Cardputer digits 26 px wide, watch 40
CLOCK_FOOTER_OFFSET_X = 5
CLOCK_FOOTER_OFFSET_Y = 3

VIEW_FOOTER_OFFSET_X = 0
VIEW_FOOTER_OFFSET_Y = 115
# -----------------------------------------------------------------------------
# AUDIO — recording and playback settings
# -----------------------------------------------------------------------------
AUDIO_SAMPLE_RATE = 16000   # Hz — good balance of quality vs file size
AUDIO_BITS        = 16      # bits per sample
AUDIO_STEREO      = False   # mono (SPM1423 is mono)
AUDIO_DEFAULT_VOL = 70      # default playback volume (0-100)
AUDIO_PLAY_BOOST = "auto"    # voice notes: "off", "auto" (a quiet recording is brought up to a good level), "x2" "x4" "x8" (a fixed gain)
RECORD_MIN_MS     = 1000    # a voice note shorter than this is not saved (the file is removed)
RECORD_MAX_S       = 120     # a take stops by itself after this long (a recording nobody stopped); 0 = no limit
RECORD_SILENT_PEAK = 300     # a take whose loudest sample is below this (of 32767) is silence: not saved; 0 = keep everything

# -----------------------------------------------------------------------------
# DEFAULTS OF USER SETTINGS ADDED WITH THE CONFIG FILE (see appconfig_schema.py)
# -----------------------------------------------------------------------------
CONFIG_FILE     = BASE_DIR + "/config.txt"     # read at start-up, on Reload config and (if edited) when the screen wakes

FOCUS_GOAL_MINUTES = 360        # daily focus goal (6 h)
FOCUS_UNDO_MIN = 15             # Statistics: "-" takes this many minutes back from today's focus (a distraction)
FOCUS_DOT = True                # coloured dot in the corner of screens while the focus timer runs (never on the clock)

TIMESYNC_AT_BOOT    = True      # one Wi-Fi/NTP attempt at start-up when no clock module gave the time
RTC_CHIP            = "off"     # the Cardputers' clock module: "off" (none: no driver is loaded), "ds3231" (Grove
                                # port), "ds1302" (the ADV's EXT header) - appconfig_schema.CLOCK_MODULES
TIME_UTC_OFFSET_MIN = 60        # standard time offset from UTC (Poland: +60)
TIME_EU_DST         = True      # European summer time

AUDIO_MIC_MAGNIFICATION = 128   # microphone gain; 0 = leave the firmware default
QUICK_HOLD_MS = 500            # G0 (the quick recorder) must be held this long; 0 = a tap starts it

WIFI_SSID     = ""              # fallback network, used when UIFlow has none saved
WIFI_PASSWORD = ""

# ---- Status bars made of '#' characters (battery, focus progress) ----
BARS_CLOCK = True               # vertical bars at the sides of the clock
BARS_MENU = False               # turn the '#' lines above and below menu titles into the same bars
BARS_OFFSET_X = 0               # distance of the vertical bars from the screen edges (pixels)
BARS_OFFSET_Y = 0               # shift of the vertical bars downwards (pixels)
BARS_TOP = "hourglass"          # the clock's top bar: the hourglass's progress (the hour's while it is idle), "hour",
BARS_TOP_COLOR = "green"        #   "full" (plain) or "off"; it fills from the left in this colour
BARS_BOTTOM = "quarter"         # the clock's bottom bar: the quarter hour's progress, "full" or "off"; it fills from
BARS_BOTTOM_COLOR = "cyan"      #   the right in this colour and starts again every 15 minutes
BARS_CHARGING = True            # a lightning mark by the clock's battery bar while the battery charges
FOCUS_BAR_FROM = "bottom"       # the clock's focus bar fills from the "bottom" (rising), or from the "top" (classic)
BATTERY_BLUE_PCT = 80           # battery at or above: blue tail; below: green ...
BATTERY_GREEN_PCT = 50          # ... at or above this: green; below: yellow ...
BATTERY_YELLOW_PCT = 20         # ... at or above this: yellow; below: red
FOCUS_RED_PCT = 25              # daily focus progress below this: red
FOCUS_YELLOW_PCT = 60           # below this: yellow; then green; at 100 (goal reached): blue

# ---- Screen ----
SCREEN_DIM_CLOCK_SECONDS = 5    # idle time before the screen dims on the main screen (the clock); 0 = never
SCREEN_DIM_OTHER_SECONDS = 5    # ... and on every other screen (menus, notes, tools); 0 = never
BRIGHTNESS = 0                  # normal brightness 1-255; 0 = leave whatever the device starts with
DIM_BRIGHTNESS = 0              # brightness while dimmed, in percent of the normal one (0 = off)

# ---- Notifications ----
NOTIFY_SOUND = True
NOTIFY_VOLUME = 60              # percent

WIFI_PROFILES_FILE = BASE_DIR + "/wifi.json"    # the WiFi networks saved from Settings -> WiFi networks

# ---- Language ----
KEYBOARD_LAYOUT = "pl"          # ALT + letter types an accented one: "pl" (ALT+a = ą), "de" (ALT+a = ä), "en" (off)
LANGUAGE = "en"                 # the user interface: "en", "pl", "fr", "de" (i18n.py; Personalize -> Display -> Language)
FONT_ENABLED = False            # draw with the .vlw font (Polish letters).  Switch it on from Settings -> Experimental -> Font test
LARGE_TEXT = False              # lists, notes, the viewer and the editors in large letters (size 2: fewer rows, easier to read)
# The font is read by the firmware as a FILE, so it cannot be frozen like a module.  build_firmware.py puts it into the
# image's system file system instead (/system/common/font/, written by every flash, so it is always the font of the
# build).  The other places are only a fallback for a firmware without it (a font uploaded by hand).  The first found wins.
from port_config import STORAGE_FLASH_ROOT as _FLASH       # /flash on the Cardputer
FONT_FILES = ("/system/common/font/squirrel.vlw", _FLASH + "/fonts/squirrel.vlw", _FLASH + "/apps/Squirrel/fonts/squirrel.vlw",
              "/sd/Squirrel/fonts/squirrel.vlw")

# ---- Notes and To-Do ----
MIND_DUMP_MAX_CHARS = 200       # a quick thought: ENTER saves it
TODO_KEEP_DAYS = 7              # a To-Do marked as done is deleted this many days later

# ---- Routines, Pomodoro ----
ROUTINE_SNOOZE_MIN = 10         # no reaction to a routine for 30 s = it comes back after this many minutes
ROUTINE_MAX_SNOOZES = 6         # ... at most this many times (OPT or DEL ends it earlier)
WATCHDOG_S = 60                 # the main loop must come round within this, or the device restarts (0: no watchdog);
                                # a frozen device restarts instead of staying frozen (squirrel_app.run)
BLE_AUTO_SYNC_MIN = 0           # Bluetooth sync by itself every N minutes, on the clock (0: only on demand); ble/auto.py
BLE_REQUIRE_PAIRING = True      # Bluetooth sync: only a head paired with a code (ble/auth.py) is served (False: test tools)
BLE_LINK_PAIRING = False        # pairing / encryption of the Bluetooth link itself: off until it is tested again (the
                                # resets it was blamed for had another cause - docs/implementation/en/backlog.md, A)
POMODORO_WORK_MIN = 25
POMODORO_BREAK_MIN = 5
POMODORO_LONG_BREAK_MIN = 15    # after the last work block of a round
POMODORO_CYCLES = 4             # work blocks in one round
HOURGLASS_MIN = 15              # the hourglass (Focus tools): the minutes it is set to; its screen changes them
TRAINING_FILE = BASE_DIR + "/training.json"
APP_VERSION = "3.0.1"            # the release: told to the other devices over Bluetooth (INFO "app", 16 bytes at most)
ROUTINES_FILE = BASE_DIR + "/routines.json"
DEFAULT_ROUTINES = ((12, 0, "CHECK TO-DO"), (20, 0, "FILL SUCCESS JOURNAL"))   # (hour, minute, text): every day, made on the first start of
                                # a device that edits (a Cardputer) when it has no routines.json yet; a watch gets the Cardputer's
MAX_BLOCK_SECONDS = 90 * 60     # the longest block of a training

# ---- Cuckoo clock, metronome ----
CUCKOO_ENABLED = False
CUCKOO_QUARTERS = True          # a quiet tick every 15 minutes (the cuckoo itself is on the hour)
CUCKOO_QUARTER_VOLUME = 20      # percent
METRO_INTERVAL_S = 5            # 0.125, 0.25, 0.5 (1/8, 1/4, 1/2 s), 1, 2, 5, 30, 60 or 120 seconds
METRO_VOLUME = 50               # percent
METRO_SOUND = "tone"            # "tone" (a short beep) or "click" (a dry click, sound.py)

# ---- Buzzer: which features may sound it, and how (Settings -> Personalize -> Buzzer) ----
# A mode is one of buzzer.MODE_NAMES (click, short, double, triple, long, alarm, sos) or "auto" = the feature's own choice:
#   Pomodoro / Training: double for a light block, triple for a hard one, long for a break;
#   metronome: short on every 4th beat, click on the others;  cuckoo: double on the hour, click for the quarters;
#   hourglass: alarm.
BUZZER_NOTIFY         = False   # notifications: routines, the end of Pomodoro / Training
BUZZER_NOTIFY_MODE    = "double"
BUZZER_INTERVALS      = False   # the start of every Pomodoro / Training block
BUZZER_INTERVALS_MODE = "auto"
BUZZER_METRONOME      = False   # every metronome beat
BUZZER_METRONOME_MODE = "auto"
BUZZER_CUCKOO         = False   # the cuckoo on the hour and the quarter ticks
BUZZER_CUCKOO_MODE    = "auto"
BUZZER_HOURGLASS      = True    # the hourglass ran out - on: asked for together with it (the watch's only signal)
BUZZER_HOURGLASS_MODE = "auto"
BUZZER_BATTERY        = True    # the low-battery warnings - on, as they are (the watch's only signal besides the screen)
BUZZER_BATTERY_MODE   = "auto"

# ---- LED: which features may light it, how, and in what colour (Settings -> Personalize -> LED) ----
# A mode is "off" or one of led.MODE_NAMES: flash, double, triple, long, pulse, alarm, sos
LED_BRIGHTNESS      = 30        # percent of the LED's full brightness (it is very bright)
LED_NOTIFY          = "off"     # notifications: routines, the end of Pomodoro / Training
LED_NOTIFY_COLOR    = "green"
LED_INTERVALS       = "off"     # the start of every Pomodoro / Training block
LED_INTERVALS_COLOR = "orange"
LED_METRONOME       = "off"     # every metronome beat
LED_METRONOME_COLOR = "blue"
LED_CUCKOO          = "off"     # the cuckoo on the hour and the quarter ticks
LED_CUCKOO_COLOR    = "yellow"
LED_HOURGLASS       = "alarm"   # the hourglass ran out
LED_HOURGLASS_COLOR = "red"
LED_BREATHING       = False     # Breathing: green growing brighter while you breathe in, blue fading while you breathe out
LED_BATTERY         = "double"  # the low-battery warnings (battery_alerts.py)
LED_BATTERY_COLOR   = "red"

# ---- Silent mode (Settings -> Silent mode): quiet hours, separately for the speaker, the buzzer and the LED ----
# Times are minutes after midnight (config.txt shows them as HH:MM).  From = To (e.g. 00:00 - 00:00) = no silent hours.
# Days: bit 0 = Monday ... bit 6 = Sunday (config.txt: MTWTFSS, '.' = a day without silence).  A night that crosses
# midnight belongs to the day it starts on: Friday 22:00 - 06:00 also silences Saturday until 06:00.
QUIET_SOUND_FROM  = 22 * 60     # 22:00
QUIET_SOUND_TO    = 6 * 60      # 06:00
QUIET_SOUND_DAYS  = 0b1111111   # every day
QUIET_BUZZER_FROM = 22 * 60
QUIET_BUZZER_TO   = 6 * 60
QUIET_BUZZER_DAYS = 0b1111111
QUIET_LED_FROM    = 22 * 60     # the LED: notifications and the charging light (Breathing, started by hand, still lights)
QUIET_LED_TO      = 6 * 60
QUIET_LED_DAYS    = 0b1111111

# ---- Power ----
BATTERY_WARN = True             # warnings at 15 %, 10 %, 5 % and right before the end (battery_alerts.py)
BATTERY_WARN_SOUND = True       # ... with a sound
BATTERY_CRITICAL_PCT = 2        # "right before the end": at this level ...
BATTERY_CRITICAL_MV = 3400      # ... or this voltage, whichever comes first
CHARGE_GUESS = False            # Experimental: charging guessed from the voltage where the device cannot tell (hw/battery.py)
BATTERY_LOG = True              # energy log: a line every 10 minutes in /sd/Squirrel/battery.csv - data for developing the power
                                # features; it stays on the card, nothing is sent anywhere
POWER_SAVE = True               # slower CPU and a longer pause between loop passes while the screen is dimmed
POWER_SLEEP = "off"             # "off"; "light" = light sleep while the screen is dimmed (experimental: the USB console
                                # drops); "deep" (only a device with a clock alarm, the watch) = after POWER_DEEP_SLEEP_MIN
                                # dimmed minutes it really sleeps; the button or the next alarm (routine, cuckoo) wakes it
POWER_DEEP_SLEEP_MIN = 10       # minutes with the screen dimmed (and nothing running) before a deep sleep
POWER_UNLOAD_SCREENS = True     # a rarely used screen is removed from memory when you leave it (more free heap, slower to open again)
