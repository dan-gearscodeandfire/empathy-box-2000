"""DM box: iron corner trim. 8 angles for the top and vertical edges, 4 flat strips at the ground, pre-mitred.

Dan's ask (2026-11-05): the CA-glued veneer will peel at the 90 deg edges, so cover every edge with
a printed metal-looking strip he paints up as iron:
  4 TOP angles      along the top plate's edges
  4 VERTICAL angles up the four corners
  4 BOTTOM strips   flat, on the faces at the ground edge (an angle there would lift the box), the
                    same width as the angles' legs
All twelve meet at the corners on 45 deg mitres cut here, so they go straight on. Dome rivets on
every leg sell "iron" once painted.

Dan (2026-11-05): legs 7 mm wide (after trying 4); no need to keep the box's opening in mind when gluing.

How a corner splits: each point of the trim near a corner goes to whichever of the pieces meeting
there it is farthest along, so every pair meets on a 45 deg plane.

Prints: angles as a tent (outside corner up, legs down at 45 deg, rivets up, no supports; each leg
stands on a FOOT flat, so use a brim). Strips flat, face up.

Run:  python gen_trim.py      (imports gen_top_panel for the box outline)
Out:  dmbox_trim_top_long_v1.stl      print 2: top angle, 240 mm edges
      dmbox_trim_top_short_v1.stl     print 2: top angle, 150 mm edges
      dmbox_trim_vertical_v1.stl      print 4: corner angle (one part fits all four corners)
      dmbox_trim_bottom_long_v1.stl   print 2: flat strip, 240 mm faces
      dmbox_trim_bottom_short_v1.stl  print 2: flat strip, 150 mm faces
      dmbox_trim_v1_drawing.png       assembled view, the corner close up, each piece as printed

Coordinates: box frame, mm; x along the 240 side, y along the 150, z up from the ground. The trim
seats on the VENEERED box [0, BX] x [0, BY] x [0, BZ]. A piece's LOCAL frame: along +x, on the face
y = 0 (outside y < 0); an angle's second leg on the face z = 0 (outside z > 0).
"""
import os

import numpy as np
from manifold3d import CrossSection, FillRule, JoinType, Manifold, OpType

import gen_top_panel as panel

HERE, W, D, T = panel.HERE, panel.W, panel.D, panel.T

# ---- the box it sits on ----
H_OUT = 72.0        # 6 bottom + 60 walls + 6 top (gen_box.py)
VENEER = 0.6        # ASSUMED, not measured (typical veneer); on the sides and top, not the bottom
FIT = 0.2           # per side, so glue and a bump in the veneer don't hold a piece off
BX = W + 2 * (VENEER + FIT)
BY = D + 2 * (VENEER + FIT)
BZ = H_OUT + VENEER + FIT
SEAM_TOP = H_OUT - T          # walls end here; top plate above
SEAM_BOT = T                  # bottom plate below

# ---- the trim ----
TH = 1.6            # strip thickness
LEG = 7.0           # visible width of every leg, from the outside corner (his call 11-05; 8 -> 4 -> 7)
RELIEF = 0.6        # groove along an angle's inside corner: clears a rounded or lifted veneer edge
RIVET_D, RIVET_H = 3.0, 0.7   # sized to the 7 mm leg
RIVET_PITCH = 35.0
RIVET_END = LEG + 6.0         # first rivet this far from a corner: clear of the mitre
STRIP_H = LEG - TH            # a flat strip covers the same face as an angle's leg (the angle's
                              # extra TH is its edge), so the 45 deg mitre meets corner to corner
FOOT = 1.0                    # tent print: width of the flat each leg stands on
BED = 256.0
NUT_D = 10.0                  # toggle nut + washer, ASSUMED (gen_label_frame.py)


# ---- sections, (y, z) ----
def angle_section(relief):
    top = CrossSection.square([LEG, TH]).translate([-TH, 0])          # y -TH..LEG-TH, z 0..TH
    side = CrossSection.square([TH, LEG]).translate([-TH, TH - LEG])  # y -TH..0,      z TH-LEG..TH
    s = top + side
    if relief:
        s = s - CrossSection([[(0.0, -relief), (0.0, 0.0), (-relief, 0.0)]]) \
              - CrossSection([[(0.0, 0.0), (-relief, 0.0), (0.0, relief)]])
    return s


def strip_section():
    return CrossSection.square([TH, STRIP_H]).translate([-TH, 0])     # y -TH..0, z 0..STRIP_H


def along_x(sec, x0, x1):
    """Extrude a (y, z) section along x from x0 to x1."""
    m = Manifold.extrude(sec, x1 - x0)                                  # (y, z) in-plane, length in z
    m = m.transform(np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]], dtype=float))  # (X,Y,Z)=(z,x,y)
    return m.translate([x0, 0, 0])


def _rot_z_to(n):
    n = np.asarray(n, float)
    if np.allclose(n, [0, 0, 1]):
        return np.eye(3)
    if np.allclose(n, [0, 0, -1]):
        return np.diag([1.0, -1.0, -1.0])
    v = np.cross([0, 0, 1], n)
    s, c = np.linalg.norm(v), n[2]
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * ((1 - c) / s ** 2)


def add_rivets(m, spots):
    """Dome rivets: (point on the outside face, outward unit normal)."""
    r = (RIVET_D ** 2 / 4 + RIVET_H ** 2) / (2 * RIVET_H)               # sphere radius of the cap
    cap = Manifold.sphere(r, 40).translate([0, 0, RIVET_H - r]).trim_by_plane([0, 0, 1], -0.05)
    for p, n in spots:
        m = m + cap.transform(np.hstack([_rot_z_to(n), np.asarray(p, float).reshape(3, 1)]))
    return m


def stations(length):
    n = max(1, int(round((length - 2 * RIVET_END) / RIVET_PITCH)) + 1)
    return [length / 2] if n == 1 else list(np.linspace(RIVET_END, length - RIVET_END, n))


def angle_rivets(length, top_face=True):
    st = stations(length)
    return (([((s, LEG / 2 - TH, TH), (0, 0, 1)) for s in st] if top_face else [])   # z = 0 face's leg
            + [((s, -TH, TH - LEG / 2), (0, -1, 0)) for s in st])                    # y = 0 face's leg


def cut(m, n, off):
    """Keep n . p >= off. trim_by_plane normalises n but NOT the offset: scale it to match."""
    n = np.asarray(n, float)
    k = np.linalg.norm(n)
    return m.trim_by_plane(list(n / k), off / k)


# ---- the three local parts (the ONLY geometry: placement and printing both start here) ----
def local_top(L, relief=RELIEF, rivets=True, top_rivets=True, mitre=True):
    """Top angle for an edge of length L. Local: along x 0..L, the box's top face is z = 0 (z <= 0
    is box), the side face is y = 0. At each end it meets the other top angle (distance y in from
    the side face) and the vertical angle (distance -z down from the top)."""
    m = along_x(angle_section(relief), -TH, L + TH)
    if rivets:
        m = add_rivets(m, angle_rivets(L, top_rivets))
    for n, off in (([1, -1, 0], 0), ([1, 0, 1], 0), ([-1, -1, 0], -L), ([-1, 0, 1], -L)) if mitre else ():
        m = cut(m, n, off)            # own: x >= y, x >= -z, L-x >= y, L-x >= -z
    return m


def local_vertical(relief=RELIEF, rivets=True, mitre=True, ground_mitre=True):
    """Corner angle, length BZ + TH. Local: along x 0..BZ+TH = up the corner from the ground; leg A
    on the face y = 0, leg B on the face z = 0 (in the box: the other face of the corner)."""
    m = along_x(angle_section(relief), 0, BZ + TH)
    if rivets:
        m = add_rivets(m, angle_rivets(BZ))
    # own: up >= across either face (vs. the bottom strips), BZ - up >= across (vs. the top angles).
    # 'across' on leg A's face is -z (along the other face) ... both legs: distances -z and y.
    # mitre=False keeps the ground mitres: the bottom strips stay separate and still meet these tips
    cuts = ((([1, 0, 1], 0), ([1, -1, 0], 0)) if ground_mitre else ())         + ((([-1, 0, 1], -BZ), ([-1, -1, 0], -BZ)) if mitre else ())
    for n, off in cuts:
        m = cut(m, n, off)
    return m


