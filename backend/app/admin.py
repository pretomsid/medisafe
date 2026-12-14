"""Admin panel API: platform statistics, users, medicine catalogue, prices, generics, interactions,
reported inaccuracies and the audit log.

Admins never get patients' health data from here: user rows show name, email, role and counts only.
Every change writes an AuditLog row.
"""
from collections import Counter
from datetime import date, datetime, timedelta

import click
from flask import Blueprint, g, jsonify, request
from flask.cli import with_appcontext

from . import pricing, seed
from .auth import admin_required, error, login_required
from .models import (Activity, AuditLog, DataReport, FoodInteraction, Generic, IngredientLimit, KnownInteraction,
                     Prescription, PrescriptionItem, Product, Record, SearchLog, SiteContent, User, db)

bp = Blueprint("admin", __name__, url_prefix="/api/admin")
public = Blueprint("data_reports", __name__, url_prefix="/api")

PER_PAGE = 25
SEVERITIES = ("high", "moderate", "low")


def audit(action, entity, entity_id=None, **detail):
    db.session.add(AuditLog(admin_id=g.user.id, action=action, entity=entity, entity_id=entity_id, detail=detail))


def page_of(query, serialize):
    page = request.args.get("page", "1")
    page = max(1, int(page)) if page.isdigit() else 1
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * PER_PAGE).limit(PER_PAGE).all()
    return jsonify(items=[serialize(r) for r in rows], page=page, per_page=PER_PAGE, total=total,
                   pages=max(1, -(-total // PER_PAGE)))


def _s(d, key, limit, required=False):
    v = d.get(key)
    v = "" if v is None else str(v).strip()
    if len(v) > limit:
        raise ValueError(f"{key} must be at most {limit} characters")
    if required and not v:
        raise ValueError(f"{key} is required")
    return v


# ---------- Statistics ----------
@bp.get("/stats")
@admin_required
def stats():
    since = datetime.now() - timedelta(days=30)
    top = (db.session.query(SearchLog.term, db.func.count(SearchLog.id)).filter(SearchLog.created >= since)
           .group_by(SearchLog.term).order_by(db.func.count(SearchLog.id).desc()).limit(10).all())
    ocr = Counter()
    for (ex,) in db.session.query(Record.extracted).filter(Record.category == "Prescription"):
        ex = ex or {}
        ocr[(ex.get("engine") or "server reader", ex.get("status") or "not read")] += 1
    ocr_rows = [{"engine": e, "status": st, "count": n} for (e, st), n in ocr.most_common()]
    day0 = date.today() - timedelta(days=13)
    start = datetime.combine(day0, datetime.min.time())
    uploads = Counter(str(d)[:10] for (d,) in db.session.query(Record.created).filter(Record.created >= start))
    signups = Counter(str(d)[:10] for (d,) in db.session.query(User.created).filter(User.created >= start))
    series = [{"date": (day0 + timedelta(days=i)).isoformat(),
               "uploads": uploads.get((day0 + timedelta(days=i)).isoformat(), 0),
               "signups": signups.get((day0 + timedelta(days=i)).isoformat(), 0)} for i in range(14)]
    checks = Activity.query.filter(db.or_(Activity.text.like("Ran interaction check%"),
                                          Activity.text.like("Ran safety report%"))).count()
    return jsonify(
        users=User.query.count(), admins=User.query.filter_by(role="admin").count(),
        prescriptions=Prescription.query.count(), uploads=Record.query.filter_by(category="Prescription").count(),
        products=Product.query.count(), generics=Generic.query.count(), interactions=KnownInteraction.query.count(),
        manufacturers=db.session.query(db.func.count(db.distinct(Product.maker))).scalar(),
        interaction_checks=checks, open_reports=DataReport.query.filter_by(status="open").count(),
        top_searches=[{"term": t, "count": c} for t, c in top], ocr=ocr_rows, series=series)


# ---------- Users ----------
def _user_row(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role or "patient", "disabled": bool(u.disabled),
            "created": u.created.isoformat() if u.created else "",
            "prescriptions": Prescription.query.filter_by(user_id=u.id).count()}


@bp.get("/users")
@admin_required
def users():
    q = User.query
    if term := (request.args.get("q") or "").strip()[:100]:
        q = q.filter(db.or_(User.name.ilike(f"%{term}%"), User.email.ilike(f"%{term}%")))
    if (role := request.args.get("role")) in ("patient", "admin"):
        q = q.filter(User.role == role) if role == "admin" else q.filter(db.or_(User.role == "patient", User.role.is_(None)))
    return page_of(q.order_by(User.id.desc()), _user_row)


@bp.put("/users/<int:uid>")
@admin_required
def update_user(uid):
    u = db.get_or_404(User, uid)
    d = request.get_json(silent=True) or {}
    if u.id == g.user.id and ("role" in d or "disabled" in d):
        return error("You can't change your own role or disable your own account")
    if "role" in d:
        if d["role"] not in ("patient", "admin"):
            return error("Role must be patient or admin")
        audit("role", "user", u.id, email=u.email, before=u.role or "patient", after=d["role"])
        u.role = d["role"]
    if "disabled" in d:
        audit("disable" if d["disabled"] else "enable", "user", u.id, email=u.email)
        u.disabled = bool(d["disabled"])
    db.session.commit()
    return jsonify(_user_row(u))


# ---------- Medicines, brands and prices ----------
PRODUCT_FIELDS = {"brand": 120, "generic": 255, "strength": 120, "form": 80, "maker": 120, "type": 20, "package": 255,
                  "price_source": 120}


def _apply_product(p, d):
    for k, n in PRODUCT_FIELDS.items():
        if k in d or p.id is None:
            setattr(p, k, _s(d, k, n, required=k in ("brand", "generic")) or (None if k in ("price_source", "package") else ""))
    if "price" in d:
        if d["price"] in (None, ""):
            p.price = None
        else:
            price = float(d["price"])
            if not 0 <= price <= 1_000_000:
                raise ValueError("Price must be between 0 and 1,000,000")
            p.price = round(price, 2)
    if not p.type:
        p.type = "allopathic"


@bp.get("/products")
@admin_required
def products():
    q = Product.query
    if term := (request.args.get("q") or "").strip()[:100]:
        q = q.filter(db.or_(Product.brand.ilike(f"%{term}%"), Product.generic.ilike(f"%{term}%")))
    if maker := (request.args.get("maker") or "").strip()[:120]:
        q = q.filter(Product.maker == maker)
    return page_of(q.order_by(Product.brand), lambda p: p.to_dict())


@bp.post("/products")
@admin_required
def create_product():
    p = Product(source="admin")
    try:
        _apply_product(p, request.get_json(silent=True) or {})
    except (ValueError, TypeError) as e:
        return error(str(e) or "Invalid value")
    p.price_updated = date.today().isoformat()
    p.price_source = p.price_source or "Entered by admin"
    db.session.add(p)
    db.session.flush()
    pricing.record_price(p)
    audit("create", "product", p.id, brand=p.brand)
    db.session.commit()
    return jsonify(p.to_dict()), 201


@bp.put("/products/<int:pid>")
@admin_required
def update_product(pid):
    p = db.get_or_404(Product, pid)
    d = request.get_json(silent=True) or {}
    before = p.to_dict()
    pricing.record_price(p)          # keeps the old price in the history if it wasn't recorded yet (older data)
    try:
        _apply_product(p, d)
    except (ValueError, TypeError) as e:
        db.session.rollback()
        return error(str(e) or "Invalid value")
    if "price" in d or "package" in d or "price_source" in d:
        p.price_updated = date.today().isoformat()
        p.price_source = p.price_source or "Entered by admin"
        pricing.record_price(p)
    changes = {k: [before[k], v] for k, v in p.to_dict().items() if before.get(k) != v}
    audit("update", "product", p.id, brand=p.brand, changes=changes)
    db.session.commit()
    return jsonify(p.to_dict())


@bp.delete("/products/<int:pid>")
@admin_required
def delete_product(pid):
    p = db.get_or_404(Product, pid)
    PrescriptionItem.query.filter_by(product_id=p.id).update({"product_id": None})
    DataReport.query.filter_by(product_id=p.id).update({"product_id": None})
    pricing.delete_history([p.id])
    audit("delete", "product", p.id, brand=p.brand, generic=p.generic)
    db.session.delete(p)
    db.session.commit()
    return jsonify(ok=True)


@bp.get("/manufacturers")
@admin_required
def manufacturers():
    q = db.session.query(Product.maker, db.func.count(Product.id), db.func.count(db.distinct(Product.generic)))
    if term := (request.args.get("q") or "").strip()[:100]:
        q = q.filter(Product.maker.ilike(f"%{term}%"))
    rows = q.group_by(Product.maker).order_by(db.func.count(Product.id).desc()).limit(200).all()
    return jsonify([{"name": m, "products": n, "generics": gcount} for m, n, gcount in rows if m])


@bp.put("/manufacturers")
@admin_required
def rename_manufacturer():
    d = request.get_json(silent=True) or {}
    try:
        old, new = _s(d, "from", 120, True), _s(d, "to", 120, True)
    except ValueError as e:
        return error(str(e))
    n = Product.query.filter_by(maker=old).update({"maker": new})
    if not n:
        return error("No products have that manufacturer", 404)
    audit("rename", "manufacturer", None, before=old, after=new, products=n)
    db.session.commit()
    return jsonify(ok=True, updated=n)


# ---------- Generics ----------
GENERIC_FIELDS = {"drug_class": 255, "therapeutic_class": 255, "indication": 255, "indication_text": 20000,
                  "pharmacology": 20000, "side_effects": 20000, "precautions": 20000, "contraindication_text": 20000,
                  "interaction_text": 20000, "pregnancy": 20000, "storage": 5000}


@bp.get("/generics")
@admin_required
def generics():
    q = Generic.query
    if term := (request.args.get("q") or "").strip()[:100]:
        q = q.filter(Generic.name.ilike(f"%{term}%"))
    return page_of(q.order_by(Generic.name), lambda x: x.to_dict())


@bp.put("/generics/<int:gid>")
@admin_required
def update_generic(gid):
    gm = db.get_or_404(Generic, gid)
    d = request.get_json(silent=True) or {}
    alias = {"contraindications": "contraindication_text", "interactions": "interaction_text"}
    changed = []
    try:
        for k, v in d.items():
            col = alias.get(k, k)
            if col in GENERIC_FIELDS:
                setattr(gm, col, _s(d, k, GENERIC_FIELDS[col]))
                changed.append(col)
    except ValueError as e:
        return error(str(e))
    audit("update", "generic", gm.id, name=gm.name, fields=changed)
    db.session.commit()
    return jsonify(gm.to_dict())


# ---------- Interaction records ----------
def _ix(r):
    return {"id": r.id, "generic_a": r.generic_a, "generic_b": r.generic_b, "severity": r.severity,
            "text": r.text or "", "source": r.source or ""}


def _apply_ix(r, d):
    a, b = _s(d, "generic_a", 120, True).casefold(), _s(d, "generic_b", 120, True).casefold()
    if a == b:
        raise ValueError("Choose two different ingredients")
    sev = d.get("severity")
    if sev not in SEVERITIES:
        raise ValueError("Severity must be high, moderate or low")
    r.generic_a, r.generic_b = sorted([a, b])
    r.severity = sev
    r.text = _s(d, "text", 255, True)
    r.source = _s(d, "source", 120, True)


@bp.get("/interactions")
@admin_required
def interactions_list():
    q = KnownInteraction.query
    # every word must match one side of the pair, so "warfarin aspirin" finds that exact pair
    for term in (request.args.get("q") or "").replace("+", " ").casefold().split()[:4]:
        q = q.filter(db.or_(KnownInteraction.generic_a.like(f"%{term[:60]}%"), KnownInteraction.generic_b.like(f"%{term[:60]}%")))
    if (sev := request.args.get("severity")) in SEVERITIES:
        q = q.filter_by(severity=sev)
    return page_of(q.order_by(KnownInteraction.generic_a, KnownInteraction.generic_b), _ix)


@bp.post("/interactions")
@admin_required
def create_interaction():
    r = KnownInteraction()
    try:
        _apply_ix(r, request.get_json(silent=True) or {})
    except ValueError as e:
        return error(str(e))
    db.session.add(r)
    db.session.flush()
    audit("create", "interaction", r.id, pair=f"{r.generic_a} + {r.generic_b}", severity=r.severity, source=r.source)
    db.session.commit()
    return jsonify(_ix(r)), 201


@bp.put("/interactions/<int:iid>")
@admin_required
def update_interaction(iid):
    r = db.get_or_404(KnownInteraction, iid)
    before = _ix(r)
    try:
        _apply_ix(r, {**before, **(request.get_json(silent=True) or {})})
    except ValueError as e:
        db.session.rollback()
        return error(str(e))
    audit("update", "interaction", r.id, before=before, after=_ix(r))
    db.session.commit()
    return jsonify(_ix(r))


@bp.delete("/interactions/<int:iid>")
@admin_required
def delete_interaction(iid):
    r = db.get_or_404(KnownInteraction, iid)
    audit("delete", "interaction", r.id, **_ix(r))
    db.session.delete(r)
    db.session.commit()
    return jsonify(ok=True)


# ---------- Safety data: maximum daily doses, food/drink interactions ----------
def _apply_limit(r, d):
    r.ingredient = _s(d, "ingredient", 120, True).casefold()
    try:
        mg = float(d.get("max_daily_mg"))
    except (TypeError, ValueError):
        raise ValueError("Maximum daily dose must be a number (mg)")
    if mg <= 0:
        raise ValueError("Maximum daily dose must be more than 0 mg")
    r.max_daily_mg = mg
    r.source = _s(d, "source", 120, True)
    r.note = _s(d, "note", 255)


def _apply_food(r, d):
    r.ingredient = _s(d, "ingredient", 120, True).casefold()
    r.food = _s(d, "food", 120, True)
    if d.get("severity") not in SEVERITIES:
        raise ValueError("Severity must be high, moderate or low")
    r.severity = d["severity"]
    r.advice = _s(d, "advice", 500, True)
    r.source = _s(d, "source", 120, True)


SAFETY_TABLES = {"limits": (IngredientLimit, _apply_limit, "dose limit"),
                 "food": (FoodInteraction, _apply_food, "food interaction")}


@bp.get("/<any(limits, food):kind>")
@admin_required
def safety_list(kind):
    model = SAFETY_TABLES[kind][0]
    q = model.query
    if term := (request.args.get("q") or "").strip().casefold()[:60]:
        q = q.filter(model.ingredient.like(f"%{term}%"))
    return page_of(q.order_by(model.ingredient, model.id), lambda r: r.to_dict())


@bp.post("/<any(limits, food):kind>")
@admin_required
def safety_create(kind):
    model, apply, label = SAFETY_TABLES[kind]
    r = model()
    try:
        apply(r, request.get_json(silent=True) or {})
    except ValueError as e:
        return error(str(e))
    if kind == "limits" and IngredientLimit.query.filter_by(ingredient=r.ingredient).first():
        return error("A limit for this ingredient already exists: edit it instead")
    db.session.add(r)
    db.session.flush()
    audit("create", label, r.id, **r.to_dict())
    db.session.commit()
    return jsonify(r.to_dict()), 201


@bp.put("/<any(limits, food):kind>/<int:rid>")
@admin_required
def safety_update(kind, rid):
    model, apply, label = SAFETY_TABLES[kind]
    r = db.get_or_404(model, rid)
    before = r.to_dict()
    try:
        apply(r, {**before, **(request.get_json(silent=True) or {})})
    except ValueError as e:
        db.session.rollback()
        return error(str(e))
    if kind == "limits" and IngredientLimit.query.filter(IngredientLimit.ingredient == r.ingredient,
                                                        IngredientLimit.id != r.id).first():
        db.session.rollback()
        return error("A limit for this ingredient already exists")
    audit("update", label, r.id, before=before, after=r.to_dict())
    db.session.commit()
    return jsonify(r.to_dict())


@bp.delete("/<any(limits, food):kind>/<int:rid>")
@admin_required
def safety_delete(kind, rid):
    model, _, label = SAFETY_TABLES[kind]
    r = db.get_or_404(model, rid)
    audit("delete", label, r.id, **r.to_dict())
    db.session.delete(r)
    db.session.commit()
    return jsonify(ok=True)


# ---------- Site text (FAQ, About) ----------
def _faq(v):
    if not isinstance(v, list) or not 1 <= len(v) <= 30:
        raise ValueError("Add 1 to 30 questions")
    out = []
    for i, x in enumerate(v, start=1):
        if not isinstance(x, dict):
            raise ValueError(f"Question {i} is not valid")
        q, a = str(x.get("q") or "").strip(), str(x.get("a") or "").strip()
        if not q or not a:
            raise ValueError(f"Question {i} needs both a question and an answer")
        if len(q) > 200 or len(a) > 1500:
            raise ValueError(f"Question {i}: question up to 200 and answer up to 1500 characters")
        out.append({"q": q, "a": a})
    return out


def _about(v):
    if not isinstance(v, list) or not 1 <= len(v) <= 8:
        raise ValueError("Add 1 to 8 paragraphs")
    out = [str(x or "").strip() for x in v]
    if any(not x for x in out):
        raise ValueError("Paragraphs can't be empty")
    if any(len(x) > 1500 for x in out):
        raise ValueError("Each paragraph can be up to 1500 characters")
    return out


CONTENT = {"faq": _faq, "about": _about}


@public.get("/content/<any(faq, about):key>")
def get_content(key):
    """Public: the edited text, or null so the website shows its built-in text."""
    c = SiteContent.query.filter_by(key=key).first()
    resp = jsonify(c.to_dict() if c else {"key": key, "value": None, "updated": ""})
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.put("/content/<any(faq, about):key>")
@admin_required
def put_content(key):
    d = request.get_json(silent=True) or {}
    try:
        value = CONTENT[key](d.get("value"))
    except ValueError as e:
        return error(str(e))
    c = SiteContent.query.filter_by(key=key).first() or SiteContent(key=key, value=value)
    before = c.value if c.id else None
    c.value, c.updated_by = value, g.user.id
    db.session.add(c)
    audit("update", "site text", None, key=key, before=before, after=value)
    db.session.commit()
    return jsonify(c.to_dict())


@bp.delete("/content/<any(faq, about):key>")
@admin_required
def reset_content(key):
    """Back to the built-in text."""
    c = SiteContent.query.filter_by(key=key).first()
    if c:
        audit("reset", "site text", None, key=key, before=c.value)
        db.session.delete(c)
        db.session.commit()
    return jsonify(ok=True)


# ---------- Reported inaccuracies ----------
@public.post("/data-reports")
@login_required
def create_data_report():
    d = request.get_json(silent=True) or {}
    try:
        msg = _s(d, "message", 1000, True)
        field = _s(d, "field", 40)
    except ValueError as e:
        return error(str(e))
    pid = d.get("product_id")
    if pid is not None and not (isinstance(pid, int) and db.session.get(Product, pid)):
        return error("Medicine not found", 404)
    if DataReport.query.filter(DataReport.user_id == g.user.id,
                               DataReport.created >= datetime.now() - timedelta(hours=1)).count() >= 10:
        return error("Too many reports in the last hour. Please try again later.", 429)
    r = DataReport(user_id=g.user.id, product_id=pid, field=field, message=msg)
    db.session.add(r)
    db.session.commit()
    return jsonify(r.to_dict()), 201


@bp.get("/reports")
@admin_required
def reports():
    q = DataReport.query
    if (st := request.args.get("status")) in ("open", "resolved", "rejected"):
        q = q.filter_by(status=st)

    def row(r):
        p = db.session.get(Product, r.product_id) if r.product_id else None
        return {**r.to_dict(), "product": {"id": p.id, "brand": p.brand, "generic": p.generic} if p else None}
    return page_of(q.order_by(DataReport.id.desc()), row)


@bp.put("/reports/<int:rid>")
@admin_required
def update_report(rid):
    r = db.get_or_404(DataReport, rid)
    d = request.get_json(silent=True) or {}
    if d.get("status") not in ("open", "resolved", "rejected"):
        return error("Status must be open, resolved or rejected")
    try:
        r.admin_note = _s(d, "admin_note", 500)
    except ValueError as e:
        return error(str(e))
    r.status = d["status"]
    r.resolved = datetime.now() if r.status != "open" else None
    audit(r.status, "report", r.id)
    db.session.commit()
    return jsonify(r.to_dict())


# ---------- Audit log ----------
@bp.get("/audit")
@admin_required
def audit_log():
    emails = dict(db.session.query(User.id, User.email))
    q = AuditLog.query
    if (ent := request.args.get("entity")):
        q = q.filter_by(entity=ent[:40])
    return page_of(q.order_by(AuditLog.id.desc()), lambda a: a.to_dict(emails.get(a.admin_id, "deleted admin")))


# ---------- CLI ----------
@click.command("create-admin")
@with_appcontext
@click.argument("email")
def create_admin_command(email):
    """Give an existing account the admin role:  flask --app run create-admin you@example.com"""
    u = User.query.filter_by(email=email.strip().lower()).first()
    if not u:
        raise click.ClickException("No account with that email. Register it in the app first.")
    u.role = "admin"
    u.disabled = False
    db.session.commit()
    click.echo(f"{u.email} is now an admin")



# ---------- Data import (future datasets), demo catalogue ----------
@bp.get("/data-status")
@admin_required
def data_status():
    from . import ai
    return jsonify(products=Product.query.count(), demo_products=Product.query.filter_by(is_demo=True).count(),
                   generics=Generic.query.count(), interactions=KnownInteraction.query.count(),
                   limits=IngredientLimit.query.count(), food=FoodInteraction.query.count(), models=ai.status(),
                   schemas={k: {"required": v["required"], "optional": v["optional"]} for k, v in seed.SCHEMAS.items()})


@bp.get("/medex-sync")
@admin_required
def medex_sync_status():
    """Hybrid catalogue: MedEx access and schedule settings, records per data status and the latest sync runs."""
    from .models import SyncRun
    from .sources.medex import sync
    by_status = Counter()
    for st, n in (db.session.query(Product.data_status, db.func.count(Product.id))
                  .filter(Product.superseded_by.is_(None), Product.is_demo.isnot(True)).group_by(Product.data_status)):
        by_status[st or "original"] += n
    runs = SyncRun.query.order_by(SyncRun.id.desc()).limit(10).all()
    return jsonify(schedule=sync.schedule_config(), status_labels=sync.STATUS_LABELS, records=dict(by_status),
                   runs=[r.to_dict() for r in runs])


@bp.get("/medex-sync/<int:rid>")
@admin_required
def medex_sync_run(rid):
    """One sync run with what happened to each medicine it looked at."""
    from .models import SyncRun
    return jsonify(db.get_or_404(SyncRun, rid).to_dict(details=True))


@bp.post("/medex-sync")
@admin_required
def medex_sync_now():
    """Run a small MedEx sync now: up to 25 existing medicines, optional new MedEx brand ids, optional dry run.
    Needs MedEx's written consent (MEDEX_AUTHORIZED, MEDEX_CONSENT_REF); stops at a CAPTCHA."""
    from .sources.medex import sync
    d = request.get_json(silent=True) or {}
    try:
        limit = max(0, min(int(d.get("limit", 10)), 25))
    except (TypeError, ValueError):
        return error("limit must be a number")
    ids = d.get("new_ids") or []
    if isinstance(ids, str):
        ids = [x.strip() for x in ids.split(",")]
    ids = [str(x).strip() for x in ids if str(x).strip()][:25]
    if any(not x.isdigit() for x in ids):
        return error("new_ids must be MedEx brand ids (numbers)")
    rec = sync.run(limit=limit, new_ids=ids, dry_run=bool(d.get("dry_run")), trigger="admin")
    audit("sync", "catalogue", rec.id, source="medex", dry_run=rec.dry_run, status=rec.status, counts=rec.counts)
    db.session.commit()
    return jsonify(rec.to_dict(details=True))


@public.get("/cron/medex-sync")
def medex_sync_cron():
    """Scheduled MedEx sync (Vercel cron). Needs the CRON_SECRET bearer token, MEDEX_SYNC_ENABLED=1 and MedEx's
    written consent; otherwise nothing is requested."""
    import hmac
    import os
    from .sources.medex import sync
    secret = os.environ.get("CRON_SECRET", "")
    given = request.headers.get("Authorization", "")
    if not secret or not hmac.compare_digest(given.encode(), f"Bearer {secret}".encode()):
        return error("Not allowed", 401)
    cfg = sync.schedule_config()
    if not cfg["enabled"]:
        return jsonify(ran=False, reason="scheduled sync is off (MEDEX_SYNC_ENABLED is not 1)")
    if not cfg["authorized"]:
        return jsonify(ran=False, reason="MedEx written consent is not recorded")
    rec = sync.run(limit=cfg["batch"], trigger="schedule")
    return jsonify(ran=True, **rec.to_dict())


@bp.post("/import")
@admin_required
def import_data():
    """CSV upload for products / generics / interactions (schemas in seed.py). Validates before saving."""
    source = (request.form.get("source") or "").strip()[:120]
    if not source:
        return error("Describe where this data comes from (source)")
    replace = request.form.get("replace") == "1"
    done, problems = {}, []
    fns = seed.IMPORTERS
    files = {k: request.files.get(k) for k in fns if request.files.get(k)}
    if not files:
        return error("Choose at least one CSV file")
    try:
        for kind, f in files.items():
            raw = f.stream.read(20 * 1024 * 1024 + 1)
            if len(raw) > 20 * 1024 * 1024:
                raise seed.ImportError_(f"{kind}.csv is larger than 20 MB")
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise seed.ImportError_(f"{kind}.csv must be UTF-8 text")
            n, errs = fns[kind](text, source, replace)
            done[kind] = n
            problems += [f"{kind}: {e}" for e in errs[:50]]
    except seed.ImportError_ as e:
        db.session.rollback()
        return error(str(e))
    audit("import", "dataset", None, source=source, replace=replace, imported=done, skipped=len(problems))
    db.session.commit()
    return jsonify(imported=done, skipped=problems)


@bp.post("/demo-data")
@admin_required
def demo_data():
    action = (request.get_json(silent=True) or {}).get("action")
    if action not in ("load", "remove"):
        return error("action must be load or remove")
    n = seed.load_demo_data() if action == "load" else seed.remove_demo_data()
    audit(f"demo-{action}", "dataset", None, products=n)
    db.session.commit()
    return jsonify(ok=True, products=n)
