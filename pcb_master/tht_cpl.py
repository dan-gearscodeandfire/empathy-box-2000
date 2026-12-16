"""Placement rows for the through-hole parts JLCPCB fits (tht_cpl.json, read by export.py).

JLC places each part by ITS OWN footprint (lib/jlc_tht.pretty), whose origin and pin numbering differ from
KiCad's (JLC's 2-pin JST has pin 1 on the right of centre, KiCad's has it at the origin on the left). So the
rows are not copied from KiCad: JLC's footprint is fitted onto the board's pads, pin for pin, at 0/90/180/270
degrees, and its origin and angle are what goes in the CPL. Then:
  - every JLC pin must land on its board pad (within 0.02 mm);
  - for the keyed JST headers, JLC's body outline must bulge to the same side of the pin row as KiCad's,
    so a reversed pin numbering cannot slip through as a perfect 180-degree fit;
  - control: the same fit, run on the SMD parts' JLC footprints, must reproduce the KiCad placement file.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tht_cpl.py           # write tht_cpl.json
    "C:/Program Files/KiCad/10.0/bin/python.exe" tht_cpl.py --plant   # J7 wired backwards in a copy: must FAIL
"""
import csv
import json
import math
import re
import sys
from pathlib import Path

import pcbnew

import design as D

HERE = Path(__file__).parent
TOL = 0.02


def jlc_fp(lib, name):
    t = (HERE / "lib" / lib / f"{name}.kicad_mod").read_text(encoding="utf-8")
    pads = {m[0]: (float(m[1]), float(m[2])) for m in
            re.findall(r'\(pad\s+"?([^"\s]+)"?\s+\w+\s+\w+\s+\(at\s+([-\d.]+)\s+([-\d.]+)', t)}
    silk = [(float(a), float(b)) for blk in re.findall(r"\(fp_line[^\n]*?F\.SilkS[^\n]*", t)
            for a, b in re.findall(r"\((?:start|end)\s+([-\d.]+)\s+([-\d.]+)\)", blk)]
    return pads, silk


def rot(p, deg):
    """Turn a footprint-local point (KiCad axes, y down) by deg counter-clockwise as seen from the top."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return p[0] * c + p[1] * s, -p[0] * s + p[1] * c


def fit(jpads, board):
    """Best of 0/90/180/270: (residual mm, angle, origin) placing JLC pad k on board point board[k]."""
    keys = sorted(board)
    best = None
    for a in (0, 90, 180, 270):
        r0 = rot(jpads[keys[0]], a)
        o = (board[keys[0]][0] - r0[0], board[keys[0]][1] - r0[1])
        err = max(math.dist((o[0] + rot(jpads[k], a)[0], o[1] + rot(jpads[k], a)[1]), board[k]) for k in keys)
        if best is None or err < best[0]:
            best = (err, a, o)
    return best


def side(points, a, b):
    """Signed distance of the points' bounding-box centre from the line a->b (which side the body sits on)."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    c = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    d = (b[0] - a[0], b[1] - a[1])
    return (d[0] * (c[1] - a[1]) - d[1] * (c[0] - a[0])) / math.hypot(*d)


def main(plant=False):
    board = pcbnew.LoadBoard(str(HERE / f"{D.PROJECT}.kicad_pcb"))
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    padpos = {(f.GetReference(), q.GetNumber()): (pcbnew.ToMM(q.GetPosition().x), pcbnew.ToMM(q.GetPosition().y))
              for f in board.GetFootprints() for q in f.Pads()}
    bad = 0

    # control: SMD parts, JLC footprint == board footprint, so the fit must give KiCad's own pos file
    pos = {r["Ref"]: r for r in csv.DictReader(open(HERE / "pos_raw.csv", encoding="utf-8"))}
    worst = 0.0
    for p in (p for p in D.PARTS if p.get("lcsc")):
        jp, _ = jlc_fp("jlc.pretty", p["fp"].split(":")[1])
        err, a, o = fit(jp, {k: padpos[(p["ref"], k)] for k in jp})
        r = pos[p["ref"]]
        off = math.dist((o[0], -o[1]), (float(r["PosX"]), float(r["PosY"])))
        da = (a - float(r["Rot"])) % 360
        worst = max(worst, off, err)
        if err > TOL or off > TOL or min(da, 360 - da) > 0.5:
            bad += 1
            print(f"  CONTROL FAIL {p['ref']}: fit {a} deg at ({o[0]:.3f}, {-o[1]:.3f}), pos file {r['Rot']} deg at ({r['PosX']}, {r['PosY']})")
    print(f"control: {sum(1 for p in D.PARTS if p.get('lcsc'))} SMD parts refitted, worst difference {worst:.4f} mm")

    rows = []
    for des, kind, pinmap in D.tht_placements():
        lcsc, name, comment = D.THT_JLC[kind]
        jp, silk = jlc_fp("jlc_tht.pretty", name)
        if plant and des == "J7":
            pinmap = {"1": pinmap["2"], "2": pinmap["1"]}
        target = {k: padpos[v] for k, v in pinmap.items()}
        assert set(jp) == set(target), (des, sorted(jp), sorted(target))
        err, a, o = fit(jp, target)
        msg = []
        if err > TOL:
            msg.append(f"pins off by {err:.3f} mm")
        if kind.startswith("conn"):  # keyed: body must sit on the same side of the pin row as KiCad's
            ref = pinmap["1"][0]
            n = str(len(pinmap))
            fab = [(pcbnew.ToMM(pt.x), pcbnew.ToMM(pt.y)) for g in fps[ref].GraphicalItems()
                   if isinstance(g, pcbnew.PCB_SHAPE) and g.GetLayer() == pcbnew.F_Fab
                   for pt in (g.GetStart(), g.GetEnd())]
            kicad_side = side(fab, padpos[(ref, "1")], padpos[(ref, n)])
            jlc_pts = [(o[0] + rot(q, a)[0], o[1] + rot(q, a)[1]) for q in silk]
            jlc_side = side(jlc_pts, padpos[(ref, "1")], padpos[(ref, n)])  # same line as KiCad's, not JLC's
            if kicad_side * jlc_side <= 0 or abs(kicad_side - jlc_side) > 0.6:
                msg.append(f"body on the wrong side (KiCad {kicad_side:+.2f} mm, JLC {jlc_side:+.2f} mm)")
        if msg:
            bad += 1
            print(f"  FAIL {des}: " + "; ".join(msg))
        rows.append({"designator": des, "lcsc": lcsc, "footprint": name, "comment": comment,
                     "x": round(o[0], 4), "y": round(-o[1], 4), "rot": a})
    print(f"through-hole: {len(rows)} placements fitted, {bad} problems")
    if not plant:
        (HERE / "tht_cpl.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print("THT CPL", "OK" if not bad else f"FAILED ({bad})")
    return bad


if __name__ == "__main__":
    plant = "--plant" in sys.argv
    if plant:
        print("PLANTED: J7 pin 1 and pin 2 swapped in a copy of the pin map")
    sys.exit(1 if main(plant) else 0)
