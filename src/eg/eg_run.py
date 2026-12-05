#!/usr/bin/env python3
"""Erdos-Gyarfas n = 24 full run (2026-12-02). Cube and conquer in the style of #556's ccsplit, one process, the only writer of its tree.

  eg_run.py init    tree from the pilot's screen: the 9 of 65,536 static cubes (first 16 edge variables) that survive
                    the base formula (min degree 3 + every C4 + lex rows); the other 65,527 are refuted by one DRAT
                    proof of  base AND NOT(cube_1) AND ... AND NOT(cube_9)  (task "screen").
  eg_run.py night   work until --until: solve pending leaves (eg_leaf.py, CPU cap --cap-min; a leaf that hits the cap
                    is split 4 ways on the next two free edge variables), then certify UNSAT leaves (CaDiCaL DRAT +
                    drat-trim, as #556's certify). Leaves cut off by a stop go back to pending; nothing is lost.
  eg_run.py status  counts.

SAT: a leaf whose model has no C4/C8/C16 and min degree >= 3 is a counterexample CANDIDATE. The run stops at once,
writes ALERT-SAT (+ the witness) here and to the hunter outbox, and touches off/EG_OFF so nothing
restarts before a person has checked it independently. The same happens if any leaf CNF fails validate_cnf.
Stops: EG_OFF / HUNTER_OFF, --until, any thermal zone >= --heat-c (95), SIGTERM (scheduler preemption).
"""
import argparse
import datetime as dt
import glob
import gzip
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = Path(os.environ.get("EG_HOME", str(Path(__file__).resolve().parents[2])))   # repo root by default
PY = os.environ.get("EG_PYTHON", sys.executable)
CADICAL, DRAT = os.environ.get("CADICAL", "cadical"), os.environ.get("DRAT_TRIM", "drat-trim")
RUN = Path(os.environ.get("EG_RUN_DIR", str(H / "eg-work/run-n24")))
TREE = RUN / "tree.json"
OUTBOX = H / "outbox"
OFF = [(H / "off" / "EG_OFF"), (H / "off" / "HUNTER_OFF")]
WAIT_OFF = (H / "off" / "EG_WAIT_FOR_CCSPLIT_OFF")   # wait-20261204, see night()
N, K = 24, 16
SPINE_SPLIT = 4
stopping = False


def log(m):
    line = f"[{dt.datetime.now():%F %T}] {m}"
    print(line, flush=True)
    with open(RUN / "run.log", "a") as f:
        f.write(line + "\n")


def load():
    return json.loads(TREE.read_text())


def save(t):
    tmp = TREE.with_suffix(".tmp")
    tmp.write_text(json.dumps(t))
    os.replace(tmp, TREE)


def max_temp():
    t = 0.0
    for f in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            t = max(t, int(open(f).read()) / 1000)
        except (OSError, ValueError):
            pass
    return t


def alert(t, name, why):
    msg = f"Erdos-Gyarfas n = {N}: {why} at leaf {name}. Run stopped; EG_OFF set. Check independently before anything else."
    (RUN / "ALERT-SAT").write_text(msg + "\n")
    OUTBOX.mkdir(parents=True, exist_ok=True)
    (OUTBOX / "EG-ALERT.txt").write_text(msg + f"\nleaf dir: {RUN / name}\n")
    (H / "off" / "EG_OFF").touch()
    t["alert"] = msg
    save(t)
    log("ALERT: " + msg)


def init(a):
    RUN.mkdir(parents=True, exist_ok=True)
    if TREE.exists():
        raise SystemExit("tree exists")
    sc = json.loads((H / "eg-work/pilot-n24/screen.json").read_text())
    if sc["tried"] != 2 ** K:
        raise SystemExit("pilot screen did not cover all 2^16 cubes")
    nodes = {}
    for idx in sorted(sc["kept"]):
        cube = [(b + 1) if (idx >> b) & 1 else -(b + 1) for b in range(K)]
        nodes[f"c{idx:05d}"] = {"cube": cube, "status": "pending", "parent": None, "depth": 0}
    t = {"n": N, "k": K, "created": dt.datetime.now().isoformat(), "nodes": nodes,
         "screen": {"survivors": sorted(nodes), "cubes": {k: v["cube"] for k, v in nodes.items()}, "status": "pending"}}
    save(t)
    log(f"init: {len(nodes)} root leaves (static cubes surviving the base formula), screen proof pending")


