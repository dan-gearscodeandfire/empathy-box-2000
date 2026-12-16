"""Build dmbox_player.kicad_pcb from design.py. Run with KiCad's bundled Python:

    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py place   # place parts, write .dsn for the autorouter
    java -jar tools/freerouting-1.9.0.jar -de dmbox_player.dsn -do dmbox_player.ses -mp 30
    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py finish  # import routes, pour ground, save
"""
import re
import sys
from pathlib import Path

import pcbnew

import design as D

HERE = Path(__file__).parent
JLC = str(HERE / "lib" / "jlc.pretty")
KICAD_FP = "C:/Program Files/KiCad/10.0/share/kicad/footprints"
PCB = str(HERE / f"{D.PROJECT}.kicad_pcb")
mm = pcbnew.FromMM


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def sym_footprints():
    """LCSC number -> footprint name, read from the downloaded symbol library."""
    text = (HERE / "lib" / "jlc.kicad_sym").read_text(encoding="utf-8")
    out = {}
    for blk in re.split(r'\n  \(symbol "', text)[1:]:
        lcsc = re.search(r'"LCSC Part"\s*"([^"]*)"', blk)
        fp = re.search(r'"Footprint"\s*"jlc:([^"]*)"', blk)
        if lcsc and fp:
            out[lcsc.group(1)] = fp.group(1)
    return out


def text(board, s, x, y, layer, size=1.0, rot=0, mirror=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(V(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(size * 0.15))
    t.SetTextAngleDegrees(rot)
    if mirror:
        t.SetMirrored(True)
    board.Add(t)


def place():
    board = pcbnew.BOARD()
    bds = board.GetDesignSettings()
    nc = bds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.25))
    nc.SetTrackWidth(mm(0.3))
    nc.SetViaDiameter(mm(0.7))
    nc.SetViaDrill(mm(0.3))
    bds.m_TrackMinWidth = mm(0.15)
    bds.m_MinClearance = mm(0.15)
    bds.m_ViasMinSize = mm(0.5)
    bds.m_MinThroughDrill = mm(0.3)
    bds.m_CopperEdgeClearance = mm(0.3)

    # outline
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

    fpname = sym_footprints()
    fpname["C5290176"] = "BAT-TH_BH-18650_nohole"
    for p in D.PARTS:
        fp = pcbnew.FootprintLoad(JLC, fpname[p["sym"]])
        assert fp, (p["ref"], fpname[p["sym"]])
        fp.SetReference(p["ref"])
        fp.SetValue(p["value"])
        fp.SetPosition(V(*p["at"]))
        board.Add(fp)
        if p["side"] == "bottom":
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        fp.SetOrientationDegrees(p["rot"])
        if re.match(r"(R|C|RD)\d", p["ref"]):
            fp.Reference().SetVisible(False)  # passives: see the assembly drawing, keeps the silkscreen readable
        seen = set()
        for pad in fp.Pads():
            n = pad.GetNumber()
            if n == "":
                # locating pegs: EasyEDA exports them as plated holes with no copper
                pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
                continue
            assert n in p["pins"], (p["ref"], n)
            seen.add(n)
            if p["pins"][n]:
                pad.SetNet(net(p["pins"][n]))
        assert seen == set(p["pins"]), (p["ref"], seen, set(p["pins"]))
    for ref, netname, at in D.TESTPOINTS:
        fp = pcbnew.FootprintLoad(KICAD_FP + "/TestPoint.pretty", "TestPoint_Pad_D1.5mm")
        fp.SetReference(ref)
        fp.SetValue(netname)
        fp.SetPosition(V(*at))
        board.Add(fp)
        for pad in fp.Pads():
            pad.SetNet(net(netname))
        fp.Reference().SetVisible(False)
        text(board, netname, at[0], at[1] - 1.7, pcbnew.F_SilkS, 0.8)

    # silkscreen
    text(board, "DM DAMAGE BOX  player unit  v0.1", 62.5, 2.0, pcbnew.F_SilkS, 1.0)
    text(board, "gearscodeandfire", 62.5, 4.0, pcbnew.F_SilkS, 1.0)
    text(board, "ANT", 4.4, 6.0, pcbnew.F_SilkS, 1.0, 90)
    text(board, "USB", 45.6, 15.2, pcbnew.F_SilkS, 1.0, 90)
    text(board, "EN", 7.0, 25.8, pcbnew.F_SilkS, 0.8)
    text(board, "VIN", 42.56, 25.8, pcbnew.F_SilkS, 0.8)
    text(board, "D23", 7.0, 4.6, pcbnew.F_SilkS, 0.8)
    text(board, "3V3", 42.56, 4.6, pcbnew.F_SilkS, 0.8)
    text(board, "PADS", 71.4, 42.4, pcbnew.F_SilkS, 0.8)
    text(board, "PWR", 71.4, 31.6, pcbnew.F_SilkS, 0.8, 90)
    text(board, "LINK", 72.0, 22.6, pcbnew.F_SilkS, 0.8)
    text(board, "ON", 71.4, 35.6, pcbnew.F_SilkS, 0.8)
    text(board, "50V", 41.6, 37.4, pcbnew.F_SilkS, 0.9)
    # battery polarity, bottom side: BT1 + at the jack end, BT2 + at the antenna end
    text(board, "+", 70.5, 15.2, pcbnew.B_SilkS, 2.5, 0, True)
    text(board, "-", 7.0, 15.2, pcbnew.B_SilkS, 2.5, 0, True)
    text(board, "+", 7.0, 39.6, pcbnew.B_SilkS, 2.5, 0, True)
    text(board, "-", 70.5, 39.6, pcbnew.B_SilkS, 2.5, 0, True)
    text(board, "CELL 1: FLAT END TOWARD ANTENNA", 38.75, 15.2, pcbnew.B_SilkS, 1.2, 0, True)
    text(board, "CELL 2: FLAT END TOWARD JACK", 38.75, 39.6, pcbnew.B_SilkS, 1.2, 0, True)

    report_overlaps(board)
    board.Save(PCB)
    ok = pcbnew.ExportSpecctraDSN(board, str(HERE / f"{D.PROJECT}.dsn"))
    print("placed", len(D.PARTS), "parts; dsn export:", ok)


