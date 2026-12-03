"""Patient data API: profile, records, medications, catalog, notifications, activity।
প্রতিটা query-তে user_id দিয়ে filter করা হয়, তাই কেউ অন্যের data দেখতে পারে না।"""
import io
import re
import os
import uuid
from datetime import date

from flask import Blueprint, current_app, g, jsonify, request, send_file, send_from_directory

from . import ai, dates, interactions, knowledge, normalize, pricing
from .auth import error, login_required, phone_problem
from .ai import live_api
from .ai import llamaparse, ocria, text_match, vision_reader
from .models import (Activity, Generic, KnownInteraction, Medication, Notification, Product, Record, SearchLog,
                     User, db, log)

bp = Blueprint("data", __name__, url_prefix="/api")

ALLOWED_EXT = {"pdf", "jpg", "jpeg", "png"}
# ফাইলের প্রথম কয়েকটা byte (magic number): নাম .pdf হলেও ভেতরে আসলে PDF কিনা
MAGIC = {"pdf": [b"%PDF-"], "png": [b"\x89PNG\r\n\x1a\n"], "jpg": [b"\xff\xd8\xff"], "jpeg": [b"\xff\xd8\xff"]}
CATEGORIES = ("Report", "Prescription")
GENDERS = ("", "Female", "Male", "Other")
BLOOD = ("", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")


def text(v, limit):
    """যেকোনো input → trimmed string; বেশি লম্বা হলে None (তখন 400 দেওয়া হয়)।"""
    s = "" if v is None else str(v).strip()
    return s if len(s) <= limit else None


def valid_date(s, allow_future=False):
    """'' বা YYYY-MM-DD; ভবিষ্যতের তারিখ (যেখানে অর্থহীন) বাদ।"""
    if not s:
        return True
    try:
        d = date.fromisoformat(s)
    except ValueError:
        return False
    return allow_future or d <= dates.latest_today()   # the patient's local today, whatever their time zone


def number(v, lo, hi):
    """'' / None → None; সংখ্যা সীমার মধ্যে না হলে ValueError।"""
    if v in ("", None):
        return None
    x = float(v)
    if not lo <= x <= hi:
        raise ValueError
    return x


def owned(model, item_id):
    """শুধু নিজের record পাওয়া যাবে; অন্যেরটা চাইলে 404।"""
    return model.query.filter_by(id=item_id, user_id=g.user.id).first_or_404()


# ---------- Profile ----------
@bp.get("/user")
@login_required
def get_user():
    return jsonify(g.user.to_dict())


@bp.put("/user")
@login_required
def update_user():
    d = request.get_json(silent=True) or {}
    u = g.user
    limits = {"name": ("name", 120), "phone": ("phone", 20), "dob": ("dob", 10), "gender": ("gender", 10),
              "blood": ("blood", 4), "ecName": ("ec_name", 120), "ecPhone": ("ec_phone", 20)}
    for key, (attr, limit) in limits.items():
        if key in d:
            v = text(d[key], limit)
            if v is None:
                return error(f"{key} is too long")
            setattr(u, attr, v)
    if not u.name:
        return error("Name is required")
    if (u.gender or "") not in GENDERS or (u.blood or "") not in BLOOD:
        return error("Invalid gender or blood group")
    if not valid_date(u.dob or ""):
        return error("Date of birth must be a valid past date (YYYY-MM-DD)")
    if msg := phone_problem(u.phone) or phone_problem(u.ec_phone):
        return error(msg)
    try:
        if "height" in d:
            u.height = number(d["height"], 30, 250)
        if "weight" in d:
            u.weight = number(d["weight"], 1, 400)
    except (TypeError, ValueError):
        return error("Height must be 30-250 cm and weight 1-400 kg")
    if "medicalHistory" in d:
        v = text(d["medicalHistory"], 4000)
        if v is None:
            return error("Medical history must be at most 4000 characters")
        u.medical_history = v
    if "chronicConditions" in d:
        d["chronic_conditions"] = d["chronicConditions"]
    for key in ("allergies", "conditions", "chronic_conditions"):
        if key in d:
            if not isinstance(d[key], list) or len(d[key]) > 50:
                return error(f"{key} must be a list of at most 50 items")
            items = [text(x, 100) for x in d[key]]
            if None in items:
                return error(f"Each item in {key} must be at most 100 characters")
            setattr(u, key, [x for x in items if x])
    log(u.id, "Updated medical profile")
    db.session.commit()
    return jsonify(u.to_dict())


PHOTO_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}


