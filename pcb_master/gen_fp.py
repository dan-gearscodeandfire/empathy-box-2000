"""Write the two module-socket footprints into lib/master.pretty. Run with any Python 3.

ESP32_DevKitV1_30pin_Sockets : 2 x 1x15 female sockets 25.4 mm apart, antenna end at -x,
                               D23 row at -y, EN row at +y (= the player board's J3/J2).
HW617_PCA9548A_Sockets       : 2 x 1x12 female sockets, bottom row (VIN..SC1) at +y, top row
                               (SC7..SD2) at -y, both read left to right (labels upright).
Origin = centre of the pin field. Every pad is named on the silkscreen, outside the module.
"""
from pathlib import Path

import design as D

OUT = Path(__file__).parent / "lib" / "master.pretty"
OUT.mkdir(parents=True, exist_ok=True)
P = 2.54
SOCK3D = "${KICAD10_3DMODEL_DIR}/Connector_PinSocket_2.54mm.3dshapes/PinSocket_1x%d_P2.54mm_Vertical.step"


def f(v):
    return f"{v:.3f}".rstrip("0").rstrip(".")


def text(s, x, y, rot=0, layer="F.SilkS", size=1.0):
    return (f'\t(fp_text user "{s}" (at {f(x)} {f(y)} {rot}) (layer "{layer}")\n'
            f'\t\t(effects (font (size {size} {size}) (thickness {f(size * 0.15)}))))\n')


def rect(x0, y0, x1, y1, layer, w=0.05):
    return (f'\t(fp_rect (start {f(x0)} {f(y0)}) (end {f(x1)} {f(y1)}) (stroke (width {w}) (type solid)) '
            f'(fill no) (layer "{layer}"))\n')


def line(x0, y0, x1, y1, layer="F.SilkS", w=0.15):
    return f'\t(fp_line (start {f(x0)} {f(y0)}) (end {f(x1)} {f(y1)}) (stroke (width {w}) (type solid)) (layer "{layer}"))\n'


def pad(num, x, y, first=False):
    shape = "roundrect" if first else "circle"
    extra = " (roundrect_rratio 0.25)" if first else ""
    return (f'\t(pad "{num}" thru_hole {shape} (at {f(x)} {f(y)}) (size 1.7 1.7) (drill 1) '
            f'(layers "*.Cu" "*.Mask"){extra})\n')


def model(n, x, y):
    # stock socket model: pin 1 at its origin, pins running down (+y); turned -90 deg so they run +x.
    # 3D offsets use y up, hence -y.
    return (f'\t(model "{SOCK3D % n}"\n\t\t(offset (xyz {f(x)} {f(-y)} 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 -90)))\n')


def footprint(name, descr, body, ref_at, items):
    x0, y0, x1, y1 = body
    return (f'(footprint "{name}"\n\t(version 20240108)\n\t(generator "gen_fp")\n\t(layer "F.Cu")\n'
            f'\t(descr "{descr}")\n'
            f'\t(property "Reference" "REF**" (at {f(ref_at[0])} {f(ref_at[1])} 0) (layer "F.SilkS")\n'
            f'\t\t(effects (font (size 1.2 1.2) (thickness 0.18))))\n'
            f'\t(property "Value" "{name}" (at 0 0 0) (layer "F.Fab")\n'
            f'\t\t(effects (font (size 1 1) (thickness 0.15))))\n'
            f'\t(attr through_hole)\n'
            + rect(x0, y0, x1, y1, "F.Fab", 0.1)
            + rect(x0 - 0.25, y0 - 0.25, x1 + 0.25, y1 + 0.25, "F.CrtYd")
            + "".join(items) + ")\n")


def devkit():
    half = D.DEVKIT_ROW_SPACING / 2
    xs = [-7 * P + i * P for i in range(15)]
    items = []
    for i, x in enumerate(xs):
        items.append(pad(i + 1, x, half, first=(i == 0)))           # EN row
        items.append(pad(i + 16, x, -half))                          # D23 row
        items.append(text(D.DEVKIT_EN_ROW[i], x, half + 2.95, 90))
        items.append(text(D.DEVKIT_D23_ROW[i], x, -half - 2.95, 90))
    # under the DevKit (visible while it is unplugged)
    items.append(text("ANTENNA", xs[0] - 5.2, 0, 90, size=1.2))
    items.append(text("USB", xs[-1] + 4.6, 0, 90, size=1.2))
    items.append(text("ESP32 DEVKIT V1  30 PIN", 0, -2.0, size=1.5))
    items.append(text("antenna end to the board edge", 0, 1.2, size=1.0))
    items.append(model(15, xs[0], -half))
    items.append(model(15, xs[0], half))
    # DevKit outline: the antenna end reaches 8.25 mm past pin 1, the USB end 7.5 mm past pin 15,
    # 28.5 mm wide (the player board's ESP32 position, Dan's DevKits)
    body = (xs[0] - 8.25, -14.25, xs[-1] + 7.5, 14.25)
    return footprint("ESP32_DevKitV1_30pin_Sockets",
                     "ESP32 DevKit V1 30-pin in two 1x15 2.54 mm female sockets, rows 25.4 mm apart",
                     body, (xs[0] - 5.2, -9.0), items)


def hw617():
    half = D.HW617_ROW_SPACING / 2
    xs = [-5.5 * P + i * P for i in range(12)]
    items = []
    for i, x in enumerate(xs):
        items.append(pad(i + 1, x, half, first=(i == 0)))            # bottom row VIN..SC1
        items.append(pad(i + 13, x, -half))                           # top row SC7..SD2
        items.append(text(D.HW617_BOTTOM[i], x, half + 2.95, 90))
        items.append(text(D.HW617_TOP[i], x, -half - 2.95, 90))
    items.append(text("HW-617 I2C MUX", 0, -1.6, size=1.5))
    items.append(text("labels upright, VIN bottom left", 0, 1.6, size=1.0))
    items.append(model(12, xs[0], half))
    items.append(model(12, xs[0], -half))
    body = (xs[0] - 1.75, -half - 1.6, xs[-1] + 1.75, half + 1.6)
    return footprint("HW617_PCA9548A_Sockets",
                     "HW-617 PCA9548A I2C mux module in two 1x12 2.54 mm female sockets",
                     body, (xs[0] - 3.2, 0), items)


for name, body in (("ESP32_DevKitV1_30pin_Sockets", devkit()), ("HW617_PCA9548A_Sockets", hw617())):
    (OUT / f"{name}.kicad_mod").write_text(body, encoding="utf-8", newline="\n")
    print("wrote", name)
