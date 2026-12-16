"""gen_cookie_boards.py : the DM box main electronics on four ElectroCookie snappable boards.

Board model (measured from Dan's photo of the copper side, 2026-10-25):
  19 columns x 17 rows. Row 0 and row 16 are one 15-hole rail each (columns 2-16).
  Rows 1-15 are vertical 3-hole strips in five bands (rows 1-3, 4-6, 7-9, 10-12, 13-15).
  The four corner strips (columns 0 and 18 in the top and bottom band) have 2 holes.
Convention on every board: top rail = 3V3, bottom rail = GND.

The script builds every board, then CHECKS it: it traces strips, rails, solder bridges, jumpers and
board-to-board wires into nets and compares them with the intended netlist (opens and shorts), and
checks that no two JST housings overlap. Then it draws the page.

    python gen_cookie_boards.py  ->  cookie_boards.html (next to this file)
"""
from pathlib import Path
import sys

NC, NR = 19, 17
RAIL_COLS = range(2, 17)


def hole_exists(c, r):
    if not (0 <= c < NC and 0 <= r < NR):
        return False
    if r in (0, 16):
        return c in RAIL_COLS
    if c in (0, 18) and r in (1, 15):
        return False
    return True


def strip_of(c, r):
    if r == 0:
        return ("rail", 0)
    if r == 16:
        return ("rail", 16)
    return ("strip", c, (r - 1) // 3)


# --------------------------------------------------------------------------- board container
class Board:
    def __init__(self, key, title, role):
        self.key, self.title, self.role = key, title, role
        self.parts = []      # dict(ref, kind, pins{name:(c,r)}, body(c0,r0,c1,r1), label, internal[[pin,pin]])
        self.headers = []    # dict(ref, name, pins[(name,(c,r))], vertical, rect)
        self.bridges = []    # ((c,r),(c,r))
        self.jumpers = []    # dict(pts, side, net_hint)
        self.res = []        # dict(ref, a, b, value)
        self.ports = []      # dict(hole, net, peer)  board-to-board wire ends

    def part(self, ref, kind, pins, body, label, internal=(), notch=None, pin1=None):
        self.parts.append(dict(ref=ref, kind=kind, pins=pins, body=body, label=label, internal=list(internal),
                               notch=notch, pin1=pin1))

    def header(self, ref, name, pins, vertical):
        cs = [p[1][0] for p in pins]
        rs = [p[1][1] for p in pins]
        n = len(pins)
        L = ((n - 1) * 2.5 + 4.9) / 2.54 / 2     # half length along the pin row, in holes
        D = 5.75 / 2.54 / 2                       # half depth across it
        cc, rc = sum(cs) / n, sum(rs) / n
        rect = (cc - D, rc - L, cc + D, rc + L) if vertical else (cc - L, rc - D, cc + L, rc + D)
        self.headers.append(dict(ref=ref, name=name, pins=pins, vertical=vertical, rect=rect))

    def bridge(self, a, b):
        self.bridges.append((a, b))

    def bus(self, c, rows_from, rows_to):
        """Bridge column c across every band gap between rows_from and rows_to."""
        for gap in (3, 6, 9, 12):
            if rows_from <= gap and gap + 1 <= rows_to:
                self.bridge((c, gap), (c, gap + 1))

    def jumper(self, pts, side="front", label="", label_t=0.5):
        self.jumpers.append(dict(pts=pts, side=side, label=label, label_t=label_t))

    def resistor(self, ref, a, b, value):
        self.res.append(dict(ref=ref, a=a, b=b, value=value))

    def port(self, hole, net, peer, side="front"):
        self.ports.append(dict(hole=hole, net=net, peer=peer, side=side))


boards = {}
LINKS = []   # ((boardkey, hole), (boardkey, hole), net)


def link(a, ha, b, hb, net, side_a="front", side_b="front"):
    boards[a].port(ha, net, b, side_a)
    boards[b].port(hb, net, a, side_b)
    LINKS.append(((a, ha), (b, hb), net))


# =========================================================================== BOARD A: ESP32
A = Board("A", "Board A · ESP32", "Brain, USB power, switches, ROLL")
boards["A"] = A
ESP_TOP = ["D23", "D22", "TX0", "RX0", "D21", "D19", "D18", "D5", "TX2", "RX2", "D4", "D2", "D15", "GND", "3V3"]
ESP_BOT = ["EN", "VP", "VN", "D34", "D35", "D32", "D33", "D25", "D26", "D27", "D14", "D12", "D13", "GND", "VIN"]
esp = {}
for i, n in enumerate(ESP_TOP):
    esp[("T", n)] = (2 + i, 3)
for i, n in enumerate(ESP_BOT):
    esp[("B", n)] = (2 + i, 13)
esp_pins = {f"{'t' if k[0]=='T' else 'b'}.{k[1]}": v for k, v in esp.items()}
A.part("U1", "esp", esp_pins, (-1.6, 2.4, 18.6, 13.6), "ESP32 DevKit V1",
       internal=[["t.GND", "b.GND"]])
A.bridge((16, 0), (16, 1))          # 3V3 pin -> top rail
A.bridge((15, 15), (15, 16))        # GND pin -> bottom rail
A.header("J1", "USB in", [("GND", (16, 16)), ("5V", (16, 15))], True)
A.header("J2", "Switch 1", [("GND", (13, 16)), ("SIG", (13, 15))], True)
A.header("J3", "Switch 2", [("GND", (10, 16)), ("SIG", (10, 15))], True)
A.header("J4", "Switch 3", [("GND", (7, 16)), ("SIG", (7, 15))], True)
A.header("J5", "Switch 4", [("3V3", (8, 0)), ("SIG", (8, 1))], True)
A.header("J6", "ROLL", [("3V3", (11, 0)), ("SIG", (11, 1))], True)

# =========================================================================== BOARD B: mux
B = Board("B", "Board B · HW-617 mux", "I2C mux, pull-ups, player LEDs")
boards["B"] = B
MUX_TOP = ["SC7", "SD7", "SC6", "SD6", "SC5", "SD5", "SC4", "SD4", "SC3", "SD3", "SC2", "SD2"]
MUX_BOT = ["VIN", "GND", "SDA", "SCL", "RST", "A0", "A1", "A2", "SD0", "SC0", "SD1", "SC1"]
mux = {n: (4 + i, 6) for i, n in enumerate(MUX_TOP)}
mux.update({n: (4 + i, 13) for i, n in enumerate(MUX_BOT)})
B.part("U2", "mux", mux, (3.35, 5.35, 15.65, 13.65), "HW-617 · PCA9548A")
B.bridge((3, 0), (3, 1))
B.bus(3, 1, 15)                      # column 3 = 3V3 the full height
B.bridge((3, 13), (4, 13))           # mux VIN onto the column-3 bus
B.bridge((5, 15), (5, 16))           # mux GND -> bottom rail
B.resistor("R1", (3, 14), (6, 14), "2k2")   # SDA pull-up
B.resistor("R2", (3, 15), (7, 15), "2k2")   # SCL pull-up
for ref, n, c in (("J7", "LED 1", 5), ("J8", "LED 2", 8), ("J9", "LED 3", 11), ("J10", "LED 4", 14)):
    B.header(ref, n, [("A", (c, 0)), ("K", (c, 1))], True)

# =========================================================================== BOARD C: OLED headers
C = Board("C", "Board C · OLED headers", "Five display cables")
boards["C"] = C
for c in (2, 7):
    C.bus(c, 1, 15)
    C.bridge((c, 15), (c, 16))                       # GND column
    C.bridge((c + 1, 0), (c + 1, 1))
    C.bus(c + 1, 1, 15)                               # 3V3 column
C.bridge((12, 15), (12, 16))
C.bridge((13, 0), (13, 1))
C.bus(13, 1, 15)
OLED = [("J11", "OLED X", 2, 15), ("J12", "OLED Y", 7, 15), ("J13", "OLED Z", 12, 15),
        ("J14", "OLED MAX", 2, 1), ("J15", "OLED DAMAGE", 7, 1)]
for ref, n, c, r in OLED:
    C.header(ref, n, [("GND", (c, r)), ("VCC", (c + 1, r)), ("SCL", (c + 2, r)), ("SDA", (c + 3, r))], False)

# =========================================================================== BOARD D: Wombats + encoders
D = Board("D", "Board D · Serial Wombats", "Encoder decoding and encoder cables")
boards["D"] = D
# SW4B is a DIP-8 (Dan's pinout card, 2026-10-26): seen from above with the notch at the top, pin 1
# VDD top-left, then SDA, SCL, WP0 down the left side; WP1, WP2, WP3, GND up the right side.
# Mounted NOTCH RIGHT, so the top row reads WP0 SCL SDA VDD and the bottom row WP1 WP2 WP3 GND,
# and VDD sits directly above GND in column c+3. (v2 had this mirrored: it was the copper-side view.)
# Each chip at column c drives one top header (cols c-3..c) and one bottom header (cols c-1..c+2):
#   c-3  GND bus, full height          c-2  3V3 bus, full height
#   c-1  WP1 sideways into this column, up to the top header's CLK; bottom band = bottom header GND
#   c    WP0 up to the top header's DT; bottom band = bottom header 3V3 (short jumper from c-2)
#   c+1  WP2 down to the bottom CLK    c+2  WP3 down to the bottom DT
#   c+3  VDD up to the 3V3 rail, GND down to the GND rail
SW4B_PINS = ["VDD", "SDA", "SCL", "WP0", "WP1", "WP2", "WP3", "GND"]   # package pins 1..8, from the card


def dip8(names, c, top, notch):
    """Pin holes of a DIP-8 lying across a band gap (rows top and top+3), seen from the component side.
    DIP pins count anticlockwise from above: notch right puts pin 1 top-right, 1-4 run left along
    the top row and 5-8 run right along the bottom row; notch left is that turned 180 degrees."""
    if notch == "right":
        holes = [(c + 3 - i, top) for i in range(4)] + [(c + i, top + 3) for i in range(4)]
    else:
        holes = [(c + i, top + 3) for i in range(4)] + [(c + 3 - i, top) for i in range(4)]
    return dict(zip(names, holes))


for k, c, top, bot in ((1, 5, ("J18", "Encoder Z"), ("J16", "Encoder X")),
                       (2, 13, ("J19", "Encoder MAX"), ("J17", "Encoder Y"))):
    pins = dip8(SW4B_PINS, c, 6, "right")
    assert pins == {"WP0": (c, 6), "SCL": (c + 1, 6), "SDA": (c + 2, 6), "VDD": (c + 3, 6),
                    "WP1": (c, 9), "WP2": (c + 1, 9), "WP3": (c + 2, 9), "GND": (c + 3, 9)}
    D.part(f"U{2+k}", "dip", pins, (c - 0.35, 6.3, c + 3.35, 8.7), f"SW4B #{k}", notch="right", pin1="VDD")
    D.header(top[0], top[1], [("GND", (c - 3, 1)), ("3V3", (c - 2, 1)), ("CLK", (c - 1, 1)), ("DT", (c, 1))], False)
    D.header(bot[0], bot[1], [("GND", (c - 1, 15)), ("3V3", (c, 15)), ("CLK", (c + 1, 15)), ("DT", (c + 2, 15))], False)
    D.bus(c - 3, 1, 15)
    D.bridge((c - 3, 15), (c - 3, 16))       # GND column
    D.bridge((c - 2, 0), (c - 2, 1))
    D.bus(c - 2, 1, 15)                      # 3V3 column
    D.bridge((c - 1, 8), (c, 8))             # WP1 sideways (copper side, under the socket)
    D.bus(c - 1, 1, 9)                       # ... and up to the top CLK
    D.bridge((c - 1, 15), (c - 1, 16))       # bottom header GND
    D.bridge((c, 3), (c, 4))                 # WP0 up to the top DT
    D.bus(c + 1, 7, 15)                      # WP2 down to the bottom CLK
    D.bus(c + 2, 7, 15)                      # WP3 down to the bottom DT
    D.bridge((c + 3, 3), (c + 3, 4))
    D.bridge((c + 3, 0), (c + 3, 1))         # VDD up to the 3V3 rail
    D.bus(c + 3, 7, 15)
    D.bridge((c + 3, 15), (c + 3, 16))       # GND down to the GND rail
    # Every jumper is one wire with a solder joint at each END only; corners sit between holes.
    D.jumper([(c - 2, 13), (c - 2, 12.5), (c, 12.5), (c, 13)], label="3V3")
D.jumper([(7, 4), (7, 4.5), (15, 4.5), (15, 4)], label="SDA")
D.jumper([(6, 5), (6, 5.5), (14, 5.5), (14, 5)], label="SCL")

# =========================================================================== board-to-board wires
link("A", (2, 0), "B", (2, 0), "3V3")
link("A", (2, 16), "B", (2, 16), "GND")
link("A", (3, 0), "C", (16, 0), "3V3")
link("A", (3, 16), "C", (16, 16), "GND")
link("A", (4, 0), "D", (7, 0), "3V3")
link("A", (4, 16), "D", (9, 16), "GND")
link("A", (6, 1), "B", (6, 15), "SDA")
link("A", (3, 1), "B", (7, 14), "SCL")
link("A", (6, 2), "D", (7, 5), "SDA")
link("A", (3, 2), "D", (6, 4), "SCL")
link("A", (2, 2), "B", (5, 3), "LED1")
link("A", (7, 2), "B", (8, 3), "LED2", side_a="back")
link("A", (10, 2), "B", (11, 3), "LED3", side_a="back")
link("A", (12, 2), "B", (14, 3), "LED4", side_a="back")
for ch, (sda, scl), (hdr, c, r) in (
        (0, ((12, 15), (13, 15)), ("X", 2, 15)), (1, ((14, 15), (15, 15)), ("Y", 7, 15)),
        (2, ((15, 4), (14, 4)), ("Z", 12, 15)), (3, ((13, 4), (12, 4)), ("MAX", 2, 1)),
        (4, ((11, 4), (10, 4)), ("DAMAGE", 7, 1))):
    land = 13 if r == 15 else 3
    link("B", sda, "C", (c + 3, land), f"{hdr}_SDA")
    link("B", scl, "C", (c + 2, land), f"{hdr}_SCL")

# =========================================================================== intended netlist
NETS = {
    "3V3": ["A.U1.t.3V3", "A.J5.3V3", "A.J6.3V3", "B.U2.VIN", "B.R1.1", "B.R2.1",
            "B.J7.A", "B.J8.A", "B.J9.A", "B.J10.A",
            "C.J11.VCC", "C.J12.VCC", "C.J13.VCC", "C.J14.VCC", "C.J15.VCC",
            "D.J16.3V3", "D.J17.3V3", "D.J18.3V3", "D.J19.3V3", "D.U3.VDD", "D.U4.VDD"],
    "GND": ["A.U1.t.GND", "A.U1.b.GND", "A.J1.GND", "A.J2.GND", "A.J3.GND", "A.J4.GND", "B.U2.GND",
            "C.J11.GND", "C.J12.GND", "C.J13.GND", "C.J14.GND", "C.J15.GND",
            "D.J16.GND", "D.J17.GND", "D.J18.GND", "D.J19.GND", "D.U3.GND", "D.U4.GND"],
    "5V": ["A.U1.b.VIN", "A.J1.5V"],
    "SDA": ["A.U1.t.D21", "B.U2.SDA", "B.R1.2", "D.U3.SDA", "D.U4.SDA"],
    "SCL": ["A.U1.t.D22", "B.U2.SCL", "B.R2.2", "D.U3.SCL", "D.U4.SCL"],
    "SW1": ["A.U1.b.D12", "A.J2.SIG"], "SW2": ["A.U1.b.D26", "A.J3.SIG"],
    "SW3": ["A.U1.b.D32", "A.J4.SIG"], "SW4": ["A.U1.t.D18", "A.J5.SIG"],
    "ROLL": ["A.U1.t.RX2", "A.J6.SIG"],
    "LED1": ["A.U1.t.D23", "B.J7.K"], "LED2": ["A.U1.t.D19", "B.J8.K"],
    "LED3": ["A.U1.t.TX2", "B.J9.K"], "LED4": ["A.U1.t.D4", "B.J10.K"],
    "X_SDA": ["B.U2.SD0", "C.J11.SDA"], "X_SCL": ["B.U2.SC0", "C.J11.SCL"],
    "Y_SDA": ["B.U2.SD1", "C.J12.SDA"], "Y_SCL": ["B.U2.SC1", "C.J12.SCL"],
    "Z_SDA": ["B.U2.SD2", "C.J13.SDA"], "Z_SCL": ["B.U2.SC2", "C.J13.SCL"],
    "MAX_SDA": ["B.U2.SD3", "C.J14.SDA"], "MAX_SCL": ["B.U2.SC3", "C.J14.SCL"],
    "DAMAGE_SDA": ["B.U2.SD4", "C.J15.SDA"], "DAMAGE_SCL": ["B.U2.SC4", "C.J15.SCL"],
    "X_CLK": ["D.U3.WP2", "D.J16.CLK"], "X_DT": ["D.U3.WP3", "D.J16.DT"],
    "Y_CLK": ["D.U4.WP2", "D.J17.CLK"], "Y_DT": ["D.U4.WP3", "D.J17.DT"],
    "Z_CLK": ["D.U3.WP1", "D.J18.CLK"], "Z_DT": ["D.U3.WP0", "D.J18.DT"],
    "MAX_CLK": ["D.U4.WP1", "D.J19.CLK"], "MAX_DT": ["D.U4.WP0", "D.J19.DT"],
    # (encoder map unchanged from v2: same Wombat pin, same header, only the copper moved)
}


# =========================================================================== checker
def check():
    errs = []
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    def H(bk, h):
        if not hole_exists(*h):
            errs.append(f"{bk}: no hole at {h}")
        return (bk, strip_of(*h))

    pin_node = {}
    occupied = {}
    for bk, b in boards.items():
        def occupy(h, who):
            k = (bk, h)
            if k in occupied:
                errs.append(f"{bk}: hole {h} used by {occupied[k]} and {who}")
            occupied[k] = who
        for p in b.parts:
            for n, h in p["pins"].items():
                pin_node[f"{bk}.{p['ref']}.{n}"] = H(bk, h)
                occupy(h, f"{p['ref']}.{n}")
            for grp in p["internal"]:
                for n in grp[1:]:
                    union(H(bk, p["pins"][grp[0]]), H(bk, p["pins"][n]))
        for hd in b.headers:
            for n, h in hd["pins"]:
                pin_node[f"{bk}.{hd['ref']}.{n}"] = H(bk, h)
                occupy(h, f"{hd['ref']}.{n}")
        for r in b.res:
            pin_node[f"{bk}.{r['ref']}.1"] = H(bk, r["a"])
            pin_node[f"{bk}.{r['ref']}.2"] = H(bk, r["b"])
        for a, c in b.bridges:
            if abs(a[0] - c[0]) + abs(a[1] - c[1]) != 1:
                errs.append(f"{bk}: bridge {a}-{c} is not between neighbouring holes")
            union(H(bk, a), H(bk, c))
        for j in b.jumpers:
            a, z = j["pts"][0], j["pts"][-1]
            for p in j["pts"][1:-1]:
                if float(p[0]).is_integer() and float(p[1]).is_integer():
                    errs.append(f"{bk}: jumper {j['label']} bends on hole {p}; bend between holes")
            if j["side"] == "front":
                for e in (a, z):
                    for p in b.parts:
                        x0, y0, x1, y1 = p["body"]
                        if x0 < e[0] < x1 and y0 < e[1] < y1:
                            errs.append(f"{bk}: jumper {j['label']} end {e} is under {p['ref']}")
                    for hd in b.headers:
                        x0, y0, x1, y1 = hd["rect"]
                        if x0 < e[0] < x1 and y0 < e[1] < y1 and e not in [q for _, q in hd["pins"]]:
                            errs.append(f"{bk}: jumper {j['label']} end {e} is under {hd['ref']}")
            union(H(bk, a), H(bk, z))
        # housings must not overlap each other or a part body
        rects = [(hd["ref"], hd["rect"]) for hd in b.headers]
        for i in range(len(rects)):
            for k in range(i + 1, len(rects)):
                (n1, r1), (n2, r2) = rects[i], rects[k]
                if r1[0] < r2[2] and r2[0] < r1[2] and r1[1] < r2[3] and r2[1] < r1[3]:
                    errs.append(f"{bk}: housings {n1} and {n2} overlap")
            for p in b.parts:
                bd = p["body"]
                r1 = rects[i][1]
                if r1[0] < bd[2] and bd[0] < r1[2] and r1[1] < bd[3] and bd[1] < r1[3]:
                    errs.append(f"{bk}: housing {rects[i][0]} overlaps {p['ref']}")
    for (a, ha), (c, hc), net in LINKS:
        union(H(a, ha), H(c, hc))

    roots = {}
    for pin, node in pin_node.items():
        roots.setdefault(find(node), set()).add(pin)
    want = {net: set(p) for net, p in NETS.items()}
    for net, pins in want.items():
        missing = [p for p in pins if p not in pin_node]
        if missing:
            errs.append(f"net {net}: unknown pins {missing}")
            continue
        rs = {find(pin_node[p]) for p in pins}
        if len(rs) > 1:
            groups = [sorted(p for p in pins if find(pin_node[p]) == r) for r in rs]
            errs.append(f"OPEN in {net}: {groups}")
    for r, pins in roots.items():
        if len(pins) < 2:
            continue
        nets = {net for net, ps in want.items() if pins & ps}
        extra = pins - set().union(*[want[n] for n in nets]) if nets else pins
        if len(nets) > 1:
            errs.append(f"SHORT between {sorted(nets)}")
        elif extra:
            errs.append(f"unintended connection {sorted(extra)} on {sorted(nets) or 'nothing'}")
    return errs


errs = check()
if errs:
    print("CHECK FAILED")
    for e in errs:
        print("  " + e)
    sys.exit(1)
n_pins = sum(len(v) for v in NETS.values())
n_bridges = sum(len(b.bridges) for b in boards.values())
n_jump = sum(len(b.jumpers) for b in boards.values())
print(f"check OK: {len(NETS)} nets, {n_pins} pin connections, {n_bridges} bridges, "
      f"{n_jump} on-board jumpers, {len(LINKS)} board-to-board wires")

# =========================================================================== drawing
P = 22


def draw_board(b, ox, oy):
    o = []
    X = lambda c: ox + 20 + c * P + P / 2
    Y = lambda r: oy + 46 + r * P + P / 2
    W, Ht = NC * P + 40, NR * P + 64
    o.append(f'<rect class="pcb" x="{ox}" y="{oy+26}" width="{W}" height="{NR*P+40}" rx="8"/>')
    o.append(f'<text class="bt" x="{ox}" y="{oy+14}">{b.title}</text>')
    o.append(f'<text class="br" x="{ox+W}" y="{oy+14}" text-anchor="end">{b.role}</text>')
    # copper: rails and strips
    for r, cls in ((0, "cu3"), (16, "cug")):
        o.append(f'<line class="cu {cls}" x1="{X(2)}" y1="{Y(r)}" x2="{X(16)}" y2="{Y(r)}"/>')
    for c in range(NC):
        for band in range(5):
            rs = [r for r in range(band * 3 + 1, band * 3 + 4) if hole_exists(c, r)]
            o.append(f'<line class="cu" x1="{X(c)}" y1="{Y(rs[0])}" x2="{X(c)}" y2="{Y(rs[-1])}"/>')
    for (mc, mr) in ((0, 0), (18, 0), (0, 16), (18, 16)):
        o.append(f'<circle class="mhole" cx="{X(mc)}" cy="{Y(mr)}" r="5"/>')
    for c in range(NC):
        for r in range(NR):
            if hole_exists(c, r):
                o.append(f'<circle class="hole" cx="{X(c)}" cy="{Y(r)}" r="3"/>')
    o.append(f'<text class="rail3" x="{X(17)+4}" y="{Y(0)+3}">3V3</text>')
    o.append(f'<text class="railg" x="{X(17)+4}" y="{Y(16)+3}">GND</text>')
    # bridges (copper side)
    for a, c in b.bridges:
        o.append(f'<line class="bridge" x1="{X(a[0])}" y1="{Y(a[1])}" x2="{X(c[0])}" y2="{Y(c[1])}"/>')
    # part bodies
    for p in b.parts:
        c0, r0, c1, r1 = p["body"]
        x0, y0 = X(c0) - P / 2 + P / 2, Y(r0) - P / 2 + P / 2
        o.append(f'<rect class="body {p["kind"]}" x="{X(c0)-0:.1f}" y="{Y(r0):.1f}" '
                 f'width="{(c1-c0)*P:.1f}" height="{(r1-r0)*P:.1f}" rx="4"/>')
        cx, cy = X((c0 + c1) / 2), Y((r0 + r1) / 2)
        if p["notch"]:
            nx = X(c1) if p["notch"] == "right" else X(c0)
            sweep = 0 if p["notch"] == "right" else 1
            o.append(f'<path class="notch" d="M{nx:.1f},{cy-6:.1f} A6,6 0 0 {sweep} {nx:.1f},{cy+6:.1f}"/>')
        if p["pin1"]:
            pc, pr = p["pins"][p["pin1"]]
            o.append(f'<circle class="pin1" cx="{X(pc):.1f}" cy="{Y(pr)+P*0.62:.1f}" r="2.6"/>')
        o.append(f'<text class="bl {p["kind"]}t" x="{cx:.1f}" y="{cy+4:.1f}" text-anchor="middle">{p["label"]}</text>')
        for n, (c, r) in p["pins"].items():
            nm = n.split(".")[-1]
            o.append(f'<rect class="pad" x="{X(c)-4.5}" y="{Y(r)-4.5}" width="9" height="9" rx="1.5"/>')
            if p["kind"] in ("esp", "mux"):
                down = r < (r0 + r1) / 2
                o.append(f'<text class="pl" x="{X(c):.1f}" y="{Y(r)+(9 if down else -9):.1f}" '
                         f'text-anchor="{"start" if down else "end"}" '
                         f'transform="rotate(90 {X(c):.1f} {Y(r)+(9 if down else -9):.1f})">{nm}</text>')
            else:
                up = r < (r0 + r1) / 2
                o.append(f'<text class="pl dipl" x="{X(c):.1f}" y="{Y(r)+(13 if up else -8):.1f}" '
                         f'text-anchor="middle">{nm}</text>')
    # resistors
    for rr in b.res:
        (ca, ra), (cb, rb) = rr["a"], rr["b"]
        o.append(f'<line class="lead" x1="{X(ca)}" y1="{Y(ra)}" x2="{X(cb)}" y2="{Y(rb)}"/>')
        mx, my = (X(ca) + X(cb)) / 2, (Y(ra) + Y(rb)) / 2
        o.append(f'<rect class="res" x="{mx-15}" y="{my-5}" width="30" height="10" rx="4"/>')
        o.append(f'<text class="rv" x="{mx}" y="{my+3}" text-anchor="middle">{rr["value"]}</text>')
    # jumpers
    for j in b.jumpers:
        d = " ".join(f"{X(c)},{Y(r)}" for c, r in j["pts"])
        cls = "jb" if j["side"] == "back" else "jf"
        o.append(f'<polyline class="jh" points="{d}"/><polyline class="{cls}" points="{d}"/>')
        for c, r in (j["pts"][0], j["pts"][-1]):
            o.append(f'<circle class="{cls}e" cx="{X(c)}" cy="{Y(r)}" r="4.2"/>')
    for j in b.jumpers:
        if not j["label"]:
            continue
        segs = list(zip(j["pts"], j["pts"][1:]))
        (c0, r0), (c1, r1) = max(segs, key=lambda sg: abs(sg[0][0] - sg[1][0]) + abs(sg[0][1] - sg[1][1]))
        t = j["label_t"]
        mx, my = X(c0 + (c1 - c0) * t), Y(r0 + (r1 - r0) * t)
        cls = "jbl" if j["side"] == "back" else "jfl"
        o.append(f'<text class="{cls}" x="{mx:.1f}" y="{my+3:.1f}" text-anchor="middle">{j["label"]}</text>')
    # headers
    for hd in b.headers:
        c0, r0, c1, r1 = hd["rect"]
        o.append(f'<rect class="jst" x="{X(c0)-0:.1f}" y="{Y(r0):.1f}" width="{(c1-c0)*P:.1f}" '
                 f'height="{(r1-r0)*P:.1f}" rx="3"/>')
        for i, (n, (c, r)) in enumerate(hd["pins"]):
            o.append(f'<rect class="hpad{" p1" if i==0 else ""}" x="{X(c)-4.5}" y="{Y(r)-4.5}" width="9" height="9" rx="1.5"/>')
            if hd["vertical"]:
                o.append(f'<text class="hl" x="{X(c)+8}" y="{Y(r)+3}">{n}</text>')
            else:
                top = r < 8
                o.append(f'<text class="hl" x="{X(c)}" y="{Y(r)+(17 if top else -11)}" text-anchor="middle">{n}</text>')
        ccx = (c0 + c1) / 2
        if hd["vertical"]:
            top = hd["pins"][0][1][1] < 8
            ty = Y(r0) - 6 if top else Y(r1) + 14
            o.append(f'<text class="hn" x="{X(ccx):.1f}" y="{ty:.1f}" text-anchor="middle">{hd["ref"]} {hd["name"]}</text>')
        else:
            top = hd["pins"][0][1][1] < 8
            ty = Y(r0) - 4 if top else Y(r1) + 13
            o.append(f'<text class="hn" x="{X(ccx):.1f}" y="{ty:.1f}" text-anchor="middle">{hd["ref"]} {hd["name"]}</text>')
    # board-to-board ports
    for pt in b.ports:
        c, r = pt["hole"]
        o.append(f'<circle class="port{" pback" if pt["side"]=="back" else ""}" cx="{X(c)}" cy="{Y(r)}" r="5.5"/>')
        up = r <= 8
        tx, ty = X(c) + 3, Y(r) + (-8 if up else 8)
        o.append(f'<text class="pt" x="{tx}" y="{ty}" text-anchor="start" '
                 f'transform="rotate({-90 if up else 90} {tx} {ty})">{pt["peer"]}·{pt["net"].replace("_", " ")}</text>')
    return "".join(o), W, NR * P + 70


svgs = []
gx, gy = 30, 20
cells = []
for i, k in enumerate("ABCD"):
    col, row = i % 2, i // 2
    s, w, h = draw_board(boards[k], gx + col * 520, gy + row * 470)
    cells.append(s)
svg = (f'<svg viewBox="0 0 1060 960" role="img" aria-label="Four ElectroCookie boards, hole for hole: '
       f'A carries the ESP32, B the mux, C the five OLED headers, D the two Serial Wombats and encoder headers.">'
       + "".join(cells) + "</svg>")

rows = "".join(f"<tr><td>{a}</td><td><code>{ha[0]},{ha[1]}</code></td><td>{b}</td><td><code>{hb[0]},{hb[1]}</code></td>"
               f"<td>{net.replace('_', ' ')}</td></tr>" for (a, ha), (b, hb), net in LINKS)
page = Path(__file__).with_name("cookie_boards.template.html").read_text(encoding="utf-8")
jrows = "".join(f"<tr><td>{bk}</td><td><code>{j['pts'][0][0]},{j['pts'][0][1]}</code></td>"
                f"<td><code>{j['pts'][-1][0]},{j['pts'][-1][1]}</code></td>"
                f"<td>{'copper' if j['side'] == 'back' else 'component'}</td><td>{j['label']}</td></tr>"
                for bk, b in boards.items() for j in b.jumpers)
page = page.replace("<!--SVG-->", svg).replace("<!--LINKS-->", rows).replace("<!--JUMPERS-->", jrows)
page = page.replace("<!--STATS-->", f"{len(NETS)} nets and {n_pins} pin connections traced: no opens, no shorts, "
                    f"no overlapping housings. {n_bridges} solder bridges, {n_jump} on-board jumpers, "
                    f"{len(LINKS)} board-to-board wires.")
Path(__file__).with_name("cookie_boards.html").write_text(page, encoding="utf-8")
print("wrote cookie_boards.html")
