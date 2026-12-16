"""DM damage box MASTER board (the ESP-NOW controller): the single source of truth.

Replaces the four ElectroCookie perfboards (../wiring_layout/gen_cookie_boards.py, v3) with one PCB.
Same parts as the cookie boards: ESP32 DevKit V1 (30 pin) and the HW-617 (PCA9548A) mux on female
sockets, two Serial Wombat 4Bs in DIP-8 sockets, 2k2 I2C pull-ups, 100R LED resistors, JST-XH 2.5 mm
headers J1-J19 (numbering and pin order kept from v3). Every resistor, capacitor and LED is SMD (0805 / 0603
JLCPCB basic parts; his call, 2026-10-30: "resistors soldered SMD style", capacitors "SMD mounted to the board"),
and JLCPCB fits the through-hole sockets and headers as well (his yes, same day): Dan solders nothing, he
plugs the DevKit, the HW-617 and the two Wombat chips into their sockets.

Changes from the cookie boards (2026-10-30):
  * SDA on D21 (the hand-built board had it on D19 by accident; Dan moved that wire to D21 on 2026-10-31).
  * The LED resistors sit on the board (R3-R6) instead of at the LED end of each cable.
  * Each Wombat sits on its OWN mux channel (ch5, ch6) with its own 2k2 pull-ups (R7-R10), so the two
    chips may carry any address, even the same one. On the cookie boards both shared the main bus and
    had to differ (the paint marks that told them apart washed off in IPA).
  * Power you can see (his ask): J1 marked 5V POWER IN, a green LED on 5V IN (D1) and a red one on 3V3 (D2).
  * Capacitors: 100n at each Wombat's VDD (C1, C2), 10u on 5V in (C3), 10u on 3V3 at the OLED fan-out (C4).

Board: 100 x 100 mm, origin top-left, x right, y down, seen from the top.
"""

BOARD_W, BOARD_H = 100.0, 100.0
PROJECT = "dmbox_master"

KICAD_FP = "C:/Program Files/KiCad/10.0/share/kicad/footprints"
FP_XH2 = "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"
FP_XH4 = "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical"
FP_DIP8 = "Package_DIP:DIP-8_W7.62mm_Socket_LongPads"
# SMD parts: JLCPCB's own footprints (easyeda2kicad), so the placement file needs no rotation fixes
FP_R = "jlc:R0805"
FP_C = "jlc:C0805"
FP_LED_RED = "jlc:LED-SMD_L1.6-W0.8-R-RD"   # C2286 KT-0603R (the player board's link LED)
FP_LED_GREEN = "jlc:LED0603-RD"             # C12624 KENTO KT-0603G (C72043 out of stock 2026-10-30)
LCSC = {"2k2": "C17520", "100R": "C17408", "1k": "C17513", "100n": "C49678", "10u": "C15850",
        "red": "C2286", "green": "C12624"}
# LED pad numbers by pin, from the JLCPCB symbols (lib/jlc.kicad_sym, asserted in check_netlist.py):
# the two parts number their pads OPPOSITE ways round.
LED_PINS = {"C2286": {"A": "1", "K": "2"}, "C12624": {"A": "2", "K": "1"}}
FP_MH = "MountingHole:MountingHole_3.2mm_M3"
FP_TP = "TestPoint:TestPoint_THTPad_D2.0mm_Drill1.0mm"
FP_DEVKIT = "master:ESP32_DevKitV1_30pin_Sockets"
FP_HW617 = "master:HW617_PCA9548A_Sockets"

