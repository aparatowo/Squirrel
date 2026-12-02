# scores.py - the high scores of the games: the best 10 of each game, kept on the SD card (/sd/soundmix/scores.json) - name, score, date.
#
# A new record (the first place) asks the player to sign with a name of up to NAME_MAX characters (tilt.py); a score that only enters the table is
# written with the name used last.  Pure logic and one JSON file, no hardware: the PC tests run it on a temporary folder.

import json
import os

FILE = "/sd/soundmix/scores.json"
KEEP = 10                                           # entries kept per game
NAME_MAX = 20
KINDS = ("tilt", "goal", "fighter", "fighter3d", "fighter3d_t", "fighter_360")       # (the 3D fighter in tunnel mode has a table of its own)


def clean_name(text):
    """A signature: printable ASCII only, no leading / trailing spaces, at most NAME_MAX characters."""
    out = "".join(c for c in str(text) if " " <= c <= "~")
    return out.strip()[:NAME_MAX]


class Scores:
    def __init__(self, path=FILE):
        self.path = path
        self.table = {k: [] for k in KINDS}         # kind -> [[score, name, date]] best first
        self.last_name = ""
        self.load()

    def load(self):
        """Read the file; a missing or damaged one is simply an empty table."""
        try:
            with open(self.path) as f:
                d = json.load(f)
            for k in KINDS:
                rows = []
                for r in d.get("table", {}).get(k, []):
                    rows.append([int(r[0]), clean_name(r[1]), str(r[2])[:10]])
                rows.sort(key=lambda r: -r[0])
                self.table[k] = rows[:KEEP]
            self.last_name = clean_name(d.get("last_name", ""))
        except (OSError, ValueError, TypeError, AttributeError, IndexError):
            pass

    def save(self):
        folder = self.path.rsplit("/", 1)[0]
        cur = ""
        for part in folder.strip("/").split("/"):
            cur += "/" + part
            try:
                os.mkdir(cur)
            except OSError:
                pass
        with open(self.path, "w") as f:
            json.dump({"table": self.table, "last_name": self.last_name}, f)

    def best(self, kind):
        rows = self.table[kind]
        return rows[0][0] if rows else 0

    def rank(self, kind, score):
        """The place (1 = a new record) the score would take, or None if it would not enter the table.  A tie goes below the older entry."""
        if score <= 0:
            return None
        rows = self.table[kind]
        place = 1
        for r in rows:
            if r[0] >= score:
                place += 1
        return place if place <= KEEP else None

    def add(self, kind, score, name, date=""):
        """Put a score in (with a signature, or the last one when `name` is None); returns its place, or None.  Saved at once."""
        place = self.rank(kind, score)
        if place is None:
            return None
        name = self.last_name if name is None else clean_name(name)
        if name:
            self.last_name = name
        self.table[kind].insert(place - 1, [score, name, date])
        del self.table[kind][KEEP:]
        self.save()
        return place

    def rows(self, kind):
        return [tuple(r) for r in self.table[kind]]
