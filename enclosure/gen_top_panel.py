"""DM box (Empathy Box 2000 master) top panel: one flat printed plate with holes, as STL.

Layout follows the 10-30 enclosure concept panel:
top row = five displays X Y Z DAMAGE MAX, knobs under X Y Z MAX, ROLL under DAMAGE;
bottom row = four player stations, LED above toggle. No name slots, no text, no mounting (v1).

Dan's calls (2026-11-03): about 8 in or WIDER (the protoboard is ~8 in and must fit inside, and so
must the 100 x 100 mm JLC board); 256 x 256 bed; 6 mm thick so there is an edge to band, thinned
from below under each control so the nuts reach; 4 player LEDs.

Part sizes are the STANDARD ones, not measured from his parts. Print fit_coupon first.

Run:  python gen_top_panel.py     (needs manifold3d, numpy, matplotlib)
Out:  dmbox_top_fit_coupon_v4.stl one of each hole, same thicknesses, face down
      (the full plate, holes + snap tabs, comes from gen_box.py as dmbox_top_v5.stl)
      dmbox_top_v4_drawing.png    top view with every centre in mm
v2 (2026-11-03, from his v1 coupon): OLED window moved and shortened, LED 3.1, ROLL 16.
v3 (2026-11-03, from his v2 coupon): LED 4.1, ROLL 16.5; "Other than that it's perfect."
v4 (2026-11-03): display windows bevelled 45 deg to the visible face, same 25 x 12.5 at the glass.

Coordinates: mm, origin at the top-left corner seen from above, x to the right, y toward the DM.
"""
import os
import struct

import numpy as np
from manifold3d import Manifold

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- plate ----
W, D, T = 240.0, 150.0, 6.0      # width, depth, thickness
SKIN = 3.0                       # plate left under knobs, toggles, ROLL (threads reach through)
OLED_SKIN = 1.6                  # thinner over the displays so the window doesn't shadow the text
EDGE_KEEP = 12.0                 # no underside pocket closer than this to an edge (box walls sit there)
MIN_WEB = 3.0                    # least plastic between two neighbouring pockets
BED = 256.0

# ---- parts: through hole, underside pocket (None = straight through the full 6 mm) ----
# Printed holes come out ~0.2 mm small; the diameters below already allow for it.
PARTS = {
    # 0.96 in SSD1306 module, 27-28 mm square board; active area 21.74 x 10.86 mm.
    # v1 had a 25 x 15 window centred on the board: Dan's coupon photo (2026-11-03) showed the
    # ribbon end of the glass in the bottom ~4 mm and the active area's top ~0.4 mm hidden.
    # Measured from the lit "9" (panel.cpp draws it at rows 12-46): the active area's centre sits
    # 2.5 mm from the board's centre TOWARD THE HEADER. v2: 25 x 12.5 window shifted that way,
    # ~0.8 mm clear of the active area top and bottom. Header (wires) goes AWAY from the DM, so
    # the digits read upright; window_dy is in layout y (negative = away from the DM).
    # v4: the window's edge is bevelled 45 deg through the whole skin (his ask): still 25 x 12.5
    # where it meets the glass, opening to 28.2 x 15.7 on the visible face. Prints face down
    # as a 45 deg overhang, no supports.
    "oled":   dict(window=(25.0, 12.5), window_dy=-2.5, pocket_sq=28.6, skin=OLED_SKIN,
                   bevel=OLED_SKIN),
    # KY-040 / EC11 encoder, M7 x 0.75 bushing; pocket clears the 12 x 12 mm body
    "knob":   dict(hole=7.4, pocket=18.0, skin=SKIN),
    # mini toggle (MTS-102 style); 6.5 fits his switches "perfect" (coupon, 2026-11-03)
    "toggle": dict(hole=6.5, pocket=17.0, skin=SKIN),
    # player LED: 4.1 hole, his number after the v2 coupon (3.1 was 1 mm too small). The 5.0
    # pocket is unchanged, so 0.45 mm of ledge is left around the hole underneath.
    "led":    dict(hole=4.1, pocket=5.0, skin=SKIN),
    # ROLL button: 16.5 hole, his number after the v2 coupon (16.0 was 0.5 mm too small);
    # pocket clears a ~22 mm nut from below
    "roll":   dict(hole=16.5, pocket=24.0, skin=SKIN),
}

# ---- layout (centres) ----
COL_X = [28.0, 74.0, 120.0, 166.0, 212.0]          # pitch 46
COL_NAMES = ["X", "Y", "Z", "DAMAGE", "MAX"]
OLED_Y = 28.0
KNOB_Y = 64.0                                       # knobs under X, Y, Z, MAX; ROLL under DAMAGE
PLAYER_X = [30.0, 90.0, 150.0, 210.0]              # pitch 60
LED_Y, TOGGLE_Y = 100.0, 122.0


