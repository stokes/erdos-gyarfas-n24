#!/usr/bin/env python3
"""Erdos-Gyarfas n = 24 pilot (2026-11-26): measure the solve rate on a random sample of cubes and extrapolate.

Cubes: all 2^K assignments to the first K edge variables of the lex-ordered encoding (edges (0,1), (0,2), ...).
A seeded random sample of S cubes is solved, W at a time, each under a CPU cap. Output pilot/ results.jsonl and
ESTIMATE.md: per-cube times, how many hit the cap, and full-run ETA = 2^K x mean cube time / workers (a lower
bound if any cube hit the cap, since those would be split further). No DRAT proofs in the pilot; it is a rate
measurement. A SAT cube whose witness passes the independent checker is written to pilot/COUNTEREXAMPLE.json.

Stops: off switch (off/EG_OFF, off/HUNTER_OFF under EG_HOME), --until (HH:MM), or any thermal zone >= --heat-c (95).
"""
import argparse
import datetime as dt
import glob
import json
import os
import random
import resource
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = os.environ.get("EG_PYTHON", sys.executable)
OFF = [(H / "off" / "EG_OFF"), (H / "off" / "HUNTER_OFF"), (H / "off" / "HUNTER_OFF")]


def max_temp_c():
    t = 0.0
    for f in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            t = max(t, int(open(f).read().strip()) / 1000)
        except (OSError, ValueError):
            pass
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--k", type=int, default=16)
    ap.add_argument("--sample", type=int, default=512)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--cap-min", type=float, default=30)
    ap.add_argument("--until", default="03:15")
    ap.add_argument("--heat-c", type=float, default=95)
    ap.add_argument("--out", default=str(Path(os.environ.get("EG_HOME", str(Path(__file__).resolve().parents[2]))) / "eg-work/pilot-n24"))
    ap.add_argument("--seed", type=int, default=24)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(); hh, mm = map(int, a.until.split(":"))
    end = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if end <= now:
        end += dt.timedelta(days=1)
    edges = [(u, v) for u in range(a.n) for v in range(u + 1, a.n)]
    var = {e: i + 1 for i, e in enumerate(edges)}   # eg_encode numbers edge variables first, in this order
    first = [var[e] for e in edges[:a.k]]
    rnd = random.Random(a.seed)
    done = {json.loads(l)["idx"] for l in open(out / "results.jsonl")} if (out / "results.jsonl").exists() else set()
    # 2026-11-26: most static cubes are refuted by the base formula alone (degree + lex + C4, no search), and
    # sampling those measures only start-up cost. Screen random cubes against the base formula and solve a sample of
    # the ones that survive; the screened-out fraction is reported and counted as (near) free in the estimate.
    import eg_encode as E
    from pysat.solvers import Solver
    pool, _, _, _, base, _ = E.build(a.n)
    screen = out / "screen.json"
    if screen.exists():
        sc = json.loads(screen.read_text())
    else:
        order = list(range(2 ** a.k)); rnd.shuffle(order)
        keep, tried = [], 0
        with Solver(name=E.encoders.SOLVER, bootstrap_with=base) as sv:
            for idx in order:
                tried += 1
                cube = [first[b] if (idx >> b) & 1 else -first[b] for b in range(a.k)]
                if sv.solve(assumptions=cube):
                    keep.append(idx)
                    if len(keep) >= a.sample:
                        break
        sc = {"tried": tried, "kept": keep, "survive_fraction": len(keep) / tried}
        screen.write_text(json.dumps(sc))
    sample = sc["kept"]
    todo = [i for i in sample if i not in done]
    log = open(out / "pilot.log", "a")
    def say(m):
        log.write(f"[{dt.datetime.now():%F %T}] {m}\n"); log.flush()
    say(f"start n={a.n} k={a.k} sample={a.sample} ({len(todo)} to do) workers={a.workers} cap={a.cap_min} min until {end:%F %H:%M}")
    running, stop = {}, None
    cap_s = int(a.cap_min * 60)
    def pre():
        os.nice(19)
        resource.setrlimit(resource.RLIMIT_CPU, (cap_s, cap_s + 10))
    while (todo or running) and not stop:
        if any(p.exists() for p in OFF):
            stop = "off switch"
        elif dt.datetime.now() >= end:
            stop = "until"
        elif max_temp_c() >= a.heat_c:
            stop = f"heat {max_temp_c():.0f} C"
        while not stop and todo and len(running) < a.workers:
            idx = todo.pop()
            cube = [first[b] if (idx >> b) & 1 else -first[b] for b in range(a.k)]
            d = out / f"cube{idx:06d}"
            p = subprocess.Popen([PY, "-W", "ignore", str(HERE / "eg_cube.py"), str(a.n), ",".join(map(str, cube)), str(d)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=pre, start_new_session=True)
            running[idx] = (p, time.time(), d)
        for idx, (p, t0, d) in list(running.items()):
            if p.poll() is None:
                continue
            del running[idx]
            r = json.loads((d / "result.json").read_text()) if (d / "result.json").exists() else {"result": "CAP"}
            rec = {"idx": idx, "result": r["result"], "wall_s": round(time.time() - t0, 1), "solve_s": r.get("seconds"),
                   "blocking": r.get("blocking"), "rounds": r.get("rounds")}
            with open(out / "results.jsonl", "a") as f:
                f.write(json.dumps(rec) + "\n")
            if r["result"] == "SAT" and r.get("witness_check") == "ok":
                (out / "COUNTEREXAMPLE.json").write_text(json.dumps(r, indent=1))
                say(f"cube {idx}: SAT witness passed the independent checker (see COUNTEREXAMPLE.json)")
            say(f"cube {idx}: {rec['result']} in {rec['wall_s']} s")
        time.sleep(5)
    if stop:
        say(f"stopping: {stop}")
        for p, _, _ in running.values():
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
    rows = [json.loads(l) for l in open(out / "results.jsonl")] if (out / "results.jsonl").exists() else []
    if rows:
        t = [r["wall_s"] for r in rows]
        capped = sum(r["result"] == "CAP" for r in rows)
        mean = sum(t) / len(t)
        sc = json.loads((out / "screen.json").read_text())
        eta_h = 2 ** a.k * sc["survive_fraction"] * mean / a.workers / 3600
        quick = [x for x in t if x < 60]
        slow = [x for x in t if x >= 60]
        (out / "ESTIMATE.md").write_text(
            f"# Erdos-Gyarfas n = {a.n} pilot estimate ({dt.datetime.now():%F %H:%M})\n\n"
            f"Sample: {len(rows)} of {2 ** a.k} cubes (first {a.k} edge variables), seed {a.seed}, cap {a.cap_min} CPU-min.\n"
            f"Screening: of {sc['tried']} random cubes tried, {sc['survive_fraction']:.1%} survive the base formula (degree + lex + C4); "
            f"the rest are refuted with no search and cost about nothing. The sample and the ETA use only survivors.\n\n"
            f"- results: {json.dumps({k: sum(r['result'] == k for r in rows) for k in ('UNSAT', 'SAT', 'CAP')})}\n"
            f"- mean cube time {mean:.0f} s, median {sorted(t)[len(t) // 2]:.0f} s, max {max(t):.0f} s\n"
            f"- full run at {a.workers} workers: about {eta_h:.1f} h ({eta_h / 8.5:.1f} nights of 8.5 h)"
            f"{' (a lower bound: ' + str(capped) + ' cubes hit the cap and would need splitting)' if capped else ''}\n"
            f"- split: {len(quick)} quick cubes (< 60 s, mostly killed at once by the lex/degree constraints), mean "
            f"{(sum(quick) / len(quick)) if quick else 0:.0f} s; {len(slow)} slow cubes, mean {(sum(slow) / len(slow)) if slow else 0:.0f} s. "
            f"Most of the real work sits in the slow ones; with few of them in the sample the ETA is rough, and a real run "
            f"should split dynamically (ccsplit style) rather than over all {2 ** a.k} static cubes, since the quick cubes "
            f"alone cost about {2 ** a.k * ((sum(quick) / len(quick)) if quick else 0) / a.workers / 3600:.1f} h of start-up overhead.\n"
            f"- no DRAT proofs in the pilot; a real run proves every cube, which adds roughly the solve time again\n")
        say("wrote ESTIMATE.md")


if __name__ == "__main__":
    main()
