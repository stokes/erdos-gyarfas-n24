#!/usr/bin/env python3
"""Validation of eg_encode.py (2026-11-26). Writes JSON lines to stdout; eg_report.py turns them into VALIDATION.md.

  eg_validate.py checks             independent-checker sanity (K4, Petersen, random graphs vs the C finder)
  eg_validate.py run N MODE FORBID  one decision; MODE lazy|direct; FORBID like 4,8,16
  eg_validate.py drat N             full problem at N in lazy mode, then CaDiCaL DRAT + drat-trim -L + lrat-check

Every SAT witness is re-checked by checker() below, an independent pure-Python DFS that shares no code with the
encoder or with encoders._find_cycles.
"""
import itertools
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eg_encode as E  # noqa: E402

H = Path(os.environ.get("EG_HOME", str(Path(__file__).resolve().parents[2])))   # repo root by default
CADICAL, DRAT, LRAT = (Path(os.environ.get(v, d)) for v, d in (("CADICAL", "cadical"), ("DRAT_TRIM", "drat-trim"), ("LRAT_CHECK", "lrat-check")))


def has_cycle_len(n, edges, L):
    """Independent: is there a simple cycle with exactly L vertices? Plain DFS from each start vertex."""
    adj = {v: set() for v in range(n)}
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)

    def dfs(start, cur, depth, seen):
        if depth == L:
            return start in adj[cur]
        for w in adj[cur]:
            if w > start and w not in seen:
                seen.add(w)
                if dfs(start, w, depth + 1, seen):
                    return True
                seen.discard(w)
        return False

    return any(dfs(s, s, 1, {s}) for s in range(n))


def checker(n, edges, forbid, mindeg=3):
    deg = [0] * n
    for u, v in edges:
        deg[u] += 1
        deg[v] += 1
    if min(deg) < mindeg:
        return f"min degree {min(deg)}"
    for L in forbid:
        if L <= n and has_cycle_len(n, edges, L):
            return f"has C{L}"
    return ""


def checks():
    out = {}
    k4 = list(itertools.combinations(range(4), 2))
    out["K4 has C4"] = has_cycle_len(4, k4, 4)
    out["K4 no C8"] = not has_cycle_len(4, k4, 8)
    pet = [(i, (i + 1) % 5) for i in range(5)] + [(5 + i, 5 + (i + 2) % 5) for i in range(5)] + [(i, i + 5) for i in range(5)]
    out["Petersen no C4"] = not has_cycle_len(10, pet, 4)
    out["Petersen has C5,C6,C8,C9; no C7"] = all(has_cycle_len(10, pet, L) for L in (5, 6, 8, 9)) and not has_cycle_len(10, pet, 7)
    # the compiled finder used for blocking agrees with the independent DFS on random graphs
    rnd, agree, total = random.Random(556), 0, 0
    for _ in range(400):
        n = rnd.randint(6, 18)
        p = rnd.uniform(0.15, 0.45)
        es = [e for e in itertools.combinations(range(n), 2) if rnd.random() < p]
        adj = [set() for _ in range(n)]
        for u, v in es:
            adj[u].add(v)
            adj[v].add(u)
        for L in (4, 8) + ((16,) if n >= 16 else ()):
            a = bool(E.encoders._find_cycles(adj, L, 1))
            b = has_cycle_len(n, es, L)
            total += 1
            agree += a == b
    out["cycle finder agrees with DFS"] = f"{agree}/{total}"
    print(json.dumps({"kind": "checks", **out}), flush=True)


def run(n, mode, forbid):
    t0 = time.time()
    res, wit, cnf, st = E.solve(n, forbid, symbreak=(mode == "lazy"), direct=(mode == "direct"))
    rec = {"kind": "run", "n": n, "mode": mode, "forbid": list(forbid), "result": res,
           "seconds": round(time.time() - t0, 2), **st}
    if res == "SAT":
        rec["witness_check"] = checker(n, wit, forbid) or "ok"
        rec["witness"] = wit
    print(json.dumps(rec), flush=True)


def drat(n, workdir):
    d = Path(workdir) / f"n{n}"
    d.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    res, _, cnf, st = E.solve(n)
    rec = {"kind": "drat", "n": n, "result": res, **st}
    if res == "UNSAT":
        E.write_cnf(d / "eg.cnf", st["nvars"], cnf)
        c = subprocess.run([str(CADICAL), "-q", "eg.cnf", "proof.drat"], cwd=d, capture_output=True, text=True)
        rec["cadical"] = "s UNSATISFIABLE" in c.stdout
        r = subprocess.run([str(DRAT), "eg.cnf", "proof.drat", "-L", "proof.lrat", "-t", "1000000"], cwd=d,
                           capture_output=True, text=True)
        rec["drat_trim"] = "s VERIFIED" in r.stdout
        l = subprocess.run([str(LRAT), "eg.cnf", "proof.lrat"], cwd=d, capture_output=True, text=True)
        rec["lrat_check"] = "c VERIFIED" in l.stdout and "NOT VERIFIED" not in l.stdout
        for f in ("proof.drat", "proof.lrat"):
            (d / f).unlink(missing_ok=True)
    rec["seconds"] = round(time.time() - t0, 1)
    print(json.dumps(rec), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "checks":
        checks()
    elif a[0] == "run":
        run(int(a[1]), a[2], tuple(int(t) for t in a[3].split(",")))
    elif a[0] == "drat":
        drat(int(a[1]), a[2])
