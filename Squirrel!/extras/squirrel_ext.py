# squirrel_ext.py - what soundmix adds to Squirrel! when both are frozen into one firmware: a menu "Sound & games" (Squirrel!'s menu_tree.py finds this module by its name)
#
#   TITLE    the label of the menu entry in Squirrel!'s main menu
#   ENTRIES  [(label, function)]: the programs; each takes over the screen, the keyboard and the speaker until it returns (SquirrelApp.run_external), ESC returns
#
# Squirrel! goes on running after them with the heap they leave, so each program lets go of its modules when it ends (_free): the music's tables, the nature synth and the
# screens would otherwise stay in memory (measured: 100 KB free before a program, 73 KB after it).

import gc
import sys

TITLE = "Sound & games"


def _free():
    for name in [m for m in sys.modules if m.startswith(("soundmix_app", "soundmix_gen"))]:
        del sys.modules[name]
    gc.collect()


def ambient():
    try:
        import soundmix_app.sounds_app as app
        app.run()
    finally:
        _free()


def nature():
    try:
        import soundmix_app.sounds_app as app
        app.run(tool=1)
    finally:
        _free()


def games():
    try:
        import soundmix_app.tilt as app
        app.run()
    finally:
        _free()


ENTRIES = (("Ambient", ambient), ("Nature", nature), ("Tilt games", games))