def local_bottom(L, rivets=True, mitre=True):
    """Flat strip, local: along x 0..L, on the face y = 0, z 0..STRIP_H up from the ground."""
    m = along_x(strip_section(), -TH, L + TH)
    if rivets:
        m = add_rivets(m, [((s, -TH, STRIP_H / 2), (0, -1, 0)) for s in stations(L)])
    for n, off in (([1, 0, -1], 0), ([-1, 0, -1], -L)) if mitre else ():
        m = cut(m, n, off)            # own: x >= z, L-x >= z
    return m


# ---- placing them on the box ----
def on_edge(m, side):
    """A local part (along x, face y = 0) onto one side face of the box:
    'S' y = 0 face, 'N' y = BY face, 'W' x = 0 face (along y), 'E' x = BX face."""
    if side == "S":
        return m
    if side == "N":
        return m.mirror([0, 1, 0]).translate([0, BY, 0])
    m = m.rotate([0, 0, -90]).mirror([0, 1, 0])          # along x -> along y, outside y<0 -> x<0
    return m if side == "W" else m.mirror([1, 0, 0]).translate([BX, 0, 0])


def place_top(m):
    return m.translate([0, 0, BZ])


def place_vertical(m, cx, cy):
    """Local (x up, leg A on y = 0, leg B on z = 0) -> corner at (0, 0): box (X, Y, Z) = (-z, y, x)."""
    m = m.transform(np.array([[0, 0, -1, 0], [0, 1, 0, 0], [1, 0, 0, 0]], dtype=float))
    if cx:
        m = m.mirror([1, 0, 0]).translate([BX, 0, 0])
    if cy:
        m = m.mirror([0, 1, 0]).translate([0, BY, 0])
    return m


def assembled(relief=RELIEF, rivets=True):
    long_top, short_top = local_top(BX, relief, rivets), local_top(BY, relief, rivets)
    long_bot, short_bot = local_bottom(BX, rivets), local_bottom(BY, rivets)
    vert = local_vertical(relief, rivets)
    p = {}
    for s in "SNWE":
        long_ = s in "SN"
        p["top_" + s] = place_top(on_edge(long_top if long_ else short_top, s))
        p["bot_" + s] = on_edge(long_bot if long_ else short_bot, s)
    for cx in (0, 1):
        for cy in (0, 1):
            p[f"vert_{cx}{cy}"] = place_vertical(vert, cx, cy)
    return p


# ---- checks ----
def _box():
    return Manifold.cube([BX, BY, BZ])


def _slab(x=None, y=None, z=None):
    big = 1e4
    lo = [(-big if r is None else r[0]) for r in (x, y, z)]
    hi = [(big if r is None else r[1]) for r in (x, y, z)]
    return Manifold.cube([h - l for l, h in zip(lo, hi)]).translate(lo)


def target():
    """What the trim must cover, built from slabs, not from the pieces: the TH skin outside the box,
    within LEG (outside measure) of any edge."""
    outer = Manifold.cube([BX + 2 * TH, BY + 2 * TH, BZ + TH]).translate([-TH, -TH, 0])
    skin = outer - _box()
    near_x = _slab(x=(-1e4, LEG - TH)) + _slab(x=(BX - LEG + TH, 1e4))
    near_y = _slab(y=(-1e4, LEG - TH)) + _slab(y=(BY - LEG + TH, 1e4))
    on_sn = _slab(y=(-1e4, 0)) + _slab(y=(BY, 1e4))          # skin of the two long faces
    on_we = _slab(x=(-1e4, 0)) + _slab(x=(BX, 1e4))          # skin of the two end faces
    sides = skin ^ _slab(z=(0, BZ))
    lid = skin ^ _slab(z=(BZ, BZ + TH))
    bands = _slab(z=(BZ + TH - LEG, 1e4)) + _slab(z=(-1e4, STRIP_H)) + (on_sn ^ near_x) + (on_we ^ near_y)
    return (sides ^ bands) + (lid ^ (near_x + near_y))


def check(pieces):
    """(worst pairwise overlap, pair), uncovered mm3, beyond-target mm3, into the box mm3,
    lift/drop interference mm3."""
    keys = list(pieces)
    worst, pair = 0.0, None
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            v = (pieces[a] ^ pieces[b]).volume()
            if v > worst:
                worst, pair = v, (a, b)
    union = Manifold.batch_boolean(list(pieces.values()), OpType.Add)
    tg = target()
    gap, extra = (tg - union).volume(), (union - tg).volume()
    intr = (union ^ _box()).volume()
    # the box opens: the top's angles lift 1 mm, the bottom's strips drop 1 mm; the vertical angles
    # stay on the walls. Nothing may collide.
    verts = Manifold.batch_boolean([m for k, m in pieces.items() if k.startswith("vert")], OpType.Add)
    moving = [m.translate([0, 0, 1.0 if k.startswith("top") else -1.0])
              for k, m in pieces.items() if not k.startswith("vert")]
    lift = sum((m ^ verts).volume() for m in moving)
    return worst, pair, gap, extra, intr, lift


def run_checks():
    """Bare pieces (no rivets, no relief) must tile the target exactly; planted faults must fail."""
    res = check(assembled(relief=0, rivets=False))
    worst, pair, gap, extra, intr, lift = res
    ok = worst < 1e-3 and gap < 1e-2 and extra < 1e-2 and intr < 1e-3 and lift < 1e-3
    assert ok, f"trim does not tile: overlap {worst:.3f} {pair}, gap {gap:.3f}, extra {extra:.3f}, " \
               f"into box {intr:.3f}, lift {lift:.3f}"

    faults = 0
    bare = assembled(relief=0, rivets=False)
    # 1. a top angle with square (unmitred) ends overlaps its neighbours
    sq = place_top(along_x(angle_section(0), -TH, BX + TH))
    f = dict(bare, top_S=sq)
    faults += check(f)[0] > 1.0
    # 2. a vertical piece cut 2 mm short leaves a gap
    f = dict(bare, vert_00=bare["vert_00"].trim_by_plane([0, 0, 1], 2.0))
    faults += check(f)[2] > 1.0
    # 3. a vertical with a lip hooked over the top angle's side leg: the top can't lift
    lip = Manifold.cube([2.0, TH, 1.0]).translate([LEG, -TH, BZ + TH])
    f = dict(bare, vert_00=bare["vert_00"] + lip)
    faults += check(f)[5] > 1.0
    # 4. a strip on the wrong face (not mirrored to the north side) is beyond the target
    f = dict(bare, bot_N=bare["bot_S"].translate([0, 5, 0]))
    faults += check(f)[3] > 1.0 or check(f)[2] > 1.0
    assert faults == 4, f"only {faults}/4 planted faults caught"
    return res, faults


# ---- print orientation ----
def as_tent(m):
    """Local angle (corner on the x axis at y = -TH, z = TH) -> outside corner up, legs at 45 deg."""
    m = m.translate([0, TH, -TH]).rotate([-45, 0, 0])   # outward bisector (-y, +z) -> +z
    bb = m.bounding_box()
    m = m.translate([0, 0, -bb[2]]).trim_by_plane([0, 0, 1], FOOT / np.sqrt(2))
    bb = m.bounding_box()
    return m.translate([-bb[0], -bb[1], -bb[2]])


def as_flat(m):
    m = m.rotate([-90, 0, 0])                    # outside (-y) -> +z
    bb = m.bounding_box()
    return m.translate([-bb[0], -bb[1], -bb[2]])


