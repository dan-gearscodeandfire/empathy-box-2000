# Empathy Box 2000

**Read this before you build the part that shocks people.**

DO NOT ATTEMPT THIS UNLESS YOU HAVE SERIOUS FAMILIARITY WITH THE ELECTRICAL PRINCIPLES INVOLVED AS THEY RELATE TO NEUROMUSCULAR EXCITATION AND TISSUE DAMAGE. NEVER PLACE THE LEADS ON ANYTHING OTHER THAN AN EXTREMITY. REPEATED EXCITATION CAN RESULT IN NEUROPATHY, MUSCLE DAMAGE, AND BURNS. THIS DEVICE HAS NO VALID OR TESTED MEDICAL APPLICATION.

- Both pads go on the **same** arm or the **same** leg. One pad on each arm puts your heart in the middle of the circuit.
- Nobody wears one who has a pacemaker or any other implanted electronics, a heart condition, or epilepsy, or who is pregnant.
- Nobody wears one while it's plugged into USB. Batteries only.
- No pads on broken skin.
- Adults only, and only people who said yes. Anybody can take the pads off whenever they want.

## What this is

I made a D&D damage box for a Dungeon Master. You dial in the roll, you hit ROLL, and the players who got hit feel it, scaled to how bad the hit was. There's one box and four player units, and they talk over ESP-NOW (no router).

How to build it, with pictures, wiring and the parts list: https://gearscodeandfire.com/builds/empathy-box-2000/

I'm not an electrical engineer. Claude designed the boards and wrote the KiCad files, and JLCPCB built them. I tested it on myself first.

## Two things to know first

- **Nothing in hardware limits how long a pulse lasts.** Only the firmware does. If you make one, put a hardware timer on it.
- **The player units don't check who is talking to them.** Any ESP32 in range on the same channel can send them commands, including the one that fires. Switch them off when nobody is playing, and take the pads off first.

## What's in here

| Folder | What it is |
|---|---|
| `order/` | Player board, ready to order: gerbers, parts list, placement file, schematic |
| `order_master/` | Controller board, same thing |
| `pcb/`, `pcb_master/` | The KiCad projects for both, and the scripts that made them |
| `firmware/helper/` | Runs on each player unit |
| `firmware/master/` | Runs on the DM box |
| `firmware/diag_master/` | Test firmware for the DM box. Run it first |
| `enclosure/` | STL files for the box, and the scripts that made them |
| `gui/`, `tools/` | Bench console and test scripts |
| `bench_checks/` | Where to put the meter probes on a new player board |
| `bench_logs/` | How I worked out what a hit point feels like, and a long hunt for a chip that wouldn't answer |
| `wiring_layout/` | Layouts for the controller I soldered by hand |

## Ordering boards

Upload the zip from `order/` or `order_master/` to JLCPCB with the BOM and CPL files next to it. The build page has the settings. Look at the placement picture they send you before you say yes.

The battery holders (BT1 and BT2) go on the bottom of the player board and you solder those yourself.

## Firmware

Install [PlatformIO](https://platformio.org/), then from this folder:

```
pio run -d firmware/helper -t upload --upload-port COM6
pio run -d firmware/master -t upload --upload-port COM5
```

Use your own ports. Each player unit prints its MAC address when it boots. Put all four in `firmware/master/src/players.cpp` before you flash the box. They're zeros in here, and the box won't send anything to a slot that's all zeros.

## Which box files to print

`dmbox_walls_v1.stl`, `dmbox_top_v5.stl`, `dmbox_bottom_v1.stl` and `dmbox_trim_cage_fused_v7.stl`. Print `dmbox_top_fit_coupon_v4.stl` first to check that your buttons fit. The other ones are older tries.

## License

MIT, see `LICENSE`. Use it, change it, keep my name on it. There's no warranty.

The fonts in `gui/static/fonts` (Literata and Marcellus SC) are under the SIL Open Font License. The part footprints in the `pcb/lib` and `pcb_master/lib` folders came from the LCSC / EasyEDA library. Those belong to their owners.