@bp.post("/user/photo")
@login_required
def upload_photo():
    f = request.files.get("photo")
    ext = f.filename.rsplit(".", 1)[-1].lower() if f and "." in (f.filename or "") else ""
    if ext not in PHOTO_TYPES:
        return error("Use a JPG or PNG photo")
    data = f.stream.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        return error("Photo must be at most 2 MB")
    if not any(data.startswith(m) for m in MAGIC[ext]):
        return error("The file content does not match its type")
    g.user.photo, g.user.photo_type = data, PHOTO_TYPES[ext]
    db.session.commit()
    return jsonify(g.user.to_dict())


@bp.get("/user/photo")
@login_required
def get_photo():
    u = User.query.options(db.undefer(User.photo)).filter_by(id=g.user.id).first()
    if not u.photo:
        return error("No photo", 404)
    resp = send_file(io.BytesIO(u.photo), mimetype=u.photo_type or "image/jpeg")
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


@bp.delete("/user/photo")
@login_required
def delete_photo():
    g.user.photo, g.user.photo_type = None, None
    db.session.commit()
    return jsonify(g.user.to_dict())


@bp.delete("/user")
@login_required
def delete_account():
    """Permanently delete the account and every record that belongs to it. Needs the current password."""
    from flask import session
    if not g.user.check_password((request.get_json(silent=True) or {}).get("password") or ""):
        return error("Password is incorrect")
    uid = g.user.id
    from .models import Prescription, PrescriptionItem
    rx_ids = [r.id for r in Prescription.query.filter_by(user_id=uid)]
    if rx_ids:
        PrescriptionItem.query.filter(PrescriptionItem.prescription_id.in_(rx_ids)).delete(synchronize_session=False)
    for r in Record.query.filter_by(user_id=uid):
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], r.stored_name or "")
        if r.stored_name and os.path.exists(path):
            os.remove(path)
    for model in owned_models():
        model.query.filter_by(user_id=uid).delete()
    db.session.delete(g.user)
    db.session.commit()
    session.clear()
    return jsonify(ok=True)


def owned_models():
    """Every table with a user_id column, children first (so foreign keys never block the delete)."""
    tables = [t for t in reversed(db.metadata.sorted_tables) if "user_id" in t.c and t.name != "user"]
    by_table = {m.__table__: m for m in (mp.class_ for mp in db.Model.registry.mappers)}
    return [by_table[t] for t in tables if t in by_table]


# ---------- Medical records (file upload) ----------
@bp.get("/records")
@login_required
def list_records():
    return jsonify([r.to_dict() for r in Record.query.filter_by(user_id=g.user.id).order_by(Record.record_date.desc())])


@bp.post("/records")
@login_required
def upload_record():
    f = request.files.get("file")
    title = text(request.form.get("title"), 200)
    cat = request.form.get("cat") or "Report"
    rdate = (request.form.get("date") or "").strip()
    if not f or not f.filename or not title:
        return error("Title (max 200 characters) and file are required")
    if cat not in CATEGORIES:
        return error("Category must be Report or Prescription")
    if not valid_date(rdate, allow_future=True):   # a date never blocks an upload: an unreadable one is left out
        rdate = ""
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED_EXT:
        return error("Only PDF, JPG or PNG files are allowed")
    head = f.stream.read(16)
    f.stream.seek(0)
    if not any(head.startswith(m) for m in MAGIC[ext]):
        return error("The file content does not match its type (PDF, JPG or PNG)")
    data = f.stream.read()
    stored = f"{uuid.uuid4().hex}.{ext}"
    try:  # disk copy is best-effort; the DB copy below is what survives on serverless hosts
        os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
        with open(os.path.join(current_app.config["UPLOAD_FOLDER"], stored), "wb") as out:
            out.write(data)
    except OSError:
        pass
    r = Record(user_id=g.user.id, title=title, category=cat, file_data=data,
               record_date=rdate or None, original_name=f.filename[:255], stored_name=stored)
    if cat == "Prescription" and not (request.form.get("mode") or "").startswith("Store"):
        r.extracted = _read_prescription(data, ext)   # "Store only (manual)" skips automatic reading
    db.session.add(r)
    log(g.user.id, f"Uploaded {title}")
    db.session.commit()
    return jsonify(r.to_dict()), 201


@bp.get("/records/readers")
@login_required
def prescription_readers():
    """Which prescription readers this server has, so the upload page can say where a photo goes."""
    hand = "gemini" if vision_reader.enabled() else "ocria-1" if llamaparse.configured() else None
    return jsonify(printed=ocria.available(), handwriting=hand)


