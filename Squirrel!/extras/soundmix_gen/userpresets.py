# userpresets.py - the user's own presets: one small JSON file per preset in a folder
#
#   {"name": "Rainy window", "title": "what it is", "params": {only what differs from the defaults}}
#
# Only the differences are stored, so a preset keeps working (with the new defaults) when settings are added later.
# Plain os/json: the same module will read /sd/soundmix/presets on the device.

import json
import os

from . import params as P

_OK = "abcdefghijklmnopqrstuvwxyz0123456789-_"


def slugify(name):
    """A safe file name stem from a display name ('Rainy window!' -> 'rainy-window')."""
    out = []
    for ch in name.strip().lower():
        out.append(ch if ch in _OK else "-")
    s = "".join(out).strip("-")
    while "--" in s:
        s = s.replace("--", "-")
    return s[:40]


def _path(folder, slug):
    return folder + "/" + slug + ".json"


def diff(params):
    """Only the settings that differ from the defaults (the volume is the listener's, not the preset's)."""
    d = P.defaults()
    full = P.validate(params)
    return {k: v for k, v in full.items() if k != "volume" and v != d[k]}


def save(folder, name, params, title=""):
    """Write a preset; the same name overwrites.  Returns its slug."""
    slug = slugify(name)
    if not slug:
        raise ValueError("the name needs letters or digits")
    if slug in P.PRESETS_SLUGS:
        raise ValueError("%r is the name of a built-in preset" % name)
    try:
        os.mkdir(folder)
    except OSError:
        pass                                            # exists already
    tmp = _path(folder, slug) + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"name": name.strip()[:40], "title": title[:120], "params": diff(params)}, f)
    if slug + ".json" in os.listdir(folder):
        os.remove(_path(folder, slug))                  # os.replace is not on every MicroPython port
    os.rename(tmp, _path(folder, slug))
    return slug


def listing(folder):
    """[{slug, name, title}] sorted by name; unreadable files are skipped."""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for fn in names:
        if not fn.endswith(".json"):
            continue
        try:
            with open(folder + "/" + fn) as f:
                d = json.load(f)
            out.append({"slug": fn[:-5], "name": str(d["name"]), "title": str(d.get("title", ""))})
        except (OSError, ValueError, KeyError):
            continue
    out.sort(key=lambda r: r["name"].lower())
    return out


def load(folder, slug):
    """(name, title, the stored differences as a validated partial dict).  KeyError when there is no such preset."""
    slug = slugify(slug)
    try:
        with open(_path(folder, slug)) as f:
            d = json.load(f)
    except OSError:
        raise KeyError(slug)
    clean = {}
    for k, v in d.get("params", {}).items():
        try:
            clean[k] = P.clean(k, v)
        except (KeyError, ValueError, TypeError):
            pass
    return d["name"], d.get("title", ""), clean


def delete(folder, slug):
    try:
        os.remove(_path(folder, slugify(slug)))
        return True
    except OSError:
        return False
