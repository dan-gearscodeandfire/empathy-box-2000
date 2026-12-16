"""DM box (Empathy Box 2000 master): walls, snap-fit top and bottom plates, and a snap coupon, as STLs.

Dan's calls (2026-11-03): the top plate SNAPS onto the walls and the bottom uses the same snap; he
edge bands every outside face, seam included. The plates sit ON the walls with the same 240 x 150
outline. The bottom pops off from underneath; the top comes off from inside once the bottom is out.
Inside height 60 mm, so 72 mm outside with both 6 mm plates.

One snap (6 hold the top, 6 hold the bottom):
  LEAF     a 2 mm slab standing just inside the wall, tied to it by a pillar at one end, free at the
           other. It bends sideways, so the bend runs ALONG the printed layers (the walls print
           upright): the strong way, in PLA or CF nylon.
  CATCH    a wedge on the leaf, facing the wall. Its ramp faces the plate; its flat face holds.
  TAB      stiff, on the plate. Drops into the gap between wall and leaf; its end bar pushes the
           catch aside, then the catch springs into the tab's WINDOW. Flat on flat: it won't pull out.
  RELEASE  a wedge at the leaf's free end, 45 deg underneath. A 3 mm rod (bamboo skewer, 3 mm hex
           key) pushed UP the gap cams the leaf open and stays there, holding it open.
             bottom: push one into each of the 6 holes underneath and leave them; the bottom drops.
             top:    with the bottom off, push one up each top snap's gap at the free end (the end
                     with no pillar), then push the top plate up from inside.

Run:  python gen_box.py      (imports gen_top_panel for the plate's holes)
Out:  dmbox_top_v5.stl           top plate = v4 holes + 6 snap tabs, FACE DOWN on the bed
      dmbox_walls_v1.stl         the four walls as one sleeve, upright, no supports
      dmbox_bottom_v1.stl        bottom plate + 6 tabs + 6 release holes, outside face down
      dmbox_snap_coupon_v1.stl   half-height walls + a small top and bottom plate, 2 snaps each
      dmbox_box_v1_drawing.png   plan of the walls, and cuts through the snaps as assembled

Coordinates: the plate generator's model frame. mm; x right, Y = D - y_layout (layout y runs down the
page seen from above), z up. Walls from z = 0 to H_IN; the top plate sits on z = H_IN.
"""
import os

import numpy as np
from manifold3d import CrossSection, Manifold

import gen_top_panel as panel

HERE, W, D, T = panel.HERE, panel.W, panel.D, panel.T

# ---- box ----
WALL = 6.0          # sleeve wall; the plate's pockets keep 12 mm off the edge for wall + snap
H_IN = 60.0         # inside height (his call) = sleeve height
FIT = 0.3           # gap between two printed parts that slide past each other

# ---- one snap. Local frame: s along the wall (0 = catch centre), u inward from the wall's inner
#      face, d into the box from the plate the tab hangs from ----
TAB_T, TAB_W = 3.0, 14.0
U_LEAF = FIT + TAB_T + FIT          # the leaf's wall-side face
LEAF_T = 2.0
LEAF_L = 30.0                       # end of the slot (root) to catch centre
ROOT = 6.0                          # pillar tying the leaf to the wall
S_FREE = 15.0                       # leaf's free end: past the tab, room for the release wedge
LEAF_GAP = 1.0                      # leaves and pillars stop this short of the top plate
CATCH_W, CATCH_D = 8.0, 1.5         # catch width; how far it reaches toward the wall
CATCH_LAND = 1.0
CATCH_RAMP = CATCH_D / np.tan(np.radians(30.0))   # 30 deg lead-in, from the push direction
CATCH_Z = 6.2                       # catch's flat face, d from the plate
PLAY = 0.15                         # the plate lifts this much before a catch takes the load
BAR = 3.0                           # the tab's end bar, beyond the window
TAB_ROOT = 2.0                      # tab between the plate and the window
TAB_L = CATCH_Z + PLAY + BAR
WIN_W = CATCH_W + 1.0
REL_S = (9.0, 14.0)                 # release wedge, along the leaf
REL_D = 3.0                         # wedge reaches to 0.6 mm from the wall
REL_LAND = 1.5
REL_ROD = 3.0                       # the release rod he pushes in
REL_HOLE = 3.4                      # bottom-plate hole for it, edge flush with the wall's inner face

