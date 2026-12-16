"""DM damage box, player unit carrier board: the single source of truth.

Every part, its JLCPCB number, its pin-to-net map and its board position live here.
gen_sch.py turns this into a KiCad schematic; gen_pcb.py turns it into a board.
UNBUILT, UNTESTED DRAFT (2026-10-06).

Board: 77.5 x 52 mm, origin top-left, x right, y down, viewed from the top.
ESP32 DevKit V1 (30 pin, rows 25.4 mm apart) plugs into J2/J3, antenna end at x = 0.
Two 18650 holders sit on the bottom.
"""

BOARD_W, BOARD_H = 77.5, 52.0

# LCSC numbers whose downloaded symbol/footprint we reuse for generic parts
SYM_R0603, SYM_R0805 = "C25804", "C17414"
SYM_C0603, SYM_C0805 = "C14663", "C15850"
SYM_C1206, SYM_C1210 = "C22367839", "C5156756"

# expected pin names, asserted against the downloaded symbols before anything is generated
EXPECT = {
    "C73018": {"1": "GND", "2": "EN", "3": "SW", "4": "VIN", "5": "FB", "6": "SW"},
    "C7377": {"1": "OUTA", "2": "-INA", "3": "+INA", "4": "-VSS", "5": "+INB", "6": "-INB", "7": "OUTB", "8": "VDD"},
    "C116509": {"1": "OD", "2": "OC", "3": "CS", "4": "VC", "5": "VDD", "6": "VSS"},
    "C2830320": {"1": "S1", "2": "D1/D2", "3": "S2", "4": "G2", "5": "D1/D2", "6": "G1"},
    "C15127": {"1": "G", "2": "S", "3": "D"},
    "C6187": {"1": "GND", "2": "VOUT", "3": "VIN", "4": "VOUT"},
    "C2145": {"1": "B", "2": "E", "3": "C"},
    "C8545": {"1": "G", "2": "S", "3": "D"},
    "C14996": {"1": "K", "2": "A"},
    "C2286": {"1": "A", "2": "K"},
}

NC = None  # pin deliberately left unconnected


def R(ref, value, lcsc, a, b, at, rot=0, block="", sym=SYM_R0603):
    return dict(ref=ref, value=value, sym=sym, lcsc=lcsc, pins={"1": a, "2": b}, at=at, rot=rot, block=block)


def C(ref, value, lcsc, a, b, at, rot=0, block="", sym=SYM_C0603):
    return dict(ref=ref, value=value, sym=sym, lcsc=lcsc, pins={"1": a, "2": b}, at=at, rot=rot, block=block)


def P(ref, value, lcsc, pins, at, rot=0, block="", side="top", bom=True):
    return dict(ref=ref, value=value, sym=lcsc, lcsc=lcsc, pins=pins, at=at, rot=rot, block=block, side=side, bom=bom)


# ESP32 header pin names, antenna end first (see ../esp32-devkit-v1-30pin-pinout.jpg)
J2_NAMES = ["EN", "VP", "VN", "D34", "D35", "D32", "D33", "D25", "D26", "D27", "D14", "D12", "D13", "GND", "VIN"]
J3_NAMES = ["D23", "D22", "TX0", "RX0", "D21", "D19", "D18", "D5", "TX2", "RX2", "D4", "D2", "D15", "GND", "3V3"]
J2_NETS = {"D34": "VBAT_SENSE", "D32": "EN_HV", "D33": "LED_DRV", "D25": "DAC", "D27": "GATE", "GND": "GND", "VIN": "VIN_DEV"}
J3_NETS = {"GND": "GND", "3V3": "+3V3"}

