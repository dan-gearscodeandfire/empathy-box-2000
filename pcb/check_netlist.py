"""Compare the netlist KiCad exports from the schematic against design.py. Exit 1 on any difference."""
import re
import sys

import design as D

t = open(f"{D.PROJECT}.net", encoding="utf-8").read()
t = t[t.index("(nets"):]
nets = {}
for blk in re.split(r"\(net\s+\(code", t)[1:]:
    name = re.search(r'\(name\s+"([^"]*)"\)', blk).group(1).lstrip("/")
    nets[name] = set(re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', blk))
exp = {}
for p in D.PARTS:
    for pin, net in p["pins"].items():
        if net:
            exp.setdefault(net, set()).add((p["ref"], pin))
for ref, net, _ in D.TESTPOINTS:
    exp.setdefault(net, set()).add((ref, "1"))
named = {k: v for k, v in nets.items() if not k.startswith("unconnected")}
bad = 0
for k in sorted(set(named) | set(exp)):
    if named.get(k) != exp.get(k):
        bad += 1
        print("DIFF", k, "| schematic only:", sorted(named.get(k, set()) - exp.get(k, set())),
              "| design only:", sorted(exp.get(k, set()) - named.get(k, set())))
print(f"schematic nets: {len(named)}, design nets: {len(exp)}, mismatched: {bad}, "
      f"unconnected pins: {sum(1 for k in nets if k.startswith('unconnected'))}")
sys.exit(1 if bad else 0)
