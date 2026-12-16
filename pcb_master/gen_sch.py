"""Generate dmbox_master.kicad_sch (and lib/master.kicad_sym) from design.py.

Style as ../pcb/gen_sch.py: every pin gets a short stub and a net label (no drawn wires between parts),
parts grouped in titled blocks. The symbols are generated here (box with named pins, all passive), so
each pin carries its real name. Written in the KiCad 6 file format, then `kicad-cli sch upgrade`.
Run with any Python 3.
"""
import uuid
from pathlib import Path

import design as D

HERE = Path(__file__).parent
G = 2.54


def U():
    return str(uuid.uuid4())


def eff(hide=False):
    return "(effects (font (size 1.27 1.27))" + (" hide)" if hide else ")")


# ---- symbols ----------------------------------------------------------------------------------------
def box_symbol(name, ref, left, right, width):
    """left/right: [(pad, pin name)] top to bottom. Returns (lib text, pins[{num,x,y,ang}])."""
    rows = max(len(left), len(right), 1)
    top, bot = G, -rows * G
    w = width / 2
    pins, ptxt = [], []
    for side, lst in ((-1, left), (1, right)):
        for i, (num, pname) in enumerate(lst):
            x, y, ang = side * (w + G), -i * G, 0 if side < 0 else 180
            pins.append(dict(num=num, x=x, y=y, ang=ang))
            ptxt.append(f'(pin passive line (at {x:.2f} {y:.2f} {ang}) (length {G}) (name "{pname}" {eff()}) '
                        f'(number "{num}" {eff()}))')
    body = (f'(rectangle (start {-w:.2f} {top - G / 2:.2f}) (end {w:.2f} {bot + G / 2:.2f}) '
            '(stroke (width 0.254) (type default) (color 0 0 0 0)) (fill (type background)))')
    text = (f'(symbol "{name}" (in_bom yes) (on_board yes)\n'
            f'    (property "Reference" "{ref}" (id 0) (at 0 {top + 1.27:.2f} 0) {eff()})\n'
            f'    (property "Value" "{name}" (id 1) (at 0 {bot - 1.27:.2f} 0) {eff()})\n'
            f'    (property "Footprint" "" (id 2) (at 0 0 0) {eff(True)})\n'
            f'    (property "Datasheet" "" (id 3) (at 0 0 0) {eff(True)})\n'
            f'    (symbol "{name}_0_1" {body})\n'
            f'    (symbol "{name}_1_1" ' + " ".join(ptxt) + "))")
    return text, pins, (top + 1.27, bot - 1.27)


def symbol_for(p):
    k = p["kind"]
    if k == "devkit":
        left = [(str(i + 1), n) for i, n in enumerate(D.DEVKIT_EN_ROW)]
        right = [(str(i + 16), n) for i, n in enumerate(D.DEVKIT_D23_ROW)]
        return "ESP32_DevKitV1", "U", left, right, 15.24
    if k == "hw617":
        left = [(str(i + 1), n) for i, n in enumerate(D.HW617_BOTTOM)]
        right = [(str(i + 13), n) for i, n in enumerate(D.HW617_TOP)]
        return "HW617_PCA9548A", "U", left, right, 15.24
    if k == "sw4b":
        left = [(str(i + 1), D.SW4B_PINS[i]) for i in range(4)]
        right = [(str(8 - i), D.SW4B_PINS[7 - i]) for i in range(4)]
        return "SerialWombat4B", "U", left, right, 12.7
    if k == "conn":
        n = len(p["names"])
        return f"JST_XH_{n}pin_{'_'.join(p['names'])}", "J", [(str(i + 1), nm) for i, nm in enumerate(p["names"])], [], 7.62
    if k == "res":
        return "R", "R", [("1", "1")], [("2", "2")], 5.08
    if k == "cap":
        return "C", "C", [("1", "1")], [("2", "2")], 5.08
    if k == "led":
        # one symbol per LED part: the two LEDs number their pads opposite ways round
        pad = {v: k_ for k_, v in p["pin_names"].items()}
        return f"LED_{p['lcsc']}", "D", [(pad["A"], "A")], [(pad["K"], "K")], 5.08
    raise ValueError(k)