NOTHING_FOUND = ("No medicine lines were recognised in this file. Use a clearer, well-lit photo, or type the "
                 "medicines in.")


def _score(meds):
    """Which reading found more: medicines first, then medicines with a schedule as written."""
    return (len(meds), sum(1 for m in meds if m.get("frequency")))


def _read_prescription(data, ext):
    """Prescription readers, in order:
      1. OCRia-nano-1 on this server (ai/ocria.py): free, fast, good on printed text. A complete reading (every
         medicine line found, every schedule readable) is used as it is and nothing leaves the server.
      2. If nano found nothing or only part of it (typical of handwriting) and PRESCRIPTION_VISION=gemini with
         GEMINI_API_KEY: Gemini vision reads the photo itself (ai/vision_reader.py). Its medicine names are checked
         against the catalogue (text_match.ground); corrected or unknown names are marked uncertain.
      3. Otherwise, or if Gemini fails, and LLAMA_CLOUD_API_KEY is set: OCRia-1
         through LlamaParse (ai/llamaparse.py). The reading that found more is used; OCRia-1's medicines, and a
         partial nano reading, are always marked uncertain.
    The text is matched to the catalogue (text_match) and each medicine to a product. If nothing is found, the review
    screen asks the patient to type the medicines.
    Status: ok / unavailable (no reader installed) / error (unreadable or no medicines)."""
    base = {"doctor": None, "date": None, "diagnosis": None, "imported": False}
    notes, nano = [], []
    if ocria.available():
        txt, err = ocria.read_text(data)
        nano = text_match.find_medicines(txt, _brand_index()) if txt else []
        if text_match.reading_is_complete(txt, nano):
            return _found(base, nano, ocria.ENGINE)
        if not nano:
            notes.append(err or "The printed-text reader found no medicines.")
    if vision_reader.enabled():
        res, info = vision_reader.read(data, ext)
        if res is not None and not res["is_prescription"] and not nano:
            return {**base, "status": "error", "medicines": [], "engine": vision_reader.ENGINE,
                    "message": "This file does not look like a prescription. Upload a photo of the prescription, "
                               "or type the medicines in."}
        if res and res["medicines"]:
            seen = text_match.ground(res["medicines"], _brand_index(), _has_strength)
            if _score(seen) >= _score(nano):
                out = _found(base, seen, vision_reader.ENGINE)
                out.update(doctor=res["doctor"], date=res["date"], diagnosis=res["diagnosis"], model=info)
                return out
        elif res is None:
            notes.append(info)
    if llamaparse.configured():
        txt, err = llamaparse.read_text(data, ext)
        hand = text_match.find_medicines(txt, _brand_index()) if txt else []
        best, engine = (hand, llamaparse.ENGINE) if hand and _score(hand) >= _score(nano) else (nano, ocria.ENGINE)
        if best:
            for m in best:
                m["uncertain"] = True                # handwriting or a partial reading: check every line
            return {**_found(base, best, engine), "ocr_text": (txt or "")[:4000]}   # what was read, to check against
        return {**base, "status": "error", "medicines": [], "engine": llamaparse.ENGINE,
                "message": err or NOTHING_FOUND, "ocr_text": (txt or "")[:4000]}
    if nano:                                         # partial reading, no handwriting reader: still useful
        return _found(base, nano, ocria.ENGINE)
    if vision_reader.enabled():                      # the handwriting reader ran but found nothing usable
        why = next((n for n in notes if "Gemini" in n), None)
        return {**base, "status": "error", "medicines": [], "engine": vision_reader.ENGINE,
                "message": (why + " " if why else "") + NOTHING_FOUND}
    if not ocria.available():
        return {**base, "status": "unavailable", "medicines": [], "engine": ocria.ENGINE,
                "message": "The prescription reader (OCRia-nano-1) is not installed on this server."}
    msg = notes[0] if notes and "found no medicines" not in notes[0] else NOTHING_FOUND
    return {**base, "status": "error", "medicines": [], "engine": ocria.ENGINE,
            "message": msg + " Handwriting needs the handwriting reader (OCRia-1), which is not turned on here."}


def _found(base, meds, engine):
    for m in meds:
        m["match"] = _catalog_match(m.get("name"), m.get("strength"), m.get("form"))
        if m.get("suggestion"):                      # "Did you mean ...?": the product it would link to
            m["suggestion_match"] = _catalog_match(m["suggestion"], m.get("strength"), m.get("form"))
    return {**base, "status": "ok", "message": "", "medicines": meds, "engine": engine}


