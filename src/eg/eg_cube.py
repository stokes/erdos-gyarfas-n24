#!/usr/bin/env python3
"""One cube of the Erdos-Gyarfas n-vertex check (for the pilot): eg_cube.py <n> <cube literals or -> <out_dir>.
Writes result.json (UNSAT / SAT with witness / killed by the CPU cap leaves no result.json)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eg_encode as E  # noqa: E402
from eg_validate import checker  # noqa: E402

n = int(sys.argv[1])
cube = [] if sys.argv[2] == "-" else [int(t) for t in sys.argv[2].split(",")]
out = Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
t0 = time.time()
res, wit, cnf, st = E.solve(n, cube=cube)
rec = {"n": n, "cube": cube, "result": res, "seconds": round(time.time() - t0, 1), **st}
if res == "SAT":
    rec["witness"] = wit
    rec["witness_check"] = checker(n, wit, E.FORBID) or "ok"   # "ok" would be a counterexample candidate
(out / "result.json").write_text(json.dumps(rec, indent=1))
print(json.dumps({k: v for k, v in rec.items() if k != "witness"}), flush=True)
