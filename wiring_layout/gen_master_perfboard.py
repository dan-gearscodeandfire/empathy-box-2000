"""gen_master_perfboard.py : draw the DM box main board (perfboard, 0.1 in grid) as an HTML page.

Every part sits on real hole positions: ESP32 DevKit V1 30-pin (rows 1.0 in apart), HW-617
(PCA9548A, rows drawn 0.7 in apart: measure yours), two Serial Wombat 4B DIP-8 (0.3 in), JST-XH
headers on the top and bottom edges. Each header brings its own GND (and 3V3) pin back to a bus;
nothing is daisy-chained between peripherals.

    python gen_master_perfboard.py  ->  master_perfboard.html (next to this file)
"""
from pathlib import Path

P = 16                 # px per 0.1 in hole
OX, OY = 40, 92        # board origin in the SVG
COLS, ROWS = 66, 35    # holes


def X(c):
    return OX + c * P + P / 2


def Y(r):
    return OY + r * P + P / 2


svg = []
halo = []   # wire halos drawn first
wires = []  # wires drawn on top of halos


def wire(pts, cls):
    d = " ".join(f"{X(c):.1f},{Y(r):.1f}" for c, r in pts)
    halo.append(f'<polyline class="halo" points="{d}"/>')
    wires.append(f'<polyline class="w {cls}" points="{d}"/>')
    for c, r in (pts[0], pts[-1]):
        wires.append(f'<circle class="sj" cx="{X(c):.1f}" cy="{Y(r):.1f}" r="2.6"/>')


def text(c, r, s, cls="lbl", anchor="middle", rot=None, dx=0, dy=0):
    x, y = X(c) + dx, Y(r) + dy
    t = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot is not None else ""
    return f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}"{t}>{s}</text>'


def pin(c, r, cls="pad"):
    return f'<rect class="{cls}" x="{X(c)-4:.1f}" y="{Y(r)-4:.1f}" width="8" height="8" rx="1.5"/>'


def body(c0, r0, c1, r1, cls="body", rx=3):
    x0, y0 = OX + c0 * P + P / 2, OY + r0 * P + P / 2
    return (f'<rect class="{cls}" x="{x0:.1f}" y="{y0:.1f}" width="{(c1-c0)*P:.1f}" '
            f'height="{(r1-r0)*P:.1f}" rx="{rx}"/>')


parts = []

# ---------------------------------------------------------------- rails
RAIL_TOP_GND, RAIL_TOP_3V3, RAIL_BOT_3V3, RAIL_BOT_GND = 3, 4, 29, 30
rails = []
for r, c1, cls in ((RAIL_TOP_GND, 64, "rg"), (RAIL_TOP_3V3, 63, "r3"),
                   (RAIL_BOT_3V3, 63, "r3"), (RAIL_BOT_GND, 64, "rg")):
    rails.append(f'<line class="rail {cls}" x1="{X(1):.1f}" y1="{Y(r):.1f}" x2="{X(c1):.1f}" y2="{Y(r):.1f}"/>')
rails.append(f'<line class="rail r3" x1="{X(63):.1f}" y1="{Y(4):.1f}" x2="{X(63):.1f}" y2="{Y(29):.1f}"/>')
rails.append(f'<line class="rail rg" x1="{X(64):.1f}" y1="{Y(3):.1f}" x2="{X(64):.1f}" y2="{Y(30):.1f}"/>')
rails.append(text(23, 3, "GND BUS", "raill", dy=-5))
rails.append(text(23, 4, "3V3 BUS", "raill3", dy=11))
rails.append(text(26, 29, "3V3 BUS", "raill3", dy=-5))
rails.append(text(26, 30, "GND BUS", "raill", dy=12))
rails.append(text(63, 16, "3V3", "raill3", rot=-90, dx=-6))
rails.append(text(64, 16, "GND", "raill", rot=-90, dx=12))