def split_vars(cube, nvars_edges, k=2):
    used = {abs(l) for l in cube}
    return [v for v in range(1, nvars_edges + 1) if v not in used][:k]


def is_spine(t, name):
    """The child where every new split variable is false (vertex 0 / row edges absent): on night 1 that child was the
    hard one at every level, while its siblings closed at once (2026-12-03)."""
    node = t["nodes"][name]
    if "spine" in node:
        return node["spine"]
    par = node.get("parent")
    if not par:
        return False
    k = len(t["nodes"][par].get("split_on", []))
    return k > 0 and all(l < 0 for l in node["cube"][-k:])


def start_solve(t, name, cap_s):
    node = t["nodes"][name]
    d = RUN / name
    shutil.rmtree(d, ignore_errors=True)
    def pre():
        os.nice(19)
        resource.setrlimit(resource.RLIMIT_CPU, (cap_s, cap_s + 10))
    p = subprocess.Popen([PY, "-W", "ignore", str(HERE / "eg_leaf.py"), str(N), ",".join(map(str, node["cube"])), str(d)],
                         stdout=subprocess.DEVNULL, stderr=open(RUN / "leaf.err", "a"), preexec_fn=pre, start_new_session=True)
    node["status"] = "running"
    return p


def finish_solve(t, name, wall):
    node = t["nodes"][name]
    d = RUN / name
    if not (d / "result.json").exists():   # CPU cap (or killed): split
        E = N * (N - 1) // 2
        width = SPINE_SPLIT if is_spine(t, name) else 2   # 2026-12-03: spine nodes split on 4 variables (16 children)
        vs = split_vars(node["cube"], E, width)
        kids = []
        for i in range(2 ** len(vs)):
            signs = [1 if not (i >> (len(vs) - 1 - b)) & 1 else -1 for b in range(len(vs))]   # last child: all false
            kn = f"{name}.{i}"
            t["nodes"][kn] = {"cube": node["cube"] + [sg * v for sg, v in zip(signs, vs)], "status": "pending",
                              "parent": name, "depth": node["depth"] + 1, "spine": all(sg < 0 for sg in signs)}
            kids.append(kn)
        node.update(status="split", split_on=vs, children=kids, wall_s=round(wall, 1))
        shutil.rmtree(d, ignore_errors=True)
        log(f"{name}: hit the cap after {wall:.0f} s; split on {vs}")
        return
    r = json.loads((d / "result.json").read_text())
    node["solve_s"] = r["seconds"]
    node["blocking"] = r.get("blocking")
    if r["result"] == "SAT":
        node["status"] = "sat"
        alert(t, name, f"SAT (independent checker says: {r.get('witness_check')})")
        return
    if r.get("validate") != "PASS":
        node["status"] = "invalid"
        alert(t, name, "leaf CNF failed validate_cnf")
        return
    node["status"] = "unsat"
    log(f"{name}: UNSAT in {r['seconds']} s ({r.get('blocking')} blocking clauses), CNF validated")


def certify(cnf_gz, d, drat_gb):
    """CaDiCaL DRAT + drat-trim on cnf_gz in d. Returns cert dict; deletes the proof only when VERIFIED."""
    cnf = d / "cert.cnf"
    with gzip.open(cnf_gz, "rb") as f, open(cnf, "wb") as g:
        shutil.copyfileobj(f, g, 1 << 20)
    t0 = time.time()
    def pre():
        os.nice(19)
    a = subprocess.run([CADICAL, "-q", str(cnf), str(d / "proof.drat")], capture_output=True, text=True, preexec_fn=pre)
    rec = {"solve": a.returncode, "solve_min": round((time.time() - t0) / 60, 1)}
    if "s UNSATISFIABLE" not in a.stdout:
        rec["status"] = "NOT certified (CaDiCaL did not say UNSAT)"
        return rec
    rec["proof_bytes"] = (d / "proof.drat").stat().st_size
    t1 = time.time()
    def pre2():
        os.nice(19)
        resource.setrlimit(resource.RLIMIT_AS, (int(drat_gb * 2**30), int(drat_gb * 2**30)))
    b = subprocess.run([DRAT, str(cnf), str(d / "proof.drat"), "-t", "1000000"], capture_output=True, text=True, preexec_fn=pre2)
    rec["check_min"] = round((time.time() - t1) / 60, 1)
    rec["status"] = "VERIFIED" if "s VERIFIED" in b.stdout else "NOT verified"
    rec["drat_trim"] = [l.strip() for l in b.stdout.replace("\r", "\n").splitlines() if l.strip().startswith(("s ", "c verification time"))][:2]
    if rec["status"] == "VERIFIED":
        (d / "proof.drat").unlink(missing_ok=True)
    cnf.unlink(missing_ok=True)
    return rec


