"""Confirmed prescriptions: review -> confirm, history, details, cost estimate, comparison, report.

Flow: a Record (uploaded file or typed text) holds the reader's *suggestions* in Record.extracted.
GET /api/records/<id>/draft turns them into editable items. The patient corrects them and POSTs
/api/prescriptions; only then is anything saved as their prescription (and optionally added to My medicines).
Every query is filtered by the logged-in user's id.
"""
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from flask import Blueprint, current_app, g, jsonify, request

from . import dates, interactions, rx_parse
from . import pricing
from .auth import error, login_required
from .models import Generic, Medication, Prescription, PrescriptionItem, Product, Record, db, log

bp = Blueprint("prescriptions", __name__, url_prefix="/api")

MAX_ITEMS = 30
MEALS = ("", "before", "after")
SLOT_TIMES = {"morning": "08:00", "noon": "13:00", "evening": "18:00", "night": "21:00"}


def _owned(model, item_id):
    return model.query.filter_by(id=item_id, user_id=g.user.id).first_or_404()


def _s(v, limit):
    """Trimmed string or None if too long."""
    s = "" if v is None else str(v).strip()
    return s if len(s) <= limit else None


def _valid_date(s):
    if not s:
        return True
    try:
        date.fromisoformat(s)           # any real calendar date; a future date is allowed (it never blocks saving)
        return True
    except ValueError:
        return False


# ---------- Draft (review screen) ----------
@bp.get("/records/<int:rid>")
@login_required
def get_record(rid):
    r = _owned(Record, rid)
    linked = Prescription.query.filter_by(record_id=r.id, user_id=g.user.id).first()
    return jsonify({**r.to_dict(), "has_file": bool(r.stored_name or r.original_name),
                    "prescription_id": linked.id if linked else None})


@bp.get("/records/<int:rid>/draft")
@login_required
def record_draft(rid):
    r = _owned(Record, rid)
    ex = r.extracted or {}
    items = [rx_parse.draft_item(m, i) for i, m in enumerate(ex.get("medicines") or [])]
    for it in items:
        if it["product_id"]:
            p = db.session.get(Product, it["product_id"])
            if p:
                it["form"] = p.form or ""
    return jsonify(record_id=r.id, title=r.title, rx_date=ex.get("date") or r.record_date or "",
                   doctor=ex.get("doctor") or "", patient_name=ex.get("patient") or "",
                   engine=ex.get("engine") or "", status=ex.get("status") or "", message=ex.get("message") or "",
                   items=items)


# ---------- Create / update ----------
def _apply_items(rx, raw_items):
    """Validate the confirmed items and attach them to rx. Returns an error message or None."""
    if not isinstance(raw_items, list) or not 1 <= len(raw_items) <= MAX_ITEMS:
        return f"Add between 1 and {MAX_ITEMS} medicines"
    rx.items.clear()
    db.session.flush()
    for pos, d in enumerate(raw_items):
        if not isinstance(d, dict):
            return "Invalid medicine entry"
        name = _s(d.get("name"), 120)
        if not name:
            return f"Medicine {pos + 1}: name is required (max 120 characters)"
        fields = {k: _s(d.get(k), n) for k, n in (("raw_text", 255), ("generic", 255), ("strength", 60), ("form", 80),
                                                 ("dose", 60), ("frequency", 60), ("duration_text", 60),
                                                 ("instructions", 255))}
        if None in fields.values():
            return f"{name}: one of the fields is too long"
        meal = d.get("meal") or ""
        if meal not in MEALS:
            return f"{name}: meal must be before, after or empty"
        dur = d.get("duration_days")
        if dur in ("", None):
            dur = None
        else:
            try:
                dur = int(dur)
            except (TypeError, ValueError):
                return f"{name}: duration must be a whole number of days"
            if not 1 <= dur <= 366:
                return f"{name}: duration must be 1-366 days"
        pattern = d.get("pattern")
        slots = {}
        if pattern:
            if not isinstance(pattern, dict):
                return f"{name}: invalid schedule"
            for s in PrescriptionItem.SLOTS:
                v = pattern.get(s, 0)
                try:
                    v = float(v or 0)
                except (TypeError, ValueError):
                    return f"{name}: schedule values must be numbers"
                if not 0 <= v <= 10:
                    return f"{name}: 0-10 units per time"
                slots[s] = v
        product = None
        if d.get("product_id"):
            product = db.session.get(Product, int(d["product_id"])) if str(d["product_id"]).isdigit() else None
            if not product:
                return f"{name}: selected catalogue medicine was not found"
        item = PrescriptionItem(position=pos, name=name, product_id=product.id if product else None,
                                generic=fields["generic"] or (product.generic if product else ""),
                                form=fields["form"] or (product.form if product else ""),
                                meal=meal, duration_days=dur, uncertain=bool(d.get("uncertain")),
                                **{k: v for k, v in fields.items() if k not in ("generic", "form")},
                                **{s: (slots.get(s) if slots else None) for s in PrescriptionItem.SLOTS})
        rx.items.append(item)
    return None