PARTS = [
    # ---- battery, 2S protection, power switch ---------------------------------
    # BT1 pad 1 sits at the antenna end, BT2 is turned 180 degrees so its pad 1 sits at the jack end:
    # the two cells face opposite ways and each holder's pad 1 is that cell's negative end.
    P("BT1", "18650 holder", "C5290176", {"1": "BMID", "2": "BATP"}, (38.75, 15.2), 0, "Battery", side="bottom"),
    P("BT2", "18650 holder", "C5290176", {"1": "BATN", "2": "BMID"}, (38.75, 39.6), 180, "Battery", side="bottom"),
    P("U4", "HY2120-CB", "C116509",
      {"1": "OD", "2": "OC", "3": "CS", "4": "HY_VC", "5": "HY_VDD", "6": "BATN"}, (62.0, 37.6), 0, "Battery"),
    P("Q5", "FS8205A", "C2830320",
      {"1": "BATN", "2": "FETD", "3": "GND", "4": "OC", "5": "FETD", "6": "OD"}, (67.5, 37.6), 0, "Battery"),
    R("R20", "330R", "C23138", "BATP", "HY_VDD", (58.0, 34.6), 0, "Battery"),
    C("C20", "100n", "C14663", "HY_VDD", "BATN", (62.0, 34.6), 0, "Battery"),
    R("R21", "330R", "C23138", "BMID", "HY_VC", (58.0, 37.0), 0, "Battery"),
    C("C21", "100n", "C14663", "HY_VC", "BATN", (58.0, 39.4), 0, "Battery"),
    R("R22", "2k", "C22975", "CS", "GND", (66.0, 34.6), 0, "Battery"),
    P("Q3", "AO3401A", "C15127", {"1": "GSW", "2": "PMID", "3": "BATP"}, (68.0, 18.5), 0, "Power switch"),
    P("Q4", "AO3401A", "C15127", {"1": "GSW", "2": "PMID", "3": "VSW"}, (68.0, 23.5), 180, "Power switch"),
    R("R23", "100k", "C25803", "PMID", "GSW", (64.0, 21.0), 90, "Power switch"),
    P("SW1", "MSK12C02", "C431540", {"1": "GND", "2": "GSW", "3": NC, "4": "GND"}, (75.1, 31.6), 90, "Power switch"),
    # ---- 5 V for the dev board ---------------------------------------------------
    P("U3", "AMS1117-5.0", "C6187", {"1": "GND", "2": "+5V", "3": "VSW", "4": "+5V"}, (53.0, 22.0), 0, "5 V supply"),
    C("C30", "10u 25V", "C15850", "VSW", "GND", (59.5, 26.5), 90, "5 V supply", SYM_C0805),
    C("C31", "22u 25V", "C45783", "+5V", "GND", (47.5, 27.0), 90, "5 V supply", SYM_C0805),
    # D3 stops USB power on the dev board from back-feeding the battery rail and the 50 V boost
    P("D3", "SS210", "C14996", {"1": "VIN_DEV", "2": "+5V"}, (47.4, 31.0), 0, "5 V supply"),
    # ---- 50 V boost ------------------------------------------------------------
    P("U2", "XL6019E1", "C73018",
      {"1": "GND", "2": "EN_HV", "3": "SWN", "4": "VSW", "5": "FB", "6": "SWN"}, (17.0, 41.0), 0, "50 V boost"),
    P("L1", "68uH", "C53663", {"1": "VSW", "2": "SWN"}, (32.6, 34.3), 0, "50 V boost"),
    P("D1", "SS210", "C14996", {"1": "HV", "2": "SWN"}, (33.2, 41.2), 180, "50 V boost"),
    C("C40", "22u 25V", "C45783", "VSW", "GND", (6.6, 43.2), 90, "50 V boost", SYM_C0805),
    C("C41", "100n", "C14663", "VSW", "GND", (6.6, 39.6), 90, "50 V boost"),
    C("C42", "10u 100V", "C5156756", "HV", "GND", (39.6, 41.2), 90, "50 V boost", SYM_C1210),
    C("C43", "10u 100V", "C5156756", "HV", "GND", (43.6, 41.2), 90, "50 V boost", SYM_C1210),
    R("R40", "200k", "C25811", "HV", "FB", (10.4, 48.6), 0, "50 V boost"),
    R("R41", "5.1k", "C23186", "FB", "GND", (6.4, 47.0), 90, "50 V boost"),
    R("R42", "100k", "C25803", "EN_HV", "GND", (9.6, 34.2), 0, "50 V boost"),
    # ---- current-controlled output stage ---------------------------------------------
    P("U1", "MCP6002", "C7377",
      {"1": "OPOUT", "2": "NINV", "3": "NPLUS", "4": "GND", "5": "GND", "6": "OPB", "7": "OPB", "8": "+3V3"},
      (27.0, 15.0), 0, "Output stage"),
    C("C10", "100n", "C14663", "+3V3", "GND", (27.0, 9.6), 0, "Output stage"),
    R("R3", "10k", "C25804", "DAC", "NPLUS", (24.8, 22.6), 0, "Output stage"),
    R("R6", "3.3k", "C22978", "NPLUS", "GND", (21.2, 20.0), 90, "Output stage"),
    R("R4", "10k", "C25804", "GATE", "+3V3", (33.6, 23.6), 0, "Output stage"),
    P("Q2", "2N7002", "C8545", {"1": "GATE", "2": "GND", "3": "NPLUS"}, (30.6, 20.4), 0, "Output stage"),
    R("R5", "1k", "C21190", "SENSE", "NINV", (21.2, 13.4), 90, "Output stage"),
    C("C11", "100p", "C14858", "OPOUT", "NINV", (21.2, 9.6), 0, "Output stage"),
    R("R2", "100R", "C22775", "OPOUT", "BASE", (32.4, 11.6), 0, "Output stage"),
    P("Q1", "MMBT5551", "C2145", {"1": "BASE", "2": "SENSE", "3": "COLL"}, (36.6, 12.6), 180, "Output stage"),
    R("R1", "10R 1%", "C22859", "SENSE", "GND", (36.4, 17.0), 90, "Output stage"),
    R("RD1", "10k", "C17414", "HV", "RDM", (50.0, 44.2), 0, "Output stage", SYM_R0805),
    R("RD2", "10k", "C17414", "RDM", "COLL", (54.6, 44.2), 0, "Output stage", SYM_R0805),
    C("C1", "4.7u 100V", "C22367839", "HV", "CMID", (50.4, 48.4), 0, "Output stage", SYM_C1206),
    C("C2", "4.7u 100V", "C22367839", "CMID", "PADA", (56.4, 48.4), 0, "Output stage", SYM_C1206),
    # PJ-320D pads, matched against KiCad's Jack_3.5mm_PJ320D_Horizontal (which names them): 1 = sleeve,
    # 2 = ring 2, 3 = ring 1, 4 = TIP. A mono plug's sleeve touches 1, 2 and 3. The barrel is at the
    # footprint's -x end, so the part is turned 180 degrees to face the board edge.
    P("J1", "PJ-320D", "C431535", {"1": "COLL", "2": "COLL", "3": "COLL", "4": "PADA"}, (70.0, 46.6), 180, "Output stage"),
    # ---- link LED, battery sense -------------------------------------------------
    P("LED1", "red", "C2286", {"1": "LED_A", "2": "GND"}, (75.4, 22.6), 90, "LED and battery sense"),
    R("R50", "330R", "C23138", "LED_DRV", "LED_A", (72.4, 26.2), 0, "LED and battery sense"),
    R("R60", "100k", "C25803", "VSW", "VBAT_SENSE", (12.6, 22.8), 0, "LED and battery sense"),
    R("R61", "33k", "C4216", "VBAT_SENSE", "GND", (12.6, 20.2), 0, "LED and battery sense"),
    C("C60", "100n", "C14663", "VBAT_SENSE", "GND", (12.6, 17.6), 0, "LED and battery sense"),
    # ---- ESP32 sockets --------------------------------------------------------------
    P("J2", "1x15 socket", "C2932676",
      {str(i + 1): J2_NETS.get(n, NC) for i, n in enumerate(J2_NAMES)}, (24.78, 27.9), 0, "ESP32 sockets"),
    P("J3", "1x15 socket", "C2932676",
      {str(i + 1): J3_NETS.get(n, NC) for i, n in enumerate(J3_NAMES)}, (24.78, 2.5), 0, "ESP32 sockets"),
]

# bare test pads, not fitted parts
TESTPOINTS = [
    ("TP1", "HV", (47.2, 36.4)), ("TP2", "SENSE", (39.4, 20.6)), ("TP3", "GND", (52.0, 32.6)),
    ("TP4", "COLL", (60.6, 44.2)), ("TP5", "PADA", (62.4, 48.6)), ("TP6", "+5V", (41.6, 31.4)),
]

for p in PARTS:
    p.setdefault("side", "top")
    p.setdefault("bom", True)

PROJECT = "dmbox_player"