def screen_cnf(t):
    sys.path.insert(0, str(HERE))
    import eg_encode as E
    pool, _, _, _, base, _ = E.build(N)
    cl = base + [[-l for l in t["screen"]["cubes"][s]] for s in t["screen"]["survivors"]]
    d = RUN / "screen"; d.mkdir(exist_ok=True)
    with gzip.open(d / "screen.cnf.gz", "wt", 3) as f:
        f.write(f"p cnf {pool.top} {len(cl)}\n")
        for c in cl:
            f.write(" ".join(map(str, c)) + " 0\n")
    return d


def night(a):
    global stopping
    if not TREE.exists():
        raise SystemExit("no tree; run init")
    me = os.getpid()
    anc, q = set(), me
    while q > 1:   # this process and its ancestors (a wrapper's command line can contain the same words)
        anc.add(q)
        try:
            q = int(open(f"/proc/{q}/stat").read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break

    def conflicts():
        out = subprocess.run(["pgrep", "-f", r"python[^ ]* (-W ignore )?[^ ]*(eg_run\.py night|cc[s]plit\.py (solve|certify))"],
                             capture_output=True, text=True).stdout.split()
        return [int(p) for p in out if int(p) not in anc]

    def only_certify(pids):   # every conflict is a ccsplit.py certify (not a solve, not another eg_run night)
        for p in pids:
            try:
                cmd = open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                continue   # already gone
            if "ccsplit.py certify" not in cmd or "eg_run.py" in cmd:
                return False
        return True

    # wait-20261204: Dec 3 19:59 eg-run refused because hunter-solve's short ccsplit certify (19:59:12-20:00:01) was
    # running. If the only conflicts are ccsplit certify, wait up to 10 min (poll 30 s) and start once they are gone.
    # Any other conflict, or the timeout, refuses as before. Off: off/EG_WAIT_FOR_CCSPLIT_OFF.
    wait_s, poll_s = int(os.environ.get("EG_CCSPLIT_WAIT_S", "600")), int(os.environ.get("EG_CCSPLIT_POLL_S", "30"))
    others = conflicts()
    if others and only_certify(others) and not WAIT_OFF.exists():
        log(f"ccsplit certify running (pid {' '.join(map(str, others))}); waiting up to {wait_s // 60} min for it to finish")
        t_end = time.time() + wait_s
        while others and only_certify(others) and time.time() < t_end and not any(p.exists() for p in OFF):
            time.sleep(poll_s)
            others = conflicts()
        if any(p.exists() for p in OFF):
            log("off switch set during the ccsplit wait; not starting"); return
        if not others:
            log("ccsplit certify finished; starting")
        elif only_certify(others):
            log("ccsplit certify still running after the wait; not starting")
            return
    if others:
        log("another eg_run night or ccsplit run is active; not starting"); return
    t = load()
    if t.get("alert"):
        log("an ALERT is set; not running until a person clears it"); return
    for nm, nd in t["nodes"].items():
        if nd["status"] == "running":
            nd["status"] = "pending"
    save(t)
    now = dt.datetime.now(); hh, mm = map(int, a.until.split(":"))
    end = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if end <= now:
        end += dt.timedelta(days=1)
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("stopping", True))
    log(f"night: workers {a.workers}, cap {a.cap_min} CPU-min (spine {a.spine_cap_min}, split {SPINE_SPLIT} ways deep), until {end:%F %H:%M}")
    solving, certs = {}, {}
    from concurrent.futures import ThreadPoolExecutor
    ex = ThreadPoolExecutor(a.cert_workers)
    why = None
    while True:
        if any(p.exists() for p in OFF):
            why = "off switch"
        elif dt.datetime.now() >= end:
            why = "until"
        elif max_temp() >= a.heat_c:
            why = f"heat {max_temp():.0f} C"
        elif stopping:
            why = "SIGTERM"
        if why:
            break
        for nm, (p, t0) in list(solving.items()):
            if p.poll() is not None:
                del solving[nm]
                finish_solve(t, nm, time.time() - t0)
                save(t)
                if t.get("alert"):
                    why = "alert"; break
        if why:
            break
        for nm, fut in list(certs.items()):
            if fut.done():
                del certs[nm]
                rec = fut.result()
                if nm == "screen":
                    t["screen"].update(cert=rec, status="certified" if rec["status"] == "VERIFIED" else "cert_failed")
                else:
                    t["nodes"][nm]["cert"] = rec
                    t["nodes"][nm]["status"] = "certified" if rec["status"] == "VERIFIED" else "cert_failed"
                log(f"{nm}: certificate {rec['status']} (CaDiCaL {rec.get('solve_min')} min, drat-trim {rec.get('check_min')} min)")
                save(t)
        pend = sorted((nd["depth"], nm) for nm, nd in t["nodes"].items() if nd["status"] == "pending")
        while pend and len(solving) + len(certs) < a.workers:
            _, nm = pend.pop(0)
            cap = a.spine_cap_min if is_spine(t, nm) else a.cap_min
            solving[nm] = (start_solve(t, nm, int(cap * 60)), time.time())
            save(t)
        if not pend and len(certs) < a.cert_workers and len(solving) + len(certs) < a.workers:
            if t["screen"]["status"] == "pending" and "screen" not in certs:
                d = screen_cnf(t)
                certs["screen"] = ex.submit(certify, d / "screen.cnf.gz", d, a.drat_gb)
            else:
                todo = [nm for nm, nd in t["nodes"].items() if nd["status"] == "unsat" and nm not in certs]
                if todo:
                    nm = todo[0]
                    certs[nm] = ex.submit(certify, RUN / nm / "cube.cnf.gz", RUN / nm, a.drat_gb)
        if not solving and not certs and not any(nd["status"] in ("pending", "unsat") for nd in t["nodes"].values()) \
                and t["screen"]["status"] != "pending":
            why = "all done"
            break
        time.sleep(5)
    log(f"stopping: {why}")
    for nm, (p, _) in solving.items():
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        if t["nodes"][nm]["status"] == "running":
            t["nodes"][nm]["status"] = "pending"
    subprocess.run(["pkill", "-f", f"{CADICAL} -q {RUN}"]); subprocess.run(["pkill", "-f", f"{DRAT} {RUN}"])
    ex.shutdown(wait=True, cancel_futures=True)
    save(t)
    status(a)


