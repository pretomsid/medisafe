"""Implementation progress tracker with a live timer (developer tool, not part of the app).

State is kept in .progress/<plan>.json so it survives restarting the terminal or Claude Code.

    python scripts/progress.py start                 # create the plan (if new) and start the clock
    python scripts/progress.py begin  <task-id>      # mark a task as the current one
    python scripts/progress.py done   <task-id>      # finish a task (records its actual time)
    python scripts/progress.py block  <task-id> "why"
    python scripts/progress.py show [--live]         # report; --live redraws the elapsed timer every second

Estimated durations are planning guesses. Actual durations are measured wall-clock time. The remaining ETA is
re-scaled by how far actual time has run over (or under) the estimate on the finished tasks.
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN_NAME = "medex"
STATE = ROOT / ".progress" / f"{PLAN_NAME}.json"

# (id, phase, task, estimated minutes)
PLAN = [
    ("inspect", "1 Repository inspection", "Inspect architecture, reader, catalogue, pricing", 20),
    ("feasibility", "2 Website feasibility", "robots.txt, Terms of Use, page structure", 30),
    ("architecture", "3 Architecture design", "Module layout, gating, plan approval", 25),
    ("integration", "4 Integration implementation", "client, parser, schemas, exceptions (gated)", 60),
    ("matching", "5 Medicine matching", "Candidate scoring, cost fields, liquids, disclaimer", 40),
    ("caching", "6 Database and caching", "PriceRecord cache, TTL, de-dup, retry, logging", 35),
    ("testing", "7 Testing", "Fixture tests + full suite", 45),
    ("docs", "8 Documentation", "API docs, README, final report", 20),
]


def _now():
    return time.time()


def _load():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return None


def _save(s):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=2), encoding="utf-8")


def _new():
    return {"started": None, "current": None,
            "tasks": {tid: {"phase": ph, "task": t, "est_min": est, "status": "pending", "began": None,
                            "actual_s": 0.0, "note": ""} for tid, ph, t, est in PLAN}}


def hms(sec):
    sec = int(max(sec, 0))
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def _actual(t, now):
    return t["actual_s"] + (now - t["began"] if t["status"] == "in_progress" and t["began"] else 0)


def summary(s, now=None):
    now = now or _now()
    tasks = s["tasks"]
    total_est = sum(t["est_min"] for t in tasks.values()) * 60
    done = [t for t in tasks.values() if t["status"] == "done"]
    done_est = sum(t["est_min"] for t in done) * 60
    timed = [t for t in done if t["actual_s"] > 0]          # tasks finished before the clock started don't set pace
    t_est, t_act = sum(t["est_min"] for t in timed) * 60, sum(t["actual_s"] for t in timed)
    ratio = min(max(t_act / t_est, 0.25), 4.0) if t_est and t_act else 1.0
    remaining = 0.0
    for t in tasks.values():
        if t["status"] == "done":
            continue
        est = t["est_min"] * 60 * ratio
        remaining += max(est - _actual(t, now), 0)
    return {"elapsed": (now - s["started"]) if s["started"] else 0, "total_est": total_est,
            "pct": round(100 * done_est / total_est, 1) if total_est else 0, "remaining": remaining, "ratio": ratio}


def render(s, now=None):
    now = now or _now()
    m = summary(s, now)
    cur = s["tasks"].get(s.get("current") or "", None)
    lines = [f"MediSafe - MedEx integration progress",
             f"  Elapsed (actual)    {hms(m['elapsed'])}",
             f"  Total estimate      {hms(m['total_est'])}",
             f"  Remaining ETA       {hms(m['remaining'])}  (pace x{m['ratio']:.2f} of estimate)",
             f"  Completed           {m['pct']}%",
             f"  Current phase       {cur['phase'] if cur else '-'}",
             f"  Current task        {cur['task'] if cur else '-'}",
             "",
             f"  {'Phase':32} {'Status':12} {'Est.':>9} {'Actual':>9}"]
    for t in s["tasks"].values():
        act = hms(_actual(t, now)) if t["status"] != "done" or t["actual_s"] else "not timed"
        lines.append(f"  {t['phase']:32} {t['status']:12} {hms(t['est_min'] * 60):>9} {act:>9}"
                     + (f"  ({t['note']})" if t["note"] else ""))
    for label, st in (("Completed", "done"), ("Pending", "pending"), ("Blocked", "blocked")):
        names = [t["phase"] for t in s["tasks"].values() if t["status"] == st]
        lines.append(f"  {label + ':':11} {', '.join(names) or '-'}")
    lines.append("  External wait (not in estimate): MedEx written authorization - not obtained; module ships disabled.")
    return "\n".join(lines)


def _task(s, tid):
    if tid not in s["tasks"]:
        sys.exit(f"Unknown task '{tid}'. Known: {', '.join(s['tasks'])}")
    return s["tasks"][tid]


def main(argv):
    cmd = argv[0] if argv else "show"
    s = _load() or _new()
    now = _now()
    if cmd == "start":
        s["started"] = s["started"] or now
    elif cmd in ("begin", "done", "block"):
        if len(argv) < 2:
            sys.exit(f"usage: progress.py {cmd} <task-id>")
        s["started"] = s["started"] or now
        t = _task(s, argv[1])
        if cmd == "begin":
            cur = s.get("current")
            if cur and cur != argv[1] and s["tasks"][cur]["status"] == "in_progress":
                c = s["tasks"][cur]
                c["actual_s"], c["began"], c["status"] = _actual(c, now), None, "pending"
            t["status"], t["began"], s["current"] = "in_progress", now, argv[1]
        elif cmd == "done":
            t["actual_s"], t["began"], t["status"] = _actual(t, now), None, "done"
            if s.get("current") == argv[1]:
                s["current"] = None
        else:
            t["actual_s"], t["began"], t["status"] = _actual(t, now), None, "blocked"
            t["note"] = " ".join(argv[2:])[:80]
    elif cmd != "show":
        sys.exit(__doc__)
    _save(s)
    if cmd == "show" and "--live" in argv:
        try:
            while True:
                sys.stdout.write("\x1b[2J\x1b[H" + render(_load()) + "\n\n  (Ctrl+C to stop)\n")
                sys.stdout.flush()
                time.sleep(1)
        except KeyboardInterrupt:
            return
    print(render(s))


if __name__ == "__main__":
    main(sys.argv[1:])
