#!/usr/bin/env python3
"""Extremal numbers for C_L-free graphs with certificates (Track B, night of 2026-10-28).

  ext2.py <L> <n> <variant: plain|nonbip> <until_epoch> <out_dir> [--no-proof | --cnf-only]

--cnf-only (night of 2026-10-29): no proof logging during the search (the in-memory proof is what hit 12 GB at
n = 15); at UNSAT only final.cnf is written, and a separate standalone CaDiCaL run streams the DRAT proof to disk.

plain   ext(C_L, n): max edges of a C_L-free graph on n vertices.
nonbip  the same over NON-bipartite graphs (the first exclusion in Faudree–Schelten–Schiermeyer's ext').

Method. Lower bound: the best of a few explicit constructions, checked C_L-free (and non-bipartite) by the
independent checker's routine. Then for m = lower + 1, decide "is there such a graph with >= m edges?" by
lazy blocking: n-cycles of length L found in a model are forbidden, and for `nonbip` every bipartition the
model admits is forbidden (some edge must lie inside a side). Symmetry breaking: adjacency rows of consecutive
vertices are lex-ordered (row i >= row i+1, ignoring columns i, i+1), which is sound (Codish et al.,
"Breaking symmetries in graph representation", 2013). If m is SAT the witness is checked and m goes up; when
UNSAT, ext = m - 1. The final UNSAT call is logged as DRAT and written with the full CNF it refers to, for
drat-trim. Writes result.json, witness.json, final.cnf, final.drat.
"""
import itertools
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "checkers"))
import check_556  # noqa: E402
import encoders  # noqa: E402
from pysat.card import CardEnc, EncType  # noqa: E402
from pysat.formula import IDPool  # noqa: E402
from pysat.solvers import Solver  # noqa: E402


def bipartition(n, edges):
    """A 2-colouring (list of 0/1) if bipartite, else None."""
    adj = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)
    side = [-1] * n
    for s in range(n):
        if side[s] >= 0:
            continue
        side[s], stack = 0, [s]
        while stack:
            u = stack.pop()
            for w in adj[u]:
                if side[w] < 0:
                    side[w] = 1 - side[u]
                    stack.append(w)
                elif side[w] == side[u]:
                    return None
    return side


def has_cl(n, edges, L):
    bits = [0] * n
    for u, v in edges:
        bits[u] |= 1 << v
        bits[v] |= 1 << u
    return check_556.has_cycle(n, bits, L)


def constructions(n, L):
    """Candidate extremal graphs: chains of K_{L-1} blocks sharing cut vertices, complete bipartite."""
    B = L - 1
    out = []
    edges, nxt, cut = [], 1, 0                     # block chain
    while nxt < n:
        size = min(B - 1, n - nxt)
        block = [cut] + list(range(nxt, nxt + size))
        edges += list(itertools.combinations(block, 2))
        cut, nxt = block[-1], nxt + size
    out.append(("block-chain", edges))
    a = n // 2
    out.append(("complete-bipartite", [(u, v) for u in range(a) for v in range(a, n)]))
    return out


def lex_rows(pool, x, n):
    """row i >=lex row i+1 over columns j not in {i, i+1}."""
    cls = []
    for i in range(n - 1):
        cols = [j for j in range(n) if j not in (i, i + 1)]
        eq_prev = None
        for t, j in enumerate(cols):
            a, b = x(i, j), x(i + 1, j)
            if eq_prev is None:
                cls.append([a, -b])                              # a_0 >= b_0
            else:
                cls.append([-eq_prev, a, -b])                    # eq_{t-1} -> a_t >= b_t
            if t < len(cols) - 1:
                eq = pool.id(("eq", i, t))
                pre = [] if eq_prev is None else [-eq_prev]
                cls.append(pre + [-a, -b, eq])                   # eq_{t-1} & a & b -> eq_t
                cls.append(pre + [a, b, eq])                     # eq_{t-1} & !a & !b -> eq_t
                eq_prev = eq
    return cls


def decide(L, n, m, variant, until, proof):
    pool = IDPool()
    edges = list(itertools.combinations(range(n), 2))
    xv = {e: pool.id(e) for e in edges}
    x = lambda u, v: xv[(min(u, v), max(u, v))]
    base = CardEnc.atleast([xv[e] for e in edges], bound=m, vpool=pool, encoding=EncType.seqcounter).clauses
    base += lex_rows(pool, x, n)
    added, rounds = [], 0
    with Solver(name=encoders.SOLVER, bootstrap_with=base, with_proof=proof) as sv:
        while time.time() < until:
            if not sv.solve():
                cert = {"cnf": base + added, "nvars": pool.top, "drat": sv.get_proof() if proof else None}
                return False, None, rounds, len(added), cert
            model = set(l for l in sv.get_model() if l > 0)
            chosen = [e for e in edges if xv[e] in model]
            adj = [set() for _ in range(n)]
            for u, v in chosen:
                adj[u].add(v)
                adj[v].add(u)
            cls = [[-x(c[i], c[(i + 1) % L]) for i in range(L)] for c in encoders._find_cycles(adj, L, 2000)]
            if not cls and variant == "nonbip":
                side = bipartition(n, chosen)
                if side is not None:
                    cls = [[xv[e] for e in edges if side[e[0]] == side[e[1]]]]
            if not cls:
                return True, chosen, rounds, len(added), None
            for c in cls:
                sv.add_clause(c)
                added.append(c)
            rounds += 1
    return None, None, rounds, len(added), None


def main():
    L, n, variant, until, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], float(sys.argv[4]), Path(sys.argv[5])
    cnf_only = "--cnf-only" in sys.argv
    proof = "--no-proof" not in sys.argv and not cnf_only
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    best, best_name = None, None
    for name, e in constructions(n, L):
        if has_cl(n, e, L) or (variant == "nonbip" and bipartition(n, e) is not None):
            continue
        if best is None or len(e) > len(best):
            best, best_name = e, name
    m = len(best) + 1 if best else 1
    log = []
    status = "open"
    while time.time() < until:
        r, w, rounds, nblocks, cert = decide(L, n, m, variant, until, proof)
        log.append({"m": m, "result": {True: "SAT", False: "UNSAT", None: "timeout"}[r], "rounds": rounds,
                    "blocking_clauses": nblocks, "t": round(time.time() - t0, 1)})
        if r is None:
            status = "timeout"
            break
        if r:
            assert not has_cl(n, w, L), "witness has a C_L"
            assert variant != "nonbip" or bipartition(n, w) is None, "witness is bipartite"
            best, best_name, m = w, "solver", len(w) + 1
            continue
        status = "exact"
        if cert and (proof or cnf_only):
            with open(out / "final.cnf", "w") as f:
                f.write(f"p cnf {cert['nvars']} {len(cert['cnf'])}\n")
                for c in cert["cnf"]:
                    f.write(" ".join(map(str, c)) + " 0\n")
            if cert["drat"] is not None:
                with open(out / "final.drat", "w") as f:
                    for line in cert["drat"]:
                        f.write(line + "\n")
        break
    res = {"L": L, "n": n, "variant": variant, "status": status, "ext": len(best) if best else None,
           "extremal_from": best_name, "extremal_bipartite": bipartition(n, best) is not None if best else None,
           "seconds": round(time.time() - t0, 1), "steps": log, "proof_logged": proof and status == "exact",
           "cnf_only": cnf_only}
    (out / "witness.json").write_text(json.dumps(best))
    (out / "result.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "steps"}))


if __name__ == "__main__":
    main()