# ---- physical pinouts (pad number = position in these lists, 1-based) ------------------------------
# ESP32 DevKit V1 30-pin, seen from above with the antenna pointing UP: the EN row is on the left,
# the D23 row on the right, both read from the antenna end (same as ../pcb/design.py, proven on the
# player board, and the cookie board A drawing).
DEVKIT_EN_ROW = ["EN", "VP", "VN", "D34", "D35", "D32", "D33", "D25", "D26", "D27", "D14", "D12", "D13", "GND", "VIN"]
DEVKIT_D23_ROW = ["D23", "D22", "TX0", "RX0", "D21", "D19", "D18", "D5", "TX2", "RX2", "D4", "D2", "D15", "GND", "3V3"]
DEVKIT_PINS = DEVKIT_EN_ROW + DEVKIT_D23_ROW                     # pads 1-15, 16-30
DEVKIT_ROW_SPACING = 25.4                                         # proven: player board J2/J3, cookie board A

# HW-617, seen from above with its labels upright (Dan's photo 2026-10-25, cookie board B drawing):
# bottom row and top row, each read left to right.
HW617_BOTTOM = ["VIN", "GND", "SDA", "SCL", "RST", "A0", "A1", "A2", "SD0", "SC0", "SD1", "SC1"]
HW617_TOP = ["SC7", "SD7", "SC6", "SD6", "SC5", "SD5", "SC4", "SD4", "SC3", "SD3", "SC2", "SD2"]
HW617_PINS = HW617_BOTTOM + HW617_TOP                             # pads 1-12, 13-24
HW617_ROW_SPACING = 7 * 2.54   # 0.7 in, as on cookie board B (rows 6 and 13); Dan confirmed 2026-10-30

# Serial Wombat 4B, DIP-8, package pins 1-8 (Dan's pinout card, verified 2026-10-26).
SW4B_PINS = ["VDD", "SDA", "SCL", "WP0", "WP1", "WP2", "WP3", "GND"]


def pad(names, name, nth=1):
    """1-based pad number of the nth pin called `name`."""
    hits = [i + 1 for i, n in enumerate(names) if n == name]
    return str(hits[nth - 1])


def dk(name, nth=1):
    return pad(DEVKIT_PINS, name, nth)


def mx(name):
    return pad(HW617_PINS, name)


def wb(name):
    return pad(SW4B_PINS, name)


# ---- parts ------------------------------------------------------------------------------------------
# kind picks the schematic symbol; pins = {pad: net}; at = footprint origin (pad 1 for stock footprints,
# the centre of the pin field for U1/U2); rot in degrees, KiCad convention (counter-clockwise).
# label = (text, side) for connectors: the side of the housing the silkscreen goes on.
PARTS = []


def part(ref, value, fp, kind, pins, at, rot=0, names=None, label=None, block="", tag=None):
    """tag = (text, dx, dy, rot): silkscreen text for a small SMD part, offset from its centre."""
    lcsc = LCSC.get(value) if kind in ("res", "cap") else None
    PARTS.append(dict(ref=ref, value=value, fp=fp, kind=kind, pins=pins, at=at, rot=rot,
                      names=names, label=label, block=block, lcsc=lcsc, tag=tag))


def smd_r(ref, value, a, b, at, rot, block, tag):
    part(ref, value, FP_R, "res", {"1": a, "2": b}, at, rot, block=block, tag=tag)


def smd_c(ref, value, a, b, at, rot, block, tag):
    part(ref, value, FP_C, "cap", {"1": a, "2": b}, at, rot, block=block, tag=tag)


def led(ref, colour, anode, cathode, at, block, tag):
    lcsc = LCSC[colour]
    fp = FP_LED_RED if colour == "red" else FP_LED_GREEN
    pins = {LED_PINS[lcsc]["A"]: anode, LED_PINS[lcsc]["K"]: cathode}
    PARTS.append(dict(ref=ref, value=f"{colour} LED", fp=fp, kind="led", pins=pins, at=at, rot=0, names=None,
                      label=None, block=block, lcsc=lcsc, tag=tag,
                      pin_names={v: k for k, v in LED_PINS[lcsc].items()}))


def conn(ref, title, pin_names, nets, at, rot, side, block):
    fp = FP_XH2 if len(pin_names) == 2 else FP_XH4
    part(ref, title, fp, "conn", {str(i + 1): n for i, n in enumerate(nets)}, at, rot,
         names=pin_names, label=(title, side), block=block)