SYMS = {}  # name -> (text, pins, (ref_y, val_y))


def get_symbol(name, ref, left, right, width):
    if name not in SYMS:
        SYMS[name] = box_symbol(name, ref, left, right, width)
    return SYMS[name]


get_symbol("TestPad", "TP", [("1", "~")], [], 2.54)
get_symbol("MountingHole", "H", [], [], 5.08)

# ---- place ------------------------------------------------------------------------------------------
items, instances = [], []


def snap(v):
    return round(v / G) * G


def place(ref, value, sym, pinnets, fp, X, Y, in_bom=True):
    text, pins, (ry, vy) = SYMS[sym]
    su = U()
    props = [
        f'(property "Reference" "{ref}" (id 0) (at {X:.2f} {Y - ry:.2f} 0) {eff()})',
        f'(property "Value" "{value}" (id 1) (at {X:.2f} {Y - vy:.2f} 0) {eff()})',
        f'(property "Footprint" "{fp}" (id 2) (at {X:.2f} {Y:.2f} 0) {eff(True)})',
        f'(property "Datasheet" "" (id 3) (at {X:.2f} {Y:.2f} 0) {eff(True)})',
    ]
    pin_uuids = " ".join(f'(pin "{p["num"]}" (uuid {U()}))' for p in pins)
    items.append(f'(symbol (lib_id "master:{sym}") (at {X:.2f} {Y:.2f} 0) (unit 1) (in_bom {"yes" if in_bom else "no"}) '
                 f'(on_board yes)\n    (uuid {su})\n    ' + "\n    ".join(props) + f"\n    {pin_uuids}\n  )")
    instances.append(f'(path "/{su}" (reference "{ref}") (unit 1) (value "{value}") (footprint "{fp}"))')
    for p in pins:
        px, py = X + p["x"], Y - p["y"]
        net = pinnets.get(p["num"])
        if net is None:
            items.append(f"(no_connect (at {px:.2f} {py:.2f}) (uuid {U()}))")
            continue
        dx, rot, just = (-G, 180, "right") if p["ang"] == 0 else (G, 0, "left")
        items.append(f"(wire (pts (xy {px:.2f} {py:.2f}) (xy {px + dx:.2f} {py:.2f})) "
                     f"(stroke (width 0) (type default) (color 0 0 0 0)) (uuid {U()}))")
        # global labels: the net is called "SDA", not "/SDA", so it matches the board's net names
        # and the DRC schematic-parity check compares connections instead of tripping on the prefix
        items.append(f'(global_label "{net}" (shape passive) (at {px + dx:.2f} {py:.2f} {rot}) (fields_autoplaced) '
                     f'(effects (font (size 1.27 1.27)) (justify {just})) (uuid {U()}) '
                     f'(property "Intersheet References" "${{INTERSHEET_REFS}}" (id 0) (at {px + dx:.2f} {py:.2f} 0) '
                     f'(effects (font (size 1.27 1.27)) hide)))')


def block_title(s, y):
    items.append(f'(text "{s}" (at 20.32 {y:.2f} 0) (effects (font (size 3 3) bold) (justify left bottom)) (uuid {U()}))')


blocks = []
for p in D.PARTS:
    if p["block"] not in blocks:
        blocks.append(p["block"])

PAGE_W = 594.0  # A2 landscape
cur_y = 45.0
for b in blocks:
    block_title(b, cur_y)
    x, row_h, y_top = 45.0, 0.0, cur_y + 10.0
    for p in [q for q in D.PARTS if q["block"] == b]:
        name, ref, left, right, width = symbol_for(p)
        text, pins, (ry, vy) = get_symbol(name, ref, left, right, width)
        w = width + 45.0
        h = (ry - vy) + 14.0
        if x + w > PAGE_W - 20:
            x, y_top, row_h = 45.0, y_top + row_h, 0.0
        X = snap(x + w / 2)
        Y = snap(y_top + ry + 4.0)
        place(p["ref"], p["value"], name, p["pins"], p["fp"], X, Y)
        x += w
        row_h = max(row_h, h)
    cur_y = y_top + row_h + 8.0

