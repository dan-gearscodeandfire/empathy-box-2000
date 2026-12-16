"""Write the JLCPCB order files into ../order/: BOM csv, placement (CPL) csv. Gerbers come from kicad-cli."""
import csv
import re
from pathlib import Path

import design as D

HERE = Path(__file__).parent
OUT = HERE.parent / "order"
OUT.mkdir(exist_ok=True)

text = (HERE / "lib" / "jlc.kicad_sym").read_text(encoding="utf-8")
fp = {}
for blk in re.split(r'\n  \(symbol "', text)[1:]:
    l = re.search(r'"LCSC Part"\s*"([^"]*)"', blk)
    f = re.search(r'"Footprint"\s*"jlc:([^"]*)"', blk)
    if l and f:
        fp[l.group(1)] = f.group(1)

groups = {}
for p in D.PARTS:
    groups.setdefault((p["value"], fp[p["sym"]], p["lcsc"]), []).append(p["ref"])
with open(OUT / "dmbox_player_BOM_JLCPCB.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for (value, foot, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
        w.writerow([value, ",".join(refs), foot, lcsc])

rows = list(csv.DictReader(open(HERE / "pos_raw.csv", encoding="utf-8")))
refs = {p["ref"] for p in D.PARTS}
with open(OUT / "dmbox_player_CPL_JLCPCB.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    n = 0
    for r in rows:
        if r["Ref"] in refs:
            w.writerow([r["Ref"], r["PosX"] + "mm", r["PosY"] + "mm", "Top" if r["Side"].lower().startswith("top") else "Bottom", r["Rot"]])
            n += 1
print("BOM lines:", len(groups), "| parts:", len(D.PARTS), "| CPL rows:", n, "| missing from CPL:", sorted(refs - {r["Ref"] for r in rows}))
