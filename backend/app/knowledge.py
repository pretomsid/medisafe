"""Medicine knowledge base: provenance, registry verification, ingredient mapping and data review (Priority 1).

Patient endpoints (logged in):
    GET /api/generics/<id>/brands          products that contain this ingredient
Admin endpoints (admin role, audit-logged):
    GET /api/admin/import-runs             import history
    GET /api/admin/review/ingredients      ingredient-to-DDInter mappings to review (candidate / unmatched / reviewed)
    PUT /api/admin/review/ingredients/<id> accept, reject or clear a mapping
    GET /api/admin/review/duplicates       products with the same brand, strength, form and manufacturer
    GET /api/admin/review/prices           products whose price sources disagree
    GET /api/admin/review/verification     products by registry-verification status
    PUT /api/admin/products/<id>/verification   set the registry status (verified needs a registry reference)
    GET /api/admin/sources                 status of every data source
"""
from collections import defaultdict
from datetime import date, datetime

from flask import Blueprint, current_app, g, jsonify, request

from . import catalog_import, ddinter_import, normalize
from .auth import admin_required, error, login_required
from .models import (ClinicalInfo, Generic, ImportRun, IngredientSynonym, KnownInteraction, PriceRecord, Product,
                     ProductIngredient, db)
from .sources import dgda, oushodh

bp = Blueprint("knowledge", __name__, url_prefix="/api")

SOURCES = {
    "bddrugbank": {"name": "BDDrugBank v1.0.0 (Zenodo 10.5281/zenodo.20749707)",
                   "license": "CC BY 4.0 dataset, derived from medex.com.bd", "url": "https://doi.org/10.5281/zenodo.20749707",
                   "note": "Primary catalogue: MedEx snapshot of 27 Sep 2025. Rights to the underlying label text are under review."},
    catalog_import.HF_SOURCE: {"name": catalog_import.HF_SOURCE_NAME, "license": "CC-BY-2.0", "url": catalog_import.HF_URL,
                               "note": "Community dataset, not an official registry; listed prices have no date."},
    oushodh.SOURCE: {"name": oushodh.SOURCE_NAME, "license": "Oushodh terms of use", "url": "https://oushodh.dev",
                     "note": "Commercial medicine data API (DGDA-based catalogue)."},
    "demo": {"name": "MediSafe demo catalogue", "license": "", "url": "", "note": "Fictional products and prices."},
    "medex": {"name": "MedEx (medex.com.bd), added by the catalogue sync", "license": "Used with MedEx's written consent",
              "url": "https://medex.com.bd",
              "note": "Not in the original dataset; added from a MedEx brand page after a duplicate check."},
    "admin": {"name": "Entered by a MediSafe admin", "license": "", "url": "", "note": ""},
}


def product_extras(p):
    """Ingredients with their interaction-data mapping, provenance and verification, for the medicine page."""
    rows = ProductIngredient.query.filter_by(product_id=p.id).order_by(ProductIngredient.position).all()
    gens = {gm.id: gm for gm in Generic.query.filter(Generic.id.in_([r.generic_id for r in rows if r.generic_id]))} if rows else {}
    if not rows:     # products not imported through the pipeline (demo, admin, older imports): split the text
        rows = [ProductIngredient(position=i, source_name=n) for i, n in enumerate(normalize.split_generic(p.generic))]
        keyed = {gm.name_key: gm for gm in Generic.query.filter(Generic.name_key.in_([catalog_import.name_key(r.source_name) for r in rows]))}
        gens = {id(r): keyed.get(catalog_import.name_key(r.source_name)) for r in rows}
    ings = []
    for r in rows:
        gm = gens.get(r.generic_id) if r.generic_id else gens.get(id(r))
        status = (gm.match_status if gm else "") or ""
        ings.append({**r.to_dict(), "interaction_data": {
            "status": status or "not_mapped", "accepted": status in normalize.ACCEPTED,
            "ddinter_name": (gm.ddinter_name if gm and status in normalize.ACCEPTED else "") or "",
            "suggestion": (gm.ddinter_name if gm and status == normalize.CANDIDATE else "") or "",
            "method": (gm.match_method if gm else "") or ""}})
    src = SOURCES.get(p.source or "", {"name": p.source or "Unknown source", "license": "", "url": "", "note": ""})
    sup = db.session.get(Product, p.superseded_by) if p.superseded_by else None
    return {"ingredients": ings,
            "superseded": {"by": sup.id, "brand": sup.brand, "reason": p.supersede_reason or ""} if sup else None,
            "provenance": {"source": p.source or "", "name": src["name"], "license": src["license"],
                           "url": p.source_url or src["url"], "note": src["note"], "record_id": p.source_id or "",
                           "retrieved_at": p.retrieved_at or "",
                           "imported_at": p.imported_at.isoformat(timespec="minutes") if p.imported_at else ""},
            "verification": {"status": p.dgda_status or "unverified", "label": dgda.LABELS.get(p.dgda_status or "unverified"),
                             "ref": p.dgda_ref or "", "checked_at": p.dgda_checked_at or ""}}


