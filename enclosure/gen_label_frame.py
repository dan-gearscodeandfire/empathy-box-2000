"""DM box: slide-in name-label frame for each player, glued onto the top plate under the toggle.

Dan's call (2026-11-04): a separate part glued onto the top (the plate itself doesn't change),
below each player's toggle switch.

Sized for 12 mm label-maker tape, the width Brother P-touch and DYMO both make. The insert is a
12.5 x 41 mm strip: the tape on its own, the tape stuck on a scrap of card, or paper cut to size
(a US file-folder label is 16.9 mm tall: trim it). It slides in from the open end; the lips hide
the strip's edges, so the window shows the middle 10.8 mm.

Below the toggle there are ~22 mm between the toggle's nut and the plate edge, so a frame for a
full-height file-folder label (~20 mm outside) won't fit with any margin. This one is 15.8 mm.

Prints FACE DOWN (front on the bed): the back is a 12.8 mm bridge over the slot, no supports.
Glue goes on the solid back, so no glue can reach the slot.

Run:  python gen_label_frame.py      (imports gen_top_panel for the plate layout)
Out:  dmbox_label_frame_v1.stl           4 frames, face down
      dmbox_label_frame_v1_drawing.png   front, section, and where they sit under the toggles
"""
import os

import numpy as np
from manifold3d import CrossSection, Manifold

import gen_top_panel as panel

HERE = panel.HERE

# ---- the label ----
TAPE = 12.0                 # label-maker tape width
INSERT = (41.0, 12.5, 0.5)  # strip he cuts: length, height, thickness (tape on card ~0.5)

# ---- one frame. x along the label (open end at +x), y up the label, z out of the box ----
SLOT_H = INSERT[1] + 0.3    # 12.8: a hand-cut strip is never exact
SLOT_L = INSERT[0] + 1.0    # 42
GAP = 0.8                   # slot thickness; 0.3 over the insert
RAIL = 1.5                  # solid beside the slot
LIP = 1.0                   # front lip over the insert's edge
BASE, FRONT = 0.8, 1.0      # glued back; front face
R = 1.0                     # outer corner radius
H_OUT = SLOT_H + 2 * RAIL   # 15.8
L_OUT = RAIL + SLOT_L       # 43.5
T_OUT = BASE + GAP + FRONT  # 2.6
BORDER = RAIL + LIP         # front border round the window, all four sides

# ---- on the plate (layout coordinates: y from the display edge down) ----
NUT_D = 10.0                # mini toggle M6 nut + washer, ASSUMED (not measured)
MARGIN = 2.0                # least clearance to the nut and to the plate edge
FRAME_Y = (panel.TOGGLE_Y + NUT_D / 2 + panel.D) / 2   # centred between nut and edge


def frame():
    corners = [(x, y) for x in (R, L_OUT - R) for y in (R, H_OUT - R)]
    outline = CrossSection.batch_hull([CrossSection.circle(R, 24).translate([x, y]) for x, y in corners])
    m = Manifold.extrude(outline, T_OUT)
    m = m - Manifold.cube([SLOT_L + 1, SLOT_H, GAP]).translate([RAIL, RAIL, BASE])   # out the +x end
    win = [L_OUT - 2 * BORDER, H_OUT - 2 * BORDER]
    return m - Manifold.cube([win[0], win[1], FRONT + 1]).translate([BORDER, BORDER, BASE + GAP - 0.01])


def insert(dz=0.0):
    il, ih, it = INSERT
    return Manifold.cube([il, ih, it]).translate([L_OUT - il, RAIL + (SLOT_H - ih) / 2,
                                                   BASE + (GAP - it) / 2 + dz])


def check_geometry():
    assert SLOT_H - INSERT[1] >= 0.25, "insert won't slide in"
    assert GAP - INSERT[2] >= 0.2, "slot too thin for the insert"
    assert H_OUT - 2 * BORDER < TAPE, "window shows the tape's edges"


def check_fit(f):
    # the strip runs flush to the open end, so a clear seat also means a clear way out
    seated = (f ^ insert()).volume()
    assert seated < 1e-6, f"insert hits the frame when seated ({seated:.2f} mm3)"
    # lift a 4 mm piece from the MIDDLE: the end bars alone would hold a strip that flops out
    il, ih, it = INSERT
    mid = Manifold.cube([4.0, ih, it]).translate([L_OUT / 2 - 2.0, RAIL + (SLOT_H - ih) / 2, BASE + (GAP - it) / 2])
    lift = (f ^ Manifold.batch_hull([mid, mid.translate([0, 0, T_OUT])])).volume()
    assert lift > 1.0, "nothing stops the middle of the strip lifting out of the window"
    return lift


def check_plate():
    y0, y1 = FRAME_Y - H_OUT / 2, FRAME_Y + H_OUT / 2
    nut = y0 - (panel.TOGGLE_Y + NUT_D / 2)
    edge = panel.D - y1
    assert nut >= MARGIN, f"frame {nut:.1f} mm from the toggle nut"
    assert edge >= MARGIN, f"frame {edge:.1f} mm from the plate edge"
    xs = sorted(panel.PLAYER_X)
    side = min(xs[0] - L_OUT / 2, panel.W - xs[-1] - L_OUT / 2)
    between = min(b - a for a, b in zip(xs, xs[1:])) - L_OUT
    assert side >= MARGIN and between >= MARGIN, "frames too close to an edge or each other"
    return nut, edge, side, between


