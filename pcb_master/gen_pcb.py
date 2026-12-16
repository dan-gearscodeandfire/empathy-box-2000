"""Build dmbox_master.kicad_pcb from design.py. Run with KiCad's bundled Python:

    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py place   # place parts, label, write .dsn
    java -jar tools/freerouting-1.9.0.jar -de dmbox_master.dsn -do dmbox_master.ses -mp 30
    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py finish  # import routes, pour ground, save
    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py thermals  # after a DRC: fix starved thermals

`place` refuses to write a board whose parts overlap, sit in the USB plug lane or on a mounting
screw, or whose DevKit / mux / Wombat sockets are not in their physical orientation (check_board.py).
"""
import json
import re
import sys
from pathlib import Path

import pcbnew

import design as D
import check_board

HERE = Path(__file__).parent
PCB = str(HERE / f"{D.PROJECT}.kicad_pcb")
mm = pcbnew.FromMM
# GND pads whose straight thermal spokes run into a neighbouring track: spokes at 45 degrees instead
SPOKES_45 = {}
TXT = 1.0          # silkscreen text height (JLCPCB minimum is 1.0 mm for legible text)
CH = 0.9           # estimated advance per character at TXT, for laying labels out


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def load_fp(spec):
    lib, name = spec.split(":")
    path = str(HERE / "lib" / f"{lib}.pretty") if lib in ("master", "jlc") else f"{D.KICAD_FP}/{lib}.pretty"
    fp = pcbnew.FootprintLoad(path, name)
    assert fp, spec
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def text(board, s, x, y, rot=0, size=TXT, back=True, bold=False):
    """Silkscreen text on the top and (mirrored, same place) on the bottom, so both sides read."""
    for layer in ([pcbnew.F_SilkS, pcbnew.B_SilkS] if back else [pcbnew.F_SilkS]):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(s)
        t.SetPosition(V(x, y))
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(size * (0.2 if bold else 0.15)))
        t.SetTextAngleDegrees(rot)
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        board.Add(t)


def bbox(fp):
    """Courtyard box in mm (x0, y0, x1, y1)."""
    poly = fp.GetCourtyard(pcbnew.F_CrtYd)
    if poly.OutlineCount() == 0:
        b = fp.GetBoundingBox(False)
    else:
        b = poly.BBox()
    return (pcbnew.ToMM(b.GetLeft()), pcbnew.ToMM(b.GetTop()), pcbnew.ToMM(b.GetRight()), pcbnew.ToMM(b.GetBottom()))


def pads_by_num(fp):
    return {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in fp.Pads()}


def label_connector(board, fp, p):
    """Per-pin names next to the pads on the inner side of the housing, then 'Jn TITLE' beyond them."""
    title, side = p["label"]
    pads = pads_by_num(fp)
    x0, y0, x1, y1 = bbox(fp)
    names = p["names"]
    longest = max(len(n) for n in names) * CH
    head = f'{p["ref"]} {title}'
    if side in ("down", "up"):
        sgn = 1 if side == "down" else -1
        edge = y1 - 0.5 if side == "down" else y0 + 0.5      # courtyard -> housing, roughly
        yc = edge + sgn * (0.4 + longest / 2)
        for i, n in enumerate(names):
            px, _ = pads[str(i + 1)]
            text(board, n, px, yc, 90)
        xs = [pads[k][0] for k in pads]
        text(board, head, (min(xs) + max(xs)) / 2, yc + sgn * (longest / 2 + 1.1), 0, bold=True)
    else:
        sgn = 1 if side == "right" else -1
        edge = x1 - 0.5 if side == "right" else x0 + 0.5
        xc = edge + sgn * (0.4 + longest / 2)
        for i, n in enumerate(names):
            _, py = pads[str(i + 1)]
            text(board, n, xc, py, 0)
        ys = [pads[k][1] for k in pads]
        text(board, head, xc + sgn * (longest / 2 + 1.1), (min(ys) + max(ys)) / 2, 90, bold=True)


def module_back_labels(board, fp, p):
    """U1/U2 carry their pin names on the top silkscreen (in the footprint); repeat them on the bottom."""
    for item in fp.GraphicalItems():
        if isinstance(item, pcbnew.PCB_TEXT) and item.GetLayer() == pcbnew.F_SilkS:
            s = item.GetText()
            if s in p["names"]:
                pos = item.GetPosition()
                t = pcbnew.PCB_TEXT(board)
                t.SetText(s)
                t.SetPosition(pos)
                t.SetLayer(pcbnew.B_SilkS)
                t.SetTextSize(pcbnew.VECTOR2I(mm(TXT), mm(TXT)))
                t.SetTextThickness(mm(TXT * 0.15))
                t.SetTextAngleDegrees(item.GetTextAngleDegrees())
                t.SetMirrored(True)
                board.Add(t)


