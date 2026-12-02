# Sound & games

The programs of the Cardputer ADV's **Sound & games** menu: **Ambient** (lo-fi music made on the device), **Nature** (wind, sea, rain, a
stream, a fire, birds, crickets, thunder - live, in 20 scenes or a surprise mix) and the **Tilt games**. They are frozen into the firmware
beside Squirrel! and take over the screen, the keyboard and the speaker until ESC.

| | |
|---|---|
| `soundmix_gen/` | the sound generators, in integers (viper kernels for the inner loops): `lofi_int`, `nature_int`, `noise_int`, `dsp_int` ... |
| `soundmix_app/` | the programs: `sounds_app` (Ambient / Nature / Loops), `pump` (keeps the speaker fed), `tilt` and the games, the screens' logic |
| `squirrel_ext.py` | what Squirrel!'s `menu_tree.py` looks for: the menu's title and its entries; each program runs through `SquirrelApp.run_external` |

**Where it comes from.** This is the device part of soundmix ([notices](../../THIRD_PARTY_NOTICES.md))
(same author, MIT), taken over at soundmix commit `3512824` (2026-12-02). From then on it is Squirrel!'s own code and is changed here;
soundmix goes on as a separate project (with the PC generator, the web page and the loop maker, none of which is here). The package names
stay `soundmix_gen` / `soundmix_app`, so the code and its imports are unchanged.

**Building.** `ports/cardputer_adv/port.toml` lists these folders under `[build]`, together with its partition table (`partitions.csv`: the app
partition 5.06 -> 5.63 MB, taken from `/system`; `/flash` keeps its place, so a flash keeps the settings and the Bluetooth keys). So
`python3 build_firmware.py` builds Squirrel! with Sound & games; `--no-port-extras` builds Squirrel! alone. After staging, the build checks that
every module here finds what it imports (`tools/check_image_imports.py`). Other ports do not get them.

**Tests.** `tools/tests/test_sound_pump.py` (the pump's timing over 150 s). The generators' own tests stay with soundmix.

The screens of these programs are in English only for now (they do not go through `i18n._`).
