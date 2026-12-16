"""Write the order files into ../order_master/:
  dmbox_master_BOM_JLCPCB.csv, dmbox_master_CPL_JLCPCB.csv  every part JLCPCB fits: the SMD parts (design.py and
                                                            the placement file build.sh exports, pos_raw.csv)
                                                            and the through-hole parts (tht_cpl.json)
  dmbox_master_parts.csv                                    what Dan plugs in afterwards
and turn the copper PDFs that build.sh exported into PNGs. Run with any Python 3 that has PyMuPDF.
"""
import csv
import json
from pathlib import Path

import design as D

HERE = Path(__file__).parent
OUT = HERE.parent / "order_master"
OUT.mkdir(exist_ok=True)

# ---- JLCPCB assembly: SMD parts only ------------------------------------------------------------------
smd = [p for p in D.PARTS if p.get("lcsc")]
groups = {}
for p in smd:
    groups.setdefault((p["value"], p["fp"].split(":")[1], p["lcsc"]), []).append(p["ref"])
tht = json.loads((HERE / "tht_cpl.json").read_text(encoding="utf-8"))
tht_groups = {}
for r in tht:
    tht_groups.setdefault((r["comment"], r["footprint"], r["lcsc"]), []).append(r["designator"])
assert len(tht) == len(D.tht_placements()), "tht_cpl.json is stale: run tht_cpl.py"
with open(OUT / f"{D.PROJECT}_BOM_JLCPCB.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for (value, foot, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
        w.writerow([value, ",".join(refs), foot, lcsc])
    for (value, foot, lcsc), refs in tht_groups.items():
        w.writerow([value, ",".join(refs), foot, lcsc])

rows = list(csv.DictReader(open(HERE / "pos_raw.csv", encoding="utf-8")))
want = {p["ref"] for p in smd}
got = set()
with open(OUT / f"{D.PROJECT}_CPL_JLCPCB.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for r in rows:
        if r["Ref"] in want:
            w.writerow([r["Ref"], r["PosX"] + "mm", r["PosY"] + "mm", "Top" if r["Side"].lower().startswith("top") else "Bottom", r["Rot"]])
            got.add(r["Ref"])
    for r in tht:  # JLC's own footprint origin and angle, fitted onto the board's pads by tht_cpl.py
        w.writerow([r["designator"], f'{r["x"]:.6f}mm', f'{r["y"]:.6f}mm', "Top", f'{r["rot"]:.6f}'])
extra = sorted({r["Ref"] for r in rows} - want)
print(f"JLC BOM: {len(groups)} SMD lines, {len(smd)} parts + {len(tht_groups)} through-hole lines, {len(tht)} parts"
      f" | CPL rows: {len(got) + len(tht)} | missing from CPL: {sorted(want - got)} | SMD on board but not in BOM: {extra}")
assert want == got and not extra

# ---- what Dan plugs in (JLCPCB solders everything, sockets and JST headers included) ---------------------
PLUG = {
    "devkit": ("ESP32 DevKit V1 30-pin", "antenna end to the board edge, USB toward the USB plug lane"),
    "hw617": ("HW-617 PCA9548A I2C mux", "labels upright, VIN bottom-left"),
    "sw4b": ("Serial Wombat 4B (DIP-8)", "notch up; never solder the chip"),
}
rows = []
for p in D.PARTS:
    if p["kind"] in PLUG:
        what, note = PLUG[p["kind"]]
        rows.append([p["ref"], what, 1, "into its socket", note])
rows.append([",".join(p["ref"] for p in D.PARTS if p["kind"] == "conn"), "JST-XH cables (switches, LEDs, OLEDs, encoders, 5 V in)",
             sum(1 for p in D.PARTS if p["kind"] == "conn"), "into the JST headers", "see the board labels"])
rows.append([",".join(r for r, _, _ in D.TESTPOINTS), "test pads (bare, nothing to fit)", 0, "",
             " ".join(f"{r}={n}" for r, n, _ in D.TESTPOINTS)])
rows.append([",".join(r for r, _ in D.MOUNTING_HOLES), "M3 mounting holes (unplated)", 0, "", "M3 screw + standoff each"])
with open(OUT / f"{D.PROJECT}_parts.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Refs", "Part", "Qty", "Goes", "Note"])
    w.writerows(rows)
print("plug-in list:", len(rows), "lines; hand-solder joints: 0")

try:
    import pymupdf
    for name in ("copper_top", "copper_bottom"):
        pdf = OUT / f"{name}.pdf"
        if pdf.exists():
            doc = pymupdf.open(pdf)
            doc[0].get_pixmap(dpi=300).save(OUT / f"{name}.png")
            doc.close()
            pdf.unlink()
except ImportError:
    print("PyMuPDF missing: copper PNGs not written")
