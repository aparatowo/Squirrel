#!/usr/bin/env python3
"""Does every module of Sound & games in the firmware stage find the modules it imports?  (A module the image lacks is an ImportError on the device that a
running Squirrel! swallows into its log: [EXT] error ...)  build_firmware.py runs it after staging a port with extras (ports/<port>/port.toml [build]).

    python3 tools/check_image_imports.py [stage folder]        # default: .build/stage

Every module is imported on the PC; only the viper modules (they need `micropython`) and device-only calls may fail.
"""
import importlib
import os
import shutil
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
stage = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, ".build", "stage")
if not os.path.isdir(os.path.join(stage, "soundmix_gen")):
    sys.exit("no soundmix_gen in %s: stage the Cardputer ADV first (build_firmware.py --stage-only)" % stage)
tmp = tempfile.mkdtemp()
shutil.copytree(stage, os.path.join(tmp, "stage"))
root = os.path.join(tmp, "stage")
# soundmix's own code (its build_image.sh stages it instead of extras/) imports two PC-only modules on CPython: empty stand-ins for them
for name, text in (("engine.py", "Engine = None\nDEFAULT_RATE = 22050\n"), ("params_nature.py", "LAYERS = ()\nROWS = ()\nPRESETS = {}\n")):
    path = os.path.join(root, "soundmix_gen", name)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(text)
sys.path.insert(0, root)
bad = []
count = 0
for pkg in ("soundmix_gen", "soundmix_app"):
    for f in sorted(os.listdir(os.path.join(root, pkg))):
        if f.endswith(".py") and f not in ("__init__.py", "engine.py", "params_nature.py"):
            m = pkg + "." + f[:-3]
            count += 1
            try:
                importlib.import_module(m)
            except ImportError as e:
                if "micropython" not in str(e):
                    bad.append((m, str(e)))
            except Exception:
                pass                                # device-only things (M5, time.ticks_ms ...) fail differently: only missing modules matter here
shutil.rmtree(tmp, ignore_errors=True)
print("%d modules checked, %d with a missing import" % (count, len(bad)))
for m, e in bad:
    print("  %s: %s" % (m, e))
sys.exit(1 if bad else 0)