def status(a):
    t = load()
    c = {}
    for nd in t["nodes"].values():
        c[nd["status"]] = c.get(nd["status"], 0) + 1
    out = {"nodes": len(t["nodes"]), **c, "screen": t["screen"]["status"], "alert": t.get("alert")}
    log("status " + json.dumps(out))
    leaves = [nd for nd in t["nodes"].values() if nd["status"] != "split"]
    if leaves and all(nd["status"] == "certified" for nd in leaves) and t["screen"]["status"] == "certified":
        (RUN / "DONE").write_text(json.dumps(out) + "\n")
        OUTBOX.mkdir(parents=True, exist_ok=True)
        (OUTBOX / "eg-n24-DONE.txt").write_text(f"Erdos-Gyarfas n = {N}: every leaf UNSAT and DRAT VERIFIED; screen VERIFIED. {json.dumps(out)}\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["init", "night", "status"])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--cert-workers", type=int, default=2)
    ap.add_argument("--cap-min", type=float, default=45)
    ap.add_argument("--spine-cap-min", type=float, default=10, help="CPU cap for spine children (all split variables false)")
    ap.add_argument("--drat-gb", type=float, default=12)
    ap.add_argument("--until", default="03:15")
    ap.add_argument("--heat-c", type=float, default=95)
    a = ap.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    {"init": init, "night": night, "status": status}[a.cmd](a)