def _has_strength(brand, strength):
    """True when the catalogue sells this brand in this strength ("20 mg" matches "20 mg" and "20mg")."""
    want = _norm_strength(strength)
    return bool(want) and any(_norm_strength(p.strength).startswith(want) for p in
                              Product.active().filter(db.func.lower(Product.brand) == brand.lower()).limit(30))


def _norm_strength(v):
    return re.sub(r"\s+", "", (v or "").lower())


ORAL_SOLID = ("tablet", "capsule")


FORM_WORDS = {"ed": "ophthalmic", "eye": "ophthalmic", "eo": "ophthalmic", "tab": "tablet", "cap": "capsule", "syp": "syrup", "syr": "syrup", "susp": "suspension",
              "inj": "injection", "drop": "drop", "oint": "ointment", "cream": "cream", "gel": "gel", "inh": "inhaler",
              "supp": "suppository", "sach": "sachet", "pow": "powder", "sol": "solution", "spray": "spray"}


def _form_word(form):
    """'Tab.' / 'Syp' / 'Capsule' -> the word the catalogue's dosage forms contain ('tablet', 'syrup', 'capsule')."""
    f = re.sub(r"[^a-z]", "", (form or "").lower())
    return next((v for k, v in FORM_WORDS.items() if f.startswith(k)), None) if f else None


def _catalog_match(name, strength=None, form=None):
    """Brand name -> catalogue product. A brand often has several products (e.g. capsule and injection), so prefer
    the written strength, then oral tablets/capsules. If the products left still differ in form or strength, the
    match is marked ambiguous and the review screen asks the patient to check it."""
    n = (name or "").strip()
    if len(n) < 2:
        return None
    cands = Product.active().filter(db.func.lower(Product.brand) == n.lower()).all()
    if not cands:
        p = Product.active().filter(Product.brand.ilike(n + "%")).order_by(db.func.length(Product.brand)).first()
        cands = [p] if p else []
    if not cands:
        return None
    want = _norm_strength(strength)
    fw = _form_word(form)

    def score(p):
        st = _norm_strength(p.strength)
        pf = (p.form or "").lower()
        return ((2 if want and (st == want or st.startswith(want)) else 0)
                + (2 if fw and fw in pf else 0)          # the form written on the prescription (Tab., Syp. ...)
                + (1 if not fw and any(f in pf for f in ORAL_SOLID) else 0))
    best = max(score(p) for p in cands)
    top = [p for p in cands if score(p) == best]
    p = top[0]
    ambiguous = len({(x.form, x.strength) for x in top}) > 1 or (want and best < 2 and len(cands) > 1)
    return {"id": p.id, "brand": p.brand, "generic": p.generic, "strength": p.strength, "form": p.form,
            "ambiguous": bool(ambiguous)}


_BRANDS = {"sig": None, "index": {}}


def _brand_index():
    """{lowercase brand: brand} for text matching; rebuilt whenever the catalogue changes (import, demo, admin)."""
    sig = (Product.query.count(), db.session.query(db.func.max(Product.id)).scalar(),
           Product.query.filter(Product.superseded_by.isnot(None)).count())
    if _BRANDS["sig"] != sig:
        index = {}
        for (b,) in db.session.query(Product.brand).filter(Product.superseded_by.is_(None)).distinct():
            if b and len(b) >= 4:
                index.setdefault(b.strip().lower(), b.strip())
        _BRANDS.update(sig=sig, index=index)
    return _BRANDS["index"]


def _generic_match(name):
    n = (name or "").strip().casefold()
    if len(n) < 4:
        return None
    g = (Generic.query.filter_by(name_key=n).first()
         or Generic.query.filter(Generic.name_key.like(n + "%")).order_by(db.func.length(Generic.name_key)).first())
    return {"id": None, "brand": None, "generic": g.name, "strength": None} if g else None