# (wall, catch centre along that wall, root toward -1/+1 along it, which plate it holds).
# Walls: y0 = Y 0 (layout y 150, the players' edge), yD = Y D (the displays' edge), x0, xW = ends.
SNAPS = [
    ("y0", 50.0, -1, "top"), ("y0", 103.0, -1, "bottom"), ("y0", 137.0, +1, "bottom"), ("y0", 190.0, +1, "top"),
    ("yD", 50.0, -1, "top"), ("yD", 103.0, -1, "bottom"), ("yD", 137.0, +1, "bottom"), ("yD", 190.0, +1, "top"),
    ("x0", 60.0, -1, "top"), ("x0", 92.0, +1, "bottom"),
    ("xW", 60.0, -1, "top"), ("xW", 92.0, +1, "bottom"),
]

# ---- coupon: same snaps, half-height walls 3 mm thick, plates the coupon's size ----
CW, CD, CH, CWALL = 118.0, 32.0, 30.0, 3.0
COUPON_SNAPS = [("y0", 43.0, -1, "top"), ("y0", 75.0, +1, "bottom"),
                ("yD", 43.0, -1, "top"), ("yD", 75.0, +1, "bottom")]


# ---- geometry helpers ----
def _poly(pts):
    cs = CrossSection([pts])
    return cs if cs.area() > 0 else CrossSection([pts[::-1]])


_SUZ = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]], float)   # extrude axis -> s, (a, b) -> (u, z)


def _prism(pts_uz, s0, s1):
    """A profile in (u, z), extruded along s from s0 to s1."""
    return Manifold.extrude(_poly(pts_uz), s1 - s0).transform(_SUZ).translate([s0, 0, 0])


def _frame(wall, w, d, wall_t):
    """Turn about z, inner-face point at along = 0, which axis 'along' is, and local +s along it."""
    return {"y0": (0.0, (0.0, wall_t), 0, +1),
            "yD": (180.0, (0.0, d - wall_t), 0, -1),
            "x0": (-90.0, (wall_t, 0.0), 1, -1),
            "xW": (90.0, (w - wall_t, 0.0), 1, +1)}[wall]


def place(m, wall, c, root, w, d, wall_t):
    """Local snap geometry (root toward -s) -> the box, catch centre at c along the wall."""
    ang, org, axis, sign = _frame(wall, w, d, wall_t)
    if root * sign > 0:
        m = m.mirror([1, 0, 0])
    p = [org[0], org[1], 0.0]
    p[axis] += c
    return m.rotate([0, 0, ang]).translate(p)


def span(c, root):
    """Where a snap sits along its wall (pillar to free end)."""
    return (c - LEAF_L - ROOT, c + S_FREE) if root < 0 else (c - S_FREE, c + LEAF_L + ROOT)


# ---- the snap's parts, local ----
def leaf(h):
    body = CrossSection.square([LEAF_L + ROOT + S_FREE, U_LEAF + LEAF_T + 0.5]).translate([-(LEAF_L + ROOT), -0.5])
    slot = (CrossSection.square([LEAF_L + S_FREE + 1, U_LEAF + 1]).translate([-LEAF_L, -1])
            + CrossSection.circle(U_LEAF / 2, 48).translate([-LEAF_L, U_LEAF / 2]))   # round end, no notch
    return Manifold.extrude(body - slot, h - LEAF_GAP)


def catch(kind, h):
    d0 = CATCH_Z - CATCH_LAND - CATCH_RAMP
    ud = [(U_LEAF + 0.5, d0), (U_LEAF, d0), (U_LEAF - CATCH_D, CATCH_Z - CATCH_LAND),
          (U_LEAF - CATCH_D, CATCH_Z), (U_LEAF + 0.5, CATCH_Z)]
    uz = ud if kind == "bottom" else [(u, h - dd) for u, dd in ud]
    return _prism(uz, -CATCH_W / 2, CATCH_W / 2)


