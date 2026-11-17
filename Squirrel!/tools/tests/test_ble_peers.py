# tools/tests/test_ble_peers.py - two Cardputers that BOTH edit: the head (ble/central.py) and a node with the "peer" capability (ble/peripheral.py) over the
# linked fake radios.  To-Dos, notes and Mind dump thoughts are synced both ways, the later edit wins, deletions travel (tombstones).  Times are driven by a fake
# wire clock, so "later" is exact.
import os
import sys
import tempfile
sys.path.insert(0, ".")
import time
if not hasattr(time, "ticks_ms"):
    time.ticks_ms = lambda: int(time.monotonic() * 1000)
    time.ticks_add = lambda a, b: a + b
    time.ticks_diff = lambda a, b: a - b
import importlib.util
_spec = importlib.util.spec_from_file_location("bluetooth", "tools/sim/fakes/bluetooth.py")
fake = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fake)
sys.modules["bluetooth"] = fake

import nuts
import records_meta
import timeutil
import ble.node_data as node_data_mod
from ble import protocol as P
from ble.auth import AuthStore
from ble.central import BleHead
from ble.node_data import NodeData
from ble.peers import Peers
from ble.peripheral import BleNode
from scheduler import RoutineStore, EventLog, DayCounter
from storage_manager import StorageManager
from todo_editor import TodoEditor

_failed = []
NOW = [1_790_000_000]                                   # the fake wire clock: every edit gets the time NOW[0] (tests move it on)
for mod in (records_meta, timeutil, node_data_mod):
    mod.wire_now = lambda: NOW[0]


def check(name, cond):
    if not cond:
        _failed.append(name)
        print("FAIL", name)


class Cfg:
    def __init__(self):
        self.v = {"TIME_UTC_OFFSET_MIN": 60}

    def keys(self):
        return list(self.v)

    def get(self, k):
        return self.v[k]

    def text_of(self, k):
        return str(self.v[k])

    def parse(self, k, text):
        return int(text)

    def set(self, k, v, save=True):
        self.v[k] = v

    def save(self):
        pass


class Rtc:
    last_sync_source = "wifi"

    def set_manual(self, dt):
        pass


def side():
    base = tempfile.mkdtemp()
    st = StorageManager(base)
    todos_done = DayCounter(base + "/focus/todos.txt")
    ed = TodoEditor(st, todos_done)
    routines = RoutineStore(base + "/routines.json")
    events = EventLog(base + "/focus/events.txt")
    peers = Peers(base + "/ble.json", base + "/focus/peers")
    data = NodeData(Cfg(), Rtc(), st, ed, routines, events=events, todos_done=todos_done, kind="cardputer", name="Cardputer",
                    caps=("routines", "todo", "notes", "mind", "stats", "hub", "peer"), slot=peers.slot, has_rtc=False, peers=peers)
    data.auth = AuthStore(base + "/ble_auth.json")
    return base, st, ed, peers, data


nuts.TRAINING_FILE = tempfile.mkdtemp() + "/training.json"
a_base, a_st, a_ed, a_peers, a_data = side()              # A: the head
b_base, b_st, b_ed, b_peers, b_data = side()              # B: the second Cardputer, a node
head_radio, node_radio = fake._BLE(), fake._BLE()
fake.link(head_radio, node_radio)
clock = [0]
log = []
node = BleNode(b_data, ble=node_radio, name="Squirrel! Cardputer", log=log.append, now_ms=lambda: clock[0])
head = BleHead(a_data, a_peers, ble=head_radio, log=log.append, now_ms=lambda: clock[0])
typed = []


def run(limit=6000):
    for _ in range(limit):
        node.tick()
        head.tick()
        if head.need_code and node.passkey and not typed:
            typed.append(node.passkey)
            head.enter_code(node.passkey)
        clock[0] += 5
        if not head.busy:
            return True
    return False


def sync():
    clock[0] += 1000
    NOW[0] += 5                                         # (the sync itself takes a little time)
    node.start(120)
    head.sync()
    ok = run()
    return ok


def texts(st, folder):
    out = {}
    for stem in st.stems(folder):
        with open("%s/%s/%s.txt" % (st.base_dir, folder, stem)) as f:
            out[stem] = f.read()
    return out


def edit(st, folder, title, text, at):
    NOW[0] = at
    st.save_item(folder, title, text)