def label_as_monograph(p):
    """The product's own label text (ClinicalInfo) in the monograph shape the medicine page shows, or None."""
    ci = ClinicalInfo.query.filter_by(product_id=p.id).first()
    if not ci:
        return None
    return {"id": -p.id, "name": f"{p.brand} (product label)", "drug_class": "", "therapeutic_class": p.therapeutic_class or "",
            "indication": "", "indication_text": ci.indications or "", "pharmacology": ci.pharmacology or "",
            "side_effects": ci.side_effects or "", "precautions": ci.precautions or "",
            "contraindications": ci.contraindications or "", "interactions": ci.interaction or "",
            "pregnancy": ci.pregnancy_lactation or "", "storage": ci.storage or "",
            "source": "Product label text as published on medex.com.bd (snapshot 27 Sep 2025), via BDDrugBank v1.0.0 "
                      "(CC BY 4.0). Rights to the label text are under review."}


@bp.get("/generics/<int:gid>/brands")
@login_required
def generic_brands(gid):
    gm = db.get_or_404(Generic, gid)
    ids = [pid for (pid,) in db.session.query(ProductIngredient.product_id).filter_by(generic_id=gm.id).distinct().limit(200)]
    products = Product.active().filter(Product.id.in_(ids)).order_by(Product.brand).all() if ids else []
    return jsonify(generic={"id": gm.id, "name": gm.name}, items=[p.to_dict() for p in products], total=len(products))


# ---------------- admin ----------------
def _audit(action, entity, entity_id=None, **detail):
    from .admin import audit
    audit(action, entity, entity_id, **detail)


