"""Business logic: catalogue product -> PriceQuote, with a database cache and the catalogue as fallback.

  quote(product)            the best listed price we may use: a MedEx price (fresh or cached) when authorized,
                            otherwise the catalogue's own listed price. Never invents a price.
  candidates(name, ...)     catalogue products a written name could mean, scored on brand + strength + form +
                            generic + manufacturer; several equally good ones are all returned, not guessed.

Cache: every MedEx price is stored as a PriceRecord(price_kind="medex"); PriceRecord.created is fetched_at. A
record younger than MEDEX_CACHE_DAYS is used without a request. Concurrent lookups of one product share a lock, so
the same page is fetched once.
"""
import logging
import math
import threading
from datetime import date, datetime, timedelta

from ... import pricing
from ...models import PRICE_SNAPSHOT_SOURCE, PriceRecord, Product, db, price_status
from . import SOURCE_NAME, client, config, configured
from .exceptions import MedexError
from .normalizer import brand_key, form_key, generic_key, maker_head, maker_key, name_key, strength_key
from .parser import parse_brand_page, parse_prices
from .schemas import PriceQuote

log = logging.getLogger(__name__)
KIND = "medex"
_locks = {}
_locks_guard = threading.Lock()


def _lock(pid):
    with _locks_guard:
        return _locks.setdefault(pid, threading.Lock())


# ---------- matching ----------
def verify(page, product):
    """A MedEx page belongs to a catalogue product only if brand AND strength AND dosage form agree, plus generic and
    manufacturer when both sides state them (bracketed notes, spacing and company renames tolerated). Returns the list of fields that disagree ([] = match)."""
    bad = []
    if brand_key(page.brand) != brand_key(product.brand):
        bad.append("brand")
    if strength_key(page.strength) != strength_key(product.strength) or (product.strength and not page.strength):
        bad.append("strength")                 # both blank (herbal syrups) is a match; one blank is not
    if page.dosage_form and product.form and form_key(page.dosage_form) != form_key(product.form):
        bad.append("dosage_form")
    if page.generic and product.generic and generic_key(page.generic) != generic_key(product.generic):
        bad.append("generic")
    if page.manufacturer and product.maker and maker_head(page.manufacturer) != maker_head(product.maker):
        bad.append("manufacturer")
    return bad


def candidates(name, strength=None, form=None, generic=None, maker=None, limit=8):
    """Products with this brand name, best first. Returns (top, all_scored): `top` holds every product sharing the
    best score, so a caller can see when the written details don't single one out."""
    n = (name or "").strip()
    if len(n) < 2:
        return [], []
    rows = Product.active().filter(db.func.lower(Product.brand) == n.lower()).limit(200).all()
    if not rows:
        return [], []

    from ...routes import _form_word              # prescription abbreviations: Tab. / Cap / Syp -> catalogue word
    fw = _form_word(form)

    def score(p):
        s = 0
        if strength and strength_key(p.strength).startswith(strength_key(strength)):
            s += 2
        if fw and fw in (p.form or "").lower():
            s += 2
        elif not fw and strength and any(f in (p.form or "").lower() for f in ("tablet", "capsule")):
            # strength written but no form ("Napa 500 mg"): a tablet/capsule, as the prescription reader assumes
            # (shown as "Priced as"). A bare brand name with no strength is still left for the patient to choose.
            s += 1
        if generic and name_key(generic) == name_key(p.generic):
            s += 1
        if maker and maker_key(maker) and maker_key(maker) == maker_key(p.maker):
            s += 1
        return s
    scored = sorted(((score(p), p) for p in rows), key=lambda x: (-x[0], x[1].id))
    best = scored[0][0]
    top = [p for s, p in scored if s == best]
    return top, [p for _, p in scored[:limit]]


def is_ambiguous(top):
    """More than one product left that differ in what changes the price (form or strength)."""
    return len({(strength_key(p.strength), form_key(p.form)) for p in top}) > 1


# ---------- quotes ----------
def _from_package(product, package, *, source, source_url, fetched_at, last_updated, status):
    up, unit = pricing.normalized_price(package)
    return PriceQuote(medicine_name=f"{product.brand} {product.strength or ''}".strip(), brand_name=product.brand,
                      generic_name=product.generic or "", strength=product.strength or "",
                      dosage_form=product.form or "", manufacturer=product.maker or "",
                      listed_price=up, price_unit=unit, pack_price=pricing.first_price(package),
                      package=package or "", source=source, source_url=source_url or "",
                      fetched_at=fetched_at or "", last_updated=last_updated or "",
                      data_status=status if up is not None else "unavailable")