def top_layout():
    items = []
    for x, name in zip(COL_X, COL_NAMES):
        items.append(("oled", name, x, OLED_Y))
        items.append(("roll" if name == "DAMAGE" else "knob", name, x, KNOB_Y))
    for i, x in enumerate(PLAYER_X, 1):
        items.append(("led", f"P{i}", x, LED_Y))
        items.append(("toggle", f"P{i}", x, TOGGLE_Y))
    return items


COUPON_W, COUPON_D = 120.0, 56.0


def coupon_layout():
    return [("oled", "X", 20.0, 28.0), ("knob", "X", 49.0, 16.0), ("toggle", "P1", 49.0, 40.0),
            ("led", "P1", 66.0, 28.0), ("roll", "DAMAGE", 96.0, 28.0)]


# ---- geometry ----
SEG = 96


def _cyl(d, z0, z1, x, y):
    return Manifold.cylinder(z1 - z0, d / 2, d / 2, SEG).translate([x, y, z0])


def _box(w, h, z0, z1, x, y):
    return Manifold.cube([w, h, z1 - z0]).translate([x - w / 2, y - h / 2, z0])


def _bevel(w, h, z0, z1, x, y):
    """45 deg frustum: w x h at z0, growing 1 mm per side for every 1 mm up to z1."""
    pts = []
    for z, g in ((z0, 0.0), (z1, z1 - z0)):
        for sx in (-1, 1):
            for sy in (-1, 1):
                pts.append([x + sx * (w / 2 + g), y + sy * (h / 2 + g), z])
    return Manifold.hull_points(pts)


def cutters(kind, x, y_layout, depth):
    """Through cut + underside pocket for one part. Model y runs up the page: Y = depth - y."""
    p, Y = PARTS[kind], depth - y_layout
    cuts = []
    if kind == "oled":
        ww, wh = p["window"]
        wy = Y - p["window_dy"]
        cuts.append(_box(ww, wh, -1, T + 1, x, wy))
        if p.get("bevel"):
            # starts 1 mm below the bevel's foot (inside the straight cut) and runs 1 mm past the
            # top face, so no cutter face lies flush with a plate face
            z0 = T - p["bevel"] - 1
            cuts.append(_bevel(ww - 2, wh - 2, z0, T + 1, x, wy))
        cuts.append(_box(p["pocket_sq"], p["pocket_sq"], -1, T - p["skin"], x, Y))
    else:
        cuts.append(_cyl(p["hole"], -1, T + 1, x, Y))
        if p["pocket"]:
            cuts.append(_cyl(p["pocket"], -1, T - p["skin"], x, Y))
    return cuts


def footprint(kind):
    """Half-size of what the part takes UNDER the plate (its pocket or hole), for the checks."""
    p = PARTS[kind]
    if kind == "oled":
        return ("sq", p["pocket_sq"] / 2)
    return ("rd", (p["pocket"] or p["hole"]) / 2)


def check(items, w, d, edge_keep):
    """Fail loudly if a pocket nears an edge or a neighbour. Returns the tightest numbers."""
    worst_edge, worst_web = 1e9, 1e9
    for kind, name, x, y in items:
        _, r = footprint(kind)
        e = min(x - r, w - x - r, y - r, d - y - r)
        assert e >= edge_keep, f"{kind} {name} pocket {e:.1f} mm from the edge (< {edge_keep})"
        worst_edge = min(worst_edge, e)
    for i, (k1, n1, x1, y1) in enumerate(items):
        for k2, n2, x2, y2 in items[i + 1:]:
            s1, r1 = footprint(k1)
            s2, r2 = footprint(k2)
            if "sq" in (s1, s2):     # square vs anything: gap along the larger axis (conservative)
                gap = max(abs(x1 - x2), abs(y1 - y2)) - r1 - r2
            else:
                gap = float(np.hypot(x1 - x2, y1 - y2)) - r1 - r2
            assert gap >= MIN_WEB, f"{k1} {n1} / {k2} {n2}: {gap:.1f} mm web (< {MIN_WEB})"
            worst_web = min(worst_web, gap)
    return worst_edge, worst_web


def build(items, w, d):
    plate = Manifold.cube([w, d, T])
    cut = Manifold()
    for kind, _, x, y in items:
        for c in cutters(kind, x, y, d):
            cut = cut + c
    return plate - cut


def face_down(m, d):
    """Rotate 180 deg about X so the visible top face lies on the bed (pockets up, no supports)."""
    return m.rotate([180, 0, 0]).translate([0, d, T])


def write_stl(m, path):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties, dtype=np.float32)[:, :3]
    t = np.asarray(mesh.tri_verts, dtype=np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("a", "<f4", 3), ("b", "<f4", 3),
                                  ("c", "<f4", 3), ("attr", "<u2")])
    rec["n"], rec["a"], rec["b"], rec["c"] = n, a, b, c
    with open(path, "wb") as f:
        f.write(b"dmbox top panel".ljust(80, b" "))
        f.write(struct.pack("<I", len(t)))
        f.write(rec.tobytes())
    return len(t)


def volume(m):
    try:
        return m.volume()
    except AttributeError:
        return m.get_properties().volume