@bp.post("/records/typed")
@login_required
def typed_prescription():
    """Manual entry: the user types the medicines (one per line); no file needed. Creates a prescription record
    that goes through the same review + safety check as an uploaded one."""
    d = request.get_json(silent=True) or {}
    txt = d.get("text")
    if not isinstance(txt, str) or len(txt) > 5000:
        return error("Type the medicine names, one per line")
    title = text(d.get("title"), 200) or "Typed prescription"
    rdate = (d.get("date") or "").strip()
    if not valid_date(rdate, allow_future=True) or not rdate:   # a date never blocks a typed prescription
        rdate = date.today().isoformat()
    meds = text_match.parse_manual(txt, _brand_index())
    if not meds:
        return error("Type at least one medicine name")
    for m in meds:
        m["match"] = _catalog_match(m["name"], m.get("strength")) or _generic_match(m["name"])
    r = Record(user_id=g.user.id, title=title, category="Prescription", record_date=rdate,
               extracted={"status": "ok", "message": "", "doctor": None, "date": None, "diagnosis": None,
                          "medicines": meds, "imported": False, "engine": "manual"})
    db.session.add(r)
    log(g.user.id, f"Typed prescription: {title}")
    db.session.commit()
    return jsonify(r.to_dict()), 201


@bp.post("/records/<int:rid>/read-text")
@login_required
def read_record_text(rid):
    """The patient types the medicines of an uploaded prescription that could not be read (one per line). Every
    typed name is kept and matched to the catalogue; nothing is corrected or guessed."""
    r = owned(Record, rid)
    if r.category != "Prescription":
        return error("Only prescriptions can be read automatically")
    txt = (request.get_json(silent=True) or {}).get("text")
    if not isinstance(txt, str) or not txt.strip() or len(txt) > 30000:
        return error("No readable text was sent")
    meds = text_match.parse_manual(txt, _brand_index())
    if not meds:
        return error("Type at least one medicine name")
    for m in meds:
        m["match"] = _catalog_match(m["name"], m.get("strength")) or _generic_match(m["name"])
    r.extracted = {"status": "ok", "message": "", "doctor": None, "date": None, "diagnosis": None,
                   "medicines": meds, "imported": False, "engine": "manual"}
    db.session.commit()
    return jsonify(r.to_dict())


@bp.post("/records/<int:rid>/extract")
@login_required
def extract_record(rid):
    """Read (or re-read) a stored prescription."""
    r = owned(Record, rid)
    if r.category != "Prescription":
        return error("Only prescriptions can be read automatically")
    data = r.file_data
    if not data and r.stored_name:
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], r.stored_name)
        if os.path.exists(path):
            with open(path, "rb") as fh:
                data = fh.read()
    if not data:
        return error("The stored file is no longer available. Please upload it again.", 404)
    r.extracted = _read_prescription(data, (r.stored_name or "x.jpg").rsplit(".", 1)[-1])
    db.session.commit()
    return jsonify(r.to_dict())


@bp.post("/records/<int:rid>/import-meds")
@login_required
def import_record_meds(rid):
    """Add the medicines the user confirmed from a prescription to their medication list (with safety screening)."""
    r = owned(Record, rid)
    items = (request.get_json(silent=True) or {}).get("items")
    if not isinstance(items, list) or not items or len(items) > 30:
        return error("Select 1-30 medicines to add")
    existing = {(m.name or "").lower() for m in Medication.query.filter_by(user_id=g.user.id, status="Current")}
    added, skipped, warnings = [], [], []
    for d in items:
        if not isinstance(d, dict):
            return error("Invalid medicine entry")
        m = Medication(user_id=g.user.id)
        payload = {"name": d.get("name"), "ingredient": d.get("ingredient"), "strength": d.get("strength"),
                   "dose": d.get("dose"), "freq": d.get("freq"), "start": r.record_date or "", "status": "Current"}
        payload = {k: (v if v is not None else "") for k, v in payload.items()}
        if (payload["name"] or "").strip().lower() in existing:
            skipped.append(payload["name"])
            continue
        if msg := _apply_med(m, payload):
            db.session.rollback()
            return error(f"{payload['name'] or 'Medicine'}: {msg}")
        db.session.add(m)
        db.session.flush()
        log(g.user.id, f"Added medication from prescription: {m.name}")
        warnings += _screen(m)
        existing.add(m.name.lower())
        added.append(m)
    if added and r.extracted:
        r.extracted = {**r.extracted, "imported": True}
    db.session.commit()
    return jsonify(added=[m.to_dict() for m in added], skipped=skipped, warnings=warnings)