# ---------------------------------------------------------------- ESP32 (antenna right, USB left)
ESP_TOP = ["VIN", "GND", "D13", "D12", "D14", "D27", "D26", "D25", "D33", "D32", "D35", "D34", "VN", "VP", "EN"]
ESP_BOT = ["3V3", "GND", "D15", "D2", "D4", "RX2", "TX2", "D5", "D18", "D19", "D21", "RX0", "TX0", "D22", "D23"]
USED = {"VIN", "GND", "D13", "D14", "D27", "D26", "D25", "3V3", "RX2", "TX2", "D18", "D19", "D21", "D22"}
esp = {}
parts.append(body(0.2, 9.1, 20.6, 20.9, "esp", 4))
parts.append(f'<rect class="ant" x="{OX+18.4*P:.1f}" y="{OY+9.6*P:.1f}" width="{2.6*P:.1f}" height="{10.8*P:.1f}" rx="2"/>')
parts.append(f'<rect class="usb" x="{OX-0.3*P:.1f}" y="{OY+13.7*P:.1f}" width="{1.6*P:.1f}" height="{2.6*P:.1f}" rx="2"/>')
parts.append(text(10, 15, "ESP32 DevKit V1 · 30-pin", "pt"))
parts.append(text(10, 16, "antenna → · micro-USB ←", "ps", dy=2))
for i, n in enumerate(ESP_TOP):
    c = 3 + i
    esp[("T", n)] = (c, 10)
    parts.append(pin(c, 10, "pad used" if n in USED else "pad"))
    parts.append(text(c, 10, n, "pin" if n in USED else "pinx", anchor="start", rot=90, dx=-3, dy=8))
for i, n in enumerate(ESP_BOT):
    c = 3 + i
    esp[("B", n)] = (c, 20)
    parts.append(pin(c, 20, "pad used" if n in USED else "pad"))
    parts.append(text(c, 20, n, "pin" if n in USED else "pinx", anchor="end", rot=90, dx=-3, dy=-8))

# ---------------------------------------------------------------- HW-617 mux
MUX_TOP = ["SC7", "SD7", "SC6", "SD6", "SC5", "SD5", "SC4", "SD4", "SC3", "SD3", "SC2", "SD2"]
MUX_BOT = ["VIN", "GND", "SDA", "SCL", "RST", "A0", "A1", "A2", "SD0", "SC0", "SD1", "SC1"]
MUX_USED = {"SC4", "SD4", "SC3", "SD3", "SC2", "SD2", "VIN", "GND", "SDA", "SCL", "SD0", "SC0", "SD1", "SC1"}
mux = {}
parts.append(body(29.4, 9.3, 41.6, 17.7, "mux", 4))
parts.append(text(35.5, 13, "HW-617 · PCA9548A", "pt", dy=2))
parts.append(text(35.5, 14, "0x70 · A0-A2, RST open", "ps", dy=4))
for i, n in enumerate(MUX_TOP):
    c = 30 + i
    mux[n] = (c, 10)
    parts.append(pin(c, 10, "pad used" if n in MUX_USED else "pad"))
    parts.append(text(c, 10, n, "pin" if n in MUX_USED else "pinx", anchor="start", rot=90, dx=-3, dy=8))
for i, n in enumerate(MUX_BOT):
    c = 30 + i
    mux[n] = (c, 17)
    parts.append(pin(c, 17, "pad used" if n in MUX_USED else "pad"))
    parts.append(text(c, 17, n, "pin" if n in MUX_USED else "pinx", anchor="end", rot=90, dx=-3, dy=-8))

# ---------------------------------------------------------------- Serial Wombat 4B x2 (DIP-8, pin 1 top-left)
SW_LEFT = ["1 VDD", "2 SDA", "3 SCL", "4 WP0"]     # pins 1-4 down the left
SW_RIGHT = ["8 GND", "7 WP3", "6 WP2", "5 WP1"]    # pins 8-5 down the right
wb = []
for k, cl in enumerate((46, 54)):
    cr = cl + 3
    parts.append(body(cl - 0.3, 11.4, cr + 0.3, 15.6, "dip", 2))
    parts.append(f'<circle class="notch" cx="{X(cl+1.5):.1f}" cy="{Y(11.4):.1f}" r="4"/>')
    parts.append(f'<circle class="p1dot" cx="{X(cl+0.95):.1f}" cy="{Y(12):.1f}" r="2"/>')
    parts.append(text(cl + 1.5, 10, f"SW4B #{k+1}", "wt", dy=10))
    m = {}
    for i, n in enumerate(SW_LEFT):
        m[n.split()[1]] = (cl, 12 + i)
        parts.append(pin(cl, 12 + i, "pad used"))
        parts.append(text(cl, 12 + i, n.split()[1], "wp", anchor="start", dx=7, dy=2.5))
    for i, n in enumerate(SW_RIGHT):
        m[n.split()[1]] = (cr, 12 + i)
        parts.append(pin(cr, 12 + i, "pad used"))
        parts.append(text(cr, 12 + i, n.split()[1], "wp", anchor="end", dx=-7, dy=2.5))
    wb.append(m)