def wedge(kind, h):
    """Release wedge: 45 deg face DOWN (prints without support, and the rod comes from below)."""
    if kind == "bottom":
        z0 = 0.6
        zs, z1 = z0 + REL_D, z0 + REL_D + REL_LAND
    else:
        z1 = h - LEAF_GAP - 0.5
        zs, z0 = z1 - REL_LAND, z1 - REL_LAND - REL_D
    uz = [(U_LEAF + 0.5, z0), (U_LEAF, z0), (U_LEAF - REL_D, zs), (U_LEAF - REL_D, z1), (U_LEAF + 0.5, z1)]
    return _prism(uz, *REL_S)


def snap(kind, h):
    return leaf(h) + catch(kind, h) + wedge(kind, h)


def tab(window=True):
    """On the plate, in (s, u, d): d = 0 is the plate face it hangs from, d < 0 sinks into the plate."""
    t = Manifold.cube([TAB_W, TAB_T, TAB_L + 1]).translate([-TAB_W / 2, FIT, -1])
    if window:
        t = t - Manifold.cube([WIN_W, TAB_T + 2, CATCH_Z + PLAY - TAB_ROOT]).translate(
            [-WIN_W / 2, FIT - 1, TAB_ROOT])
    c = 0.8                      # lead-in chamfer on the end bar's leaf side
    e = FIT + TAB_T
    return t - _prism([(e - c, TAB_L + 0.01), (e + 0.01, TAB_L - c), (e + 0.01, TAB_L + 0.01)],
                      -TAB_W / 2 - 1, TAB_W / 2 + 1)


def release_hole():
    s = (REL_S[0] + REL_S[1]) / 2
    return Manifold.cylinder(T + 2, REL_HOLE / 2, REL_HOLE / 2, 48).translate([s, REL_HOLE / 2, -T - 1])


# ---- parts, in the box frame ----
def walls(w, d, h, wall_t, snaps):
    m = Manifold.cube([w, d, h]) - Manifold.cube([w - 2 * wall_t, d - 2 * wall_t, h + 2]).translate(
        [wall_t, wall_t, -1])
    for wall, c, root, kind in snaps:
        m = m + place(snap(kind, h), wall, c, root, w, d, wall_t)
    return m


def top_plate(w, d, items, snaps, wall_t, window=True):
    """Plate z 0..T (visible face at T), tabs hanging below z = 0; the box puts it at z = H_IN."""
    m = panel.build(items, w, d)
    for wall, c, root, kind in snaps:
        if kind == "top":
            m = m + place(tab(window).mirror([0, 0, 1]), wall, c, root, w, d, wall_t)
    return m


def bottom_plate(w, d, snaps, wall_t, window=True):
    m = Manifold.cube([w, d, T]).translate([0, 0, -T])
    for wall, c, root, kind in snaps:
        if kind == "bottom":
            m = m + place(tab(window), wall, c, root, w, d, wall_t)
            m = m - place(release_hole(), wall, c, root, w, d, wall_t)
    return m


# ---- checks ----
def check_layout(w, d, wall_t, snaps):
    """Snaps stay off the corners and off each other. Returns the tightest gap."""
    worst = 1e9
    length = {"y0": w, "yD": w, "x0": d, "xW": d}
    for wall in length:
        spans = sorted(span(c, r) for wl, c, r, _ in snaps if wl == wall)
        lo, hi = wall_t + 4.0, length[wall] - wall_t - 4.0
        for a, b in spans:
            assert a >= lo and b <= hi, f"snap {a:.0f}..{b:.0f} on {wall} runs into a corner"
        for (_, b1), (a2, _) in zip(spans, spans[1:]):
            assert a2 - b1 >= 2.0, f"snaps on {wall} overlap ({b1:.0f} / {a2:.0f})"
            worst = min(worst, a2 - b1)
    return worst