# U1: ESP32 DevKit. Pin map v3 (cookie boards) with SDA back on D21.
U1_NETS = {
    dk("VIN"): "5V", dk("GND", 1): "GND", dk("GND", 2): "GND", dk("3V3"): "3V3",
    dk("D21"): "SDA", dk("D22"): "SCL",
    dk("D12"): "SW1", dk("D26"): "SW2", dk("D32"): "SW3", dk("D18"): "SW4", dk("RX2"): "ROLL",
    dk("D23"): "LED1", dk("D19"): "LED2", dk("TX2"): "LED3", dk("D4"): "LED4",
}
part("U1", "ESP32 DevKit V1 30-pin", FP_DEVKIT, "devkit",
     {str(i + 1): U1_NETS.get(str(i + 1)) for i in range(30)}, (26.78, 22.5), 0, names=DEVKIT_PINS,
     block="ESP32 DevKit (in 2 x 1x15 female sockets)")

# U2: HW-617 mux. Channels 0-4 = OLEDs X, Y, Z, MAX, DAMAGE; 5-6 = Wombat #1, #2; 7 spare.
# A0-A2 left open (the module pulls them down: address 0x70, confirmed on hardware); RST open (pulled up).
U2_NETS = {
    mx("VIN"): "3V3", mx("GND"): "GND", mx("SDA"): "SDA", mx("SCL"): "SCL",
    mx("SD0"): "X_SDA", mx("SC0"): "X_SCL", mx("SD1"): "Y_SDA", mx("SC1"): "Y_SCL",
    mx("SD2"): "Z_SDA", mx("SC2"): "Z_SCL", mx("SD3"): "MAX_SDA", mx("SC3"): "MAX_SCL",
    mx("SD4"): "DAMAGE_SDA", mx("SC4"): "DAMAGE_SCL",
    mx("SD5"): "WB1_SDA", mx("SC5"): "WB1_SCL", mx("SD6"): "WB2_SDA", mx("SC6"): "WB2_SCL",
}
part("U2", "HW-617 PCA9548A", FP_HW617, "hw617",
     {str(i + 1): U2_NETS.get(str(i + 1)) for i in range(24)}, (36.0, 66.0), 0, names=HW617_PINS,
     block="I2C mux (HW-617 in 2 x 1x12 female sockets)")
smd_r("R1", "2k2", "3V3", "SDA", (29.0, 44.0), 0, "I2C mux (HW-617 in 2 x 1x12 female sockets)", ("R1", 3.2, 0, 0))
smd_r("R2", "2k2", "3V3", "SCL", (29.0, 47.0), 0, "I2C mux (HW-617 in 2 x 1x12 female sockets)", ("R2", 3.2, 0, 0))

# U3/U4: Serial Wombat 4B in DIP-8 sockets, notch UP (pin 1 top-left, as the card shows it).
# Encoder map unchanged from cookie v2/v3: X = #1 WP2 CLK / WP3 DT, Z = #1 WP1 CLK / WP0 DT,
# Y = #2 WP2 / WP3, MAX = #2 WP1 / WP0.
for k, ref, (x, y), (ra, rb), enc in ((1, "U3", (64.0, 40.0), ("R7", "R8"), ("X", "Z")),
                                      (2, "U4", (64.0, 62.0), ("R9", "R10"), ("Y", "MAX"))):
    blk = "Encoder decoders (Serial Wombat 4B in DIP-8 sockets)"
    part(ref, f"SW4B #{k}", FP_DIP8, "sw4b",
         {wb("VDD"): "3V3", wb("SDA"): f"WB{k}_SDA", wb("SCL"): f"WB{k}_SCL",
          wb("WP2"): f"{enc[0]}_CLK", wb("WP3"): f"{enc[0]}_DT",
          wb("WP1"): f"{enc[1]}_CLK", wb("WP0"): f"{enc[1]}_DT", wb("GND"): "GND"},
         (x, y), 0, names=SW4B_PINS, block=blk)
    smd_r(ra, "2k2", "3V3", f"WB{k}_SDA", (77.0, y + 2.0), 90, blk, (ra, 0, 2.8, 0))
    smd_r(rb, "2k2", "3V3", f"WB{k}_SCL", (80.0, y + 2.0), 90, blk, (rb, 0, 2.8, 0))
    # decoupling right above the socket, between pin 1 (VDD, left) and pin 8 (GND, right)
    smd_c(f"C{k}", "100n", "3V3", "GND", (x + 3.81, y - 3.0), 0, blk, (f"C{k}", -3.4, 0, 0))

