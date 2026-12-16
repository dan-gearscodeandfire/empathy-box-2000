"""Checks on the master board, run by gen_pcb.py (place and finish) and on their own:

    "C:/Program Files/KiCad/10.0/bin/python.exe" check_board.py            # the routed board
    "C:/Program Files/KiCad/10.0/bin/python.exe" check_board.py --control  # prove the checks bite

1. Every pad carries the net design.py gives it; no part missing, none extra.
2. Physical orientation, from the pad positions on the board (not from a hand-typed table):
   DevKit  : seen from above, antenna up, the EN row is on the LEFT (player board + cookie board A).
   HW-617  : labels upright, VIN bottom-left, SC1 bottom-right, SC7 top-left.
   SW4B    : DIP-8 notch up, pin 1 top-left, 1-4 down the left, 5-8 up the right (Dan's card).
3. Placement: no courtyard overlaps, nothing on a mounting screw, only low parts in the USB plug lane,
   everything on the board. After routing: nothing left unconnected.
"""
import math
import sys
from pathlib import Path

import pcbnew

import design as D

HERE = Path(__file__).parent
TOL = 0.05


def mm(v):
    return pcbnew.ToMM(v)


def pad_pos(fp):
    return {p.GetNumber(): (mm(p.GetPosition().x), mm(p.GetPosition().y)) for p in fp.Pads()}


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def devkit_orientation(en, vin, d23):
    """Errors for a DevKit whose EN, VIN and D23 pins sit at these board positions (y down)."""
    errs = []
    if abs(dist(en, d23) - D.DEVKIT_ROW_SPACING) > TOL:
        errs.append(f"row spacing {dist(en, d23):.2f} mm, expected {D.DEVKIT_ROW_SPACING}")
    if abs(dist(en, vin) - 14 * 2.54) > TOL:
        errs.append(f"EN to VIN {dist(en, vin):.2f} mm, expected {14 * 2.54:.2f}")
    # heading = towards the antenna (VIN -> EN); the EN row must lie on the left of that heading
    if cross(sub(en, vin), sub(en, d23)) >= 0:
        errs.append("MIRRORED: with the antenna up, the EN row is not on the left")
    return errs


def hw617_orientation(vin, sc1, sc7):
    errs = []
    if abs(dist(vin, sc7) - D.HW617_ROW_SPACING) > TOL:
        errs.append(f"row spacing {dist(vin, sc7):.2f} mm, expected {D.HW617_ROW_SPACING:.2f}")
    if abs(dist(vin, sc1) - 11 * 2.54) > TOL:
        errs.append(f"VIN to SC1 {dist(vin, sc1):.2f} mm, expected {11 * 2.54:.2f}")
    # up = bottom row -> top row; with labels upright the bottom row runs VIN -> SC1 to the RIGHT of up
    if cross(sub(sc7, vin), sub(sc1, vin)) <= 0:
        errs.append("MIRRORED: with the labels upright, SC1 is not to the right of VIN")
    return errs


def dip8_notch_up(pp):
    p1 = pp["1"]
    want = {"1": (0, 0), "2": (0, 2.54), "3": (0, 5.08), "4": (0, 7.62),
            "5": (7.62, 7.62), "6": (7.62, 5.08), "7": (7.62, 2.54), "8": (7.62, 0)}
    bad = [n for n, (dx, dy) in want.items() if dist(pp[n], (p1[0] + dx, p1[1] + dy)) > TOL]
    return [f"pads {bad} not where a notch-up DIP-8 has them (pin 1 top-left, 1-4 down the left)"] if bad else []


def orientation(board):
    errs = []
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    u1 = pad_pos(fps["U1"])
    errs += [f"U1 {e}" for e in devkit_orientation(u1[D.dk("EN")], u1[D.dk("VIN")], u1[D.dk("D23")])]
    # the antenna end must face the nearest board edge
    if not (u1[D.dk("EN")][0] < u1[D.dk("VIN")][0] and u1[D.dk("EN")][0] < 12):
        errs.append("U1 antenna end does not face the left board edge")
    u2 = pad_pos(fps["U2"])
    errs += [f"U2 {e}" for e in hw617_orientation(u2[D.mx("VIN")], u2[D.mx("SC1")], u2[D.mx("SC7")])]
    for ref in ("U3", "U4"):
        errs += [f"{ref} {e}" for e in dip8_notch_up(pad_pos(fps[ref]))]
    return errs


def nets(board):
    errs = []
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    want = {p["ref"]: p["pins"] for p in D.PARTS}
    want.update({ref: {"1": net} for ref, net, _ in D.TESTPOINTS})
    for ref, _ in D.MOUNTING_HOLES:
        want[ref] = {}
    for ref in sorted(set(want) - set(fps)):
        errs.append(f"{ref} missing from the board")
    for ref in sorted(set(fps) - set(want)):
        errs.append(f"{ref} on the board but not in design.py")
    for ref, fp in fps.items():
        if ref not in want:
            continue
        for p in fp.Pads():
            num = p.GetNumber()
            if num == "":
                continue
            got = p.GetNetname() or None
            exp = want[ref].get(num)
            if got != exp:
                errs.append(f"{ref} pad {num} ({D.pin_name(ref, num)}): board net {got}, design {exp}")
    return errs