def _page(query, serialize, per=25):
    page = request.args.get("page", "1")
    page = max(1, int(page)) if page.isdigit() else 1
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * per).limit(per).all()
    return jsonify(items=[serialize(r) for r in rows], page=page, per_page=per, total=total, pages=max(1, -(-total // per)))


@bp.get("/admin/import-runs")
@admin_required
def import_runs():
    q = ImportRun.query
    if (kind := request.args.get("kind")):
        q = q.filter_by(kind=kind[:30])
    return _page(q.order_by(ImportRun.id.desc()), lambda r: r.to_dict())


@bp.get("/admin/review/ingredients")
@admin_required
def review_ingredients():
    """status=candidate (default) | unmatched | reviewed; ordered by how many products use the ingredient."""
    st = request.args.get("status", "candidate")
    used = db.session.query(ProductIngredient.generic_id, db.func.count(ProductIngredient.id).label("n")) \
        .group_by(ProductIngredient.generic_id).subquery()
    q = db.session.query(Generic, db.func.coalesce(used.c.n, 0)).outerjoin(used, used.c.generic_id == Generic.id)
    if st == "reviewed":
        q = q.filter(Generic.match_reviewed_by.isnot(None))
    elif st in ("candidate", "unmatched"):
        q = q.filter(Generic.match_status == st, Generic.match_reviewed_by.is_(None))
    else:
        return error("status must be candidate, unmatched or reviewed")
    if term := (request.args.get("q") or "").strip().casefold()[:60]:
        q = q.filter(Generic.name_key.like(f"%{term}%"))
    counts = dict(db.session.query(Generic.match_status, db.func.count(Generic.id)).group_by(Generic.match_status))
    resp = _page(q.order_by(db.func.coalesce(used.c.n, 0).desc(), Generic.name),
                 lambda r: {"id": r[0].id, "name": r[0].name, "products": r[1], "status": r[0].match_status or "",
                            "target": r[0].ddinter_name or "", "method": r[0].match_method or "",
                            "reviewed": bool(r[0].match_reviewed_by)})
    data = resp.get_json()
    data["counts"] = {k or "not_mapped": v for k, v in counts.items()}
    return jsonify(data)


def _ddinter_name(name):
    """True when `name` is a drug name in the imported DDInter 2.0 data."""
    n = (name or "").strip().casefold()
    return bool(n) and KnownInteraction.query.filter(
        KnownInteraction.source == ddinter_import.SOURCE,
        db.or_(KnownInteraction.generic_a == n, KnownInteraction.generic_b == n)).first() is not None


@bp.put("/admin/review/ingredients/<int:gid>")
@admin_required
def review_ingredient(gid):
    gm = db.get_or_404(Generic, gid)
    d = request.get_json(silent=True) or {}
    action = d.get("action")
    key = normalize.norm_name(gm.name)
    before = {"status": gm.match_status, "target": gm.ddinter_name}
    if action == "accept":
        target = (d.get("target") or gm.ddinter_name or "").strip()[:120]
        if not target:
            return error("Give the DDInter drug name this ingredient is")
        if not _ddinter_name(target):
            return error(f"'{target}' is not a drug name in the imported DDInter 2.0 data")
        IngredientSynonym.query.filter_by(name_key=key).delete()
        db.session.add(IngredientSynonym(name_key=key, target=target, status="verified", source="admin review",
                                         reviewed_by=g.user.id))
        gm.ddinter_name, gm.match_status, gm.match_method = target, normalize.SYNONYM, "reviewed by admin"
    elif action == "reject":
        target = (gm.ddinter_name or d.get("target") or "").strip()[:120]
        if target:
            db.session.add(IngredientSynonym(name_key=key, target=target, status="rejected", source="admin review",
                                             reviewed_by=g.user.id))
        gm.ddinter_name, gm.match_status, gm.match_method = None, normalize.UNMATCHED, "look-alike rejected by admin"
    elif action == "clear":
        IngredientSynonym.query.filter_by(name_key=key).delete()
        gm.match_reviewed_by = None
        ddinter_import.map_ingredients(ddinter_import.ddinter_drugs_from_db())
        _audit("clear", "ingredient mapping", gm.id, name=gm.name, before=before)
        db.session.commit()
        return jsonify(ok=True, status=gm.match_status, target=gm.ddinter_name or "")
    else:
        return error("action must be accept, reject or clear")
    gm.match_reviewed_by = g.user.id
    _audit(action, "ingredient mapping", gm.id, name=gm.name, before=before, after={"status": gm.match_status, "target": gm.ddinter_name})
    db.session.commit()
    return jsonify(ok=True, status=gm.match_status, target=gm.ddinter_name or "")


@bp.get("/admin/review/duplicates")
@admin_required
def review_duplicates():
    groups = defaultdict(list)
    for row in db.session.query(Product.id, Product.brand, Product.strength, Product.form, Product.maker, Product.source,
                                Product.source_id).filter(db.or_(Product.is_demo.is_(None), Product.is_demo.is_(False)),
                                                          Product.superseded_by.is_(None)):
        groups[normalize.duplicate_key(row.brand, row.strength, row.form, row.maker)].append(row)
    dup = sorted((v for v in groups.values() if len(v) > 1), key=lambda v: (-len(v), v[0].brand))
    page = request.args.get("page", "1")
    page = max(1, int(page)) if page.isdigit() else 1
    per = 25
    items = [{"brand": v[0].brand, "strength": v[0].strength or "", "form": v[0].form or "", "maker": v[0].maker or "",
              "products": [{"id": r.id, "source": r.source or "", "record_id": r.source_id or ""} for r in v]}
             for v in dup[(page - 1) * per: page * per]]
    return jsonify(items=items, page=page, per_page=per, total=len(dup), pages=max(1, -(-len(dup) // per)))


@bp.get("/admin/review/prices")
@admin_required
def review_prices():
    """Products whose latest prices from different sources disagree (e.g. dataset vs Oushodh vs admin)."""
    latest = {}
    for r in PriceRecord.query.order_by(PriceRecord.id):
        if r.unit_price is not None:
            latest[(r.product_id, r.source)] = r
    by_product = defaultdict(list)
    for (pid, _), r in latest.items():
        by_product[pid].append(r)
    conflicts = [(pid, rs) for pid, rs in by_product.items() if len({round(r.unit_price, 2) for r in rs}) > 1]
    names = dict(db.session.query(Product.id, Product.brand).filter(Product.id.in_([p for p, _ in conflicts]))) if conflicts else {}
    items = [{"product_id": pid, "brand": names.get(pid, ""), "prices": [r.to_dict() for r in rs]} for pid, rs in conflicts[:200]]
    return jsonify(items=items, total=len(conflicts))


@bp.get("/admin/review/verification")
@admin_required
def review_verification():
    st = request.args.get("status", "unverified")
    if st not in dgda.STATUSES:
        return error(f"status must be one of {', '.join(dgda.STATUSES)}")
    q = Product.active().filter(db.func.coalesce(Product.dgda_status, "unverified") == st,
                             db.or_(Product.is_demo.is_(None), Product.is_demo.is_(False)))
    if term := (request.args.get("q") or "").strip()[:100]:
        q = q.filter(db.or_(Product.brand.ilike(f"%{term}%"), Product.generic.ilike(f"%{term}%")))
    counts = dict(db.session.query(db.func.coalesce(Product.dgda_status, "unverified"), db.func.count(Product.id))
                  .filter(db.or_(Product.is_demo.is_(None), Product.is_demo.is_(False)))
                  .group_by(db.func.coalesce(Product.dgda_status, "unverified")))
    resp = _page(q.order_by(Product.brand), lambda p: p.to_dict())
    data = resp.get_json()
    data["counts"] = counts
    return jsonify(data)


@bp.put("/admin/products/<int:pid>/verification")
@admin_required
def set_verification(pid):
    p = db.get_or_404(Product, pid)
    d = request.get_json(silent=True) or {}
    st, ref = d.get("status"), str(d.get("ref") or "").strip()[:120]
    if (msg := dgda.validate_verification(st, ref)):
        return error(msg)
    before = {"status": p.dgda_status, "ref": p.dgda_ref}
    p.dgda_status, p.dgda_ref = st, (ref or None)
    p.dgda_checked_at = date.today().isoformat() if st != "unverified" else None
    _audit("verify", "product", p.id, brand=p.brand, before=before, after={"status": st, "ref": ref})
    db.session.commit()
    return jsonify(p.to_dict())


@bp.get("/admin/sources")
@admin_required
def sources_status():
    count = lambda **kw: Product.query.filter_by(**kw).count()
    testing = current_app.config.get("TESTING")
    from .models import DgdaRegistryEntry
    return jsonify(
        bddrugbank={"name": "BDDrugBank v1.0.0 (Zenodo 10.5281/zenodo.20749707)", "products": count(source="bddrugbank"),
                    "license": "CC BY 4.0, derived from medex.com.bd (label text rights under review)"},
        hf={"name": catalog_import.HF_SOURCE_NAME, "products": count(source=catalog_import.HF_SOURCE), "license": "CC-BY-2.0",
            "active": Product.active().filter(Product.source == catalog_import.HF_SOURCE).count()},
        ddinter={"name": "DDInter 2.0 (downloaded files)", "license": ddinter_import.LICENSE,
                 "records": KnownInteraction.query.filter_by(source=ddinter_import.SOURCE).count(),
                 "mapped_ingredients": Generic.query.filter(Generic.match_status.in_(normalize.ACCEPTED)).count(),
                 "ingredients": Generic.query.count()},
        oushodh={**({"configured": oushodh.configured(), "ok": None, "message": None} if testing else oushodh.status()),
                 "products": count(source=oushodh.SOURCE)},
        dgda={**({"available": None, "message": "not checked in tests"} if testing else dgda.status()),
              "entries": DgdaRegistryEntry.query.count()},
        verification=dict(db.session.query(db.func.coalesce(Product.dgda_status, "unverified"), db.func.count(Product.id))
                          .group_by(db.func.coalesce(Product.dgda_status, "unverified"))),
        last_imports=[r.to_dict() for r in ImportRun.query.order_by(ImportRun.id.desc()).limit(5)],
        checked_at=datetime.now().isoformat(timespec="seconds"))
