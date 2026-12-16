"""Netlist checks. Exit 1 on any difference.

1. The netlist KiCad exports from the schematic (dmbox_master.net) == design.py.
2. design.py == the cookie-board v3 netlist (../wiring_layout/gen_cookie_boards.py, NETS) with ONLY the
   documented 2026-10-30 changes applied: LED resistors moved onto the board, each Wombat on its own
   mux channel with its own pull-ups, test pads. Anything else that moved (an encoder pin, a switch
   GPIO, an OLED channel) is a difference.

    python check_netlist.py              # both checks
    python check_netlist.py --plant      # same, against a copy of the design with one planted fault
"""
import ast
import copy
import re
import sys
from pathlib import Path

import design as D

HERE = Path(__file__).parent


def schematic_nets(path):
    t = path.read_text(encoding="utf-8")
    t = t[t.index("(nets"):]
    nets = {}
    for blk in re.split(r"\(net\s+\(code", t)[1:]:
        name = re.search(r'\(name\s+"([^"]*)"\)', blk).group(1).lstrip("/")
        nets[name] = set(re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', blk))
    return {k: v for k, v in nets.items() if not k.startswith("unconnected")}


def cookie_nets():
    src = (HERE.parent / "wiring_layout" / "gen_cookie_boards.py").read_text(encoding="utf-8")
    i = src.index("NETS = {") + len("NETS = ")
    depth, j = 0, i
    while True:
        depth += {"{": 1, "}": -1}.get(src[j], 0)
        j += 1
        if depth == 0:
            break
    return ast.literal_eval(src[i:j])


def translate(node, parts):
    """'A.U1.t.D21' / 'B.U2.SDA' / 'D.U3.WP2' / 'C.J11.SCL' / 'B.R1.2' -> (ref, pad) on the master PCB."""
    bits = node.split(".")
    ref = bits[1]
    if ref == "U1":
        row, name = bits[2], bits[3]
        return ref, D.dk(name, 2 if (name == "GND" and row == "t") else 1)
    if ref == "U2":
        return ref, D.mx(bits[2])
    if ref in ("U3", "U4"):
        return ref, D.wb(bits[2])
    if ref.startswith("R"):
        return ref, bits[2]
    if ref.startswith("J"):
        names = next(p["names"] for p in parts if p["ref"] == ref)
        return ref, str(names.index(bits[2]) + 1)
    raise ValueError(node)


def expected_from_cookie(parts):
    exp = {net: {translate(n, parts) for n in nodes} for net, nodes in cookie_nets().items()}
    # change 1: a 100R on the board between each LED GPIO and the header's K pin
    for n, (r, j) in enumerate((("R3", "J7"), ("R4", "J8"), ("R5", "J9"), ("R6", "J10")), start=1):
        k = (j, "2")
        exp[f"LED{n}"] = (exp[f"LED{n}"] - {k}) | {(r, "1")}
        exp[f"LED{n}_K"] = {(r, "2"), k}
    # change 2: Wombat #1 on mux ch5, #2 on ch6, each with its own 2k2 pull-ups to 3V3
    for k, u, (ra, rb) in ((1, "U3", ("R7", "R8")), (2, "U4", ("R9", "R10"))):
        exp["SDA"].discard((u, D.wb("SDA")))
        exp["SCL"].discard((u, D.wb("SCL")))
        exp[f"WB{k}_SDA"] = {(u, D.wb("SDA")), ("U2", D.mx(f"SD{4 + k}")), (ra, "2")}
        exp[f"WB{k}_SCL"] = {(u, D.wb("SCL")), ("U2", D.mx(f"SC{4 + k}")), (rb, "2")}
        exp["3V3"] |= {(ra, "1"), (rb, "1")}
    # change 3: test pads
    for ref, net, _ in D.TESTPOINTS:
        exp[net].add((ref, "1"))
    # change 4 (Dan, 2026-10-30): power LEDs and capacitors
    led = {p["ref"]: {v: k for k, v in p["pin_names"].items()} for p in parts if p["kind"] == "led"}
    exp["5V"] |= {("R11", "1"), ("C3", "1")}
    exp["PWR5_A"] = {("R11", "2"), ("D1", led["D1"]["A"])}
    exp["3V3"] |= {("R12", "1"), ("C1", "1"), ("C2", "1"), ("C4", "1")}
    exp["PWR3_A"] = {("R12", "2"), ("D2", led["D2"]["A"])}
    exp["GND"] |= {("D1", led["D1"]["K"]), ("D2", led["D2"]["K"]),
                   ("C1", "2"), ("C2", "2"), ("C3", "2"), ("C4", "2")}
    return exp


def led_pins_match_jlc():
    """design.LED_PINS against the pin names in JLCPCB's own symbols (lib/jlc.kicad_sym)."""
    t = (HERE / "lib" / "jlc.kicad_sym").read_text(encoding="utf-8")
    bad = 0
    for blk in re.split(r'\n  \(symbol "', t)[1:]:
        lcsc = (re.search(r'"LCSC Part"\s*"([^"]*)"', blk) or [0, 0])[1]
        if lcsc in D.LED_PINS:
            pins = dict(re.findall(r'\(name\s+"([^"]*)".*?\(number\s+"([^"]*)"', blk, re.S))
            got = {"A": pins.get("A"), "K": pins.get("K", pins.get("C"))}
            ok = got == D.LED_PINS[lcsc]
            bad += not ok
            print(f"LED {lcsc}: JLC symbol A=pad {got['A']} K=pad {got['K']}, design {D.LED_PINS[lcsc]}:", "OK" if ok else "MISMATCH")
    return bad


def compare(label, got, exp):
    bad = 0
    for k in sorted(set(got) | set(exp)):
        if got.get(k) != exp.get(k):
            bad += 1
            only_g = sorted(got.get(k, set()) - exp.get(k, set()))
            only_e = sorted(exp.get(k, set()) - got.get(k, set()))
            fmt = lambda s: [f"{r}.{p}({D.pin_name(r, p)})" for r, p in s]
            print(f"  DIFF {k}: only in {label[0]}: {fmt(only_g)} | only in {label[1]}: {fmt(only_e)}")
    print(f"{label[0]} vs {label[1]}: {len(got)} / {len(exp)} nets, {bad} mismatched")
    return bad


def main(plant=False):
    parts = copy.deepcopy(D.PARTS)
    design = D.netlist()
    if plant:
        # planted fault: encoder X's CLK and DT swapped at Wombat #1 (WP2 <-> WP3), in a COPY
        design = {k: set(v) for k, v in design.items()}
        design["X_CLK"] = (design["X_CLK"] - {("U3", D.wb("WP2"))}) | {("U3", D.wb("WP3"))}
        design["X_DT"] = (design["X_DT"] - {("U3", D.wb("WP3"))}) | {("U3", D.wb("WP2"))}
        print("PLANTED: X_CLK / X_DT swapped at U3 in a copy of the design netlist")
    bad = led_pins_match_jlc()
    bad += compare(("schematic", "design"), schematic_nets(HERE / f"{D.PROJECT}.net"), design)
    bad += compare(("design", "cookie v3 + documented changes"), design, expected_from_cookie(parts))
    print("NETLIST", "OK" if not bad else f"FAILED ({bad})")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main("--plant" in sys.argv) else 0)