# ---- JST-XH headers (pin 1 first; v3 numbering and order) -------------------------------------------
# left edge, pin 1 at the top: USB power in, the four PC switches, ROLL. J1 alone is turned over
# (5V on top) so its 5V track leaves straight up and its GND pad sits in open pour.
conn("J1", "5V IN", ["GND", "5V"], ["GND", "5V"], (5.0, 46.0), 90, "right", "Power and switches")
# power you can see: green = 5 V arriving on J1, red = the DevKit's 3V3 regulator is up (about 2 mA each)
PWR = "Power indicators and bulk capacitors"
led("D1", "green", "PWR5_A", "GND", (17.0, 43.0), PWR, ("5V IN", 0, -1.9, 0))
led("D2", "red", "PWR3_A", "GND", (23.0, 43.0), PWR, ("3V3", 0, -1.9, 0))
smd_r("R11", "1k", "5V", "PWR5_A", (17.0, 46.0), 0, PWR, ("R11", 0, 1.9, 0))
smd_r("R12", "1k", "3V3", "PWR3_A", (23.0, 46.0), 0, PWR, ("R12", 0, 1.9, 0))
smd_c("C3", "10u", "5V", "GND", (17.0, 50.5), 0, PWR, ("C3", 3.2, 0, 0))
smd_c("C4", "10u", "3V3", "GND", (46.0, 82.5), 0, PWR, ("C4", 3.2, 0, 0))
for ref, title, net, y in (("J2", "SW1", "SW1", 52.0), ("J3", "SW2", "SW2", 60.5), ("J4", "SW3", "SW3", 69.0)):
    conn(ref, title, ["GND", "SIG"], ["GND", net], (5.0, y), 270, "right", "Power and switches")
conn("J5", "SW4", ["3V3", "SIG"], ["3V3", "SW4"], (5.0, 77.5), 270, "right", "Power and switches")
conn("J6", "ROLL", ["3V3", "SIG"], ["3V3", "ROLL"], (5.0, 86.0), 270, "right", "Power and switches")

# top edge: player LEDs (anode on 3V3, cathode through the resistor to the GPIO: active LOW)
for i, x in enumerate((57.0, 66.0, 75.0, 84.0)):
    n = i + 1
    conn(f"J{6 + n}", f"LED{n}", ["A", "K"], ["3V3", f"LED{n}_K"], (x, 4.0), 0, "down", "Player LEDs")
    smd_r(f"R{2 + n}", "100R", f"LED{n}", f"LED{n}_K", (x + 1.25, 14.0), 90, "Player LEDs", (f"R{2 + n}", 2.4, 0, 90))

# bottom edge: the five OLEDs on mux channels 0-4
for i, (name, x) in enumerate((("X", 14.0), ("Y", 30.0), ("Z", 46.0), ("MAX", 62.0), ("DAMAGE", 78.0))):
    conn(f"J{11 + i}", f"OLED {name}", ["GND", "VCC", "SCL", "SDA"],
         ["GND", "3V3", f"{name}_SCL", f"{name}_SDA"], (x, 94.0), 0, "up", "OLED displays")