def drawing(pieces, prints, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    def tris(m):
        mesh = m.to_mesh()
        v = np.asarray(mesh.vert_properties)[:, :3]
        return v[np.asarray(mesh.tri_verts)]

    def shade(t, rgb):
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        k = 0.45 + 0.55 * np.clip(n @ np.array([-0.4, -0.6, 0.7]) / 1.0, 0, 1)
        return np.clip(np.outer(k, rgb), 0, 1)

    col = {"top": (0.55, 0.55, 0.6), "vert": (0.75, 0.45, 0.3), "bot": (0.35, 0.5, 0.7)}
    fig = plt.figure(figsize=(16, 11))

    def view(ax, keep, lim, elev, azim, title):
        bx = tris(_box())
        ax.add_collection3d(Poly3DCollection(bx, facecolors=shade(bx, (0.85, 0.72, 0.55)), linewidths=0))
        for k, m in pieces.items():
            m = m ^ keep if keep is not None else m
            if m.is_empty():
                continue
            t = tris(m)
            ax.add_collection3d(Poly3DCollection(t, facecolors=shade(t, col[k.split("_")[0]]), linewidths=0))
        ax.set_xlim(*lim[0]); ax.set_ylim(*lim[1]); ax.set_zlim(*lim[2])
        ax.set_box_aspect([lim[i][1] - lim[i][0] for i in range(3)])
        ax.view_init(elev, azim); ax.set_title(title); ax.set_axis_off()

    a1 = fig.add_subplot(2, 2, 1, projection="3d")
    view(a1, None, ((-5, BX + 5), (-5, BY + 5), (0, BZ + 5)), 25, -60,
         "assembled: grey = TOP, rust = VERTICAL, blue = BOTTOM")
    a2 = fig.add_subplot(2, 2, 2, projection="3d")
    c = 22
    clip = Manifold.cube([c + 5, c + 5, BZ + 10]).translate([-5, -5, -1])
    view(a2, clip, ((-5, c), (-5, c), (0, BZ + 3)), 18, -135, "corner (0,0), outside, full height: 45 deg mitres")
    # print layouts
    a3 = fig.add_subplot(2, 2, 3)
    a3.set_title("as printed (side view of each): tents and flats; mm")
    y = 0
    for name, (m, n) in prints.items():
        bb = m.bounding_box()
        a3.add_patch(plt.Rectangle((0, y), bb[3], bb[5], fill=False))
        a3.text(bb[3] + 3, y + bb[5] / 2, f"{name}  x{n}   {bb[3]:.1f} x {bb[4]:.1f} x {bb[5]:.1f}", va="center")
        y += bb[5] + 6
    a3.set_xlim(0, 420); a3.set_ylim(-3, y + 3); a3.set_aspect("equal")
    a4 = fig.add_subplot(2, 2, 4)
    a4.axis("off")
    a4.text(0, 1, GLUE_NOTES, va="top", family="monospace", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# the label frame (15.8 tall) must clear the top angle's inner edge on the players' side
_LEG_IN = LEG - TH - VENEER - FIT
TOGGLE_LABEL_MAX = (D - _LEG_IN - 0.3 - 15.8 / 2) - panel.TOGGLE_Y


GLUE_NOTES = f"""ORDER: dry-fit all 12 first, then glue the verticals
  (they set the corners), then the bottom strips, then the top angles.

ASSUMED, not measured: veneer {VENEER} mm, +{FIT} mm fit per side.
  Box outside with veneer: {W + 2 * VENEER:g} x {D + 2 * VENEER:g} x {H_OUT + VENEER:g}.
  Thicker veneer -> mitres open; set VENEER and rerun.

Legs {LEG:g} mm wide, {TH:g} thick; strips {STRIP_H:g} tall.
Print: tents with a brim (each leg stands on a {FOOT:g} mm flat)."""


def fused_cap(mitre=False):
    """His idea (11-05): the 4 top angles and the 4 verticals as ONE part, a cage that drops over the
    box. Built from UNMITRED angles overlapping at the corners (mitred ones only touch, and a union
    of touching faces stays 8 bodies); the volume check proves it is the same shape. Printed upside down: the top face on the bed (so no rivets on it; they'd need supports),
    the verticals standing up. The bottom strips can't join it: upside down they'd be 240 mm
    bridges in mid-air, so they stay separate."""
    long_top = local_top(BX, top_rivets=False, mitre=mitre)
    short_top = local_top(BY, top_rivets=False, mitre=mitre)
    parts = [place_top(on_edge(long_top if s in "SN" else short_top, s)) for s in "SNWE"]
    parts += [place_vertical(local_vertical(mitre=mitre), cx, cy) for cx in (0, 1) for cy in (0, 1)]
    cap = Manifold.batch_boolean(parts, OpType.Add)
    cap = cap.rotate([180, 0, 0])                      # top face down on the bed
    bb = cap.bounding_box()
    return cap.translate([-bb[0], -bb[1], -bb[2]])


# ---- top bars (v3, his ask 11-06): flat 7 mm straps across the top face, over the bubbling veneer.
# One long bar between the knob row and the LED row, 4 short bars splitting the display/knob grid
# into its 5 columns, 3 splitting the player grid into its 4. Panel layout coords (gen_top_panel):
# x from the left, y from the far edge toward the DM; box frame: X = x + VF, Y = D - y + VF.
VF = VENEER + FIT
BAR_W = LEG
SPLIT_Y = (panel.KNOB_Y + panel.LED_Y) / 2                                   # 82
UPPER_X = [(a + b) / 2 for a, b in zip(panel.COL_X, panel.COL_X[1:])]       # 51 97 143 189
LOWER_X = [(a + b) / 2 for a, b in zip(panel.PLAYER_X, panel.PLAYER_X[1:])]  # 60 120 180
# what shows ON the top face, as keep-outs (layout coords): rects (x0, y0, x1, y1), circles (x, y, r)
KNOB_CAP_R = 10.0       # encoder knob, ASSUMED <= 20 mm across
ROLL_BEZEL_R = 12.0     # ROLL button bezel, ASSUMED <= 24 mm across
LED_R, NUT_R = 4.0, NUT_D / 2
BAR_CLEAR = 2.0         # least gap from a bar's edge to anything on the face


def face_keepouts():
    rects, circles = [], []
    o = panel.PARTS["oled"]
    ww, wh = o["window"][0] + 2 * o["bevel"], o["window"][1] + 2 * o["bevel"]
    for x, name in zip(panel.COL_X, panel.COL_NAMES):
        wy = panel.OLED_Y + o["window_dy"]
        rects.append((x - ww / 2, wy - wh / 2, x + ww / 2, wy + wh / 2))
        circles.append((x, panel.KNOB_Y, ROLL_BEZEL_R if name == "DAMAGE" else KNOB_CAP_R))
    for x in panel.PLAYER_X:
        circles += [(x, panel.LED_Y, LED_R), (x, panel.TOGGLE_Y, NUT_R)]
    # v4: no glued label frames any more; the nameplates are part of the cage
    return rects, circles


def bar_rects():
    """Each bar's footprint on the plate, layout coords (x0, y0, x1, y1); ends run into the band."""
    h = BAR_W / 2
    e = VF                                     # ends stop at the veneered box's edge, inside the band
    bars = [(-e, SPLIT_Y - h, W + e, SPLIT_Y + h)]
    bars += [(x - h, -e, x + h, SPLIT_Y) for x in UPPER_X]
    bars += [(x - h, SPLIT_Y, x + h, D + e) for x in LOWER_X]
    return bars


def bar_clearance(bars):
    rects, circles = face_keepouts()
    worst = 1e9
    for bx0, by0, bx1, by1 in bars:
        for x0, y0, x1, y1 in rects:
            dx, dy = max(x0 - bx1, bx0 - x1, 0.0), max(y0 - by1, by0 - y1, 0.0)
            worst = min(worst, float(np.hypot(dx, dy)) if dx and dy else max(dx, dy))
        for cx, cy, r in circles:
            dx, dy = max(bx0 - cx, 0.0, cx - bx1), max(by0 - cy, 0.0, cy - by1)
            worst = min(worst, float(np.hypot(dx, dy)) - r)
    return worst


def _rivet_runs(a, b, blocks):
    """Rivet stations along [a, b], skipping 3 mm past each block: a crossing bar (its centre; half
    width BAR_W/2) or (centre, half-width) for anything wider (a boss)."""
    blocks = sorted((c, BAR_W / 2) if np.isscalar(c) else tuple(c) for c in blocks)
    edges = [(a, 0.0)] + [(c, h) for c, h in blocks if a < c < b] + [(b, 0.0)]
    out = []
    for (lo, hl), (hi, hh) in zip(edges, edges[1:]):
        lo2 = lo + hl + 3.0
        hi2 = hi - hh - 3.0
        if hi2 - lo2 < 0:
            continue
        n = max(1, int(round((hi2 - lo2) / RIVET_PITCH)) + 1)
        out += [(lo2 + hi2) / 2] if n == 1 else list(np.linspace(lo2, hi2, n))
    return out


# ---- v4 (his asks 11-06): operator bosses on the upper bars, nameplates in the player sections ----
# X d Y + Z = DAMAGE | MAX: the bars between the displays carry the operators; the DAMAGE|MAX bar
# carries nothing (his call: the only spacer with no operand or equals sign).
OPS = ["d", "+", "=", None]          # one per UPPER_X bar
BOSS_D = 13.0
BOSS_Y = panel.OLED_Y + panel.PARTS["oled"]["window_dy"]     # level with the display windows (25.5)
GLYPH_H = 8.0                        # the glyph's box, tallest side
GLYPH_RAISE = 0.6
# nameplate: fills each player section from the front band up to 2 mm short of the switch nut; a
# 0.3 mm recess takes a 12 mm label-maker strip (self-adhesive, peel to change); a rivet each end
TAPE_W = 12.0
PLATE_TOP_Y = panel.TOGGLE_Y + NUT_R + BAR_CLEAR             # 129
RECESS = (40.0, TAPE_W + 0.6, 0.3)                           # length, height, depth
ORNAMENTS = False      # set per build: v3 = bars only, v4 = bars + bosses/glyphs + nameplates
# v5 (his ask 11-06, "punctuate the d + ="): each boss becomes a medallion. Sunken field, raised rim,
# taller glyph: dry-brushed, the rim and glyph catch the highlight and the field stays dark.
PUNCT = False
FIELD_DEPTH = 0.4      # field sunk below the bar's top face
RIM_W, RIM_H = 0.8, 0.6
PUNCT_RAISE = 1.0      # glyph top above the bar's top face (so 1.4 mm proud of the field)
PUNCT_H = 7.6          # glyph box, shrunk to stay clear inside the rim
# v6 (his asks 11-06): the last words on the top, "MAX" and "ROLL", as plaques in the medallion style,
# hung on the long bar right under their control; and no rivets crowding (band rivets that land on
# a nameplate or within RIVET_SPACING of another rivet are dropped).
LABELS = False
LABEL_TEXT = [("ROLL", panel.COL_X[3]), ("MAX", panel.COL_X[4])]   # under the ROLL button, the MAX knob
LABEL_CAP = 6.0        # capital height
LABEL_PAD = 1.0        # letters to the rim, each side
LABEL_Y = SPLIT_Y + 1.5            # 83.5: plaque centre, nudged toward the LEDs to clear the ROLL bezel
# v7 (his review as a UI designer, 11-06): v6 hung both words on the divider, under their controls,
# where the hand covers them and MAX read as "P4 MAX". Now each lives inside its own column, on the
# far side of the control: MAX titles its display, hung from the back band; ROLL sits just above the
# button (closer to it than to the DAMAGE display) on a strap across the DAMAGE column. It has to read
# on camera, because whoever opens the box on camera won't know to press it otherwise.
LABEL_LAYOUT = "v6"
_LH = LABEL_CAP + 2 * (LABEL_PAD + RIM_W)                    # plaque height, 9.6
LABEL_SETS = {
    "v6": [("ROLL", panel.COL_X[3], LABEL_Y, None), ("MAX", panel.COL_X[4], LABEL_Y, None)],
    "v7": [("ROLL", panel.COL_X[3], panel.KNOB_Y - ROLL_BEZEL_R - BAR_CLEAR - _LH / 2, "strap"),
           ("MAX", panel.COL_X[4], (LEG - TH - VF) + _LH / 2 - 0.1, None)],     # top edge 0.1 into the band
}
RIVET_SPACING = 8.0


def glyph(ch):
    """A raised operator as a CrossSection centred on (0, 0) in the box frame's (X, Y). +Y points
    away from the DM, i.e. 'up' as he reads the panel, so plain text orientation reads upright."""
    s = PUNCT_H if PUNCT else GLYPH_H
    if ch == "+":
        w = 1.6
        return CrossSection.square([s * 0.85, w]).translate([-s * 0.425, -w / 2]) + \
            CrossSection.square([w, s * 0.85]).translate([-w / 2, -s * 0.425])
    if ch == "=":
        w, g = 1.6, 1.6
        bar = CrossSection.square([s * 0.85, w]).translate([-s * 0.425, 0])
        return bar.translate([0, g / 2]) + bar.translate([0, -g / 2 - w])
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    tp = TextPath((0, 0), ch, size=10, prop=FontProperties(family="DejaVu Sans", weight="bold"))
    cs = CrossSection([np.asarray(q, float) for q in tp.to_polygons() if len(q) > 2], FillRule.EvenOdd)
    b = cs.bounds()                                          # (xmin, ymin, xmax, ymax)
    k = s / max(b[2] - b[0], b[3] - b[1])
    return cs.translate([-(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2]).scale([k, k])


def text_cs(txt, cap=LABEL_CAP):
    """Bold capitals as a CrossSection centred on (0, 0), DM-upright like glyph()."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    fp = FontProperties(family="DejaVu Sans", weight="bold")
    hb = TextPath((0, 0), "H", size=10, prop=fp).get_extents()
    k = cap / hb.height
    tp = TextPath((0, 0), txt, size=10, prop=fp)
    cs = CrossSection([np.asarray(q, float) for q in tp.to_polygons() if len(q) > 2], FillRule.EvenOdd)
    b = cs.bounds()
    return cs.translate([-(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2]).scale([k, k])


def label_plates():
    """Per label: (text, centre x, centre y (layout), outer w, outer h, mount)."""
    out = []
    for txt, x, y, mount in LABEL_SETS[LABEL_LAYOUT]:
        b = text_cs(txt).bounds()
        w = (b[2] - b[0]) + 2 * (LABEL_PAD + RIM_W)
        out.append((txt, x, y, w, _LH, mount))
    return out


def label_straps():
    """Layout rects of the straps that carry 'strap' plaques: bar to bar across the column."""
    out = []
    for txt, x, y, w, h, mount in label_plates():
        if mount == "strap":
            i = panel.COL_X.index(x)
            out.append((UPPER_X[i - 1], y - BAR_W / 2, UPPER_X[i], y + BAR_W / 2))
    return out


def _rrect(w, h, r):
    return CrossSection.square([w - 2 * r, h - 2 * r]).translate([-(w - 2 * r) / 2, -(h - 2 * r) / 2]) \
        .offset(r, JoinType.Round, 2.0, 32)


def nameplate_rects():
    """Per player section (layout coords): the plate (band to bar, nut to edge) and its recess."""
    band = LEG - TH - VF
    xs = [band] + [v for x in LOWER_X for v in (x - BAR_W / 2, x + BAR_W / 2)] + [W - band]
    plates, recesses = [], []
    vis_mid = (PLATE_TOP_Y + D - band) / 2
    rl, rh, _ = RECESS
    for i, px in enumerate(panel.PLAYER_X):
        x0, x1 = xs[2 * i], xs[2 * i + 1]
        plates.append((x0 - 1.0, PLATE_TOP_Y, x1 + 1.0, D + VF))     # 1 mm into the band/bars
        recesses.append((px - rl / 2, vis_mid - rh / 2, px + rl / 2, vis_mid + rh / 2))
    return plates, recesses


def _layout_box(r, z0, z1):
    x0, y0, x1, y1 = r
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0 + VF, D - y1 + VF, z0])


def ornaments():
    """Bosses + nameplates (add), recess cutters (cut), rivet spots, and what goes on AFTER the cut
    (glyphs, v5 rims), in the box frame."""
    z = BZ + TH
    add, cut, spots, after = [], [], [], []
    r = BOSS_D / 2
    for x, op in zip(UPPER_X, OPS):
        if op is None:
            continue
        cx, cy = x + VF, D - BOSS_Y + VF
        add.append(Manifold.cylinder(TH, r, r, 64).translate([cx, cy, BZ]))
        if PUNCT:
            ri = r - RIM_W
            cut.append(Manifold.cylinder(FIELD_DEPTH + 1, ri, ri, 64).translate([cx, cy, z - FIELD_DEPTH]))
            ring = Manifold.cylinder(RIM_H + 0.05, r, r, 64) - \
                Manifold.cylinder(RIM_H + 1, ri, ri, 64).translate([0, 0, -0.5])
            after.append(ring.translate([cx, cy, z - 0.05]))
            g0 = z - FIELD_DEPTH - 0.05
            after.append(Manifold.extrude(glyph(op), PUNCT_RAISE - (g0 - z)).translate([cx, cy, g0]))
        else:
            after.append(Manifold.extrude(glyph(op), GLYPH_RAISE + 0.05).translate([cx, cy, z - 0.05]))
    for sr in (label_straps() if LABELS else []):
        add.append(_layout_box(sr, BZ, z))
    for txt, x, y, w, h, _ in (label_plates() if LABELS else []):
        cx, cy = x + VF, D - y + VF
        outer = _rrect(w, h, 1.5)
        inner = _rrect(w - 2 * RIM_W, h - 2 * RIM_W, 0.8)
        add.append(Manifold.extrude(outer, TH).translate([cx, cy, BZ]))
        cut.append(Manifold.extrude(inner, FIELD_DEPTH + 1).translate([cx, cy, z - FIELD_DEPTH]))
        after.append(Manifold.extrude(outer - inner, RIM_H + 0.05).translate([cx, cy, z - 0.05]))
        g0 = z - FIELD_DEPTH - 0.05
        after.append(Manifold.extrude(text_cs(txt), PUNCT_RAISE - (g0 - z)).translate([cx, cy, g0]))
    for pr, rr in zip(*nameplate_rects()):
        add.append(_layout_box(pr, BZ, z))
        cut.append(_layout_box(rr, z - RECESS[2], z + 1))
        ym = D - (rr[1] + rr[3]) / 2 + VF
        for ex in ((pr[0] + 1.0 + rr[0]) / 2, (rr[2] + pr[2] - 1.0) / 2):
            spots.append(((ex + VF, ym, z), (0, 0, 1)))
    return (Manifold.batch_boolean(add, OpType.Add), Manifold.batch_boolean(cut, OpType.Add), spots,
            Manifold.batch_boolean(after, OpType.Add))


def ornament_clearance(boss_d=BOSS_D):
    """Least gap: bosses to the display openings; nameplates to the switch nuts and LEDs."""
    rects, circles = face_keepouts()
    worst = 1e9
    for x, op in zip(UPPER_X, OPS):
        if op is None:
            continue
        for x0, y0, x1, y1 in rects:
            dx, dy = max(x0 - x, 0.0, x - x1), max(y0 - BOSS_Y, 0.0, BOSS_Y - y1)
            worst = min(worst, float(np.hypot(dx, dy)) - boss_d / 2)
    boxes = [(x - w / 2, y - h / 2, x + w / 2, y + h / 2) for _, x, y, w, h, _ in label_plates()] \
        + label_straps() if LABELS else []
    for px0, py0, px1, py1 in boxes:
        for cx, cy, r in circles:
            dx, dy = max(px0 - cx, 0.0, cx - px1), max(py0 - cy, 0.0, cy - py1)
            worst = min(worst, float(np.hypot(dx, dy)) - r)
        for x0, y0, x1, y1 in rects:                       # the display openings
            dx, dy = max(x0 - px1, px0 - x1, 0.0), max(y0 - py1, py0 - y1, 0.0)
            worst = min(worst, float(np.hypot(dx, dy)) if dx and dy else max(dx, dy))
    for x0, y0, x1, y1 in nameplate_rects()[0]:
        for cx, cy, r in circles:
            dx, dy = max(x0 - cx, 0.0, cx - x1), max(y0 - cy, 0.0, cy - y1)
            worst = min(worst, float(np.hypot(dx, dy)) - r)
    return worst


def top_bars(rivets=True):
    """The bars in the box frame, on the top face (z BZ..BZ+TH), plus their rivet spots."""
    m, spots = [], []
    band = LEG - TH - VF                       # band's inner edge, in from the plate edge
    for x0, y0, x1, y1 in bar_rects():
        X0, X1 = x0 + VF, x1 + VF
        Y0, Y1 = D - y1 + VF, D - y0 + VF
        m.append(Manifold.cube([X1 - X0, Y1 - Y0, TH]).translate([X0, Y0, BZ]))
    z = BZ + TH
    long_y = D - SPLIT_Y + VF
    lab = [(x, w / 2) for _, x, y, w, h, _ in label_plates() if abs(y - SPLIT_Y) < h] \
        if (ORNAMENTS and LABELS) else []                  # only plaques that sit on the long bar
    for x in _rivet_runs(band, W - band, UPPER_X + LOWER_X + lab):
        spots.append(((x + VF, long_y, z), (0, 0, 1)))
    for x, op in zip(UPPER_X, OPS if ORNAMENTS else [None] * len(UPPER_X)):
        # v6: the plain DAMAGE|MAX bar spaces its rivets as if it had a boss, so all four bars match
        blk = [(BOSS_Y, BOSS_D / 2)] if (op or (ORNAMENTS and LABELS)) else []
        for y in _rivet_runs(band, SPLIT_Y - BAR_W / 2, blk):
            spots.append(((x + VF, D - y + VF, z), (0, 0, 1)))
    for x in LOWER_X:
        hi = PLATE_TOP_Y - 0.5 if ORNAMENTS else D - band   # v4: the bar ends in the nameplates
        lo = SPLIT_Y + BAR_W / 2
        for _, lx, ly, w, h, _ in (label_plates() if (ORNAMENTS and LABELS) else []):
            if abs(x - lx) <= w / 2 + RIVET_D and ly + h / 2 > lo:   # v6: a plaque on this bar's top end
                lo = max(lo, ly + h / 2 + 1.0)
        for y in _rivet_runs(lo, hi, []):
            spots.append(((x + VF, D - y + VF, z), (0, 0, 1)))
    if ORNAMENTS:
        orn, _, osp, _ = ornaments()
        m.append(orn)
        spots += osp
    bars = Manifold.batch_boolean(m, OpType.Add)
    return (add_rivets(bars, spots) if rivets else bars), len(spots)


def band_rivet_spots():
    """The top band's top-face rivets in the box frame (what local_top puts there), as (x, y)."""
    inset = LEG / 2 - TH
    out = []
    for s in stations(BX):
        out += [(s, inset), (s, BY - inset)]
    for s in stations(BY):
        out += [(inset, s), (BX - inset, s)]
    return out


def bar_rivet_spots():
    """Every rivet top_bars() places (bars, nameplates), as (x, y) in the box frame."""
    got = []
    global add_rivets
    keep = add_rivets
    add_rivets = lambda m, spots: (got.extend(spots), m)[1]
    try:
        top_bars()
    finally:
        add_rivets = keep
    return [(p[0], p[1]) for p, _ in got]


def band_rivets_kept():
    """v6: drop band rivets on the front (players') band, where the nameplates carry their own, and
    any that crowd another rivet."""
    others = bar_rivet_spots()
    plates = nameplate_rects()[0]
    kept = []
    for X, Y in band_rivet_spots():
        if Y < LEG:                                    # front band: box y ~ 0 is the players' edge
            continue
        x, y = X - VF, D - (Y - VF)
        on_plate = any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in plates)
        crowd = any(np.hypot(X - a, Y - b) < RIVET_SPACING for a, b in others)
        if not (on_plate or crowd):
            kept.append((X, Y))
    return kept


def fused_cage(mitre=False, relief=RELIEF, top_rivets=False, bars=False, upright=False, top_only=False):
    """His next step (11-05, after the fused cap printed perfectly): the cap PLUS the 4 bottom strips,
    all 12 edges as ONE part. Same build as fused_cap (unmitred, overlapping). Printed the same way,
    top face down, so the strips are the LAST layers: each is a 240/150 mm span over air and needs
    supports (tree supports; below each strip is only the top angle's side leg, 62 mm down).
    top_rivets=True (v2, his ask 11-05): he prints it in his own orientation, so the top face gets its
    rivets back; the STL stays top-face down, so they're the lowest points (reorient in the slicer).
    top_only=True (his ask 11-06): just the top, the 4 top angles and the face, no verticals and no
    bottom strips; unmitred, so the corners are closed with no notch for a vertical."""
    v6 = LABELS and bars and ORNAMENTS and top_rivets      # band top rivets placed here, filtered
    long_top = local_top(BX, relief, top_rivets=top_rivets and not v6, mitre=mitre)
    short_top = local_top(BY, relief, top_rivets=top_rivets and not v6, mitre=mitre)
    parts = [place_top(on_edge(long_top if s in "SN" else short_top, s)) for s in "SNWE"]
    if not top_only:
        parts += [on_edge(local_bottom(BX if s in "SN" else BY, mitre=mitre), s) for s in "SNWE"]
        parts += [place_vertical(local_vertical(relief, mitre=mitre, ground_mitre=mitre), cx, cy)
                  for cx in (0, 1) for cy in (0, 1)]
    if bars:
        parts.append(top_bars()[0])
    cage = Manifold.batch_boolean(parts, OpType.Add)
    if bars and ORNAMENTS:
        o = ornaments()                        # recesses last: the band and bars would refill them;
        cage = (cage - o[1]) + o[3]            # then the glyphs (and v5 rims) go on
        if v6:
            cage = add_rivets(cage, [((x, y, BZ + TH), (0, 0, 1)) for x, y in band_rivets_kept()])
    if upright:
        return cage                            # box frame, for probing (checks only)
    cage = cage.rotate([180, 0, 0])                    # top face down on the bed
    bb = cage.bounding_box()
    return cage.translate([-bb[0], -bb[1], -bb[2]])


def main():
    res, faults = run_checks()
    pieces = assembled()
    prints = {
        "top_long":     (as_tent(local_top(BX)), 2),
        "top_short":    (as_tent(local_top(BY)), 2),
        "vertical":     (as_tent(local_vertical()), 4),
        "bottom_long":  (as_flat(local_bottom(BX)), 2),
        "bottom_short": (as_flat(local_bottom(BY)), 2),
    }
    for name, (m, n) in prints.items():
        bb = m.bounding_box()
        assert max(bb[3], bb[4]) <= BED, f"{name} too long for the bed: {bb[3]:.1f}"
        assert bb[2] > -1e-6 and m.genus() == 0, f"{name}: bad orientation/genus {m.genus()}"
        # outside faces (and rivets) UP: a tent is wider than tall and its top is the outside
        # corner; a strip carries its rivets above its TH-thick body
        if name.startswith("bottom"):
            assert (m ^ Manifold.cube([1e4, 1e4, 1e4]).translate([-1, -1, TH + 0.05])).volume() > 1, name
        else:
            assert bb[4] > bb[5] and abs(bb[4] - 2 * LEG / np.sqrt(2)) < 1.0, f"{name} not a tent: {bb}"
            peak = m ^ Manifold.cube([1e4, 1e4, 1e4]).translate([-1, -1, bb[5] - 0.3])
            pb = peak.bounding_box()
            assert abs((pb[1] + pb[4]) / 2 - bb[4] / 2) < 1.0, f"{name}: peak off centre {pb}"
        nt = panel.write_stl(m, os.path.join(HERE, f"dmbox_trim_{name}_v1.stl"))
        print(f"{name:13s} x{n}  {bb[3]:6.1f} x {bb[4]:5.1f} x {bb[5]:5.1f} mm  {m.volume() / 1000:5.2f} cm3  {nt} tris")
    drawing(pieces, prints, os.path.join(HERE, "dmbox_trim_v1_drawing.png"))
    cap = fused_cap()
    bb = cap.bounding_box()
    assert len(cap.decompose()) == 1, "fused cap is not one piece"
    same = abs(cap.volume() - fused_cap(mitre=True).volume())
    # allowed: where the pieces overlap they fill each other's RELIEF groove (~1 mm3 a corner)
    assert same < 12.0, f"fused cap differs from the mitred pieces by {same:.2f} mm3"
    assert cap.genus() == 1, f"fused cap genus {cap.genus()} (a ring frame is 1)"
    assert max(bb[3], bb[4]) <= BED, f"fused cap too big for the bed: {bb}"
    # the top face is the lowest layer: a full frame of plastic at z = 0..TH
    first = cap ^ Manifold.cube([1e4, 1e4, 0.2])
    assert abs(first.volume() / 0.2 - (2 * LEG * (BX + BY + 4 * TH) - 4 * LEG ** 2)) < 15, "cap not top-face down"
    nt = panel.write_stl(cap, os.path.join(HERE, "dmbox_trim_cap_fused_v1.stl"))
    print(f"fused cap     x1  {bb[3]:6.1f} x {bb[4]:5.1f} x {bb[5]:5.1f} mm  {cap.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (+ the 4 bottom strips separately); differs from the mitred set by {same:.1f} mm3 (relief fills)")
    cage = fused_cage()
    bb = cage.bounding_box()
    assert len(cage.decompose()) == 1, "fused cage is not one piece"
    same = abs(cage.volume() - fused_cage(mitre=True).volume())
    # with no relief groove the fused and mitred sets are the SAME solid; the relief-on gap (~15 mm3)
    # is only grooves filled where pieces overlap
    bare = abs(fused_cage(relief=0).volume() - fused_cage(mitre=True, relief=0).volume())
    assert bare < 1e-3, f"fused cage differs from the mitred pieces by {bare:.4f} mm3 (no relief)"
    # 2 rings + 4 posts: 8 corners, 12 edges -> 12 - 8 + 1 = 5 holes
    assert cage.genus() == 5, f"fused cage genus {cage.genus()} (two rings joined by 4 posts is 5)"
    assert max(bb[3], bb[4]) <= BED, f"fused cage too big for the bed: {bb}"
    first = cage ^ Manifold.cube([1e4, 1e4, 0.2])
    assert abs(first.volume() / 0.2 - (2 * LEG * (BX + BY + 4 * TH) - 4 * LEG ** 2)) < 15, "cage not top-face down"
    # it differs from the cap by exactly the 4 strips (as fused, rivets on, no mitres to share)
    strips = sum(on_edge(local_bottom(BX if s in "SN" else BY), s).volume() for s in "SNWE")
    assert abs(cage.volume() - cap.volume() - strips) < 15, "cage != cap + strips"
    # the strips are the top 5.4 mm of the print: a full ring up there, nothing beneath but supports
    last = cage ^ Manifold.cube([1e4, 1e4, 1e4]).translate([-1, -1, bb[5] - 0.2])
    assert abs(last.volume() / 0.2 - 2 * TH * (BX + BY + 2 * TH)) < 15, "strips not at the top of the print"
    nt = panel.write_stl(cage, os.path.join(HERE, "dmbox_trim_cage_fused_v1.stl"))
    print(f"fused cage    x1  {bb[3]:6.1f} x {bb[4]:5.1f} x {bb[5]:5.1f} mm  {cage.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (all 12 edges); differs from the mitred set by {same:.1f} mm3; strips span "
          f"{BX:.1f}/{BY:.1f} mm at z {bb[5] - STRIP_H:.1f}..{bb[5]:.1f} -> SUPPORTS")
    # v2: the same cage with rivets on the top face
    cage2 = fused_cage(top_rivets=True)
    bb2 = cage2.bounding_box()
    assert len(cage2.decompose()) == 1 and cage2.genus() == 5, "cage v2 not one 5-hole body"
    n_top = 2 * len(stations(BX)) + 2 * len(stations(BY))
    one = add_rivets(Manifold.cube([10, 10, 1]).translate([-5, -5, -1]), [((0, 0, 0), (0, 0, 1))]).volume() - 100
    assert abs(cage2.volume() - cage.volume() - n_top * one) < 0.5,         f"v2 adds {cage2.volume() - cage.volume():.2f} mm3, expected {n_top} rivets = {n_top * one:.2f}"
    # the rivets face OUT of the top face: top-face down, they are the only thing below the frame
    tips = cage2 ^ Manifold.cube([1e4, 1e4, RIVET_H - 0.1]).translate([-1, -1, 0])
    assert len(tips.decompose()) == n_top, f"{len(tips.decompose())} rivet tips under the top face, want {n_top}"
    assert abs(bb2[5] - bb[5] - RIVET_H) < 1e-3, "v2 height != v1 + rivet"
    nt = panel.write_stl(cage2, os.path.join(HERE, "dmbox_trim_cage_fused_v2.stl"))
    print(f"fused cage v2 x1  {bb2[3]:6.1f} x {bb2[4]:5.1f} x {bb2[5]:5.1f} mm  {cage2.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (+{n_top} rivets on the top face)")
    # v3: v2 + the top bars
    clear = bar_clearance(bar_rects())
    assert clear >= BAR_CLEAR, f"a bar is {clear:.2f} mm from something on the top face"
    # planted: a bar slid 12 mm onto the X display / onto P1's switch must fail the clearance
    for fault in ([(UPPER_X[0] - 12 - 3.5, 0.0, UPPER_X[0] - 12 + 3.5, SPLIT_Y)],
                  [(LOWER_X[0] - 26 - 3.5, SPLIT_Y, LOWER_X[0] - 26 + 3.5, D)]):
        assert bar_clearance(fault) < BAR_CLEAR, f"planted bar fault not caught: {fault}"
    cage3 = fused_cage(top_rivets=True, bars=True)
    bb3 = cage3.bounding_box()
    # 5 holes in the cage + 1 (long bar splits the top ring) + 4 upper + 3 lower windows
    assert len(cage3.decompose()) == 1 and cage3.genus() == 13, f"cage v3 genus {cage3.genus()} (want 13)"
    assert abs(bb3[5] - bb2[5]) < 1e-3 and abs(bb3[3] - bb2[3]) < 1e-3, "bars changed the outline"
    bar_m, n_br = top_bars()
    # the bars stay on the top face: nothing below its plane, nothing above a rivet
    assert (bar_m ^ _slab(z=(-1e4, BZ - 0.01))).volume() < 1e-6, "bar below the top face"
    nt = panel.write_stl(cage3, os.path.join(HERE, "dmbox_trim_cage_fused_v3.stl"))
    print(f"fused cage v3 x1  {bb3[3]:6.1f} x {bb3[4]:5.1f} x {bb3[5]:5.1f} mm  {cage3.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (+1 long, {len(UPPER_X)} upper, {len(LOWER_X)} lower bars, {n_br} rivets; nearest face part {clear:.1f} mm)")
    # v4: v3 + operator bosses (d + =) + nameplates in the player sections
    global ORNAMENTS
    ORNAMENTS = True
    oc = ornament_clearance()
    assert oc >= BAR_CLEAR, f"a boss or nameplate is {oc:.2f} mm from something on the face"
    assert ornament_clearance(boss_d=20.0) < BAR_CLEAR, "planted fault (20 mm boss) not caught"
    for op in OPS:
        if op:
            b = glyph(op).bounds()
            reach = max(np.hypot(x, y) for x in (b[0], b[2]) for y in (b[1], b[3]))
            assert reach <= BOSS_D / 2 - 0.4, f"glyph {op!r} reaches {reach:.2f} mm, boss radius {BOSS_D / 2}"
            assert glyph(op).area() > 8.0, f"glyph {op!r} empty or tiny"
    cage4 = fused_cage(top_rivets=True, bars=True)
    bb4 = cage4.bounding_box()
    assert len(cage4.decompose()) == 1 and cage4.genus() == 13, f"cage v4 genus {cage4.genus()} (want 13)"
    assert abs(bb4[3] - bb3[3]) < 1e-3 and abs(bb4[4] - bb3[4]) < 1e-3, "v4 changed the footprint"
    # each recess is really a 0.3 mm pocket with a floor (probe the cage in the box frame, unrotated)
    box_cage = fused_cage(top_rivets=True, bars=True, upright=True)
    for (x0, y0, x1, y1) in nameplate_rects()[1]:
        pocket = _layout_box((x0 + 1, y0 + 1, x1 - 1, y1 - 1), BZ + TH - RECESS[2] + 0.02, BZ + TH - 0.02)
        floor = pocket.translate([0, 0, -RECESS[2]])
        assert (box_cage ^ pocket).volume() < 1e-3, f"nameplate recess at x {x0:.0f} is filled"
        assert (box_cage ^ floor).volume() > 0.9 * floor.volume(), f"nameplate at x {x0:.0f} has no floor"
    nt = panel.write_stl(cage4, os.path.join(HERE, "dmbox_trim_cage_fused_v4.stl"))
    print(f"fused cage v4 x1  {bb4[3]:6.1f} x {bb4[4]:5.1f} x {bb4[5]:5.1f} mm  {cage4.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (+ bosses {[o for o in OPS if o]}, 4 nameplates, recess {RECESS[0]:g} x {RECESS[1]:g} x {RECESS[2]:g}; "
          f"nearest face part {oc:.1f} mm)")
    # v5: v4 with punctuated medallions
    global PUNCT
    PUNCT = True
    ri = BOSS_D / 2 - RIM_W
    for op in OPS:
        if op:
            b = glyph(op).bounds()
            reach = max(np.hypot(x, y) for x in (b[0], b[2]) for y in (b[1], b[3]))
            gapr = ri - reach
            assert gapr >= 0.4, f"glyph {op!r} {gapr:.2f} mm from the rim (want >= 0.4)"
    cage5 = fused_cage(top_rivets=True, bars=True)
    bb5 = cage5.bounding_box()
    assert len(cage5.decompose()) == 1 and cage5.genus() == 13, f"cage v5 genus {cage5.genus()} (want 13)"
    assert abs(bb5[3] - bb4[3]) < 1e-3 and abs(bb5[4] - bb4[4]) < 1e-3, "v5 changed the footprint"
    # probe each medallion in the box frame: field sunk, rim up, glyph tallest
    bc = fused_cage(top_rivets=True, bars=True, upright=True)
    z = BZ + TH
    for x, op in zip(UPPER_X, OPS):
        if not op:
            continue
        cx, cy = x + VF, D - BOSS_Y + VF
        rim = (Manifold.cylinder(RIM_H - 0.1, BOSS_D / 2 - 0.1, BOSS_D / 2 - 0.1, 64)
               - Manifold.cylinder(RIM_H, ri + 0.1, ri + 0.1, 64).translate([0, 0, -0.05])).translate([cx, cy, z + 0.02])
        assert (bc ^ rim).volume() > 0.95 * rim.volume(), f"{op!r}: rim missing"
        g = Manifold.extrude(glyph(op), 0.1)
        top = g.translate([cx, cy, z + PUNCT_RAISE - 0.15])
        assert (bc ^ top).volume() > 0.95 * top.volume(), f"{op!r}: glyph not {PUNCT_RAISE} mm proud"
        above = g.translate([cx, cy, z + PUNCT_RAISE + 0.05])
        assert (bc ^ above).volume() < 1e-6, f"{op!r}: glyph taller than {PUNCT_RAISE}"
        # the field: a ring of empty space just inside the rim, below the bar top
        moat = (Manifold.cylinder(FIELD_DEPTH - 0.1, ri - 0.05, ri - 0.05, 64)
                - Manifold.cylinder(FIELD_DEPTH, ri - 0.35, ri - 0.35, 64).translate([0, 0, -0.05]))
        moat = moat.translate([cx, cy, z - FIELD_DEPTH + 0.05])
        assert (bc ^ moat).volume() < 0.02 * moat.volume(), f"{op!r}: field not sunk"
    nt = panel.write_stl(cage5, os.path.join(HERE, "dmbox_trim_cage_fused_v5.stl"))
    print(f"fused cage v5 x1  {bb5[3]:6.1f} x {bb5[4]:5.1f} x {bb5[5]:5.1f} mm  {cage5.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (medallions: field -{FIELD_DEPTH}, rim +{RIM_H} x {RIM_W} wide, glyph +{PUNCT_RAISE}, {PUNCT_H} tall)")
    # v6: v5 + MAX / ROLL plaques + band rivets de-crowded; v7: the same checks, plaques moved
    global LABELS, LABEL_LAYOUT
    LABELS = True
    for LABEL_LAYOUT, ver, genus in (("v6", 6, 13), ("v7", 7, 14)):     # v7: the ROLL strap adds a window
        build_labelled(ver, genus, bb5)
    build_top_only()                                                      # v7's top, on its own
    LABEL_LAYOUT = "v6"
    LABELS = False
    PUNCT = False
    ORNAMENTS = False
    w, pair, gap, extra, intr, lift = res
    print(f"bare tiling: overlap {w:.4f} mm3, uncovered {gap:.4f}, beyond {extra:.4f}, into box {intr:.4f}, "
          f"lift/drop interference {lift:.4f}; planted faults caught {faults}/4")
    print(f"box with veneer+fit {BX:.1f} x {BY:.1f} x {BZ:.1f}")
    total = sum(m.volume() * n for m, n in prints.values()) / 1000
    print(f"total {total:.1f} cm3 (~{total * 1.24:.0f} g PLA)")


def build_labelled(ver, genus, bb5):
    """v6/v7: checks + STL for a labelled cage (LABEL_LAYOUT picks where the words go)."""
    ocl = ornament_clearance()
    assert ocl >= BAR_CLEAR, f"v{ver}: a plaque/boss/nameplate is {ocl:.2f} mm from something on the face"
    for txt, x, y, w, h, _ in label_plates():
        tb = text_cs(txt).bounds()
        assert (w - 2 * RIM_W) - (tb[2] - tb[0]) >= 2 * LABEL_PAD - 1e-6, f"{txt}: letters reach the rim"
    # rivet spacing: every top-face rivet >= RIVET_SPACING from every other, none on a recess
    pts = np.array(band_rivets_kept() + bar_rivet_spots())
    dd = np.hypot(*(pts[:, None, :] - pts[None, :, :]).transpose(2, 0, 1)); np.fill_diagonal(dd, 1e9)
    assert dd.min() >= RIVET_SPACING - 1e-6, f"rivets {dd.min():.2f} mm apart (< {RIVET_SPACING})"
    allp = np.array(band_rivet_spots() + bar_rivet_spots())       # planted: the unfiltered set must fail
    da = np.hypot(*(allp[:, None, :] - allp[None, :, :]).transpose(2, 0, 1)); np.fill_diagonal(da, 1e9)
    assert da.min() < RIVET_SPACING, "planted fault (unfiltered band rivets) not caught"
    for x0, y0, x1, y1 in nameplate_rects()[1]:
        for X, Y in pts:
            x, y = X - VF, D - (Y - VF)
            gap_ = np.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) - RIVET_D / 2
            assert gap_ >= 1.0, f"rivet at ({x:.1f}, {y:.1f}) {gap_:.2f} mm from a recess"
    # no rivet on a plaque either
    for _, x, y, w, h, _ in label_plates():
        for X, Y in pts:
            xx, yy = X - VF, D - (Y - VF)
            gap_ = np.hypot(max(x - w / 2 - xx, 0, xx - x - w / 2), max(y - h / 2 - yy, 0, yy - y - h / 2))
            assert gap_ - RIVET_D / 2 >= 1.0, f"rivet at ({xx:.1f}, {yy:.1f}) on/near a plaque"
    cage = fused_cage(top_rivets=True, bars=True)
    bbl = cage.bounding_box()
    assert len(cage.decompose()) == 1 and cage.genus() == genus, f"cage v{ver} genus {cage.genus()} (want {genus})"
    assert abs(bbl[3] - bb5[3]) < 1e-3 and abs(bbl[4] - bb5[4]) < 1e-3 and abs(bbl[5] - bb5[5]) < 1e-3, f"v{ver} outline"
    bcl = fused_cage(top_rivets=True, bars=True, upright=True)
    z = BZ + TH
    for txt, x, y, w, h, _ in label_plates():
        cx, cy = x + VF, D - y + VF
        letters = Manifold.extrude(text_cs(txt), 0.1)
        top = letters.translate([cx, cy, z + PUNCT_RAISE - 0.15])
        assert (bcl ^ top).volume() > 0.95 * top.volume(), f"{txt}: letters not {PUNCT_RAISE} mm proud"
        assert (bcl ^ letters.translate([cx, cy, z + PUNCT_RAISE + 0.05])).volume() < 1e-6, f"{txt}: too tall"
        rim = Manifold.extrude(_rrect(w - 0.2, h - 0.2, 1.4) - _rrect(w - 2 * RIM_W + 0.2, h - 2 * RIM_W + 0.2, 0.9),
                               RIM_H - 0.1).translate([cx, cy, z + 0.02])
        assert (bcl ^ rim).volume() > 0.95 * rim.volume(), f"{txt}: rim missing"
        moat = Manifold.extrude(_rrect(w - 2 * RIM_W - 0.1, h - 2 * RIM_W - 0.1, 0.75)
                                - _rrect(w - 2 * RIM_W - 0.6, h - 2 * RIM_W - 0.6, 0.5),
                                FIELD_DEPTH - 0.1).translate([cx, cy, z - FIELD_DEPTH + 0.05])
        assert (bcl ^ moat).volume() < 0.02 * moat.volume(), f"{txt}: field not sunk"
    nt = panel.write_stl(cage, os.path.join(HERE, f"dmbox_trim_cage_fused_v{ver}.stl"))
    lp = ", ".join(f"{t} {w:.1f} x {h:.1f}" for t, _, _, w, h, _ in label_plates())
    print(f"fused cage v{ver} x1  {bbl[3]:6.1f} x {bbl[4]:5.1f} x {bbl[5]:5.1f} mm  {cage.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (plaques {lp}; {len(band_rivets_kept())}/{len(band_rivet_spots())} band rivets kept; "
          f"closest rivets {dd.min():.1f} mm; nearest face part {ocl:.1f} mm)")



def build_top_only():
    """His ask 11-06: only the top of cage v7, the 4 top angles + the face, no verticals, no notches.
    Proof it is v7's top: it equals the v7 cage cut at the top angles' lower edge (minus the stubs of
    the verticals, which overlap the angles there and add nothing). STL upright: legs on the bed."""
    top = fused_cage(top_rivets=True, bars=True, upright=True, top_only=True)
    full = fused_cage(top_rivets=True, bars=True, upright=True)
    z0 = BZ + TH - LEG                                  # lower edge of the top angles' side legs
    bt = top.bounding_box()
    assert abs(bt[2] - z0) < 1e-6, f"top part starts at z {bt[2]:.3f}, want {z0:.3f}"
    assert len(top.decompose()) == 1, f"top part is {len(top.decompose())} bodies"
    slab = cut(full, [0, 0, 1], z0)
    assert (top - slab).volume() < 1e-3, "top part has material v7 doesn't"
    # v7 has more only where the verticals' stubs filled the top angles' relief groove (the inside
    # corner, z BZ - RELIEF .. BZ, against a side face) for the last LEG - TH at each corner. Without
    # the verticals the groove runs out to the corner, as it does along the rest of each edge.
    lost = slab - top
    diff = lost.volume()
    for pc in lost.decompose():
        b = pc.bounding_box()
        in_groove = b[2] >= BZ - RELIEF - 1e-6 and b[5] <= BZ + 1e-6 and (
            b[0] >= -RELIEF - 1e-6 and b[3] <= RELIEF + 1e-6 or b[0] >= BX - RELIEF - 1e-6 and b[3] <= BX + RELIEF + 1e-6
            or b[1] >= -RELIEF - 1e-6 and b[4] <= RELIEF + 1e-6 or b[1] >= BY - RELIEF - 1e-6 and b[4] <= BY + RELIEF + 1e-6)
        assert in_groove or pc.volume() < 1e-4, f"top part lost {pc.volume():.3f} mm3 outside the relief groove at {b}"
    assert diff < 8 * RELIEF * RELIEF * (LEG - TH) * 1.01, f"top part lost {diff:.3f} mm3 (more than 8 groove stubs)"
    # no notch: each top corner's side legs are solid all the way round (a mitred angle leaves a
    # 45 deg gap there). Probe a 1 mm cube in each leg just past the corner.
    for X in (-TH / 2, BX + TH / 2):
        for Y in (-TH / 2, BY + TH / 2):
            probe = Manifold.cube([0.4, 0.4, 1.0], center=True).translate([X, Y, z0 + 1.0])
            assert (top ^ probe).volume() > 0.95 * probe.volume(), f"corner ({X:.1f}, {Y:.1f}) is notched"
    notched = cut(top, [1, 1, 0], 2.0)                  # planted fault: chop a corner off
    pr = Manifold.cube([0.4, 0.4, 1.0], center=True).translate([-TH / 2, -TH / 2, z0 + 1.0])
    assert (notched ^ pr).volume() < 1e-6, "planted fault (cut corner) not caught"
    out = top.translate([-bt[0], -bt[1], -bt[2]])
    nt = panel.write_stl(out, os.path.join(HERE, "dmbox_trim_top_v7.stl"))
    bo = out.bounding_box()
    print(f"top only (v7)  {bo[3]:6.1f} x {bo[4]:5.1f} x {bo[5]:5.1f} mm  {out.volume() / 1000:5.2f} cm3  {nt} tris"
          f"  (genus {top.genus()}; = v7 above z {z0:.1f} but {diff:.1f} mm3 of groove stubs; 4 corners closed)")


if __name__ == "__main__":
    main()
