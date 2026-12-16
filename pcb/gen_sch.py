"""Generate dmbox_player.kicad_sch from design.py.

Style: every pin gets a short stub and a net label (no drawn wires between parts), parts grouped
in titled blocks. Written in the KiCad 6 file format, then upgraded with `kicad-cli sch upgrade`.
Run with any Python 3.
"""
import re
import uuid
from pathlib import Path

import design as D

HERE = Path(__file__).parent
LIB = (HERE / "lib" / "jlc.kicad_sym").read_text(encoding="utf-8")


def U():
    return str(uuid.uuid4())


# ---- parse the downloaded symbol library ------------------------------------------
def split_symbols(text):
    starts = [m.start() for m in re.finditer(r'\n  \(symbol "', text)]
    out = {}
    for a, b in zip(starts, starts[1:] + [text.rstrip().rfind(")")]):
        blk = text[a:b].strip("\n")
        name = re.search(r'\(symbol "([^"]+)"', blk).group(1)
        lcsc = re.search(r'"LCSC Part"\s*"([^"]*)"', blk)
        fp = re.search(r'"Footprint"\s*"([^"]*)"', blk)
        pins = [
            dict(num=n, name=nm, x=float(x), y=float(y), ang=int(a_))
            for (x, y, a_, nm, n) in re.findall(
                r'\(pin\s+\w+\s+\w+\s*\(at\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)\).*?\(name\s+"([^"]*)".*?\(number\s+"([^"]*)"', blk, re.S)
        ]
        out[lcsc.group(1) if lcsc else name] = dict(name=name, text=blk, pins=pins, fp=fp.group(1) if fp else "")
    return out


SYMS = split_symbols(LIB)

for lcsc, exp in D.EXPECT.items():
    got = {p["num"]: p["name"] for p in SYMS[lcsc]["pins"]}
    assert got == exp, f"{lcsc}: symbol pins {got} != expected {exp}"

TP_SYM = '''(symbol "dm:TP" (in_bom no) (on_board yes)
    (property "Reference" "TP" (id 0) (at 2.54 2.54 0) (effects (font (size 1.27 1.27))))
    (property "Value" "TP" (id 1) (at 2.54 -2.54 0) (effects (font (size 1.27 1.27))))
    (property "Footprint" "" (id 2) (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (property "Datasheet" "" (id 3) (at 0 0 0) (effects (font (size 1.27 1.27)) hide))
    (symbol "TP_0_1" (circle (center 3.81 0) (radius 1.27) (stroke (width 0) (type default) (color 0 0 0 0)) (fill (type none))))
    (symbol "TP_1_1" (pin passive line (at 0 0 0) (length 2.54) (name "1" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27))))))
  )'''
TP_PINS = [dict(num="1", name="1", x=0.0, y=0.0, ang=0)]

# ---- place parts block by block ---------------------------------------------------
G = 2.54
STUB = 2.54
items = []  # s-expressions
instances = []
used = {}


def snap(v):
    return round(v / G) * G


def bbox(pins):
    xs = [p["x"] for p in pins]
    ys = [p["y"] for p in pins]
    return min(xs), max(xs), min(ys), max(ys)


def place(ref, value, lib_id, pins, pinnets, fp, lcsc, X, Y, in_bom=True):
    su = U()
    x0, x1, y0, y1 = bbox(pins)
    props = [
        f'(property "Reference" "{ref}" (id 0) (at {X:.2f} {Y - y1 - 5.08:.2f} 0) (effects (font (size 1.27 1.27))))',
        f'(property "Value" "{value}" (id 1) (at {X:.2f} {Y - y0 + 5.08:.2f} 0) (effects (font (size 1.27 1.27))))',
        f'(property "Footprint" "{fp}" (id 2) (at {X:.2f} {Y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
        f'(property "Datasheet" "" (id 3) (at {X:.2f} {Y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
        f'(property "LCSC" "{lcsc}" (id 4) (at {X:.2f} {Y:.2f} 0) (effects (font (size 1.27 1.27)) hide))',
    ]
    pin_uuids = " ".join(f'(pin "{n}" (uuid {U()}))' for n in sorted({p["num"] for p in pins}))
    items.append(
        f'(symbol (lib_id "{lib_id}") (at {X:.2f} {Y:.2f} 0) (unit 1) (in_bom {"yes" if in_bom else "no"}) (on_board yes)\n'
        f'    (uuid {su})\n    ' + "\n    ".join(props) + f"\n    {pin_uuids}\n  )")
    instances.append(f'(path "/{su}" (reference "{ref}") (unit 1) (value "{value}") (footprint "{fp}"))')
    for p in pins:
        px, py = X + p["x"], Y - p["y"]
        net = pinnets.get(p["num"])
        if net is None:
            items.append(f"(no_connect (at {px:.2f} {py:.2f}) (uuid {U()}))")
            continue
        dx, dy, rot, just = {0: (-STUB, 0, 180, "right"), 180: (STUB, 0, 0, "left"),
                             90: (0, STUB, 270, "right"), 270: (0, -STUB, 90, "left")}[p["ang"]]
        ex, ey = px + dx, py + dy
        items.append(f"(wire (pts (xy {px:.2f} {py:.2f}) (xy {ex:.2f} {ey:.2f})) (stroke (width 0) (type default) (color 0 0 0 0)) (uuid {U()}))")
        items.append(f'(label "{net}" (at {ex:.2f} {ey:.2f} {rot}) (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid {U()}))')


