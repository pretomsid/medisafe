"""Whole-prescription price calculator.

POST /api/prices/estimate prices every line of a prescription (read from an upload, typed, or a saved
prescription). Rules:
  - quantity = units per day (from an explicit schedule such as 1+0+1) x duration in days, or the quantity the
    patient typed; it is never guessed;
  - only medicines matched to the catalogue and priced per unit (tablet/capsule) can be costed per unit; for a
    bottle, tube or inhaler a typed quantity is the number of packs, priced at the listed pack price;
  - for each line, the cheapest product with the same generic, strength, dosage form and type is shown with the
    possible saving. This is information only; switching brands needs the prescriber's or pharmacist's agreement.
Nothing is saved.
"""
import re

from flask import Blueprint, jsonify, request

from . import pricing
from .auth import error, login_required
from .models import PriceRecord, Product, db

bp = Blueprint("prices", __name__, url_prefix="/api/prices")

SLOTS = ("morning", "noon", "evening", "night")
MAX_ITEMS = 30


def _norm(v):
    return re.sub(r"\s+", " ", (v or "").strip().casefold())


def _cheapest(p):
    """Lowest per-unit price among exact equivalents (same generic, strength, form, type), including p itself."""
    cands = Product.active().filter(db.func.lower(Product.generic) == p.generic.lower()).all()
    best = None
    for x in cands:
        if _norm(x.strength) != _norm(p.strength) or _norm(x.form) != _norm(p.form) or _norm(x.type) != _norm(p.type):
            continue
        up, unit = pricing.normalized_price(x.package)
        if up is None or unit != "unit":
            continue
        if best is None or up < best[1]:
            best = (x, up)
    return best


def _number(v, lo, hi):
    if v in (None, ""):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise ValueError
    if not lo <= n <= hi:
        raise ValueError
    return n


_ML_DOSE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*ml\b", re.I)
DISCLAIMER = "Estimated medicine cost based on available listed prices. Actual pharmacy prices may vary."


def _ml_dose(dose):
    """'5 ml' -> 5.0. Only an explicit ml amount counts; spoons, drops or 'as directed' are never converted."""
    m = _ML_DOSE.match(str(dose or ""))
    return float(m.group(1)) if m and 0 < float(m.group(1)) <= 100 else None


def price_line(d):
    from .routes import _catalog_match          # same matching as prescription reading
    from .sources.medex import service as medex
    name = str(d.get("name") or "").strip()[:120]
    out = {"name": name, "strength": str(d.get("strength") or "")[:60], "product": None, "unit_price": None, "unit": None,
           "per_day": None, "duration_days": None, "quantity": None, "quantity_unit": None, "quantity_source": None,
           "estimate": None, "reason": None, "cheapest": None, "candidates": None, "quote": None,
           "data_status": "unavailable", "price_source_status": None, "pack": None}
    if not name:
        out["reason"] = "No medicine name"
        return out
    pid = d.get("product_id")
    p = db.session.get(Product, int(pid)) if str(pid or "").isdigit() else None
    pat = d.get("pattern") if isinstance(d.get("pattern"), dict) else None
    per_day = sum(float(pat.get(s) or 0) for s in SLOTS) if pat else None
    dur = _number(d.get("duration_days"), 1, 366)
    qty_typed = _number(d.get("quantity"), 1, 10000)
    out.update(per_day=per_day or None, duration_days=int(dur) if dur else None)
    if not p:
        # brand + strength + form (+ generic, manufacturer when given); several equally likely products are
        # returned for the patient to choose, never picked silently
        top, scored = medex.candidates(name, d.get("strength"), d.get("form"), d.get("generic"), d.get("maker"))
        if top and medex.is_ambiguous(top):
            out["candidates"] = [{**x.to_dict(), "unit_price": pricing.normalized_price(x.package)[0],
                                  "price_unit": pricing.normalized_price(x.package)[1]} for x in scored]
            out["data_status"] = "ambiguous"
            out["reason"] = f"Several products are called {name} (different strength or form): choose the one on the prescription"
            return out
        p = top[0] if top else None
    if not p:
        m = _catalog_match(name, d.get("strength"))
        p = db.session.get(Product, m["id"]) if m and m.get("id") else None
    if qty_typed:
        out.update(quantity=qty_typed, quantity_source="entered")
    elif per_day and dur:
        out.update(quantity=per_day * dur, quantity_source="prescription")
    if not p:
        out["reason"] = "Not found in the medicine catalogue"
        return out
    q, src_status = medex.quote(p)
    up, unit = q.listed_price, q.price_unit
    out.update(product=p.to_dict(), unit_price=up, unit=unit, quote=q.to_dict(), data_status=q.data_status,
               price_source_status=src_status)
    if up is not None and unit != "unit" and qty_typed and q.pack_price is not None:
        # syrup, cream, inhaler...: the patient typed how many packs they will buy
        out.update(quantity=qty_typed, quantity_unit="pack", quantity_source="entered",
                   estimate=round(qty_typed * q.pack_price, 2))
        return out
    if up is not None and unit == "ml":
        ml = _ml_dose(d.get("dose"))
        best = medex.liquid_cost(q.package, ml * per_day * dur) if ml and per_day and dur else None
        if best:
            n, label, cost = best
            out.update(quantity=n, quantity_unit=label, quantity_source="prescription", estimate=cost)
            return out
        out.update(quantity=None, quantity_source=None,
                   reason="Not priced per tablet/capsule (syrup/suspension): the dose in ml, the daily schedule and "
                          "the duration are all needed to work out the number of bottles, or enter the number of bottles")
        return out
    if up is None or unit != "unit":
        out["reason"] = ("No listed price for this product" if up is None else
                         "Not priced per tablet/capsule (e.g. cream or inhaler): enter the number of packs")
        return out
    out["quantity_unit"] = "tablet/capsule"
    size, label = pricing.pack_size(q.package)
    if size:   # offered as a one-click choice ("buy 1 strip"), never used as a quantity on its own
        out["pack"] = {"size": size, "label": label, "price": round(size * up, 2)}
    best = _cheapest(p)
    if not out["quantity"]:
        out["reason"] = ("Duration not specified in prescription" if per_day else "Daily schedule not specified")
        out["reason"] += ": enter the total number of tablets/capsules"
    else:
        out["estimate"] = round(out["quantity"] * up, 2)
    if best and best[0].id != p.id and best[1] < up:
        alt, alt_up = best
        out["cheapest"] = {"product": alt.to_dict(), "unit_price": alt_up,
                           "estimate": round(out["quantity"] * alt_up, 2) if out["quantity"] else None,
                           "saving": round(out["quantity"] * (up - alt_up), 2) if out["quantity"] else None}
    return out


