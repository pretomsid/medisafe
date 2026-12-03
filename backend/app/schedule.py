"""Daily medicine schedule, reminder times and dose tracking.

Slots come only from the confirmed prescription pattern or from what the patient sets. A dose is "taken" or
"missed" only when the patient says so; a reminder being shown never counts as taking a medicine.
"""
import re
from datetime import date, datetime, timedelta

from flask import Blueprint, g, jsonify, request

from . import dates
from .auth import error, login_required
from .models import DoseLog, Medication, Notification, db, log

bp = Blueprint("schedule", __name__, url_prefix="/api")

SLOTS = ("morning", "noon", "evening", "night")
STATUSES = ("taken", "missed", "snoozed")
TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _day(s, default=None):
    if not s:
        return default
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _active_on(m, day):
    start, end = _day(m.start), _day(m.end)
    return (not start or start <= day) and (not end or day <= end)


def _course(m, day):
    start, end = _day(m.start), _day(m.end)
    if not (start and end) or end < start:
        return None
    total = (end - start).days + 1
    done = min(max((day - start).days + 1, 0), total)
    return {"day": done, "total": total, "pct": round(done / total * 100)}


@bp.get("/schedule")
@login_required
def schedule():
    day = _day(request.args.get("date"), date.today())
    if not day:
        return error("date must be YYYY-MM-DD")
    meds = [m for m in Medication.query.filter_by(user_id=g.user.id, status="Current") if _active_on(m, day)]
    logs = {(l.medication_id, l.slot): l for l in DoseLog.query.filter_by(user_id=g.user.id, date=day.isoformat())}
    doses, unscheduled = [], []
    for m in meds:
        slots = [s for s in (m.slots or []) if s.get("slot") in SLOTS and s.get("qty")]
        if not slots:
            unscheduled.append({**m.to_dict(), "course": _course(m, day)})
            continue
        for s in slots:
            row = logs.get((m.id, s["slot"]))
            doses.append({"medication_id": m.id, "name": m.name, "strength": m.strength or "", "dose": m.dose or "",
                          "slot": s["slot"], "time": s.get("time") or "", "qty": s["qty"],
                          "status": row.status if row else None, "snooze_until": (row.snooze_until or "") if row else "",
                          "reminders": bool(m.reminders), "course": _course(m, day)})
    doses.sort(key=lambda x: (x["time"] or "99", SLOTS.index(x["slot"])))
    if day == date.today():
        _reminder_notifications(doses)
    return jsonify(date=day.isoformat(), doses=doses, unscheduled=unscheduled,
                   summary={"total": len(doses), "taken": sum(1 for d in doses if d["status"] == "taken"),
                            "missed": sum(1 for d in doses if d["status"] == "missed"),
                            "pending": sum(1 for d in doses if d["status"] in (None, "snoozed"))})


def _reminder_notifications(doses):
    """In-app reminders: for each due dose (reminders on, time reached, not yet recorded) add one notification,
    so it shows in the bell even without browser notification permission. A reminder never marks a dose taken."""
    now = datetime.now().strftime("%H:%M")
    today = date.today().isoformat()
    added = False
    for d in doses:
        due = d["snooze_until"] if d["status"] == "snoozed" else d["time"]
        if not d["reminders"] or d["status"] in ("taken", "missed") or not due or due > now:
            continue
        title = f"Time for {d['name']} ({d['slot']}, {due})"[:200]
        if Notification.query.filter_by(user_id=g.user.id, type="Reminder", title=title, created=date.today()).first():
            continue
        db.session.add(Notification(user_id=g.user.id, type="Reminder", title=title,
                                    text=f"Take {d['qty']} {d['dose'] or 'unit(s)'} as prescribed, then mark it taken on "
                                         f"your schedule ({today})."[:255]))
        added = True
    if added:
        db.session.commit()


@bp.get("/reminders")
@login_required
def reminders():
    """Every current medicine with its reminder times and on/off state."""
    meds = Medication.query.filter_by(user_id=g.user.id, status="Current").order_by(Medication.name).all()
    return jsonify([{**m.to_dict(), "has_times": bool(m.slots)} for m in meds])