# ---------------------------------------------------------------- headers
def header(c0, row, name, jn, pins, top):
    n = len(pins)
    y0 = Y(row) - 7 if top else Y(row) - 7
    parts.append(f'<rect class="jst" x="{X(c0)-7:.1f}" y="{y0:.1f}" width="{(n-1)*P+14:.1f}" height="14" rx="2"/>')
    for i, p in enumerate(pins):
        parts.append(pin(c0 + i, row, "pad used"))
        parts.append(text(c0 + i, row, p, "hp", anchor="start" if top else "end", rot=-90,
                          dx=3, dy=-10 if top else 12))
    mid = c0 + (n - 1) / 2
    if top:
        parts.append(text(mid, row, jn, "jn", dy=-50))
        parts.append(text(mid, row, name, "jt", dy=-38))
    else:
        parts.append(text(mid, row, jn, "jn", dy=52))
        parts.append(text(mid, row, name, "jt", dy=64))
    parts.append(f'<polygon class="p1" points="{X(c0)-7:.1f},{Y(row)+(8 if top else -8):.1f} '
                 f'{X(c0)-2:.1f},{Y(row)+(8 if top else -8):.1f} {X(c0)-7:.1f},{Y(row)+(13 if top else -13):.1f}"/>')
    return {p: (c0 + i, row) for i, p in enumerate(pins)}


TOP, BOT = 1, 33
J = {}
J["USB"] = header(1, TOP, "USB in", "J1", ["GND", "5V"], True)
J["SW1"] = header(5, TOP, "Switch 1", "J2", ["GND", "SIG"], True)
J["SW2"] = header(8, TOP, "Switch 2", "J3", ["GND", "SIG"], True)
J["SW3"] = header(11, TOP, "Switch 3", "J4", ["GND", "SIG"], True)
J["SW4"] = header(14, TOP, "Switch 4", "J5", ["GND", "SIG"], True)
J["ROLL"] = header(17, TOP, "ROLL", "J6", ["GND", "SIG"], True)
J["DMG"] = header(26, TOP, "OLED DAMAGE", "J15", ["GND", "VCC", "SCL", "SDA"], True)
J["MAX"] = header(32, TOP, "OLED MAX", "J14", ["GND", "VCC", "SCL", "SDA"], True)
J["Z"] = header(38, TOP, "OLED Z", "J13", ["GND", "VCC", "SCL", "SDA"], True)
J["LED1"] = header(5, BOT, "LED 1", "J7", ["GND", "SIG"], False)
J["LED2"] = header(7, BOT, "LED 2", "J8", ["GND", "SIG"], False)
J["LED3"] = header(9, BOT, "LED 3", "J9", ["GND", "SIG"], False)
J["LED4"] = header(11, BOT, "LED 4", "J10", ["GND", "SIG"], False)
J["X"] = header(36, BOT, "OLED X", "J11", ["GND", "VCC", "SCL", "SDA"], False)
J["Y"] = header(40, BOT, "OLED Y", "J12", ["GND", "VCC", "SCL", "SDA"], False)
J["EX"] = header(46, BOT, "Encoder X", "J16", ["CLK", "DT", "3V3", "GND"], False)
J["EY"] = header(50, BOT, "Encoder Y", "J17", ["CLK", "DT", "3V3", "GND"], False)
J["EZ"] = header(54, BOT, "Encoder Z", "J18", ["CLK", "DT", "3V3", "GND"], False)
J["EM"] = header(58, BOT, "Encoder MAX", "J19", ["CLK", "DT", "3V3", "GND"], False)