def place():
    board = pcbnew.BOARD()
    bds = board.GetDesignSettings()
    ns = bds.m_NetSettings
    nc = ns.GetDefaultNetclass()
    nc.SetClearance(mm(0.25))
    nc.SetTrackWidth(mm(0.3))
    nc.SetViaDiameter(mm(0.7))
    nc.SetViaDrill(mm(0.3))
    pwr = pcbnew.NETCLASS("Power")
    pwr.SetClearance(mm(0.25))
    pwr.SetTrackWidth(mm(0.6))
    pwr.SetViaDiameter(mm(0.8))
    pwr.SetViaDrill(mm(0.4))
    ns.SetNetclass("Power", pwr)
    for n in ("GND", "3V3", "5V"):
        ns.SetNetclassPatternAssignment(n, "Power")
    bds.m_TrackMinWidth = mm(0.15)
    bds.m_MinClearance = mm(0.15)
    bds.m_ViasMinSize = mm(0.5)
    bds.m_MinThroughDrill = mm(0.3)
    bds.m_CopperEdgeClearance = mm(0.3)

    r = pcbnew.PCB_SHAPE(board)
    r.SetShape(pcbnew.SHAPE_T_RECT)
    r.SetStart(V(0, 0))
    r.SetEnd(V(D.BOARD_W, D.BOARD_H))
    r.SetLayer(pcbnew.Edge_Cuts)
    r.SetWidth(mm(0.1))
    board.Add(r)

    nets = {}

    def net(name):
        if name not in nets:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            nets[name] = ni
        return nets[name]

    for p in D.PARTS:
        fp = load_fp(p["fp"])
        fp.SetReference(p["ref"])
        fp.SetValue(p["value"])
        fp.SetPosition(V(*p["at"]))
        board.Add(fp)
        fp.SetOrientationDegrees(p["rot"])
        seen = set()
        for pad in fp.Pads():
            n = pad.GetNumber()
            assert n in p["pins"], (p["ref"], n)
            seen.add(n)
            if p["pins"][n]:
                pad.SetNet(net(p["pins"][n]))
        assert seen == set(p["pins"]), (p["ref"], seen ^ set(p["pins"]))
        for num in SPOKES_45.get(p["ref"], ()):
            next(q for q in fp.Pads() if q.GetNumber() == num).SetThermalSpokeAngleDegrees(45)
        if p["kind"] == "conn":
            fp.Reference().SetVisible(False)
            label_connector(board, fp, p)
        elif p["kind"] in ("res", "cap", "led"):
            fp.Reference().SetVisible(False)
            s, dx, dy, trot = p["tag"]
            text(board, s, p["at"][0] + dx, p["at"][1] + dy, trot, back=False, bold=(p["kind"] == "led"))
        elif p["kind"] == "sw4b":
            fp.Reference().SetVisible(False)
            pads = pads_by_num(fp)
            cx = (pads["1"][0] + pads["8"][0]) / 2
            text(board, f'{p["ref"]} {p["value"]}', cx, pads["1"][1] - 5.4, 0, bold=True)
            enc = sorted({n.split("_")[0] for n in p["pins"].values() if n and n.endswith(("_CLK", "_DT"))})
            text(board, "enc " + " + ".join(enc), cx, pads["4"][1] + 2.6, 0)
        elif p["kind"] in ("devkit", "hw617"):
            module_back_labels(board, fp, p)
        fp.Value().SetVisible(False)

    for ref, netname, at in D.TESTPOINTS:
        fp = load_fp(D.FP_TP)
        fp.SetReference(ref)
        fp.SetValue(netname)
        fp.SetPosition(V(*at))
        board.Add(fp)
        for pad in fp.Pads():
            pad.SetNet(net(netname))
            # probe points, never soldered: solid to the pour (TP1 sat in a pocket of pour that its
            # thermal spokes could only reach as an island)
            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        text(board, netname, at[0], at[1] - 2.2, 0)
    for ref, at in D.MOUNTING_HOLES:
        fp = load_fp(D.FP_MH)
        fp.SetReference(ref)
        fp.SetValue("M3")
        fp.SetPosition(V(*at))
        board.Add(fp)
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)

    # antenna keep-out: no tracks, vias or pour under the ESP32 module's antenna end
    x0, y0, x1, y1 = D.ANTENNA_KEEPOUT
    ko = pcbnew.ZONE(board)
    ko.SetIsRuleArea(True)
    ko.SetDoNotAllowTracks(True)
    ko.SetDoNotAllowVias(True)
    ko.SetDoNotAllowZoneFills(True)
    ko.SetDoNotAllowPads(False)
    ko.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.F_Cu)
    ls.AddLayer(pcbnew.B_Cu)
    ko.SetLayerSet(ls)
    ol = ko.Outline()
    ol.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ol.Append(mm(x), mm(y))
    board.Add(ko)

    # silkscreen: title, lane, orientation notes
    text(board, "DM DAMAGE BOX  MASTER  v1.0", 70.0, 77.0, 0, size=1.2, bold=True)
    text(board, "gearscodeandfire  2026-10-30", 70.0, 79.4, 0)
    text(board, "USB plug lane: low parts only", 66.0, 28.2, 0, back=False)
    text(board, "SOLDER THE SOCKETS, NEVER THE CHIPS", 70.0, 82.0, 0, back=False)

    board.SynchronizeNetsAndNetClasses(True)
    problems = check_board.check(board, True)
    board.Save(PCB)
    if problems:
        print(f"PLACEMENT FAILED: {problems} problem(s); board saved for inspection, no .dsn written")
        sys.exit(1)
    ok = pcbnew.ExportSpecctraDSN(board, str(HERE / f"{D.PROJECT}.dsn"))
    print("placed", len(D.PARTS), "parts +", len(D.TESTPOINTS), "test pads; dsn export:", ok)