def _apply_header(rx, d):
    title = _s(d.get("title"), 200)
    doctor, patient, notes = _s(d.get("doctor"), 120), _s(d.get("patient_name"), 120), _s(d.get("notes"), 500)
    rx_date = (d.get("rx_date") or "").strip()
    if title is None or doctor is None or patient is None or notes is None:
        return "One of the fields is too long"
    if not _valid_date(rx_date):        # a date never blocks saving: an unreadable one is left out
        rx_date = ""
    rx.title = title or rx.title or f"Prescription {rx_date or date.today().isoformat()}"
    rx.doctor, rx.patient_name, rx.notes, rx.rx_date = doctor, patient, notes, rx_date or None
    return None


def _add_to_medicines(rx):
    """Create Medication rows for the confirmed items (skipping medicines the patient already takes)."""
    existing = {(m.name or "").lower() for m in Medication.query.filter_by(user_id=g.user.id, status="Current")}
    added, skipped, warnings = [], [], []
    start = rx.rx_date or date.today().isoformat()
    for it in rx.items:
        if it.name.lower() in existing:
            skipped.append(it.name)
            continue
        end = ""
        if it.duration_days:
            end = (date.fromisoformat(start) + timedelta(days=it.duration_days - 1)).isoformat()
        pat = it.pattern()
        slots = [{"slot": s, "time": SLOT_TIMES[s], "qty": q} for s, q in (pat or {}).items() if q]
        m = Medication(user_id=g.user.id, name=it.name, ingredient=(it.generic or "")[:120], strength=(it.strength or "")[:40],
                       dose=(it.dose or "")[:60], freq=(it.frequency or "")[:60], start=start, end=end, status="Current",
                       prescription_item_id=it.id, slots=slots or None)
        db.session.add(m)
        db.session.flush()
        others = Medication.query.filter(Medication.user_id == g.user.id, Medication.status == "Current",
                                         Medication.id != m.id).all()
        warnings += interactions.screen_medication(g.user, m, others)
        existing.add(it.name.lower())
        added.append(m.to_dict())
    return added, skipped, warnings


@bp.post("/prescriptions")
@login_required
def create_prescription():
    d = request.get_json(silent=True) or {}
    rx = Prescription(user_id=g.user.id, title="")
    record = None
    if d.get("record_id"):
        record = _owned(Record, int(d["record_id"]))
        if Prescription.query.filter_by(record_id=record.id).first():
            return error("This prescription has already been confirmed", 409)
        rx.record_id = record.id
        rx.source = (record.extracted or {}).get("engine") or ""
        rx.title = record.title
    else:
        rx.source = "manual"
    if msg := _apply_header(rx, d):
        return error(msg)
    db.session.add(rx)
    if msg := _apply_items(rx, d.get("items")):
        db.session.rollback()
        return error(msg)
    db.session.flush()
    added, skipped, warnings = _add_to_medicines(rx) if d.get("add_to_medicines") else ([], [], [])
    if record and record.extracted:
        record.extracted = {**record.extracted, "imported": True}
    log(g.user.id, f"Confirmed prescription: {rx.title} ({len(rx.items)} medicines)")
    db.session.commit()
    return jsonify(prescription=rx.to_dict(), added=added, skipped=skipped, warnings=warnings), 201


@bp.put("/prescriptions/<int:pid>")
@login_required
def update_prescription(pid):
    rx = _owned(Prescription, pid)
    d = request.get_json(silent=True) or {}
    if msg := _apply_header(rx, d):
        return error(msg)
    if "items" in d:
        # medicines already added from this prescription keep their data but lose the link to the old rows
        old_ids = [i.id for i in rx.items]
        if old_ids:
            Medication.query.filter(Medication.prescription_item_id.in_(old_ids)).update(
                {"prescription_item_id": None}, synchronize_session=False)
        if msg := _apply_items(rx, d["items"]):
            db.session.rollback()
            return error(msg)
    log(g.user.id, f"Corrected prescription: {rx.title}")
    db.session.commit()
    return jsonify(rx.to_dict())