def catalogue_quote(product):
    """The catalogue's own listed price (imported dataset / admin), with its source and date."""
    outdated = price_status(product.price_updated) == "outdated"
    fetched = product.retrieved_at or (product.imported_at.isoformat(timespec="seconds")
                                       if getattr(product, "imported_at", None) else "")
    return _from_package(product, product.package, source=product.price_source or PRICE_SNAPSHOT_SOURCE,
                         source_url=product.source_url, fetched_at=fetched, last_updated=product.price_updated,
                         status="stale" if outdated else "available")


def _record_quote(product, r, status):
    path = brand_path(product)
    return _from_package(product, r.package, source=r.source, source_url=config()["base"] + path if path else "",
                         fetched_at=r.created.isoformat(timespec="seconds") if r.created else "",
                         last_updated=r.price_date, status=status)


def _cached(product):
    return (PriceRecord.query.filter_by(product_id=product.id, price_kind=KIND)
            .order_by(PriceRecord.id.desc()).first())


def _fresh(r, now):
    return r and r.created and now - r.created < timedelta(days=config()["cache_days"])


_IDS = {}


def _brand_ids():
    """{brand|strength|form[|maker]: MedEx brand id} from the CC-BY HF dataset (brand_ids.json.gz). Only keys that
    point to exactly one brand id are in the file. Catalogues imported without the id (older pipeline) use it."""
    if not _IDS:
        import gzip
        import json
        from pathlib import Path
        f = Path(__file__).with_name("brand_ids.json.gz")
        if f.exists():
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                _IDS.update(json.load(fh)["ids"])
    return _IDS


ID_SOURCES = ("hf-abm", "bddrugbank", "medex")    # catalogue sources whose source_id is the MedEx brand id


def brand_path(product):
    """MedEx brand page of a catalogue product: the stored brand id, else the id table. verify() still rejects
    the page if it turns out not to be this product."""
    if product.source in ID_SOURCES and str(product.source_id or "").isdigit():
        return f"/brands/{product.source_id}"
    k = f"{name_key(product.brand)}|{strength_key(product.strength)}|{form_key(product.form)}"
    ids = _brand_ids()
    bid = ids.get(k + "|" + maker_key(product.maker)) or ids.get(k)
    return f"/brands/{bid}" if bid else None


def medex_quote(product, now=None, fetch=True):
    """(PriceQuote or None, status). Status: cached | fresh | stale | not_authorized | not_found | mismatch |
    unreachable | http_error | parse_error. None means "use the catalogue price instead"."""
    now = now or datetime.now()
    r = _cached(product)
    if _fresh(r, now):
        return _record_quote(product, r, "cached"), "cached"
    if not configured():
        return (_record_quote(product, r, "stale"), "stale") if r else (None, "not_authorized")
    path = brand_path(product)
    if not path or not fetch:
        return (_record_quote(product, r, "stale"), "stale") if r else (None, "not_found")
    with _lock(product.id):
        r = _cached(product)                       # another request may have just fetched it
        if _fresh(r, now):
            return _record_quote(product, r, "cached"), "cached"
        try:
            url, html = client.get(path)
            page = parse_brand_page(html, url)
        except MedexError as e:
            log.warning("MedEx lookup failed for product %s: %s", product.id, e)
            return (_record_quote(product, r, "stale"), "stale") if r else (None, e.code)
        bad = verify(page, product)
        if bad:
            log.warning("MedEx page %s does not match product %s (%s)", url, product.id, ", ".join(bad))
            return None, "mismatch"
        package = page.package_text()
        up, unit = pricing.normalized_price(package)
        if up is None:
            return None, "not_found"               # page has no readable price: nothing is stored or guessed
        rec = PriceRecord(product_id=product.id, price=pricing.first_price(package), package=package[:255],
                          unit_price=up, unit=unit, source=SOURCE_NAME, price_date=date.today().isoformat(),
                          currency="BDT", price_kind=KIND, created=now)
        db.session.add(rec)
        db.session.commit()
        q = _record_quote(product, rec, "fresh")
        q.source_url = url
        return q, "fresh"


def quote(product, now=None):
    """Best usable listed price: MedEx (authorized, fresh or cached) else the catalogue's listed price."""
    q, status = medex_quote(product, now)
    if q is not None and q.listed_price is not None and status in ("fresh", "cached"):
        return q, status
    return catalogue_quote(product), status


# ---------- liquids ----------
def liquid_cost(package, ml_total):
    """Fewest-Taka way to buy ml_total of a liquid from the listed bottle sizes: (bottles, bottle label, cost) or
    None when no bottle size with a price is listed. A part bottle is a whole bottle (ceil)."""
    _, packs = parse_prices(package)
    best = None
    for p in packs:
        if p.unit != "ml" or not p.size:
            continue
        n = math.ceil(ml_total / p.size - 1e-9)
        cost = round(n * p.price, 2)
        if best is None or cost < best[2]:
            best = (n, p.label, cost)
    return best