def finish():
    board = pcbnew.LoadBoard(PCB)
    print("ses import:", pcbnew.ImportSpecctraSES(board, str(HERE / f"{D.PROJECT}.ses")))
    gnd = board.FindNet("GND")
    m = 0.4
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNetCode(gnd.GetNetCode())
        z.SetLocalClearance(mm(0.4))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.4))
        z.SetThermalReliefSpokeWidth(mm(0.5))
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((m, m), (D.BOARD_W - m, m), (D.BOARD_W - m, D.BOARD_H - m), (m, D.BOARD_H - m)):
            ol.Append(mm(x), mm(y))
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    # stitch the two pours wherever both layers have solid ground with room for a via
    pours = [z for z in board.Zones() if not z.GetIsRuleArea()]
    n = 0
    y = 2.0
    while y < D.BOARD_H - 1.5:
        x = 2.0
        while x < D.BOARD_W - 1.5:
            pts = [V(x + dx, y + dy) for dx in (-0.9, 0, 0.9) for dy in (-0.9, 0, 0.9)]
            if all(z.HitTestFilledArea(z.GetLayer(), pt) for z in pours for pt in pts):
                via = pcbnew.PCB_VIA(board)
                via.SetPosition(V(x, y))
                via.SetWidth(mm(0.7))
                via.SetDrill(mm(0.3))
                via.SetNetCode(gnd.GetNetCode())
                via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                board.Add(via)
                n += 1
            x += 4.0
        y += 4.0
    print("ground stitching vias:", n)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB)
    tracks = list(board.GetTracks())
    print("tracks+vias:", len(tracks), "vias:", sum(1 for t in tracks if t.Type() == pcbnew.PCB_VIA_T))
    problems = check_board.check(board, False)
    sys.exit(1 if problems else 0)


def thermals():
    """Fix every pad drc.rpt calls a starved thermal: first turn its spokes (45 <-> 90 degrees), and if
    the next DRC still calls it starved, connect it solid. Records what it did in thermal_fixes.json
    (a solid GND pad takes a little longer to solder)."""
    fixes_path = HERE / "thermal_fixes.json"
    fixes = json.loads(fixes_path.read_text()) if fixes_path.exists() else {}
    rpt = (HERE / "drc.rpt").read_text(encoding="utf-8")
    starved = set()
    for blk in re.split(r"\n(?=\[)", rpt):
        if blk.startswith("[starved_thermal]"):
            m = re.search(r"pad (\S+) \[[^\]]*\] of (\S+)", blk)
            starved.add((m.group(2), m.group(1)))
    board = pcbnew.LoadBoard(PCB)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    for ref, num in sorted(starved):
        pad = next(q for q in fps[ref].Pads() if q.GetNumber() == num)
        key = f"{ref}.{num}"
        if key not in fixes:
            ang = pad.GetThermalSpokeAngleDegrees()
            pad.SetThermalSpokeAngleDegrees(90 if abs(ang - 45) < 1 else 45)
            fixes[key] = f"spokes {ang:g} -> {pad.GetThermalSpokeAngleDegrees():g} deg"
        else:
            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
            fixes[key] = "solid"
        print("thermal fix:", key, fixes[key])
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB)
    fixes_path.write_text(json.dumps(fixes, indent=1))


if __name__ == "__main__":
    {"place": place, "finish": finish, "thermals": thermals}[sys.argv[1]]()