@bp.delete("/prescriptions/<int:pid>")
@login_required
def delete_prescription(pid):
    """Deletes the confirmed prescription. ?file=1 also deletes the uploaded file. Medicines stay in My medicines."""
    import os
    rx = _owned(Prescription, pid)
    ids = [i.id for i in rx.items]
    if ids:
        Medication.query.filter(Medication.prescription_item_id.in_(ids)).update(
            {"prescription_item_id": None}, synchronize_session=False)
    record = db.session.get(Record, rx.record_id) if rx.record_id else None
    title = rx.title
    db.session.delete(rx)
    if record and request.args.get("file") == "1" and record.user_id == g.user.id:
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], record.stored_name or "")
        if record.stored_name and os.path.exists(path):
            os.remove(path)
        db.session.delete(record)
    log(g.user.id, f"Deleted prescription: {title}")
    db.session.commit()
    return jsonify(ok=True)


# ---------- Read ----------
@bp.get("/prescriptions")
@login_required
def list_prescriptions():
    rxs = Prescription.query.filter_by(user_id=g.user.id).order_by(
        Prescription.rx_date.desc(), Prescription.created.desc()).all()
    linked = {r.record_id for r in rxs if r.record_id}
    pending = [r for r in Record.query.filter_by(user_id=g.user.id, category="Prescription").order_by(Record.id.desc())
               if r.id not in linked]
    out = []
    for rx in rxs:
        d = rx.to_dict(items=False)
        d["medicines"] = [i.name for i in rx.items]
        d["uncertain"] = sum(1 for i in rx.items if i.uncertain)
        d["has_file"] = bool(rx.record_id)
        out.append(d)
    return jsonify(prescriptions=out, pending=[{
        "record_id": r.id, "title": r.title, "date": r.record_date or "", "file": r.original_name or "",
        "status": (r.extracted or {}).get("status") or "not_read",
        "found": len((r.extracted or {}).get("medicines") or [])} for r in pending])


def _cost(item):
    """Estimated course cost. Only when every input is known: catalogue match priced per unit, explicit
    schedule and a duration. Otherwise returns the reason it can't be estimated."""
    if not item.product_id:
        return {"estimate": None, "reason": "Not matched to a catalogue medicine"}
    p = db.session.get(Product, item.product_id)
    unit_price, unit = pricing.normalized_price(p.package) if p else (None, None)
    base = {"product": p.to_dict() if p else None, "unit_price": unit_price, "unit": unit}
    if unit_price is None or unit != "unit":
        return {**base, "estimate": None, "reason": "Only tablets/capsules priced per unit can be estimated"}
    pat = item.pattern()
    if not pat:
        return {**base, "estimate": None, "reason": "Daily schedule not specified"}
    per_day = sum(pat.values())
    if not item.duration_days:
        return {**base, "estimate": None, "per_day": per_day, "reason": "Duration not specified in prescription"}
    qty = per_day * item.duration_days
    return {**base, "per_day": per_day, "quantity": qty, "estimate": round(qty * unit_price, 2), "reason": None}


def _detail(rx):
    d = rx.to_dict()
    start = rx.rx_date
    for item, out in zip(rx.items, d["items"]):
        out["cost"] = _cost(item)
        out["start"] = start or ""
        out["end"] = ((date.fromisoformat(start) + timedelta(days=item.duration_days - 1)).isoformat()
                      if start and item.duration_days else "")
    priced = [i["cost"]["estimate"] for i in d["items"] if i["cost"].get("estimate") is not None]
    d["cost_total"] = round(sum(priced), 2) if priced else None
    d["cost_priced"] = len(priced)
    if rx.record_id:
        r = db.session.get(Record, rx.record_id)
        d["record"] = {"id": r.id, "file": r.original_name or "", "has_file": bool(r.stored_name)} if r else None
    return d


@bp.get("/prescriptions/<int:pid>")
@login_required
def get_prescription(pid):
    return jsonify(_detail(_owned(Prescription, pid)))


@bp.get("/prescriptions/<int:pid>/report")
@login_required
def prescription_report(pid):
    """Everything the printable report needs, in one response."""
    d = _report_data(_owned(Prescription, pid))
    log(g.user.id, f"Generated report: {d['title']}")
    db.session.commit()
    return jsonify(d)


@bp.get("/prescriptions/<int:pid>/report.pdf")
@login_required
def prescription_report_pdf(pid):
    """The prescription report as a downloadable PDF (made on the server, owner only, never cached)."""
    from . import pdf
    d = _report_data(_owned(Prescription, pid))
    log(g.user.id, f"Downloaded PDF report: {d['title']}")
    db.session.commit()
    return pdf.send(pdf.prescription_report(d), f"medisafe-prescription-{d['rx_date'] or d['id']}.pdf")


