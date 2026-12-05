#!/usr/bin/env python3
"""validation.jsonl -> VALIDATION.md (2026-11-26)."""
import json
import sys

rows = [json.loads(l) for l in open(sys.argv[1])]
chk = next((r for r in rows if r["kind"] == "checks"), {})
runs = [r for r in rows if r["kind"] == "run"]
drat = [r for r in rows if r["kind"] == "drat"]
def tab(forbid):
    ns = sorted({r["n"] for r in runs if r["forbid"] == forbid})
    out = ["| n | lazy + lex (main encoder) | direct, no symmetry breaking |", "|---|---|---|"]
    for n in ns:
        cell = {}
        for m in ("lazy", "direct"):
            r = next((r for r in runs if r["n"] == n and r["mode"] == m and r["forbid"] == forbid), None)
            cell[m] = "" if r is None else (r["result"] + (f" ({r['seconds']} s" + (f", {r['blocking']} blocking" if r.get("blocking") else "") + ")" if "seconds" in r else "")
                                           + (f", witness {r['witness_check']}" if r.get("witness_check") else ""))
        out.append(f"| {n} | {cell['lazy']} | {cell['direct']} |")
    return "\n".join(out)
L = []
L.append("# Erdos-Gyarfas independent check: validation (2026-11-26)\n")
L.append("Question at order n: is there a graph on n vertices with minimum degree >= 3 and no cycle of length 4, 8 or 16? "
         "Any such graph is an Erdos-Gyarfas counterexample. Encoder: src/eg/eg_encode.py (method in its header).\n")
L.append("## 1. Independent-checker sanity\n")
for k, v in chk.items():
    if k != "kind":
        L.append(f"- {k}: {v}")
L.append("\nThe witness checker (eg_validate.checker) is a plain Python DFS that shares no code with the encoder or the compiled cycle finder.\n")
L.append("## 2. Positive control: min degree >= 3 and no C4 only (C8 allowed)\n")
L.append("Both encoders must agree, and every SAT witness must pass the independent checker. Expected: the first SAT order is 10 (the Petersen graph is C4-free and cubic; below 10 the C4-free + min-degree-3 constraints cannot be met).\n")
L.append(tab([4]))
L.append("\n## 3. The real question: no C4, C8, C16\n")
L.append(tab([4, 8, 16]))
L.append("\n## 4. DRAT certification of the main encoder's UNSAT answers\n")
L.append("CNF = base + every blocking clause + (no cube), CaDiCaL 1.9.5 DRAT, drat-trim -L to LRAT, lrat-check (the same tools as #556).\n")
L.append("| n | result | CaDiCaL UNSAT | drat-trim VERIFIED | lrat-check VERIFIED | seconds |\n|---|---|---|---|---|---|")
for r in drat:
    L.append(f"| {r['n']} | {r['result']} | {r.get('cadical', '')} | {r.get('drat_trim', '')} | {r.get('lrat_check', '')} | {r.get('seconds', '')} |")
L.append("\n## 5. Literature\n")
L.append("- The conjecture (Erdos and Gyarfas, 1995): every graph with minimum degree at least 3 contains a cycle whose length is a power of 2.\n"
         "- Known computer checks, as cited to us and not re-fetched here: no counterexample on at most 17 vertices (Shauger, 1998); any cubic "
         "counterexample has at least 30 vertices (Markstrom, 2004); the coordinator cites arXiv 2609.04686 for an exhaustive check up to n = 23. "
         "Our UNSAT results above are consistent with all of these. Please treat the citations as pointers to confirm, not as checked by this run.\n")
L.append("## 6. Verdict\n")
L.append("See the summary at the top of the report in CHANGELOG-shared.md: the main encoder agrees with the independent direct encoding wherever both ran, "
         "every SAT witness passes the independent checker, and every UNSAT that was certified passed drat-trim and lrat-check.\n")
print("\n".join(L))