block_title("Test pads and mounting holes (no parts)", cur_y)
x = 45.0
for ref, net, _ in D.TESTPOINTS:
    place(ref, net, "TestPad", {"1": net}, D.FP_TP, snap(x), snap(cur_y + 14.0), in_bom=False)
    x += 30.0
for ref, _ in D.MOUNTING_HOLES:
    place(ref, "M3", "MountingHole", {}, D.FP_MH, snap(x), snap(cur_y + 14.0), in_bom=False)
    x += 20.0

notes = [
    "DM damage box MASTER board (ESP-NOW controller). Generated from design.py. Replaces the four ElectroCookie boards (cookie v3).",
    "Power: USB 5 V in on J1 -> DevKit VIN. EVERYTHING else runs on the DevKit's 3V3 (never 5 V pull-ups on ESP32 pins).",
    "I2C: SDA D21, SCL D22, 2k2 pull-ups R1/R2. Mux 0x70 (A0-A2 pulled down on the module). OLEDs on ch0-4, Wombat #1 on ch5, #2 on ch6.",
    "Each Wombat has its own channel and its own 2k2 pull-ups (R7-R10): the two chips may share an address.",
    "Switches: SW1-3 short SIG to GND (internal pull-up). SW4 and ROLL short SIG to 3V3 (internal pull-DOWN).",
    "Player LEDs active LOW: anode on 3V3 (J pin A), cathode (pin K) -> 100R -> GPIO.",
    "Power LEDs: D1 green = 5 V in, D2 red = 3V3 up (1k each, about 2 mA). C1/C2 100n at the Wombats, C3 10u on 5V in, C4 10u on 3V3.",
    "JLCPCB fits every part: SMD (R, C, D) by machine, through-hole (sockets, JST-XH) by hand.",
    "Encoders: X = #1 WP2 CLK / WP3 DT, Z = #1 WP1 CLK / WP0 DT, Y = #2 WP2 / WP3, MAX = #2 WP1 / WP0 (unchanged from cookie v2/v3).",
]
for i, n in enumerate(notes):
    items.append(f'(text "{n}" (at 20.32 {12.0 + i * 3.6:.2f} 0) (effects (font (size 1.8 1.8)) (justify left bottom)) (uuid {U()}))')

lib_inline = []
lib_file = []
for name, (text, _, _) in SYMS.items():
    lib_file.append(text)
    lib_inline.append(text.replace(f'(symbol "{name}"', f'(symbol "master:{name}"', 1))

out = (
    f"(kicad_sch (version 20211123) (generator eeschema)\n  (uuid {U()})\n  (paper \"A2\")\n"
    f"  (title_block (title \"DM damage box - master\") (date \"2026-10-30\") (rev \"1.0\"))\n"
    "  (lib_symbols\n  " + "\n  ".join(lib_inline) + "\n  )\n  "
    + "\n  ".join(items)
    + '\n  (sheet_instances (path "/" (page "1")))\n  (symbol_instances\n    '
    + "\n    ".join(instances) + "\n  )\n)\n"
)
(HERE / f"{D.PROJECT}.kicad_sch").write_text(out, encoding="utf-8", newline="\n")
(HERE / "lib" / "master.kicad_sym").write_text(
    "(kicad_symbol_lib (version 20211014) (generator gen_sch)\n  " + "\n  ".join(lib_file) + "\n)\n",
    encoding="utf-8", newline="\n")
print("wrote schematic:", len(D.PARTS), "parts,", len(D.TESTPOINTS), "test pads,", len(SYMS), "symbols, bottom y =", round(cur_y + 30))