@bp.get("/records/<int:rid>/file")
@login_required
def download_record(rid):
    r = owned(Record, rid)
    inline = request.args.get("inline") == "1"      # shown on the review screen; still only for the owner
    if r.file_data:
        ext = (r.stored_name or "x.bin").rsplit(".", 1)[-1].lower()
        mime = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}.get(ext)
        resp = send_file(io.BytesIO(r.file_data), as_attachment=not inline, mimetype=mime,
                         download_name=r.original_name or "record")
    elif not r.stored_name:
        return error("This record has no file (it was typed in manually)", 404)
    else:
        resp = send_from_directory(current_app.config["UPLOAD_FOLDER"], r.stored_name,
                                   as_attachment=not inline, download_name=r.original_name)
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@bp.delete("/records/<int:rid>")
@login_required
def delete_record(rid):
    r = owned(Record, rid)
    from .models import Prescription
    Prescription.query.filter_by(record_id=r.id, user_id=g.user.id).update({"record_id": None})
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], r.stored_name or "")
    if r.stored_name and os.path.exists(path):
        os.remove(path)
    db.session.delete(r)
    log(g.user.id, f"Deleted record: {r.title}")
    db.session.commit()
    return jsonify(ok=True)


# ---------- Medications ----------
MED_LIMITS = {"name": 120, "ingredient": 120, "strength": 40, "dose": 60, "freq": 60, "start": 10, "end": 10,
              "status": 10}


def _apply_med(m, d):
    for f in Medication.FIELDS:
        if f in d:
            v = text(d[f], MED_LIMITS[f])
            if v is None:
                return f"{f} must be at most {MED_LIMITS[f]} characters"
            setattr(m, f, v)
    m.status = m.status or "Current"
    if not m.name:
        return "Medicine name is required"
    if m.status not in ("Current", "Previous"):
        return "Status must be Current or Previous"
    if not valid_date(m.start or "", allow_future=True) or not valid_date(m.end or "", allow_future=True):
        return "Dates must be in YYYY-MM-DD format"
    if m.end and m.start and m.end < m.start:
        return "End date cannot be before start date"


def _screen(m):
    """Current ওষুধ হলে বাকি current ওষুধ আর allergy/condition-এর সাথে check (ঝুঁকি পেলে notification)।"""
    if m.status != "Current":
        return []
    others = Medication.query.filter(Medication.user_id == g.user.id, Medication.status == "Current",
                                     Medication.id != m.id).all() if m.id else \
        Medication.query.filter_by(user_id=g.user.id, status="Current").all()
    return interactions.screen_medication(g.user, m, [o for o in others if o is not m])


@bp.get("/meds")
@login_required
def list_meds():
    return jsonify([m.to_dict() for m in Medication.query.filter_by(user_id=g.user.id)])


@bp.post("/meds")
@login_required
def add_med():
    m = Medication(user_id=g.user.id)
    if msg := _apply_med(m, request.get_json(silent=True) or {}):
        return error(msg)
    db.session.add(m)
    log(g.user.id, f"Added medication: {m.name}")
    warnings = _screen(m)
    db.session.commit()
    return jsonify({**m.to_dict(), "warnings": warnings}), 201


@bp.put("/meds/<int:mid>")
@login_required
def update_med(mid):
    m = owned(Medication, mid)
    if msg := _apply_med(m, request.get_json(silent=True) or {}):
        db.session.rollback()
        return error(msg)
    log(g.user.id, f"Updated medication: {m.name}")
    warnings = _screen(m)
    db.session.commit()
    return jsonify({**m.to_dict(), "warnings": warnings})


@bp.delete("/meds/<int:mid>")
@login_required
def delete_med(mid):
    m = owned(Medication, mid)
    from .models import DoseLog
    DoseLog.query.filter_by(medication_id=m.id).delete()
    db.session.delete(m)
    log(g.user.id, f"Removed medication: {m.name}")
    db.session.commit()
    return jsonify(ok=True)


# ---------- Catalog (server-side search; ২১ হাজার ওষুধ একবারে পাঠানো হয় না) ----------
@bp.get("/catalog")
@login_required
def catalog():
    q = (request.args.get("q") or "").strip()[:100]
    form = (request.args.get("form") or "").strip()
    maker = (request.args.get("maker") or "").strip()[:120]
    limit = request.args.get("limit", "30")
    limit = max(1, min(int(limit), 100)) if limit.isdigit() else 30
    query = Product.active()
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(Product.brand.ilike(like), Product.generic.ilike(like), Product.maker.ilike(like)))
        # নাম দিয়ে শুরু হলে আগে দেখাও
        query = query.order_by(db.case((Product.brand.ilike(f"{q}%"), 0), (Product.generic.ilike(f"{q}%"), 1),
                                       else_=2), Product.brand)
        if len(q) >= 3:
            db.session.add(SearchLog(term=q.lower()[:100]))
            db.session.commit()
    else:
        query = query.order_by(Product.brand)
    if form:
        query = query.filter(Product.form == form)
    if maker:  # maker_exact=1 when the name was picked from the /catalog/makers list
        query = query.filter(Product.maker == maker if request.args.get("maker_exact") == "1"
                             else Product.maker.ilike(f"%{maker}%"))
    if ingredient := (request.args.get("ingredient") or "").strip()[:100]:
        query = query.filter(Product.generic.ilike(f"%{ingredient}%"))
    return jsonify([_with_unit(p) for p in query.limit(limit)])