def _report_data(rx):
    d = _detail(rx)
    for item, out in zip(rx.items, d["items"]):
        info = []
        for name in (item.generic or "").split("+"):
            gm = Generic.query.filter_by(name_key=name.strip().casefold()).first() if name.strip() else None
            if gm:
                info.append({"name": gm.name, "drug_class": gm.drug_class or "", "indication": gm.indication or "",
                             "storage": gm.storage or ""})
        out["generics"] = info
    named = [SimpleNamespace(brand=i.name, generic=i.generic) for i in rx.items if i.generic]
    pairs = []
    for a in range(len(named)):
        for b in range(a + 1, len(named)):
            r = interactions.check_pair(named[a], named[b], live=False)
            pairs.append({k: r[k] for k in ("a", "b", "category", "verified", "predicted")})
    d["interactions"] = pairs
    d["unchecked"] = [i.name for i in rx.items if not i.generic]
    d["patient"] = {"name": g.user.name, "allergies": g.user.allergies or [], "conditions": g.user.conditions or []}
    d["generated"] = datetime.now().isoformat(timespec="minutes")
    d["matched"] = sum(1 for i in rx.items if i.product_id)
    return d


# ---------- Compare two prescriptions ----------
FIELDS_COMPARED = ("strength", "dose", "frequency", "duration_days", "meal", "instructions")


def _key(item):
    """Same medicine = same generic + form if matched, otherwise same name."""
    if item.generic:
        return ("g", item.generic.strip().lower(), (item.form or "").strip().lower())
    return ("n", item.name.strip().lower(), "")


@bp.get("/prescriptions/compare")
@login_required
def compare_prescriptions():
    try:
        a_id, b_id = int(request.args.get("a", "")), int(request.args.get("b", ""))
    except ValueError:
        return error("Choose two prescriptions to compare")
    if a_id == b_id:
        return error("Choose two different prescriptions")
    a, b = _owned(Prescription, a_id), _owned(Prescription, b_id)
    ka, kb = {_key(i): i for i in a.items}, {_key(i): i for i in b.items}
    added = [kb[k].to_dict() for k in kb if k not in ka]
    removed = [ka[k].to_dict() for k in ka if k not in kb]
    changed, unchanged = [], []
    for k in ka:
        if k not in kb:
            continue
        x, y = ka[k], kb[k]
        diffs = [{"field": f, "before": getattr(x, f), "after": getattr(y, f)}
                 for f in FIELDS_COMPARED if (getattr(x, f) or "") != (getattr(y, f) or "")]
        if x.pattern() != y.pattern() and not any(d["field"] == "frequency" for d in diffs):
            diffs.append({"field": "frequency", "before": x.frequency, "after": y.frequency})
        entry = {"before": x.to_dict(), "after": y.to_dict(), "changes": diffs}
        (changed if diffs else unchanged).append(entry)
    return jsonify(a=a.to_dict(items=False), b=b.to_dict(items=False), added=added, removed=removed,
                   changed=changed, unchanged=unchanged,
                   note="This lists differences only. Ask the prescribing clinician about any change.")


# ---------- Dashboard summary ----------
@bp.get("/dashboard")
@login_required
def dashboard():
    from .models import Notification
    from .schedule import schedule as _schedule_view
    rxs = Prescription.query.filter_by(user_id=g.user.id).order_by(Prescription.rx_date.desc(), Prescription.created.desc()).all()
    since = (date.today() - timedelta(days=30)).isoformat()
    recent_cost, priced, items = 0.0, 0, 0
    for rx in rxs:
        if (rx.rx_date or "") >= since:
            for it in rx.items:
                items += 1
                c = _cost(it)
                if c.get("estimate") is not None:
                    recent_cost += c["estimate"]
                    priced += 1
    today = _schedule_view().get_json()
    now = datetime.now().strftime("%H:%M")
    upcoming = [d for d in today["doses"] if d["status"] in (None, "snoozed")]
    nxt = next((d for d in upcoming if (d["snooze_until"] or d["time"]) >= now), upcoming[0] if upcoming else None)
    warnings = Notification.query.filter_by(user_id=g.user.id, type="Interaction", read=False).order_by(
        Notification.id.desc()).limit(5).all()
    pending = Record.query.filter_by(user_id=g.user.id, category="Prescription").count() - sum(1 for r in rxs if r.record_id)
    return jsonify(
        prescriptions=len(rxs), pending_review=max(pending, 0),
        active_medicines=Medication.query.filter_by(user_id=g.user.id, status="Current").count(),
        today=today, next_dose=nxt,
        recent=[{**r.to_dict(items=False), "medicines": [i.name for i in r.items]} for r in rxs[:3]],
        warnings=[w.to_dict() for w in warnings],
        expense={"total": round(recent_cost, 2) if priced else None, "priced": priced, "items": items, "since": since},
        profile_complete=bool(g.user.dob or g.user.allergies or g.user.conditions))