blocks = []
for p in D.PARTS:
    if p["block"] not in blocks:
        blocks.append(p["block"])

PAGE_W = 841.0  # A1 landscape
cur_y = 30.0
for b in blocks:
    items.append(f'(text "{b}" (at 20.32 {cur_y:.2f} 0) (effects (font (size 3 3) bold) (justify left bottom)) (uuid {U()}))')
    x = 45.0
    row_h = 0.0
    y_top = cur_y + 12.0
    for p in [q for q in D.PARTS if q["block"] == b]:
        s = SYMS[p["sym"]]
        used[s["name"]] = s
        x0, x1, y0, y1 = bbox(s["pins"])
        w = (x1 - x0) + 62.0
        h = (y1 - y0) + 28.0
        if x + w > PAGE_W - 20:
            x = 45.0
            y_top += row_h
            row_h = 0.0
        X = snap(x + 30.0 - x0)
        Y = snap(y_top + 12.0 + y1)
        fp = s["fp"]
        place(p["ref"], p["value"], "jlc:" + s["name"], s["pins"], p["pins"], fp, p["lcsc"], X, Y, p["bom"])
        x += w
        row_h = max(row_h, h)
    cur_y = y_top + row_h + 6.0

items.append(f'(text "Test points (bare pads)" (at 20.32 {cur_y:.2f} 0) (effects (font (size 3 3) bold) (justify left bottom)) (uuid {U()}))')
x = 45.0
for ref, net, _at in D.TESTPOINTS:
    place(ref, net, "dm:TP", TP_PINS, {"1": net}, "TestPoint:TestPoint_Pad_D1.5mm", "", snap(x), snap(cur_y + 15.0), in_bom=False)
    x += 40.0

notes = [
    "DM damage box, player unit carrier board. UNBUILT DRAFT 2026-10-06. Generated from design.py.",
    "Ceiling: DAC 3.3 V x 3.3k/(10k+3.3k) = 0.82 V across R1 (10R) = 82 mA. Rail: 1.25 V x (1 + 200k/5.1k) = 50.3 V.",
    "GATE is active LOW: R4 holds Q2 on (output off) until the ESP32 pulls D27 low for one pulse.",
    "EN_HV has a pull-down (R42): the XL6019 enable pin floats HIGH, so the 50 V rail stays off until D32 drives it.",
    "C1 + C2 in series block DC to the pads. J1 tip = PADA, sleeve = COLL (pad B).",
    "D3 blocks USB power from the dev board reaching the battery rail: on USB alone the 50 V boost has no supply.",
    "Q3 + Q4 back to back: power switch and reverse-battery block. SW1 pulls their gates to ground to turn on.",
]
for i, n in enumerate(notes):
    items.append(f'(text "{n}" (at 20.32 {12.0 + i * 3.0:.2f} 0) (effects (font (size 1.5 1.5)) (justify left bottom)) (uuid {U()}))')

lib_syms = []
for s in used.values():
    lib_syms.append(s["text"].replace(f'(symbol "{s["name"]}"', f'(symbol "jlc:{s["name"]}"', 1))
lib_syms.append(TP_SYM)

root = U()
out = (
    f"(kicad_sch (version 20211123) (generator eeschema)\n  (uuid {root})\n  (paper \"A1\")\n"
    f"  (title_block (title \"DM damage box - player unit\") (date \"2026-10-06\") (rev \"0.1 draft\"))\n"
    "  (lib_symbols\n  " + "\n  ".join(lib_syms) + "\n  )\n  "
    + "\n  ".join(items)
    + '\n  (sheet_instances (path "/" (page "1")))\n  (symbol_instances\n    '
    + "\n    ".join(instances) + "\n  )\n)\n"
)
(HERE / f"{D.PROJECT}.kicad_sch").write_text(out, encoding="utf-8", newline="\n")
print("wrote schematic:", len(D.PARTS), "parts,", len(D.TESTPOINTS), "test points, bottom y =", round(cur_y + 30))