def courtyard(fp):
    poly = fp.GetCourtyard(pcbnew.F_CrtYd)
    b = poly.BBox() if poly.OutlineCount() else fp.GetBoundingBox(False)
    return (mm(b.GetLeft()), mm(b.GetTop()), mm(b.GetRight()), mm(b.GetBottom()))


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def placement(board):
    errs = []
    boxes = {f.GetReference(): courtyard(f) for f in board.GetFootprints() if not f.GetReference().startswith("H")}
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if overlaps(boxes[a], boxes[b]):
                errs.append(f"courtyards overlap: {a} {[round(v, 2) for v in boxes[a]]} / {b} {[round(v, 2) for v in boxes[b]]}")
        x0, y0, x1, y1 = boxes[a]
        if x0 < -0.01 or y0 < -0.01 or x1 > D.BOARD_W + 0.01 or y1 > D.BOARD_H + 0.01:
            errs.append(f"{a} off the board: {[round(v, 2) for v in boxes[a]]}")
        if overlaps(boxes[a], D.USB_LANE) and not a.startswith(("R", "C", "D", "TP")):
            errs.append(f"{a} sits in the USB plug lane")
        for h, (hx, hy) in D.MOUNTING_HOLES:
            cx, cy = min(max(hx, x0), x1), min(max(hy, y0), y1)
            if math.hypot(cx - hx, cy - hy) < D.MH_CLEAR:
                errs.append(f"{a} within {D.MH_CLEAR} mm of mounting hole {h}")
    return errs


def check(board, placement_stage):
    errs = nets(board) + orientation(board)
    if placement_stage:
        errs += placement(board)
    else:
        board.BuildConnectivity()
        un = board.GetConnectivity().GetUnconnectedCount(False)
        if un:
            errs.append(f"{un} unrouted connection(s)")
    for e in errs:
        print("CHECK:", e)
    print(f"check_board: {len(errs)} problem(s) ({'placement' if placement_stage else 'routed'} stage)")
    return len(errs)


def control():
    """Prove the orientation checks pass a known-good board and fail a mirrored one."""
    ok = True
    player = pcbnew.LoadBoard(str(HERE.parent / "pcb" / "dmbox_player.kicad_pcb"))
    fps = {f.GetReference(): f for f in player.GetFootprints()}
    j2, j3 = pad_pos(fps["J2"]), pad_pos(fps["J3"])          # player: J2 = EN row, J3 = D23 row
    e = devkit_orientation(j2["1"], j2["15"], j3["1"])
    print("control 1, player board DevKit sockets (built, DevKit seats and runs):", e or "PASS")
    ok &= not e
    e = devkit_orientation(j3["1"], j3["15"], j2["1"])        # rows swapped = the board flipped over
    print("control 2, same sockets with the rows swapped (mirror):", e or "PASS")
    ok &= bool(e)
    # cookie board B drawing (mux working on it): VIN col 4 row 13, SC1 col 15 row 13, SC7 col 4 row 6
    h = 2.54
    e = hw617_orientation((4 * h, 13 * h), (15 * h, 13 * h), (4 * h, 6 * h))
    print("control 3, cookie board B mux position:", e or "PASS")
    ok &= not e
    e = hw617_orientation((15 * h, 13 * h), (4 * h, 13 * h), (15 * h, 6 * h))
    print("control 4, cookie board B mux with the rows reversed (mirror):", e or "PASS")
    ok &= bool(e)
    good = {"1": (0, 0), "2": (0, 2.54), "3": (0, 5.08), "4": (0, 7.62),
            "5": (7.62, 7.62), "6": (7.62, 5.08), "7": (7.62, 2.54), "8": (7.62, 0)}
    mirrored = {k: (7.62 - x, y) for k, (x, y) in good.items()}  # the cookie v2 mistake
    print("control 5, notch-up DIP-8:", dip8_notch_up(good) or "PASS")
    ok &= not dip8_notch_up(good)
    e = dip8_notch_up(mirrored)
    print("control 6, mirrored DIP-8 (cookie v2's error):", e or "PASS")
    ok &= bool(e)
    print("CONTROLS", "OK: the checks pass good boards and catch mirrored ones" if ok else "FAILED")
    return ok


if __name__ == "__main__":
    if "--control" in sys.argv:
        sys.exit(0 if control() else 1)
    b = pcbnew.LoadBoard(str(HERE / f"{D.PROJECT}.kicad_pcb"))
    sys.exit(1 if check(b, False) else 0)