def check_geometry():
    """Clearances that the shapes alone decide."""
    assert WALL + U_LEAF + LEAF_T <= panel.EDGE_KEEP, "leaves reach past the plate's no-pocket edge band"
    assert TAB_ROOT + 0.5 <= CATCH_Z - CATCH_LAND - CATCH_RAMP, "window starts too close to the catch"
    assert U_LEAF - REL_D >= 0.5, "release wedge too close to the wall to print a gap"
    assert REL_ROD < U_LEAF, "release rod can't fit up the gap"
    push = FIT + TAB_T - (U_LEAF - CATCH_D)              # how far the tab pushes the catch in
    a = LEAF_L + (REL_S[0] + REL_S[1]) / 2               # root to the release wedge
    rod = REL_ROD - (U_LEAF - REL_D)                     # how far the rod pushes the wedge in
    at_catch = rod * LEAF_L ** 2 * (3 * a - LEAF_L) / (2 * a ** 3)   # cantilever, load at a
    assert at_catch >= push + 0.15, f"release opens the catch {at_catch:.2f} mm, needs {push:.2f}"
    strain = 1.5 * LEAF_T * push / LEAF_L ** 2
    return push, at_catch, strain


def check_fit(top, wl, bottom, h):
    """Seated: plates on the walls, every catch in its window. Returns overlap volumes (must be 0)."""
    return (top.translate([0, 0, h]) ^ wl).volume(), (bottom ^ wl).volume()


# ---- drawing ----
def _patch(ax, cs, fc, ec="#222", lw=0.5):
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    verts, codes = [], []
    for poly in cs.to_polygons():
        p = np.asarray(poly)
        if len(p) < 3:
            continue
        verts += list(p) + [p[0]]
        codes += [Path.MOVETO] + [Path.LINETO] * (len(p) - 1) + [Path.CLOSEPOLY]
    if verts:
        ax.add_patch(PathPatch(Path(verts, codes), fc=fc, ec=ec, lw=lw))


