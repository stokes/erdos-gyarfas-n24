# Erdos-Gyarfas independent check: validation (2026-11-26)

Question at order n: is there a graph on n vertices with minimum degree >= 3 and no cycle of length 4, 8 or 16? Any such graph is an Erdos-Gyarfas counterexample. Encoder: src/eg/eg_encode.py (method in its header).

## 1. Independent-checker sanity

- K4 has C4: True
- K4 no C8: True
- Petersen no C4: True
- Petersen has C5,C6,C8,C9; no C7: True
- cycle finder agrees with DFS: 883/883

The witness checker (eg_validate.checker) is a plain Python DFS that shares no code with the encoder or the compiled cycle finder.

## 2. Positive control: min degree >= 3 and no C4 only (C8 allowed)

Both encoders must agree, and every SAT witness must pass the independent checker. Expected: the first SAT order is 10 (the Petersen graph is C4-free and cubic; below 10 the C4-free + min-degree-3 constraints cannot be met).

| n | lazy + lex (main encoder) | direct, no symmetry breaking |
|---|---|---|
| 4 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 5 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 6 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 7 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 8 | UNSAT (0.0 s) | UNSAT (0.01 s) |
| 9 | UNSAT (0.0 s) | UNSAT (0.44 s) |
| 10 | SAT (0.0 s), witness ok | SAT (0.0 s), witness ok |
| 11 | SAT (0.0 s), witness ok | SAT (0.0 s), witness ok |
| 12 | SAT (0.0 s), witness ok | SAT (0.0 s), witness ok |
| 13 | SAT (0.01 s), witness ok | SAT (0.0 s), witness ok |
| 14 | SAT (0.01 s), witness ok | SAT (0.01 s), witness ok |

## 3. The real question: no C4, C8, C16

| n | lazy + lex (main encoder) | direct, no symmetry breaking |
|---|---|---|
| 4 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 5 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 6 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 7 | UNSAT (0.0 s) | UNSAT (0.0 s) |
| 8 | UNSAT (0.0 s) | UNSAT (0.02 s) |
| 9 | UNSAT (0.0 s) | UNSAT (0.68 s) |
| 10 | UNSAT (0.0 s, 91 blocking) | UNSAT (21.3 s) |
| 11 | UNSAT (0.01 s, 326 blocking) | TIMEOUT |
| 12 | UNSAT (0.01 s, 950 blocking) | TIMEOUT |
| 13 | UNSAT (0.03 s, 2485 blocking) |  |
| 14 | UNSAT (0.1 s, 5945 blocking) |  |
| 15 | UNSAT (0.24 s, 12331 blocking) |  |
| 16 | UNSAT (0.79 s, 33285 blocking) |  |
| 17 | UNSAT (3.11 s, 122095 blocking) |  |
| 18 | UNSAT (14.51 s, 394979 blocking) |  |

## 4. DRAT certification of the main encoder's UNSAT answers

CNF = base + every blocking clause + (no cube), CaDiCaL 1.9.5 DRAT, drat-trim -L to LRAT, lrat-check (the same tools as #556).

| n | result | CaDiCaL UNSAT | drat-trim VERIFIED | lrat-check VERIFIED | seconds |
|---|---|---|---|---|---|
| 10 | UNSAT | True | True | True | 0.1 |
| 11 | UNSAT | True | True | True | 0.1 |
| 12 | UNSAT | True | True | True | 0.1 |
| 13 | UNSAT | True | True | True | 0.1 |
| 14 | UNSAT | True | True | True | 0.3 |
| 15 | UNSAT | True | True | True | 0.7 |

## 5. Literature

- The conjecture (Erdos and Gyarfas, 1995): every graph with minimum degree at least 3 contains a cycle whose length is a power of 2.
- Known computer checks, as cited to us and not re-fetched here: no counterexample on at most 17 vertices (Shauger, 1998); any cubic counterexample has at least 30 vertices (Markstrom, 2004); the coordinator cites arXiv 2609.04686 for an exhaustive check up to n = 23. Our UNSAT results above are consistent with all of these. Please treat the citations as pointers to confirm, not as checked by this run.

## 6. Verdict

See the summary at the top of the report in CHANGELOG-shared.md: the main encoder agrees with the independent direct encoding wherever both ran, every SAT witness passes the independent checker, and every UNSAT that was certified passed drat-trim and lrat-check.


## 7. CNF validator (validate_cnf.py, added 2026-11-26 10:05)

Reads only the clause list and n. Checks: every all-negative 4/8/16 clause is a real simple cycle of K_n with no duplicates; the C4 clauses are exactly all 3*C(n,4) 4-cycles; C8+C16 clause counts equal the solver-reported blocking count; every other edge-only clause is a lex_rows first-column clause or a cube unit; and, with a SAT solver on the non-cycle clauses, each vertex having at most 2 edges is UNSAT and at most 3 edges is SAT. Mutation tests at n = 11: a fake 8-cycle, a missing C4 clause, a stray edge clause and a min-degree-2 encoding are all caught; the clean CNF passes.

| n | formula | C4 (expected) | C8 | C16 | blocking | degree semantics | verdict |
|---|---|---|---|---|---|---|---|
| 10 | full solve | 630 (630) | 91 | 0 | 91 | True | PASS |
| 11 | full solve | 990 (990) | 326 | 0 | 326 | True | PASS |
| 12 | full solve | 1485 (1485) | 950 | 0 | 950 | True | PASS |
| 13 | full solve | 2145 (2145) | 2485 | 0 | 2485 | True | PASS |
| 14 | full solve | 3003 (3003) | 5945 | 0 | 5945 | True | PASS |
| 15 | full solve | 4095 (4095) | 12331 | 0 | 12331 | True | PASS |
| 16 | full solve | 5460 (5460) | 23210 | 10075 | 33285 | True | PASS |
| 17 | full solve | 7140 (7140) | 43448 | 78647 | 122095 | True | PASS |
| 18 | full solve | 9180 (9180) | 74538 | 320441 | 394979 | True | PASS |
| 24 | base only | 31878 (31878) | 0 | 0 | 0 | True | PASS |
| 24 | cube 28608 | 31878 (31878) | 0 | 0 | 0 | True | PASS |
| 24 | cube 23932 | 31878 (31878) | 0 | 0 | 0 | True | PASS |
| 24 | cube 50182 | 31878 (31878) | 0 | 0 | 0 | True | PASS |

n = 24 is checked on the base formula and on three pilot cubes (a full n = 24 CNF only exists after the run). Screening note: of random cubes on the first 16 edge variables only about 0.02% survive the base formula (degree + lex + C4), so the n = 24 run is a handful of real cubes, not 65,536; the pilot now screens cubes first and solves only survivors.

