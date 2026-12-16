#!/usr/bin/env bash
# The whole master-board pipeline, in order. Stops at the first failed check.
#   bash build.sh          # footprints, schematic, ERC, netlist checks, place, route, finish, DRC, outputs
#   bash build.sh outputs  # only re-export the order files and renders from the current board
set -euo pipefail
cd "$(dirname "$0")"
K="C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
KPY="C:/Program Files/KiCad/10.0/bin/python.exe"
P=dmbox_master
OUT=../order_master

if [ "${1:-}" != "outputs" ]; then
  python gen_fp.py
  python gen_sch.py
  "$K" sch upgrade $P.kicad_sch >/dev/null
  "$K" sch erc --severity-all --exit-code-violations -o erc.rpt $P.kicad_sch
  "$K" sch export netlist -o $P.net $P.kicad_sch >/dev/null
  python check_netlist.py
  "$KPY" check_board.py --control
  "$KPY" gen_pcb.py place
  mkdir -p logs
  java -jar tools/freerouting-1.9.0.jar -de $P.dsn -do $P.ses -mp 30 > logs/freerouting.log 2>&1
  "$KPY" gen_pcb.py finish
  rm -f thermal_fixes.json
  for i in 1 2; do  # starved thermals depend on where the router ran: turn spokes, then go solid
    "$K" pcb drc --severity-all -o drc.rpt $P.kicad_pcb >/dev/null
    grep -q '^\[starved_thermal' drc.rpt || break
    "$KPY" gen_pcb.py thermals
  done
  "$K" pcb drc --severity-all --schematic-parity --exit-code-violations -o drc.rpt $P.kicad_pcb
fi

mkdir -p $OUT/gerbers
rm -f $OUT/gerbers/*
"$K" pcb export gerbers -o $OUT/gerbers/ --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts \
  --use-drill-file-origin --subtract-soldermask $P.kicad_pcb >/dev/null
"$K" pcb export drill -o $OUT/gerbers/ --format excellon --drill-origin absolute --excellon-units mm --excellon-separate-th $P.kicad_pcb >/dev/null
rm -f $OUT/${P}_gerbers.zip
(cd $OUT/gerbers && python -c "import zipfile,glob; z=zipfile.ZipFile('../${P}_gerbers.zip','w',zipfile.ZIP_DEFLATED); [z.write(f) for f in sorted(glob.glob('*'))]; z.close()")
"$K" sch export pdf -o $OUT/${P}_schematic.pdf $P.kicad_sch >/dev/null
"$K" pcb render -o $OUT/board_top.png -w 2000 -h 2000 --side top --quality high $P.kicad_pcb >/dev/null
"$K" pcb render -o $OUT/board_bottom.png -w 2000 -h 2000 --side bottom --quality high $P.kicad_pcb >/dev/null
"$K" pcb render -o $OUT/board_iso.png -w 2400 -h 1600 --quality high --rotate "-40,0,-25" --zoom 0.8 --perspective --floor $P.kicad_pcb >/dev/null
"$K" pcb export pdf -o $OUT/copper_top.pdf --layers F.Cu,Edge.Cuts --mode-single $P.kicad_pcb >/dev/null
"$K" pcb export pdf -o $OUT/copper_bottom.pdf --layers B.Cu,Edge.Cuts --mode-single --mirror $P.kicad_pcb >/dev/null
"$K" pcb export pos -o pos_raw.csv --format csv --units mm --side front --smd-only $P.kicad_pcb >/dev/null
"$KPY" tht_cpl.py
if "$KPY" tht_cpl.py --plant >/dev/null; then echo "tht_cpl.py did not catch the planted reversed JST"; exit 1; fi
python export.py
ls -la $OUT