def resistor(c, r0, r1, label, side="right"):
    x = X(c)
    parts.append(f'<line class="lead" x1="{x:.1f}" y1="{Y(r0):.1f}" x2="{x:.1f}" y2="{Y(r1):.1f}"/>')
    ym = (Y(r0) + Y(r1)) / 2
    h = min(22, abs(Y(r1) - Y(r0)) - 8)
    parts.append(f'<rect class="res" x="{x-4.5:.1f}" y="{ym-h/2:.1f}" width="9" height="{h:.1f}" rx="3"/>')
    parts.append(f'<rect class="band" x="{x-4.5:.1f}" y="{ym-h/2+4:.1f}" width="9" height="2"/>')
    parts.append(f'<rect class="band" x="{x-4.5:.1f}" y="{ym+h/2-6:.1f}" width="9" height="2"/>')
    parts.append(pin(c, r0, "pad used"))
    parts.append(pin(c, r1, "pad used"))
    parts.append(text(c, (r0 + r1) / 2, label, "rl", anchor="start" if side == "right" else "end",
                      dx=8 if side == "right" else -8, dy=3))


# ---------------------------------------------------------------- nets
T, B = lambda n: esp[("T", n)], lambda n: esp[("B", n)]
# ESP power
wire([T("GND"), (4, RAIL_TOP_GND)], "gnd")
wire([B("3V3"), (3, RAIL_BOT_3V3)], "v33")
wire([B("GND"), (4, RAIL_BOT_GND)], "gnd")
wire([J["USB"]["5V"], (2, 6), T("VIN")], "v5")
wire([J["USB"]["GND"], (1, RAIL_TOP_GND)], "gnd")
# switches + ROLL: GPIO -> diagonal -> straight up into the header
for key, gp in (("SW1", "D13"), ("SW2", "D14"), ("SW3", "D27"), ("SW4", "D26"), ("ROLL", "D25")):
    sc, sr = J[key]["SIG"]
    wire([T(gp), (sc, 6), (sc, sr)], "sig")
    gc, gr = J[key]["GND"]
    wire([(gc, gr), (gc, RAIL_TOP_GND)], "gnd")
# LEDs: GPIO -> 100R (rows 22-25) -> header
for key, gp in (("LED1", "RX2"), ("LED2", "TX2"), ("LED3", "D18"), ("LED4", "D19")):
    sc, sr = J[key]["SIG"]
    resistor(sc, 22, 25, "", "right")
    wire([B(gp), (sc, 22)], "sig")
    wire([(sc, 25), (sc, sr)], "sig")
    gc, gr = J[key]["GND"]
    wire([(gc, gr), (gc, RAIL_BOT_GND)], "gnd")
parts.append(text(2.6, 23.5, "100Ω ×4", "rl", anchor="end", dy=3))
# I2C lanes: SCL row 26, SDA row 27
SCL_ROW, SDA_ROW = 26, 27
wire([B("D22"), (16, SCL_ROW), (53, SCL_ROW)], "scl")
wire([B("D21"), (13, SDA_ROW), (52, SDA_ROW)], "sda")
resistor(22, SDA_ROW, RAIL_BOT_3V3, "2k2", "left")
resistor(24, SCL_ROW, RAIL_BOT_3V3, "2k2", "right")
# mux host side
wire([mux["VIN"], (30, RAIL_BOT_3V3)], "v33")
wire([mux["GND"], (31, RAIL_BOT_GND)], "gnd")
wire([mux["SDA"], (32, SDA_ROW)], "sda")
wire([mux["SCL"], (33, SCL_ROW)], "scl")
# mux channels to OLED headers (top: Z, MAX, DAMAGE; bottom: X, Y)
wire([mux["SC2"], J["Z"]["SCL"]], "scl")
wire([mux["SD2"], J["Z"]["SDA"]], "sda")
wire([mux["SC3"], (38, 6), (34, 6), J["MAX"]["SCL"]], "scl")
wire([mux["SD3"], (39, 5), (35, 5), J["MAX"]["SDA"]], "sda")
wire([mux["SC4"], (36, 8), (28, 8), J["DMG"]["SCL"]], "scl")
wire([mux["SD4"], (37, 7), (29, 7), J["DMG"]["SDA"]], "sda")
wire([mux["SD0"], (38, 21), (39, 23), J["X"]["SDA"]], "sda")
wire([mux["SC0"], (39, 20), (38, 22), J["X"]["SCL"]], "scl")
wire([mux["SD1"], (40, 19), (43, 22), J["Y"]["SDA"]], "sda")
wire([mux["SC1"], (41, 18), (42, 19), J["Y"]["SCL"]], "scl")
for key in ("Z", "MAX", "DMG"):
    wire([J[key]["GND"], (J[key]["GND"][0], RAIL_TOP_GND)], "gnd")
    wire([J[key]["VCC"], (J[key]["VCC"][0], RAIL_TOP_3V3)], "v33")