def face_down(m):
    return m.rotate([180, 0, 0]).translate([0, H_OUT, T_OUT])


def drawing(f, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

    fig = plt.figure(figsize=(13, 8))
    fig.suptitle(f"DM box name-label frame v1: {L_OUT:g} x {H_OUT:g} x {T_OUT:g} mm, "
                 f"takes a {INSERT[0]:g} x {INSERT[1]:g} mm strip (12 mm label tape)", fontsize=12)

    ax = fig.add_axes([0.05, 0.52, 0.42, 0.38])
    ax.set_title("Front (as glued on). Dashed = slot under the lips; open at the right")
    ax.add_patch(FancyBboxPatch((0, 0), L_OUT, H_OUT, boxstyle=f"round,pad=0,rounding_size={R}",
                                fc="#c8b79a", ec="#222"))
    ax.add_patch(Rectangle((L_OUT - INSERT[0], RAIL + (SLOT_H - INSERT[1]) / 2), INSERT[0], INSERT[1],
                           fc="#fffbe8", ec="none"))
    ax.add_patch(Rectangle((RAIL, RAIL), SLOT_L, SLOT_H, fill=False, ec="#444", ls="--"))
    ax.add_patch(Rectangle((BORDER, BORDER), L_OUT - 2 * BORDER, H_OUT - 2 * BORDER, fc="#fffbe8", ec="#222"))
    ax.text(L_OUT / 2, H_OUT / 2, "PLAYER NAME", ha="center", va="center", fontsize=11, family="monospace")
    ax.set_xlim(-2, L_OUT + 6), ax.set_ylim(-2, H_OUT + 2), ax.set_aspect("equal")

    ax = fig.add_axes([0.55, 0.52, 0.40, 0.38])
    ax.set_title("Section across the middle (box face at the bottom)")
    sec = f.rotate([0, 90, 0]).slice(-L_OUT / 2).to_polygons()
    for p in sec:
        p = np.asarray(p)
        ax.fill(p[:, 1], p[:, 0], fc="#c8b79a", ec="#222")
    ins = insert()
    ip = np.asarray(ins.rotate([0, 90, 0]).slice(-L_OUT / 2).to_polygons()[0])
    ax.fill(ip[:, 1], ip[:, 0], fc="#fffbe8", ec="#b08400")
    ax.axhline(0, color="#6b4a2b", lw=3)
    ax.set_xlabel("mm"), ax.set_aspect("equal"), ax.set_xlim(-1, H_OUT + 1), ax.set_ylim(-1, T_OUT + 1)

    ax = fig.add_axes([0.05, 0.06, 0.90, 0.36])
    ax.set_title(f"On the top plate: centred {FRAME_Y - panel.TOGGLE_Y:.1f} mm below each toggle's centre "
                 f"(nut + washer assumed {NUT_D:g} mm)")
    ax.add_patch(Rectangle((0, 90), panel.W, panel.D - 90, fc="#f3efe6", ec="#3b2617", lw=1.6))
    for x in panel.PLAYER_X:
        ax.add_patch(Circle((x, panel.LED_Y), 2.05, fc="#d33", ec="#222"))
        ax.add_patch(Circle((x, panel.TOGGLE_Y), NUT_D / 2, fc="#999", ec="#222"))
        ax.add_patch(Rectangle((x - L_OUT / 2, FRAME_Y - H_OUT / 2), L_OUT, H_OUT, fc="#c8b79a", ec="#222"))
    ax.set_xlim(-5, panel.W + 5), ax.set_ylim(panel.D + 3, 90), ax.set_aspect("equal")
    ax.set_xlabel("mm from the left edge"), ax.set_ylabel("mm from the display edge")
    fig.savefig(path, dpi=110)


def main():
    check_geometry()
    f = frame()
    lift = check_fit(f)
    nut, edge, side, between = check_plate()
    plate = Manifold()
    for i in range(4):
        plate = plate + face_down(f).translate([i * (L_OUT + 5.0), 0, 0])
    n = panel.write_stl(plate, os.path.join(HERE, "dmbox_label_frame_v1.stl"))
    drawing(f, os.path.join(HERE, "dmbox_label_frame_v1_drawing.png"))
    print(f"frame {L_OUT:g} x {H_OUT:g} x {T_OUT:g} mm, genus {f.genus()}, {f.volume() / 1000:.2f} cm3 each; "
          f"4-up STL {n} tris")
    print(f"window {L_OUT - 2 * BORDER:g} x {H_OUT - 2 * BORDER:g}; insert seated clear, lips hold it "
          f"(lift-out overlap {lift:.1f} mm3)")
    print(f"on the plate: centre {FRAME_Y - panel.TOGGLE_Y:.1f} mm below the toggle; {nut:.1f} mm to the nut, "
          f"{edge:.1f} mm to the edge, {side:.1f} mm to the side edges, {between:.1f} mm between frames")


if __name__ == "__main__":
    main()
