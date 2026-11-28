"""Whole-prescription price calculator.

POST /api/prices/estimate prices every line of a prescription (read from an upload, typed, or a saved
prescription). Rules:
  - quantity = units per day (from an explicit schedule such as 1+0+1) x duration in days, or the quantity the
    patient typed; it is never guessed;
  - only medicines matched to the catalogue and priced per unit (tablet/capsule) can be costed per unit;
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


def price_line(d):
    from .routes import _catalog_match          # same matching as prescription reading
    name = str(d.get("name") or "").strip()[:120]
    out = {"name": name, "strength": str(d.get("strength") or "")[:60], "product": None, "unit_price": None, "unit": None,
           "per_day": None, "duration_days": None, "quantity": None, "quantity_source": None, "estimate": None,
           "reason": None, "cheapest": None}
    if not name:
        out["reason"] = "No medicine name"
        return out
    pid = d.get("product_id")
    p = db.session.get(Product, int(pid)) if str(pid or "").isdigit() else None
    if not p:
        m = _catalog_match(name, d.get("strength"))
        p = db.session.get(Product, m["id"]) if m and m.get("id") else None
    pat = d.get("pattern") if isinstance(d.get("pattern"), dict) else None
    per_day = sum(float(pat.get(s) or 0) for s in SLOTS) if pat else None
    dur = _number(d.get("duration_days"), 1, 366)
    qty_typed = _number(d.get("quantity"), 1, 10000)
    out.update(per_day=per_day or None, duration_days=int(dur) if dur else None)
    if qty_typed:
        out.update(quantity=qty_typed, quantity_source="entered")
    elif per_day and dur:
        out.update(quantity=per_day * dur, quantity_source="prescription")
    if not p:
        out["reason"] = "Not found in the medicine catalogue"
        return out
    up, unit = pricing.normalized_price(p.package)
    out.update(product=p.to_dict(), unit_price=up, unit=unit)
    if up is None or unit != "unit":
        out["reason"] = "Not priced per tablet/capsule (e.g. syrup or cream): enter the price from the pack"
        return out
    best = _cheapest(p)
    if not out["quantity"]:
        out["reason"] = ("Duration not specified in prescription" if per_day else "Daily schedule not specified") + \
                        ": enter the total number of tablets/capsules"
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
                   note="Listed catalogue prices, not live pharmacy prices. Quantities come only from the prescription "
                        "or what you entered. Confirm any brand change with your doctor or pharmacist.")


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