for key in ("X", "Y"):
    wire([J[key]["GND"], (J[key]["GND"][0], RAIL_BOT_GND)], "gnd")
    wire([J[key]["VCC"], (J[key]["VCC"][0], RAIL_BOT_3V3)], "v33")
# Wombats
for m, (sda_c, scl_c) in zip(wb, ((44, 45), (52, 53))):
    wire([m["VDD"], (m["VDD"][0], RAIL_TOP_3V3)], "v33")
    wire([m["GND"], (m["GND"][0], RAIL_TOP_GND)], "gnd")
    wire([m["SDA"], (sda_c, m["SDA"][1]), (sda_c, SDA_ROW)], "sda")
    wire([m["SCL"], (scl_c, m["SCL"][1]), (scl_c, SCL_ROW)], "scl")
for m, a, b in ((wb[0], "EX", "EY"), (wb[1], "EZ", "EM")):
    # first encoder: WP0 = CLK, WP1 = DT; second: WP2 = CLK, WP3 = DT
    wire([m["WP0"], J[a]["CLK"]], "enc")
    c1, _ = J[a]["DT"]
    wire([m["WP1"], (c1, 17), J[a]["DT"]], "enc")
    c2, _ = J[b]["CLK"]
    wire([m["WP2"], (c2, m["WP2"][1]), J[b]["CLK"]], "enc")
    c3, _ = J[b]["DT"]
    wire([m["WP3"], (c3, m["WP3"][1]), J[b]["DT"]], "enc")
    for k in (a, b):
        wire([J[k]["3V3"], (J[k]["3V3"][0], RAIL_BOT_3V3)], "v33")
        wire([J[k]["GND"], (J[k]["GND"][0], RAIL_BOT_GND)], "gnd")

# ---------------------------------------------------------------- assemble
W = OX * 2 + COLS * P
H = OY + ROWS * P + 96
holes = (f'<pattern id="holes" x="{OX}" y="{OY}" width="{P}" height="{P}" patternUnits="userSpaceOnUse">'
         f'<circle class="hole" cx="{P/2}" cy="{P/2}" r="1.7"/></pattern>')
board = (f'<rect class="pcb" x="{OX-6}" y="{OY-6}" width="{COLS*P+12}" height="{ROWS*P+12}" rx="6"/>'
         f'<rect fill="url(#holes)" x="{OX}" y="{OY}" width="{COLS*P}" height="{ROWS*P}"/>')
svg_doc = (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Perfboard layout of the DM box main board: '
           f'ESP32 DevKit, HW-617 mux and two Serial Wombat 4Bs, 3V3 and GND buses top and bottom, and nineteen '
           f'JST headers, each with its own ground back to a bus.">'
           f'<defs>{holes}</defs>{board}' + "".join(rails) + "".join(parts) + "".join(halo) + "".join(wires) +
           "</svg>")

page = Path(__file__).with_name("master_perfboard.template.html").read_text(encoding="utf-8")
Path(__file__).with_name("master_perfboard.html").write_text(page.replace("<!--SVG-->", svg_doc), encoding="utf-8")
print("wrote master_perfboard.html", W, "x", H)
