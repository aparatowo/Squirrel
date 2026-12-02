# store.py - the user's own presets on the SD card (the part of the app that touches files, kept apart so the PC tests can run it on a
# temporary folder).  One JSON file per preset, only the differences from the defaults (soundmix_gen.userpresets); a preset belongs to a tool by
# the start of its name: snd-1, lofi-3 ...  Lo-fi presets keep the seed, so the very same music plays again.

import os

from soundmix_gen import userpresets as U

FOLDER = "/sd/soundmix/presets"


def ensure(folder):
    """The folder and the ones above it (/sd/soundmix may not exist yet).  Never touches anything that is there."""
    cur = ""
    for part in folder.strip("/").split("/"):
        cur += "/" + part
        try:
            os.mkdir(cur)
        except OSError:
            pass


def load_all(folder, ui):
    """[(name, stored settings)] of this tool's user presets, in name order."""
    out = []
    prefix = ui.TAG.lower() + "-"
    for r in U.listing(folder):
        if r["slug"].startswith(prefix):
            try:
                _name, _title, values = U.load(folder, r["slug"])
            except (KeyError, ValueError, OSError):
                continue
            out.append((r["name"], values))
    return out


def save(folder, ui, seed=None):
    """Store the current settings under the next free name; the tool's preset list is refreshed and the new one selected.  Returns the name."""
    ensure(folder)
    name = ui.next_name()
    params = dict(ui.p)
    if seed is not None and ui.TAG == "LOFI":
        params["seed"] = seed
    U.save(folder, name, params)
    ui.set_user_presets(load_all(folder, ui), select=name)
    return name


def delete(folder, ui):
    """Delete the current preset if it is one of the user's.  Returns its name, or None."""
    name = ui.preset
    if not ui.is_user(name):
        return None
    U.delete(folder, U.slugify(name))
    ui.set_user_presets(load_all(folder, ui))
    return name