def _with_unit(p):
    unit_price, unit = pricing.normalized_price(p.package)
    return {**p.to_dict(), "unit_price": unit_price, "unit": unit}


@bp.get("/catalog/forms")
@login_required
def catalog_forms():
    rows = db.session.query(Product.form, db.func.count()).filter(Product.superseded_by.is_(None)) \
        .group_by(Product.form).order_by(db.func.count().desc())
    return jsonify([f for f, _ in rows if f])


@bp.get("/catalog/makers")
@login_required
def catalog_makers():
    """Manufacturers of the products shown (not superseded), alphabetical, with how many products each has."""
    rows = (db.session.query(Product.maker, db.func.count())
            .filter(Product.superseded_by.is_(None), Product.maker.isnot(None), Product.maker != "")
            .group_by(Product.maker).order_by(db.func.lower(Product.maker)))
    return jsonify([{"name": m, "products": n} for m, n in rows])


@bp.get("/catalog/<int:pid>")
@login_required
def catalog_item(pid):
    """One product with the full monograph of each of its generics. ?live=0 skips the slow live lookup."""
    p = db.get_or_404(Product, pid)
    gens = [Generic.query.filter_by(name_key=x.strip().casefold()).first() for x in p.generic.split("+")]
    out = {**_with_unit(p), "generics": [x.to_dict() for x in gens if x and _has_monograph(x)],
           "missing_generics": [x.strip() for x, gm in zip(p.generic.split("+"), gens) if not gm or not _has_monograph(gm)],
           **knowledge.product_extras(p)}
    if not out["generics"] and (label := knowledge.label_as_monograph(p)):
        # this product's own label text (as published), shown in place of a generic monograph
        out["generics"], out["missing_generics"] = [label], []
    if request.args.get("live") != "0":
        out["live_info"] = live_api.get_live_drug_monograph(p.generic.split("+")[0].strip())
    return jsonify(out)


def _has_monograph(gm):
    """Name-only generic rows (created by catalogue imports) have no clinical text: treat them as no monograph."""
    return any(getattr(gm, f) for f in ("indication_text", "indication", "side_effects", "precautions",
                                         "contraindication_text", "interaction_text", "pharmacology", "drug_class"))


@bp.get("/catalog/<int:pid>/live")
@login_required
def catalog_live(pid):
    p = db.get_or_404(Product, pid)
    first_generic = p.generic.split("+")[0].strip()
    return jsonify(live_api.get_live_drug_monograph(first_generic))


# ---------- Equivalent brands (database matching; no trained model) ----------
def _norm(v):
    return re.sub(r"\s+", " ", (v or "").strip().casefold())


@bp.get("/alternatives/<int:pid>")
@login_required
def alternatives(pid):
    """Products with exactly the same generic, strength, dosage form and type, compared by price per unit.
    Plain database matching; an equivalent-brand ranking model can be plugged in later (ai.MODELS)."""
    p = db.get_or_404(Product, pid)
    cands = Product.active().filter(db.func.lower(Product.generic) == p.generic.lower(), Product.id != p.id).all()
    found = [x for x in cands if _norm(x.strength) == _norm(p.strength) and _norm(x.form) == _norm(p.form)
             and _norm(x.type) == _norm(p.type)]
    base_price, base_unit = pricing.normalized_price(p.package)
    alts = []
    for prod in found:
        unit_price, unit = pricing.normalized_price(prod.package)
        comparable = unit is not None and unit == base_unit
        diff = round(unit_price - base_price, 4) if comparable and base_price is not None else None
        alts.append({**prod.to_dict(), "unit_price": unit_price, "unit": unit, "comparable": comparable,
                     "price_diff": diff,
                     "reason": f"Same generic, strength ({p.strength}), form ({p.form}) and type"})
    alts.sort(key=lambda a: (not a["comparable"], a["unit_price"] if a["unit_price"] is not None else float("inf")))
    for rank, a in enumerate(alts, start=1):
        a["rank"] = rank
    return jsonify(selected={**p.to_dict(), "unit_price": base_price, "unit": base_unit},
                   alternatives=alts, model="Exact match on generic, strength, form and type (database rule)",
                   disclaimer="Price comparison only. Prices are compared per unit (tablet/capsule, ml, gm or dose) "
                              "only when both packages use the same unit. Consult a doctor or pharmacist before "
                              "changing any medicine.")