def drawing(items, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle

    fig, ax = plt.subplots(figsize=(12, 8.2), dpi=150)
    ax.add_patch(Rectangle((0, 0), W, D, fill=True, fc="#f3efe6", ec="#3b2617", lw=1.6))
    ax.add_patch(Rectangle((EDGE_KEEP, EDGE_KEEP), W - 2 * EDGE_KEEP, D - 2 * EDGE_KEEP, fill=False,
                           ec="#b9a98f", lw=0.6, ls=(0, (2, 3))))
    for kind, name, x, y in items:
        p = PARTS[kind]
        if kind == "oled":
            s = p["pocket_sq"]
            ax.add_patch(Rectangle((x - s / 2, y - s / 2), s, s, fill=False, ec="#7a6e5c", lw=0.8, ls="--"))
            ww, wh = p["window"]
            wy = y + p["window_dy"]
            b = p.get("bevel", 0.0)
            if b:
                ax.add_patch(Rectangle((x - ww / 2 - b, wy - wh / 2 - b), ww + 2 * b, wh + 2 * b,
                                       fc="#9a948a", ec="#1d1d20", lw=0.6))
            ax.add_patch(Rectangle((x - ww / 2, wy - wh / 2), ww, wh, fc="#1d1d20", ec="#1d1d20"))
            ax.text(x, wy, name, color="#efe8db", ha="center", va="center", fontsize=7, weight="bold")
            ax.text(x, y + s / 2 - 1.2, "header this way ↑", ha="center", va="bottom", fontsize=5.5,
                    color="#7a6e5c")
        else:
            if p["pocket"]:
                ax.add_patch(Circle((x, y), p["pocket"] / 2, fill=False, ec="#7a6e5c", lw=0.8, ls="--"))
            ax.add_patch(Circle((x, y), p["hole"] / 2, fc="#1d1d20", ec="#1d1d20"))
            label = {"knob": f"{name} knob", "roll": "ROLL", "led": f"{name} LED",
                     "toggle": f"{name} switch"}[kind]
            off = (p["pocket"] or p["hole"]) / 2 + 1.5
            ax.text(x, y + off, label, ha="center", va="top", fontsize=6.5, color="#3b2617")
    for x in COL_X:
        ax.text(x, -3, f"{x:g}", ha="center", va="bottom", fontsize=7, color="#555")
    for x in PLAYER_X:
        ax.text(x, D + 3, f"{x:g}", ha="center", va="top", fontsize=7, color="#555")
    for y, lab in [(OLED_Y, "displays"), (KNOB_Y, "knobs, ROLL"), (LED_Y, "LEDs"), (TOGGLE_Y, "switches")]:
        ax.text(W + 3, y, f"{y:g}  {lab}", ha="left", va="center", fontsize=7, color="#555")
    ax.text(W / 2, -11, f"{W:g} mm", ha="center", fontsize=9, weight="bold")
    ax.text(-8, D / 2, f"{D:g} mm", ha="center", va="center", rotation=90, fontsize=9, weight="bold")
    ax.text(0, D + 12, (f"DM box top v4, seen from above. {T:g} mm thick. Solid = through hole. "
                        f"Dashed = pocket from below: knobs/switches/LEDs/ROLL leave {SKIN:g} mm, displays "
                        f"{OLED_SKIN:g} mm.\nGrey band = 45° bevel round each display window. "
                        f"Faint dashed line = {EDGE_KEEP:g} mm in from the edge "
                        "(walls may sit outside it). Centres in mm from the top-left corner."),
            fontsize=7, va="top", color="#333")
    ax.set_xlim(-16, W + 34)
    ax.set_ylim(D + 26, -16)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main():
    assert W <= BED - 10 and D <= BED - 10, "plate does not fit the bed with a brim"
    top = top_layout()
    edge, web = check(top, W, D, EDGE_KEEP)
    coupon = coupon_layout()
    check(coupon, COUPON_W, COUPON_D, 2.0)

    plate = build(top, W, D)
    n = plate.num_tri()     # the plate STL itself is written by gen_box.py, with its snap tabs
    cp = build(coupon, COUPON_W, COUPON_D)
    nc = write_stl(face_down(cp, COUPON_D), os.path.join(HERE, "dmbox_top_fit_coupon_v4.stl"))
    drawing(top, os.path.join(HERE, "dmbox_top_v4_drawing.png"))

    vol = volume(plate) / 1000.0
    print(f"top plate {W:g} x {D:g} x {T:g} mm, {len(top)} cut-outs, {n} triangles, "
          f"genus {plate.genus()}, {vol:.1f} cm3 (~{vol * 1.2:.0f} g nylon CF at 100% infill)")
    print(f"tightest pocket-to-edge {edge:.1f} mm, tightest web between pockets {web:.1f} mm")
    print(f"coupon {COUPON_W:g} x {COUPON_D:g} mm, {len(coupon)} cut-outs, {nc} triangles, "
          f"genus {cp.genus()}")


if __name__ == "__main__":
    main()
