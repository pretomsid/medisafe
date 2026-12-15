"""Package price parsing. Plain text rules, no dataset or model involved.

Pack descriptions look like "Unit Price: ৳ 1.20,(20's pack: ৳ 24.00)", "100 ml bottle: ৳ 40.00",
"15 gm tube: ৳ 120" or "200 metered doses: ৳ 350". Prices are only compared when both products
are priced in the same unit (per tablet/capsule, ml, gm or dose).
"""
import re

_UNIT_PRICE = re.compile(r"Unit Price:\s*৳\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_PACK_PRICE = re.compile(r"^\s*([\d.]+)\s*(ml|gm|mg|iu|metered doses?|metered sprays?|tablets?)\b[^:]*:\s*৳\s*([\d,]+(?:\.\d+)?)",
                         re.IGNORECASE)
_FIRST_PRICE = re.compile(r"৳\s*([\d,]+(?:\.\d+)?)")
_UNIT_NAME = {"ml": "ml", "gm": "gm", "mg": "mg", "iu": "IU", "tablet": "tablet", "tablets": "tablet",
              "metered dose": "dose", "metered doses": "dose", "metered spray": "dose", "metered sprays": "dose"}


def normalized_price(package):
    """'100 ml bottle: ৳ 40.12' -> (0.4012, 'ml'); 'Unit Price: ৳ 1.20' -> (1.2, 'unit'); unknown -> (None, None)."""
    text = package or ""
    m = _UNIT_PRICE.search(text)
    if m:
        return float(m.group(1).replace(",", "")), "unit"
    m = _PACK_PRICE.search(text)
    if m:
        size, unit, price = float(m.group(1)), m.group(2).lower(), float(m.group(3).replace(",", ""))
        if size > 0:
            return price / size, _UNIT_NAME.get(unit, unit)
    return None, None


_PACK_COUNT = re.compile(r"(\d+)\s*'s\s*pack", re.IGNORECASE)
_STRIP_PRICE = re.compile(r"\(\s*strip:\s*৳\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_STRIP_BOX = re.compile(r"(\d+)\s*x\s*(\d+)\s*:", re.IGNORECASE)


def pack_size(package):
    """Tablets/capsules in the smallest pack named in a per-unit price text, with its name:
    "(10's pack: ৳ 480)" -> (10, "pack"); "(10 x 10: ৳ 290)" -> (10, "strip"); otherwise (None, None).
    Used only to offer "buy 1 pack" as a choice for the patient, never as a guessed quantity."""
    text = package or ""
    m = _STRIP_BOX.search(text)
    if m and 0 < int(m.group(2)) <= 1000:
        return int(m.group(2)), "strip"
    m = _PACK_COUNT.search(text)
    if m and 0 < int(m.group(1)) <= 1000:
        return int(m.group(1)), "pack"
    # BDDrugBank: "Unit Price: ৳ 48.00,(strip: ৳ 480.00)": the count is strip price / unit price when whole
    m, u = _STRIP_PRICE.search(text), _UNIT_PRICE.search(text)
    if m and u:
        unit, strip = float(u.group(1).replace(",", "")), float(m.group(1).replace(",", ""))
        n = round(strip / unit) if unit > 0 else 0
        if 1 <= n <= 1000 and abs(n * unit - strip) <= 0.011 * n:
            return n, "strip"
    return None, None


def first_price(package):
    """First Taka amount in a pack description, or None."""
    m = _FIRST_PRICE.search(package or "")
    return float(m.group(1).replace(",", "")) if m else None


def record_price(product, force=False):
    """Append the product's current price to its history (needs product.id). Skipped when nothing changed since
    the last record, unless force. Returns the new PriceRecord or None."""
    from .models import PriceRecord, db
    last = PriceRecord.query.filter_by(product_id=product.id).order_by(PriceRecord.id.desc()).first()
    src = product.price_source or "Imported dataset"
    if not force and last and (last.price, last.package or "", last.source, last.price_date or "") ==             (product.price, product.package or "", src, product.price_updated or ""):
        return None
    if product.price is None and not product.package:
        return None
    up, unit = normalized_price(product.package)
    r = PriceRecord(product_id=product.id, price=product.price, package=product.package, unit_price=up, unit=unit,
                    source=src[:120], price_date=product.price_updated)
    db.session.add(r)
    return r


def record_prices_bulk(rows):
    """rows: product dicts that already carry "id" (bulk import). One history row each when a price is listed."""
    from .models import PriceRecord, db
    batch = []
    for r in rows:
        if r.get("id") and (r.get("price") is not None or r.get("package")):
            up, unit = normalized_price(r.get("package"))
            batch.append(dict(product_id=r["id"], price=r.get("price"), package=r.get("package"), unit_price=up,
                              unit=unit, source=(r.get("price_source") or "Imported dataset")[:120],
                              price_date=r.get("price_updated")))
    db.session.bulk_insert_mappings(PriceRecord, batch)
    return len(batch)


def delete_history(product_ids):
    """Rows that belong to products being deleted: price history and ingredient rows. SQLite doesn't enforce
    ON DELETE CASCADE by default, so they are removed explicitly (every product-delete path calls this)."""
    from .models import PriceRecord, ProductIngredient
    ids = list(product_ids)
    for i in range(0, len(ids), 500):
        PriceRecord.query.filter(PriceRecord.product_id.in_(ids[i:i + 500])).delete(synchronize_session=False)
        ProductIngredient.query.filter(ProductIngredient.product_id.in_(ids[i:i + 500])).delete(synchronize_session=False)