# ---- before the first sync: each has its own things
edit(a_st, "todo", "Zakupy", "Zakupy\n> mleko\n> chleb", 1_790_000_100)
edit(a_st, "notes", "Plan", "Plan\nna jutro", 1_790_000_100)
edit(a_st, "mind", "Mysl A", "Mysl A", 1_790_000_100)
edit(b_st, "todo", "Moje B", "Moje B\ndo zrobienia", 1_790_000_110)
edit(b_st, "notes", "Notatka B", "Notatka B\ntresc", 1_790_000_110)
edit(b_st, "mind", "Mysl B", "Mysl B", 1_790_000_110)

node.start(120)
head.scan(1)
check("scan ends", run())
addr, addr_type, name = head.found[0]
entry = a_peers.add(addr, addr_type, name)
check("the node is slot 1", entry["slot"] == 1)
check("the node reports it is a peer", "peer" in b_data.info()["caps"] and "mind" in b_data.info()["caps"])
check("first sync ends", sync())
print("   ", head.status, "|", head.results)
check("synced", head.status == "Synced 1 of 1")
check("A got B's To-Do, note and thought", "moje_b" in texts(a_st, "todo") and "notatka_b" in texts(a_st, "notes") and "mysl_b" in texts(a_st, "mind"))
check("B got A's To-Do, note and thought", "zakupy" in texts(b_st, "todo") and "plan" in texts(b_st, "notes") and "mysl_a" in texts(b_st, "mind"))
check("the same records on both", {k: texts(a_st, f) == texts(b_st, f) for f in ("todo", "notes", "mind") for k in [f]} == {"todo": True, "notes": True, "mind": True})
ids_a = {r["t"].split("\n")[0]: r["id"] for r in a_data.records(P.SET_TODO) if not r.get("del")}
ids_b = {r["t"].split("\n")[0]: r["id"] for r in b_data.records(P.SET_TODO) if not r.get("del")}
check("the same ids on both sides", ids_a == ids_b)
check("B's own record is in slot 1, A's in slot 0", ids_a["Moje B"] >> 13 == 1 and ids_a["Zakupy"] >> 13 == 0)
check("nothing more to do", (sync(), list(head.results.values()))[1] == ["up to date"])

# ---- the later edit wins, whichever side made it
edit(a_st, "notes", "Plan", "Plan\nna jutro - zmiana A", 1_790_001_000)               # edited on A first ...
edit(b_st, "notes", "Plan", "Plan\nna jutro - zmiana B", 1_790_001_100)               # ... then on B: B wins
edit(b_st, "notes", "Notatka B", "Notatka B\nB, wczesniej", 1_790_001_000)
edit(a_st, "notes", "Notatka B", "Notatka B\nA, pozniej", 1_790_001_200)             # here A is later
check("second sync ends", sync())
check("the later edit of B won on both", texts(a_st, "notes")["plan"] == texts(b_st, "notes")["plan"] == "Plan\nna jutro - zmiana B")
check("the later edit of A won on both", texts(a_st, "notes")["notatka_b"] == texts(b_st, "notes")["notatka_b"] == "Notatka B\nA, pozniej")
check("a thought edited on B reaches A", (edit(b_st, "mind", "Mysl B", "Mysl B\ndopisek", 1_790_001_300), sync(), texts(a_st, "mind")["mysl_b"])[2] == "Mysl B\ndopisek")

# ---- created on both between syncs
edit(a_st, "todo", "Nowe A", "Nowe A\n> jedno\n> drugie", 1_790_002_000)
edit(b_st, "todo", "Nowe B", "Nowe B", 1_790_002_010)
edit(b_st, "mind", "Mysl C", "Mysl C", 1_790_002_020)
check("third sync ends", sync())
check("both new To-Dos on both", {"nowe_a", "nowe_b"} <= set(texts(a_st, "todo")) and {"nowe_a", "nowe_b"} <= set(texts(b_st, "todo")))
check("the new thought on A", "mysl_c" in texts(a_st, "mind"))
ids = [r["id"] for r in a_data.records(P.SET_TODO) if not r.get("del")]
check("no id twice", len(ids) == len(set(ids)))

# ---- checklist ticks on both sides (different items) merge
NOW[0] = 1_790_003_000
ia = a_st.stems("todo").index("zakupy")
a_ed.toggle_item(ia, "mleko", "2026-11-17")
NOW[0] = 1_790_003_050
ib = b_st.stems("todo").index("zakupy")
b_ed.toggle_item(ib, "chleb", "2026-11-17")
check("fourth sync ends", sync())
check("both ticks on A", a_ed.checklist_state(a_st.stems("todo").index("zakupy")) == [("mleko", True), ("chleb", True)])
check("both ticks on B", b_ed.checklist_state(b_st.stems("todo").index("zakupy")) == [("mleko", True), ("chleb", True)])