def drawing(top, wl, bottom, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    wood, plate_c, bot_c = "#c9b79c", "#8fa7c4", "#a9c49b"
    fig = plt.figure(figsize=(13, 10), dpi=150)
    ax = fig.add_axes([0.03, 0.45, 0.94, 0.49])
    _patch(ax, wl.slice(H_IN / 2), wood)
    for wall, c, root, kind in SNAPS:
        ang, org, axis, sign = _frame(wall, W, D, WALL)
        p = [org[0], org[1]]
        p[axis] += c
        n = {"y0": (0, 1), "yD": (0, -1), "x0": (1, 0), "xW": (-1, 0)}[wall]
        q = (p[0] + n[0] * 17, p[1] + n[1] * 17)
        ax.text(q[0], q[1], "TOP" if kind == "top" else "BOTTOM", ha="center", va="center", fontsize=6.5,
                weight="bold", color="#1d3f6e" if kind == "top" else "#2f5d24",
                rotation=0 if axis == 0 else 90)
    for poly in bottom.slice(-T / 2).to_polygons():
        p = np.asarray(poly)
        if len(p) > 8 and np.ptp(p[:, 0]) < REL_HOLE + 0.2:
            ax.plot(*np.vstack([p, p[:1]]).T, color="#b0301e", lw=0.9)
    ax.set_xlim(-4, W + 4)
    ax.set_ylim(-4, D + 4)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"Walls cut halfway up, seen from above (display edge at the top). {W:g} x {D:g} mm, "
                 f"{WALL:g} mm walls, {H_IN:g} mm tall.\nTOP / BOTTOM = which plate that leaf holds. "
                 "Red rings = release holes in the bottom plate.", fontsize=8, loc="left")

    cuts = [(50.0, "TOP snap, cut through the catch", H_IN - 13, H_IN + T + 1),
            (103.0, "BOTTOM snap, cut through the catch", -T - 1, 13),
            (103.0 + (REL_S[0] + REL_S[1]) / 2, "BOTTOM snap, cut through the release wedge", -T - 1, 13)]
    for i, (x, title, z0, z1) in enumerate(cuts):
        a = fig.add_axes([0.05 + i * 0.32, 0.07, 0.28, 0.29])
        for m, col in [(wl, wood), (top.translate([0, 0, H_IN]), plate_c), (bottom, bot_c)]:
            _patch(a, m.rotate([0, 90, 0]).slice(-x), col)
        a.set_xlim(z0, z1)   # section coords come out as (z, Y): z across, Y up
        a.set_ylim(-1, 20)
        a.set_aspect("equal")
        a.set_title(title, fontsize=8)
        a.set_xlabel("height (mm), 0 = top of the bottom plate", fontsize=7)
        a.set_ylabel("in from the outside face (mm)", fontsize=7)
        a.tick_params(labelsize=6)
    fig.text(0.05, 0.41, "Cuts: tan = walls (leaf, catch, release wedge), blue = top plate and its tab, "
             "green = bottom plate and its tab. Outside of the box is at the bottom of each cut.",
             fontsize=7.5)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def main():
    push, at_catch, strain = check_geometry()
    gap = check_layout(W, D, WALL, SNAPS)
    check_layout(CW, CD, CWALL, COUPON_SNAPS)

    wl = walls(W, D, H_IN, WALL, SNAPS)
    top = top_plate(W, D, panel.top_layout(), SNAPS, WALL)
    bot = bottom_plate(W, D, SNAPS, WALL)
    ov = check_fit(top, wl, bot, H_IN)
    assert max(ov) < 1e-3, f"seated parts overlap: top {ov[0]:.3f}, bottom {ov[1]:.3f} mm3"
    # the catches must actually reach into the tabs: without windows, they collide
    ov_solid = check_fit(top_plate(W, D, panel.top_layout(), SNAPS, WALL, window=False), wl,
                         bottom_plate(W, D, SNAPS, WALL, window=False), H_IN)
    assert min(ov_solid) > 1.0, f"catches don't engage the tabs: {ov_solid}"

    cwl = walls(CW, CD, CH, CWALL, COUPON_SNAPS)
    ctop = top_plate(CW, CD, [], COUPON_SNAPS, CWALL)
    cbot = bottom_plate(CW, CD, COUPON_SNAPS, CWALL)
    cov = check_fit(ctop, cwl, cbot, CH)
    assert max(cov) < 1e-3, f"coupon parts overlap: {cov}"

    n_top = panel.write_stl(panel.face_down(top, D), os.path.join(HERE, "dmbox_top_v5.stl"))
    n_wl = panel.write_stl(wl, os.path.join(HERE, "dmbox_walls_v1.stl"))
    n_bot = panel.write_stl(bot.translate([0, 0, T]), os.path.join(HERE, "dmbox_bottom_v1.stl"))
    coupon = (cwl + panel.face_down(ctop, CD).translate([0, CD + 8, 0])
              + cbot.translate([0, 2 * CD + 16, T]))
    panel.write_stl(coupon, os.path.join(HERE, "dmbox_snap_coupon_v1.stl"))
    drawing(top, wl, bot, os.path.join(HERE, "dmbox_box_v1_drawing.png"))

    g = {k: sum(1 for s in SNAPS if s[3] == k) for k in ("top", "bottom")}
    print(f"walls {W:g} x {D:g} x {H_IN:g} mm, {WALL:g} mm thick, genus {wl.genus()}, "
          f"{wl.volume() / 1000:.0f} cm3 (~{wl.volume() / 1000 * 1.2:.0f} g CF nylon solid), {n_wl} tris")
    print(f"top v5: {g['top']} tabs, genus {top.genus()}, {top.volume() / 1000:.1f} cm3, {n_top} tris")
    print(f"bottom: {g['bottom']} tabs + holes, genus {bot.genus()}, {bot.volume() / 1000:.1f} cm3, {n_bot} tris")
    print(f"seated overlap top/bottom {ov[0]:.4f}/{ov[1]:.4f} mm3; without windows "
          f"{ov_solid[0]:.1f}/{ov_solid[1]:.1f} mm3 (catches engage)")
    print(f"snap: tab pushes the catch {push:.2f} mm (leaf strain ~{strain * 100:.2f}%); "
          f"{REL_ROD:g} mm rod opens it ~{at_catch:.2f} mm (beam estimate); tightest snap spacing {gap:.0f} mm")
    print(f"coupon {CW:g} x {CD:g} x {CH:g} walls, genus {cwl.genus()}/{ctop.genus()}/{cbot.genus()}, "
          f"overlap {cov[0]:.4f}/{cov[1]:.4f}")


if __name__ == "__main__":
    main()
