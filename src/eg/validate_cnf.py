#!/usr/bin/env python3
"""Validate the CNFs that eg_encode.py produces (2026-11-26). Independent of eg_encode's logic: it only reads the
clause list and the stated n. Usage: validate_cnf.py N [cube-index]  (prints one JSON line).

A CNF over edge variables 1..E (edges of K_n in combinations order, as eg_encode numbers them) plus auxiliary
variables (> E) passes when:
  1. every clause made only of negative edge literals is a simple cycle of length 4, 8 or 16 in K_n (each vertex of
     the clause's edge set has degree 2, the edges form one connected cycle), with no duplicates;
  2. the 4-cycle clauses are exactly all 3*C(n,4) 4-cycles of K_n;
  3. the 8- and 16-cycle clause counts equal the blocking count the solver reported;
  4. every other clause that uses only edge variables is a lex_rows first-column clause (x(i,j) or not x(i+1,j), j not in
     {i, i+1}) or a cube unit clause; anything else fails;
  5. degree semantics, checked with a SAT solver on all non-cycle clauses: for each vertex v, adding "v has at most 2
     edges" is UNSAT, and adding "v has at most 3 edges" is SAT. So the formula forces min degree >= 3 and allows 3.
"""
import itertools
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eg_encode as E  # noqa: E402   (only to produce the CNF under test)
from pysat.card import CardEnc, EncType  # noqa: E402
from pysat.solvers import Solver  # noqa: E402


def validate(n, cnf, nvars, blocking, cube=()):
    edges = list(itertools.combinations(range(n), 2))
    Ecount = len(edges)
    ev = {i + 1: e for i, e in enumerate(edges)}
    vid = {e: i + 1 for i, e in enumerate(edges)}
    fails, cyc = [], {4: set(), 8: set(), 16: set()}
    other = []
    cube_units = {(l,) for l in cube}
    lexpairs = set()
    for i in range(n - 1):
        for j in range(n):
            if j not in (i, i + 1):
                lexpairs.add(frozenset((vid[(min(i, j), max(i, j))], -vid[(min(i + 1, j), max(i + 1, j))])))
    for c in cnf:
        if all(abs(l) <= Ecount for l in c):
            if all(l < 0 for l in c) and len(c) in (4, 8, 16):
                es = [ev[-l] for l in c]
                deg = {}
                for u, v in es:
                    deg[u] = deg.get(u, 0) + 1
                    deg[v] = deg.get(v, 0) + 1
                ok = len(set(es)) == len(es) and len(deg) == len(c) and all(d == 2 for d in deg.values())
                if ok:   # connected: walk the cycle
                    adj = {}
                    for u, v in es:
                        adj.setdefault(u, []).append(v)
                        adj.setdefault(v, []).append(u)
                    start = es[0][0]; prev, cur, steps = None, start, 0
                    while True:
                        nxt = adj[cur][0] if adj[cur][0] != prev else adj[cur][1]
                        prev, cur, steps = cur, nxt, steps + 1
                        if cur == start:
                            break
                    ok = steps == len(c)
                if not ok:
                    fails.append(f"not a {len(c)}-cycle: {c[:8]}")
                    continue
                key = frozenset(es)
                if key in cyc[len(c)]:
                    fails.append(f"duplicate {len(c)}-cycle clause")
                cyc[len(c)].add(key)
            elif tuple(c) in cube_units:
                pass
            elif frozenset(c) in lexpairs and len(c) == 2:
                pass
            else:
                fails.append(f"unexpected edge-only clause {c[:8]}")
        else:
            other.append(c)
    want4 = 3 * (n * (n - 1) * (n - 2) * (n - 3) // 24) if n >= 4 else 0
    if len(cyc[4]) != want4:
        fails.append(f"C4 clauses {len(cyc[4])}, expected {want4}")
    if len(cyc[8]) + len(cyc[16]) != blocking:
        fails.append(f"C8+C16 clauses {len(cyc[8]) + len(cyc[16])}, solver reported {blocking}")
    # degree semantics on the non-cycle part (card + lex + any lex first-column clauses + cube units)
    noncyc = [c for c in cnf if not (all(abs(l) <= Ecount and l < 0 for l in c) and len(c) in (4, 8, 16))
              and tuple(c) not in cube_units]   # degree semantics are checked on the formula without the cube
    top = max([nvars] + [abs(l) for c in cnf for l in c])
    from pysat.formula import IDPool
    deg_ok = True
    for v in range(n):
        lits = [vid[(min(v, w), max(v, w))] for w in range(n) if w != v]
        for k, want in ((2, False), (3, True)):
            pool = IDPool(start_from=top + 1)
            extra = CardEnc.atmost(lits, bound=k, vpool=pool, encoding=EncType.seqcounter).clauses
            with Solver(name="cadical195", bootstrap_with=noncyc + extra) as s:
                got = s.solve()
            if got != want:
                deg_ok = False
                fails.append(f"vertex {v}: at most {k} edges is {'SAT' if got else 'UNSAT'}, expected {'SAT' if want else 'UNSAT'}")
    return {"c4": len(cyc[4]), "c4_expected": want4, "c8": len(cyc[8]), "c16": len(cyc[16]), "blocking": blocking,
            "other_clauses": len(other), "degree_semantics": deg_ok, "fails": fails[:10], "pass": not fails}


def main():
    n = int(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "base":   # the base formula only (no solve, no blocking clauses)
        pool, edges, xv, x, base, lazy = E.build(n)
        t1 = time.time()
        out = {"n": n, "cube": "base", "result": "not solved"}
        out.update(validate(n, base, pool.top, 0))
        out["validate_s"] = round(time.time() - t1, 1)
        print(json.dumps(out), flush=True)
        return
    cube = ()
    if len(sys.argv) > 2:   # a pilot-style cube: index over the first 16 edge variables
        idx = int(sys.argv[2])
        cube = tuple((b + 1) if (idx >> b) & 1 else -(b + 1) for b in range(16))
    t0 = time.time()
    res, _, cnf, st = E.solve(n, cube=cube)
    out = {"n": n, "cube": sys.argv[2] if len(sys.argv) > 2 else None, "result": res, "solve_s": round(time.time() - t0, 1)}
    t1 = time.time()
    out.update(validate(n, cnf, st["nvars"], st["blocking"], cube))
    out["validate_s"] = round(time.time() - t1, 1)
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