# ---- deletions travel; a later edit beats an older deletion, a later deletion beats an older edit
NOW[0] = 1_790_004_000
a_st.delete_path(a_base + "/todo/nowe_b.txt")                      # A deletes ...
check("a tombstone is kept for it", len(a_data.storage.meta("todo").tombs()) == 1)
edit(b_st, "todo", "Nowe B", "Nowe B\nzmienione pozniej", 1_790_004_500)         # ... B edited it LATER: it lives
NOW[0] = 1_790_004_000
a_st.delete_path(a_base + "/mind/mysl_c.txt")                      # a thought: deleted on A at 4000 ...
edit(b_st, "mind", "Mysl C", "Mysl C\nstarsza edycja", 1_790_003_900)                # ... B's edit is OLDER: the deletion wins
NOW[0] = 1_790_005_000
b_st.delete_path(b_base + "/notes/notatka_b.txt")                  # B deletes a note, A did not touch it: deleted on A too
check("fifth sync ends", sync())
check("the later edit beat the older deletion", "nowe_b" in texts(a_st, "todo") and texts(a_st, "todo")["nowe_b"] == "Nowe B\nzmienione pozniej")
check("... and B kept it", texts(b_st, "todo")["nowe_b"] == "Nowe B\nzmienione pozniej")
check("the later deletion beat the older edit", "mysl_c" not in texts(a_st, "mind") and "mysl_c" not in texts(b_st, "mind"))
check("a note deleted on B is gone on A", "notatka_b" not in texts(a_st, "notes") and "notatka_b" not in texts(b_st, "notes"))
check("everything equal again", all(texts(a_st, f) == texts(b_st, f) for f in ("todo", "notes", "mind")))
check("nothing more to do after the deletions", (sync(), list(head.results.values()))[1] == ["up to date"])

# ---- an id of a deleted record is not given out again; the tombstone survives a restart
before = {r["id"] for r in a_data.records(P.SET_NOTES) if r.get("del")}
check("the tombstone of the note is remembered on A", len(before) == 1)
tomb_id = next(iter(before))
edit(a_st, "notes", "Po usunieciu", "Po usunieciu", 1_790_006_000)
new_ids = {r["id"] for r in a_data.records(P.SET_NOTES) if not r.get("del")}
check("a new note does not reuse a deleted record's id", tomb_id not in new_ids)
again = StorageManager(a_base)
check("tombstones survive a restart", len(again.meta("notes").tombs()) == 1)
check("they are forgotten after 90 days", (NOW.__setitem__(0, 1_790_006_000 + 91 * 86400), len(StorageManager(a_base).meta("notes").tombs()))[1] == 0)
NOW[0] = 1_790_006_100

# ---- a watch-like node (no "peer"): the old rule stays - the head is the only author
w_base, w_st, w_ed, w_peers, w_data = side()
w_data._info["caps"] = ["routines", "todo", "stats"]
w_data._info["kind"] = "twatch"
wh_radio, wn_radio = fake._BLE(), fake._BLE()
fake.link(wh_radio, wn_radio)
wnode = BleNode(w_data, ble=wn_radio, name="Squirrel! T-Watch", log=log.append, now_ms=lambda: clock[0])
whead = BleHead(a_data, a_peers, ble=wh_radio, log=log.append, now_ms=lambda: clock[0])
w_st.save_item("todo", "Z zegarka", "Z zegarka")
typed.clear()
wnode.start(120)
whead.scan(1)
for _ in range(3000):
    wnode.tick()
    whead.tick()
    clock[0] += 5
    if not whead.busy:
        break
wa, wt, wn = whead.found[0]
a_peers.add(wa, wt, wn)
whead.sync()
for _ in range(8000):
    wnode.tick()
    whead.tick()
    if whead.need_code and wnode.passkey and not typed:
        typed.append(wnode.passkey)
        whead.enter_code(wnode.passkey)
    clock[0] += 5
    if not whead.busy:
        break
print("   ", whead.status, "|", whead.results)
check("the watch got the head's To-Dos", "zakupy" in texts(w_st, "todo"))
check("the head did not take the watch's own To-Do", "z_zegarka" not in texts(a_st, "todo"))
check("no tombstone was sent to the watch", all(not r.get("del") for r in w_data.records(P.SET_TODO)))

print("FAILED: %s" % ", ".join(_failed) if _failed else "OK")
sys.exit(1 if _failed else 0)
