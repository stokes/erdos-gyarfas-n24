#!/usr/bin/env python3
"""One leaf of the Erdos-Gyarfas n-vertex run (2026-12-02): eg_leaf.py <n> <cube literals or -> <out_dir>.

Solves base + cube with lazy C8/C16 blocking (eg_encode.solve). Writes out_dir/result.json and:
  UNSAT -> out_dir/cube.cnf.gz (base + every blocking clause + cube units: the formula the DRAT proof is about) and
           out_dir/validate.json (validate_cnf.validate on that exact clause list);
  SAT   -> out_dir/witness.json and out_dir/SAT (a counterexample CANDIDATE; the orchestrator stops everything).
Killed by the CPU cap -> no result.json (the orchestrator splits the leaf).
"""
import gzip
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eg_encode as E  # noqa: E402
import validate_cnf as V  # noqa: E402
from eg_validate import checker  # noqa: E402

n = int(sys.argv[1])
cube = [] if sys.argv[2] == "-" else [int(t) for t in sys.argv[2].split(",")]
out = Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
t0 = time.time()
res, wit, cnf, st = E.solve(n, cube=cube)
rec = {"n": n, "cube": cube, "result": res, "seconds": round(time.time() - t0, 1), **st}
if res == "SAT":
    (out / "witness.json").write_text(json.dumps(wit))
    rec["witness_check"] = checker(n, wit, E.FORBID) or "ok"   # "ok": passes the independent checker
    (out / "SAT").write_text(rec["witness_check"] + "\n")
else:
    with gzip.open(out / "cube.cnf.gz.part", "wt", 3) as f:
        f.write(f"p cnf {st['nvars']} {len(cnf)}\n")
        for c in cnf:
            f.write(" ".join(map(str, c)) + " 0\n")
    (out / "cube.cnf.gz.part").rename(out / "cube.cnf.gz")
    v = V.validate(n, cnf, st["nvars"], st["blocking"], tuple(cube))
    (out / "validate.json").write_text(json.dumps(v, indent=1))
    rec["validate"] = "PASS" if v["pass"] else "FAIL"
(out / "result.json").write_text(json.dumps(rec, indent=1))
print(json.dumps(rec), flush=True)