@bp.post("/estimate")
@login_required
def estimate():
    items = (request.get_json(silent=True) or {}).get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
        return error(f"Send 1 to {MAX_ITEMS} medicines")
    lines = []
    for d in items:
        if not isinstance(d, dict):
            return error("Invalid medicine entry")
        try:
            lines.append(price_line(d))
        except ValueError:
            return error(f"{d.get('name') or 'Medicine'}: quantity must be 1-10000 and duration 1-366 days")
    priced = [x for x in lines if x["estimate"] is not None]
    total = round(sum(x["estimate"] for x in priced), 2)
    cheapest_total = round(sum((x["cheapest"]["estimate"] if x["cheapest"] and x["cheapest"]["estimate"] is not None
                                else x["estimate"]) for x in priced), 2)
    demo = any(x["product"] and x["product"].get("is_demo") for x in lines)
    return jsonify(items=lines, total=total if priced else None, priced=len(priced), count=len(lines),
                   cheapest_total=cheapest_total if priced else None,
                   saving=round(total - cheapest_total, 2) if priced else None, demo=demo,
                   unpriced=[x["name"] for x in lines if x["estimate"] is None],
                   # a listed price is known but the quantity isn't (no schedule/duration and nothing typed)
                   needs_quantity=[x["name"] for x in lines if x["estimate"] is None and x["unit_price"] is not None],
                   no_price=[x["name"] for x in lines if x["estimate"] is None and x["unit_price"] is None],
                   disclaimer=DISCLAIMER,
                   note=DISCLAIMER + " Listed prices, not live pharmacy prices. Quantities come only from the "
                        "prescription or what you entered. Confirm any brand change with your doctor or pharmacist.")


@bp.get("/history/<int:pid>")
@login_required
def history(pid):
    """Every listed price of one product, newest first, each with its source and date."""
    p = db.get_or_404(Product, pid)
    if not PriceRecord.query.filter_by(product_id=p.id).first() and pricing.record_price(p):
        db.session.commit()          # products imported before price history existed start with their current price
    rows = PriceRecord.query.filter_by(product_id=p.id).order_by(PriceRecord.id.desc()).limit(50).all()
    return jsonify(product_id=p.id, is_demo=bool(p.is_demo), items=[r.to_dict() for r in rows],
                   note="Listed catalogue prices, not live pharmacy prices.")