# right edge: the four encoders, pin 1 at the top
for i, (name, y) in enumerate((("X", 24.0), ("Y", 39.0), ("Z", 54.0), ("MAX", 69.0))):
    conn(f"J{16 + i}", f"ENC {name}", ["GND", "3V3", "CLK", "DT"],
         ["GND", "3V3", f"{name}_CLK", f"{name}_DT"], (95.5, y), 270, "left", "Encoders")

# ---- test pads (through-hole, nothing to fit: probe them or hook a wire on) ------------------------
TESTPOINTS = [("TP1", "GND", (37.0, 46.5)), ("TP2", "3V3", (41.5, 46.5)), ("TP3", "5V", (46.0, 46.5)),
              ("TP4", "SDA", (50.5, 46.5)), ("TP5", "SCL", (55.0, 46.5))]

MOUNTING_HOLES = [("H1", (4.0, 4.0)), ("H2", (96.0, 4.0)), ("H3", (4.0, 96.0)), ("H4", (96.0, 96.0))]
MH_CLEAR = 3.5   # radius kept free around each hole for an M3 screw head

# The DevKit's micro-USB plug sticks out at about 11 mm above the board: only low parts (resistors,
# test pads) may sit in this lane, so a cable still fits for flashing.
USB_LANE = (52.5, 15.5, 80.0, 29.5)
# No copper (tracks or pour) under the ESP32 module's antenna end.
ANTENNA_KEEPOUT = (0.0, 6.0, 7.5, 38.0)

# JLCPCB fits the through-hole parts too (Dan, 2026-10-30): part, JLC's own footprint for it
# (lib/jlc_tht.pretty, used only to work out the placement file) and the BOM comment.
THT_JLC = {
    "conn2": ("C158012", "CONN-TH_B2B-XH-A-LF-SN", "JST XH 2-pin vertical B2B-XH-A(LF)(SN)"),
    "conn4": ("C144395", "CONN-TH_B4B-XH-A-LF-SN", "JST XH 4-pin vertical B4B-XH-A(LF)(SN)"),
    "devkit_row": ("C25503121", "HDR-TH_2541FV-15P-B", "1x15 female header 2.54 mm, 8.5 mm"),
    "hw617_row": ("C2905419", "HDR-TH_12P-P2.54-V-F", "1x12 female header 2.54 mm, 8.5 mm"),
    "dip8": ("C72124", "DIP-8_L10.2-W10.2-P2.54-LS7.6-BL", "DIP-8 IC socket 7.62 mm"),
}


def tht_placements():
    """Every through-hole part JLCPCB fits: (designator, THT_JLC key, {JLC pad: (board ref, board pad)}).
    Each module socket is two single-row headers, so U1 and U2 get one designator per row (U1A/U1B...)."""
    out = []
    for p in PARTS:
        ref, k = p["ref"], p["kind"]
        if k == "conn":
            n = len(p["names"])
            out.append((ref, f"conn{n}", {str(i): (ref, str(i)) for i in range(1, n + 1)}))
        elif k == "devkit":
            for row, first in (("A", 0), ("B", 15)):
                out.append((ref + row, "devkit_row", {str(i): (ref, str(first + i)) for i in range(1, 16)}))
        elif k == "hw617":
            for row, first in (("A", 0), ("B", 12)):
                out.append((ref + row, "hw617_row", {str(i): (ref, str(first + i)) for i in range(1, 13)}))
        elif k == "sw4b":
            out.append((ref, "dip8", {str(i): (ref, str(i)) for i in range(1, 9)}))
    return out

# Intended netlist, built from the parts above (the checker compares the schematic and the board to it).
NC = None


def netlist():
    out = {}
    for p in PARTS:
        for pin, net in p["pins"].items():
            if net:
                out.setdefault(net, set()).add((p["ref"], pin))
    for ref, net, _ in TESTPOINTS:
        out.setdefault(net, set()).add((ref, "1"))
    return out


def pin_name(ref, pin):
    for p in PARTS:
        if p["ref"] == ref:
            if p.get("pin_names"):
                return p["pin_names"][pin]
            return p["names"][int(pin) - 1] if p.get("names") else pin
    return pin