@bp.get("/model-info")
@login_required
def model_info():
    return jsonify(models=ai.status(), live_apis=live_api.get_live_apis_status(),
                   database={"products": Product.query.count(),
                             "demo_products": Product.query.filter_by(is_demo=True).count(),
                             "generics": Generic.query.count(),
                             "interaction_records": KnownInteraction.query.count()},
                   note="The previous datasets and trained models were removed. New ones will be integrated later.")


# ---------- Medicine information for any generic name (live OpenFDA label) ----------
@bp.get("/medicine-info")
@login_required
def medicine_info():
    """Information for a generic name: imported monograph first (if any), plus the live OpenFDA label.
    A brand name (e.g. "Napa") is resolved to its generic through the catalogue and returned in `brand`."""
    name = (request.args.get("name") or "").strip()[:120]
    if len(name) < 3:
        return error("Enter a generic or brand name (at least 3 letters)")
    brand = _brand_lookup(name)
    if brand and len(brand["generics"]) == 1:
        name = brand["generics"][0]
    gm = Generic.query.filter_by(name_key=name.casefold()).first() or Generic.query.filter(
        Generic.name_key.like(name.casefold() + " %")).order_by(db.func.length(Generic.name_key)).first()
    products = Product.active().filter(db.func.lower(Product.generic) == name.lower())
    if brand:  # the brand the patient typed comes first
        products = products.order_by(db.case((db.func.lower(Product.brand) == brand["brand"].casefold(), 0), else_=1))
    products = products.limit(20).all()
    label = live_api.get_openfda_label(name) if request.args.get("live") != "0" else None
    from . import extra_checks
    from .models import FoodInteraction
    keys = {name.casefold()} | ({gm.name_key} if gm else set())
    food = [f.to_dict() for f in FoodInteraction.query.filter(FoodInteraction.ingredient.in_(keys))]
    return jsonify(name=name, monograph=gm.to_dict() if gm else None, label=label,
                   products=[_with_unit(p) for p in products], food=food,
                   label_food=extra_checks.label_food_mentions(label), brand=brand,
                   ingredients=normalize.split_generic(name) if "+" in name else [])


def _brand_lookup(text):
    """When the text is a brand name (e.g. "Napa", "Napa 500 mg") rather than a generic, the generic(s) it contains.
    Only used if the text is not itself a known generic. Exact brand match only, nothing guessed."""
    key = text.casefold()
    if Generic.query.filter_by(name_key=key).first() or Product.active().filter(db.func.lower(Product.generic) == key).first():
        return None
    bare = re.sub(r"\s+\d.*$", "", text).strip() or text  # "Napa 500 mg" -> "Napa"
    rows = Product.active().filter(db.func.lower(Product.brand) == bare.casefold()).limit(200).all()
    if not rows:
        return None
    generics = sorted({p.generic for p in rows if p.generic}, key=str.casefold)
    return {"query": text, "brand": rows[0].brand, "generics": generics,
            "products": [{"id": p.id, "generic": p.generic, "strength": p.strength, "form": p.form, "maker": p.maker}
                         for p in rows[:20]]}


@bp.put("/notifications/<int:nid>/read")
@login_required
def read_one(nid):
    n = owned(Notification, nid)
    n.read = True
    db.session.commit()
    return jsonify(n.to_dict())


@bp.delete("/notifications/<int:nid>")
@login_required
def delete_notification(nid):
    db.session.delete(owned(Notification, nid))
    db.session.commit()
    return jsonify(ok=True)


# ---------- Notifications, activity ----------
@bp.get("/notifications")
@login_required
def notifications():
    q = Notification.query.filter_by(user_id=g.user.id).order_by(Notification.id.desc())
    return jsonify([n.to_dict() for n in q])


@bp.post("/notifications/read-all")
@login_required
def read_all():
    Notification.query.filter_by(user_id=g.user.id).update({"read": True})
    db.session.commit()
    return jsonify(ok=True)


@bp.get("/activity")
@login_required
def activity():
    limit = request.args.get("limit", "10")
    limit = max(1, min(int(limit), 200)) if limit.isdigit() else 10
    q = Activity.query.filter_by(user_id=g.user.id).order_by(Activity.id.desc()).limit(limit)
    return jsonify([a.to_dict() for a in q])