def box(fp):
    """Pad-and-courtyard-free bounding box from pads only, in mm: (x0, y0, x1, y1)."""
    xs, ys = [], []
    for pad in fp.Pads():
        bb = pad.GetBoundingBox()
        xs += [bb.GetLeft(), bb.GetRight()]
        ys += [bb.GetTop(), bb.GetBottom()]
    return (pcbnew.ToMM(min(xs)), pcbnew.ToMM(min(ys)), pcbnew.ToMM(max(xs)), pcbnew.ToMM(max(ys)))


# body half-extents (mm) beyond the pads for parts whose body is larger than its pad box, by ref
BODY = {"J1": (-7.2, -3.1, 4.9, 3.1), "U2": None, "L1": (-3.0, -3.0, 3.0, 3.0)}


def report_overlaps(board):
    fps = list(board.GetFootprints())
    boxes = {}
    for fp in fps:
        b = box(fp)
        boxes[fp.GetReference()] = (b, fp.IsFlipped(), any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH for p in fp.Pads()))
    refs = sorted(boxes)
    bad = 0
    for i, a in enumerate(refs):
        (ax0, ay0, ax1, ay1), aflip, atht = boxes[a]
        if ax0 < 0.3 or ay0 < 0.3 or ax1 > D.BOARD_W - 0.3 or ay1 > D.BOARD_H - 0.3:
            if a not in ("SW1",):
                print("NEAR EDGE", a, [round(v, 2) for v in boxes[a][0]])
        for b in refs[i + 1:]:
            (bx0, by0, bx1, by1), bflip, btht = boxes[b]
            if aflip != bflip and not (atht or btht):
                continue
            if a.startswith("BT") or b.startswith("BT"):
                # holders: only their two pins matter on the top side; checked separately by DRC
                continue
            g = 0.2
            if ax0 - g < bx1 and bx0 - g < ax1 and ay0 - g < by1 and by0 - g < ay1:
                bad += 1
                print("OVERLAP", a, [round(v, 2) for v in boxes[a][0]], b, [round(v, 2) for v in boxes[b][0]])
    print("pad-box overlaps:", bad)


def finish():
    board = pcbnew.LoadBoard(PCB)
    ses = str(HERE / f"{D.PROJECT}.ses")
    print("ses import:", pcbnew.ImportSpecctraSES(board, ses))
    gnd = board.FindNet("GND")
    # ground pour on both layers, kept out of the antenna corner (x < 6.5, y < 30)
    outline = [(6.5, 0.4), (D.BOARD_W - 0.4, 0.4), (D.BOARD_W - 0.4, D.BOARD_H - 0.4), (0.4, D.BOARD_H - 0.4), (0.4, 30.0), (6.5, 30.0)]
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNetCode(gnd.GetNetCode())
        z.SetLocalClearance(mm(0.4))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.4))
        ol = z.Outline()
        ol.NewOutline()
        for x, y in outline:
            ol.Append(mm(x), mm(y))
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    # stitch the two ground pours together wherever both layers have solid ground with room for a via
    zones = list(board.Zones())
    n = 0
    y = 2.0
    while y < D.BOARD_H - 1.5:
        x = 2.0
        while x < D.BOARD_W - 1.5:
            pts = [V(x + dx, y + dy) for dx in (-0.9, 0, 0.9) for dy in (-0.9, 0, 0.9)]
            if all(z.HitTestFilledArea(z.GetLayer(), pt) for z in zones for pt in pts):
                via = pcbnew.PCB_VIA(board)
                via.SetPosition(V(x, y))
                via.SetWidth(pcbnew.F_Cu, mm(0.7)) if hasattr(via, "SetWidth") else None
                via.SetDrill(mm(0.3))
                via.SetNetCode(gnd.GetNetCode())
                via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                board.Add(via)
                n += 1
            x += 3.0
        y += 3.0
    print("ground stitching vias:", n)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB)
    tracks = [t for t in board.GetTracks()]
    print("tracks+vias:", len(tracks), "vias:", sum(1 for t in tracks if t.Type() == pcbnew.PCB_VIA_T))


if __name__ == "__main__":
    {"place": place, "finish": finish}[sys.argv[1]]()
