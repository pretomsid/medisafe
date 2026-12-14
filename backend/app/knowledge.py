"""Medicine knowledge base: provenance, registry verification, ingredient mapping and data review (Priority 1).

Patient endpoints (logged in):
    GET /api/generics/<id>/brands          products that contain this ingredient
(The admin data-review endpoints were removed with the admin panel on 2026-12-15.)
"""
from flask import Blueprint, jsonify

from . import catalog_import, normalize
from .auth import login_required
from .models import ClinicalInfo, Generic, Product, ProductIngredient, db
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