@bp.put("/meds/<int:mid>/reminders")
@login_required
def toggle_reminders(mid):
    m = Medication.query.filter_by(id=mid, user_id=g.user.id).first_or_404()
    on = bool((request.get_json(silent=True) or {}).get("on"))
    if on and not m.slots:
        return error("Set the times for this medicine first")
    m.reminders = on
    db.session.commit()
    return jsonify(m.to_dict())


@bp.put("/meds/<int:mid>/schedule")
@login_required
def set_schedule(mid):
    m = Medication.query.filter_by(id=mid, user_id=g.user.id).first_or_404()
    d = request.get_json(silent=True) or {}
    raw = d.get("slots")
    if not isinstance(raw, list) or len(raw) > 4:
        return error("slots must be a list of up to 4 times")
    slots, seen = [], set()
    for s in raw:
        if not isinstance(s, dict) or s.get("slot") not in SLOTS or s["slot"] in seen:
            return error("Each slot must be one of morning, noon, evening, night (once each)")
        if not TIME.match(str(s.get("time") or "")):
            return error("Times must be HH:MM (24-hour)")
        try:
            qty = float(s.get("qty"))
        except (TypeError, ValueError):
            return error("Quantity must be a number")
        if not 0 < qty <= 10:
            return error("Quantity must be more than 0 and at most 10")
        seen.add(s["slot"])
        slots.append({"slot": s["slot"], "time": s["time"], "qty": qty})
    m.slots = sorted(slots, key=lambda x: SLOTS.index(x["slot"])) or None
    if "reminders" in d:
        m.reminders = bool(d["reminders"])
    log(g.user.id, f"Updated schedule for {m.name}")
    db.session.commit()
    return jsonify(m.to_dict())


@bp.post("/doses")
@login_required
def record_dose():
    d = request.get_json(silent=True) or {}
    mid = d.get("medication_id")
    m = Medication.query.filter_by(id=mid, user_id=g.user.id).first() if isinstance(mid, int) else None
    if not m:
        return error("Medicine not found", 404)
    day = _day(d.get("date"), date.today())
    if not day or day > dates.latest_today():   # patient's local today (see app/dates.py)
        return error("You can only record doses for today or earlier")
    if day < date.today() - timedelta(days=30):
        return error("Doses older than 30 days can't be changed")
    slot, status = d.get("slot"), d.get("status")
    if slot not in SLOTS:
        return error("Unknown time of day")
    row = DoseLog.query.filter_by(medication_id=m.id, date=day.isoformat(), slot=slot).first()
    if status == "clear":
        if row:
            db.session.delete(row)
        db.session.commit()
        return jsonify(ok=True, status=None)
    if status not in STATUSES:
        return error("Status must be taken, missed, snoozed or clear")
    snooze = None
    if status == "snoozed":
        minutes = d.get("minutes", 10)
        if not isinstance(minutes, int) or not 5 <= minutes <= 120:
            return error("Snooze for 5-120 minutes")
        snooze = (datetime.now() + timedelta(minutes=minutes)).strftime("%H:%M")
    if not row:
        row = DoseLog(user_id=g.user.id, medication_id=m.id, date=day.isoformat(), slot=slot, status=status)
        db.session.add(row)
    row.status, row.snooze_until = status, snooze
    db.session.commit()
    return jsonify(row.to_dict())


@bp.get("/doses/history")
@login_required
def dose_history():
    days = request.args.get("days", "30")
    days = max(1, min(int(days), 90)) if days.isdigit() else 30
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    names = {m.id: m.name for m in Medication.query.filter_by(user_id=g.user.id)}
    rows = DoseLog.query.filter(DoseLog.user_id == g.user.id, DoseLog.date >= since).order_by(
        DoseLog.date.desc(), DoseLog.at.desc()).all()
    taken = sum(1 for r in rows if r.status == "taken")
    missed = sum(1 for r in rows if r.status == "missed")
    return jsonify(days=days, logs=[{**r.to_dict(), "name": names.get(r.medication_id, "Deleted medicine")} for r in rows],
                   summary={"taken": taken, "missed": missed,
                            "adherence": round(taken / (taken + missed) * 100) if taken + missed else None})
