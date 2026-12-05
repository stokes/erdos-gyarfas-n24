#!/usr/bin/env python3
"""Erdos-Gyarfas independent check: SAT encoding (2026-11-26).

Question at order n: is there a graph on n vertices with minimum degree >= 3 and no cycle of length 4, 8 or 16
(the powers of two that fit; C2 is not a simple cycle, C32 needs n >= 32)? A counterexample to Erdos-Gyarfas on
n vertices exists iff this is SAT. UNSAT at n, for every n up to N, means no counterexample on <= N vertices.

Encoding (variables x_uv for u < v, "edge uv present"):
  * degree: for every vertex, at least 3 of its n-1 edge variables (pysat sequential counter);
  * no C4: one clause per 4-cycle of K_n, eagerly (n = 24: 31,878 clauses);
  * no C8 / C16: lazily, CEGAR style, exactly as #556's cc_cube.py: solve, look for forbidden cycles in the model
    with the compiled cycle finder (encoders._find_cycles), add a blocking clause "not all of these edges" per
    cycle found, repeat. Each blocking clause excludes only graphs containing that cycle, so it is implied by the
    problem; the final CNF (base + blocking + cube units) is what gets the DRAT proof;
  * symmetry breaking (optional, on by default): ext2.lex_rows, the same adjacent-row lex order as #556 (row i >=lex
    row i+1 over the columns other than i, i+1). Sound for any property invariant under relabelling: every graph
    has a lex-maximal labelling, and that labelling satisfies all these clauses. Nothing else is assumed (no
    connectivity, regularity or minimal-counterexample facts).
A "direct" mode (used only for validation) adds every forbidden cycle of K_n eagerly and uses no symmetry breaking,
so it shares neither the lazy loop nor the lex constraints with the main mode.
"""
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "checkers"))
import encoders  # noqa: E402
from ext2 import lex_rows  # noqa: E402
from pysat.card import CardEnc, EncType  # noqa: E402
from pysat.formula import IDPool  # noqa: E402
from pysat.solvers import Solver  # noqa: E402

FORBID = (4, 8, 16)


def cycles_of_kn(n, L):
    """Every L-cycle of K_n once (vertex tuples, smallest vertex first, second < last)."""
    for c in itertools.combinations(range(n), L):
        first, rest = c[0], c[1:]
        for p in itertools.permutations(rest):
            if p[0] < p[-1]:
                yield (first,) + p


def build(n, forbid=FORBID, symbreak=True, direct=False, mindeg=3):
    pool = IDPool()
    edges = list(itertools.combinations(range(n), 2))
    xv = {e: pool.id(e) for e in edges}
    x = lambda u, v: xv[(min(u, v), max(u, v))]
    base = []
    for v in range(n):
        lits = [x(v, w) for w in range(n) if w != v]
        base += CardEnc.atleast(lits, bound=mindeg, vpool=pool, encoding=EncType.seqcounter).clauses
    eager = [L for L in forbid if L <= n and (L == 4 or direct)]
    for L in eager:
        for c in cycles_of_kn(n, L):
            base.append([-x(c[i], c[(i + 1) % L]) for i in range(L)])
    if symbreak:
        base += lex_rows(pool, x, n)
    lazy = [L for L in forbid if L <= n and L not in eager]
    return pool, edges, xv, x, base, lazy


def graph_of(model, edges, xv):
    m = set(l for l in model if l > 0)
    return [e for e in edges if xv[e] in m]


def solve(n, forbid=FORBID, symbreak=True, direct=False, cube=(), mindeg=3, limit=2000):
    """Returns (result, witness_edges or None, cnf clauses incl. blocking + cube units, stats)."""
    pool, edges, xv, x, base, lazy = build(n, forbid, symbreak, direct, mindeg)
    added, rounds = [], 0
    with Solver(name=encoders.SOLVER, bootstrap_with=base) as sv:
        while True:
            if not sv.solve(assumptions=list(cube)):
                res, wit = "UNSAT", None
                break
            g = graph_of(sv.get_model(), edges, xv)
            adj = [set() for _ in range(n)]
            for u, v in g:
                adj[u].add(v)
                adj[v].add(u)
            cls = []
            for L in lazy:
                cls += [[-x(c[i], c[(i + 1) % L]) for i in range(L)] for c in encoders._find_cycles(adj, L, limit)]
            if not cls:
                res, wit = "SAT", g
                break
            for c in cls:
                sv.add_clause(c)
                added.append(c)
            rounds += 1
    cnf = base + added + [[l] for l in cube]
    return res, wit, cnf, {"nvars": pool.top, "base": len(base), "blocking": len(added), "rounds": rounds}


def write_cnf(path, nvars, cnf):
    with open(path, "w") as f:
        f.write(f"p cnf {nvars} {len(cnf)}\n")
        for c in cnf:
            f.write(" ".join(map(str, c)) + " 0\n")
