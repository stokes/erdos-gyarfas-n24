#!/usr/bin/env python3
"""Independent checker for Erdos 556 certificates (standard library only; shares no code with encoders.py).

Erdos556.erdos_556: for n >= 4, multicolourRamsey (cycleGraph n) 3 <= 4n - 3, i.e. every 3-colouring of the
edges of K_{4n-3} contains a monochromatic n-cycle (a copy of C_n, not necessarily induced). A certificate is a
counterexample candidate: a 3-colouring of K_N with NO monochromatic C_n.

Method (deliberately different from the encoder's DFS): for each colour class and each start vertex s, a
Held-Karp style DP over vertex subsets whose minimum is s: reach[(mask, v)] = there is a path from s through
exactly the vertices of mask ending at v. A cycle exists iff some mask of size n has v adjacent to s.

Certificate JSON: {"n": n, "n_vertices": N, "colours": 3, "edges": [[u, v, colour], ...]}
"""
import json
import sys


def has_cycle(N, adj, n):
    """adj: list of neighbour bitmasks. True iff the graph has a simple cycle on exactly n vertices (n >= 3)."""
    for s in range(N):
        higher = ~((1 << (s + 1)) - 1)                   # only vertices > s may join (s is the minimum)
        frontier = {(1 << s, s)}
        for _ in range(n - 1):
            nxt = set()
            for mask, v in frontier:
                cand = adj[v] & higher & ~mask
                while cand:
                    low = cand & -cand
                    w = low.bit_length() - 1
                    nxt.add((mask | low, w))
                    cand ^= low
            frontier = nxt
            if not frontier:
                break
        for mask, v in frontier:
            if adj[v] >> s & 1:
                return True
    return False


def check(cert):
    n, N, C = int(cert["n"]), int(cert["n_vertices"]), int(cert.get("colours", 3))
    seen = {}
    adj = [[0] * N for _ in range(C)]
    for u, v, c in cert["edges"]:
        u, v, c = int(u), int(v), int(c)
        if not (0 <= u < N and 0 <= v < N and u != v and 0 <= c < C):
            return False, f"bad entry {u},{v},{c}"
        key = (min(u, v), max(u, v))
        if key in seen and seen[key] != c:
            return False, f"edge {key} coloured twice"
        seen[key] = c
        adj[c][u] |= 1 << v
        adj[c][v] |= 1 << u
    if len(seen) != N * (N - 1) // 2:
        return False, f"colouring not total: {len(seen)} of {N * (N - 1) // 2}"
    for c in range(C):
        if has_cycle(N, adj[c], n):
            return False, f"colour {c} contains a {n}-cycle"
    refutes = C == 3 and n >= 4 and N >= 4 * n - 3
    return True, (f"{C}-colouring of K_{N} with no monochromatic C_{n}"
                  + ("; this REFUTES erdos_556 at n=%d" % n if refutes else " (below 4n-3: not a counterexample)"))


if __name__ == "__main__":
    ok, msg = check(json.load(open(sys.argv[1])))
    print(("PASS: " if ok else "FAIL: ") + msg)
    sys.exit(0 if ok else 1)
