"""Oushodh API adapter (https://oushodh.dev, OpenAPI 1.0.1 — saved copy: data/raw/oushodh/openapi-1.0.1.json).

Configuration (server side only, never sent to the browser):
    OUSHODH_API_KEY=oush_...                      # from https://app.oushodh.dev (paid plan)
    OUSHODH_API_BASE_URL=https://api.oushodh.dev  # optional

Without a key the adapter is "not configured": nothing is called and nothing is imported.

Used endpoints (as documented): GET /v1/meta, GET /v1/medicines (limit 1-500, cursor, updated_since, q).
Rate limits: 429 with Retry-After (per-minute or monthly quota); the client waits and retries a few times.
Terms (oushodh.dev/terms-of-use): stored copies may be synced; no resale or republishing as a data set; Oushodh's
medicine IDs must be kept (stored in product.source_id / product.oushodh_id).

    flask --app run sync-oushodh [--since 2026-11-01T00:00:00Z] [--max-pages N]
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

import click
from flask.cli import with_appcontext

from .. import normalize, pricing
from ..models import Generic, ImportRun, PriceRecord, Product, ProductIngredient, db

SOURCE = "oushodh"
SOURCE_NAME = "Oushodh API (oushodh.dev)"
DEFAULT_BASE = "https://api.oushodh.dev"
TIMEOUT = 20
MAX_RETRIES = 3


class OushodhError(Exception):
    def __init__(self, message, code=""):
        super().__init__(message)
        self.code = code


def config():
    return {"key": os.environ.get("OUSHODH_API_KEY", "").strip(),
            "base": os.environ.get("OUSHODH_API_BASE_URL", DEFAULT_BASE).rstrip("/")}


def configured():
    """Free-first policy: this paid provider runs only when an operator explicitly allows paid providers
    (ALLOW_PAID_PROVIDERS=1) AND sets a key. MediSafe never needs it: the catalogue comes from local datasets."""
    return bool(config()["key"]) and os.environ.get("ALLOW_PAID_PROVIDERS") == "1"


def _http(url, key):
    """GET url with the bearer key. Returns (status, headers, body bytes). Separate so tests can replace it."""
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json",
                                               "User-Agent": "MediSafe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


def get(path, params=None, sleep=time.sleep):
    cfg = config()
    if not cfg["key"]:
        raise OushodhError("Oushodh is disabled (paid provider; needs ALLOW_PAID_PROVIDERS=1 and OUSHODH_API_KEY)", "not_configured")
    url = cfg["base"] + path + ("?" + urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v not in (None, "")})
                                if params else "")
    for attempt in range(MAX_RETRIES + 1):
        try:
            status, headers, body = _http(url, cfg["key"])
        except Exception as e:                       # network error / timeout
            if attempt == MAX_RETRIES:
                raise OushodhError(f"Oushodh unreachable: {e}", "unreachable")
            sleep(2 ** attempt)
            continue
        if status == 429 and attempt < MAX_RETRIES:
            wait = headers.get("Retry-After") or headers.get("retry-after") or "5"
            sleep(min(float(wait) if str(wait).replace(".", "").isdigit() else 5, 60))
            continue
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except ValueError:
            raise OushodhError(f"Oushodh returned a non-JSON answer (HTTP {status})", "bad_response")
        if status >= 400:
            err = (data or {}).get("error") or {}
            raise OushodhError(f"Oushodh error {status}: {err.get('message') or 'request failed'}", err.get("code") or str(status))
        return data
    raise OushodhError("Oushodh rate limit: try again later", "rate_limited")


def status():
    """{"configured", "ok", "medicines", "last_import", "message"}: calls /v1/meta only when a key is set."""
    if not configured():
        return {"configured": False, "ok": False,
                "message": "Disabled: optional paid provider, not used (free-first data policy)."}
    try:
        m = get("/v1/meta")
        return {"configured": True, "ok": True, "medicines": m.get("medicines"), "last_import": m.get("last_import"),
                "id_profile": m.get("id_profile"), "message": None}
    except OushodhError as e:
        return {"configured": True, "ok": False, "message": str(e)}


def iter_medicines(updated_since=None, limit=500, max_pages=None, sleep=time.sleep):
    cursor, pages = None, 0
    while True:
        page = get("/v1/medicines", {"limit": limit, "cursor": cursor, "updated_since": updated_since}, sleep=sleep)
        for m in page.get("items") or []:
            yield m
        pages += 1
        cursor = page.get("next")
        if not cursor or (max_pages and pages >= max_pages):
            return


def to_product(m):
    """Oushodh Medicine -> Product fields. Unknown values stay empty; nothing is filled in."""
    last = (m.get("last_updated") or "")[:25]
    price_per = m.get("price_per") or ""
    package = (f"{price_per}: ৳ {m['price']:.2f}" if m.get("price") is not None and price_per else (m.get("size") or ""))[:255]
    return dict(source=SOURCE, source_id=str(m.get("id") or "")[:20], oushodh_id=str(m.get("uuid") or "")[:64],
                brand=(m.get("brand") or m.get("product_name") or "")[:120], generic=(m.get("generic_name") or "")[:255],
                strength=(m.get("strength") or "")[:120], form=(m.get("dosage_form") or "")[:80],
                maker=(m.get("manufacturer") or "")[:120], type=(m.get("medicine_type") or "allopathic")[:20],
                price=m.get("price"), package=package or None,
                price_source=(f"Oushodh ({m['price_source']})" if m.get("price_source") else "Oushodh")[:120],
                price_updated=last[:10] or None, source_url=(m.get("source_url") or "")[:255] or None, retrieved_at=last,
                dgda_status="listed_oushodh" if m.get("dgda_listed") else "unverified", raw=m, is_demo=False)


def sync(updated_since=None, max_pages=None, triggered_by="cli", sleep=time.sleep):
    """Upsert Oushodh medicines as products (source "oushodh"), with price history and ingredients."""
    run = ImportRun(source=SOURCE_NAME, kind="oushodh", file="/v1/medicines", revision=updated_since or "",
                    triggered_by=triggered_by)
    db.session.add(run)
    db.session.commit()
    rid = run.id
    counts = {"products_new": 0, "products_updated": 0, "products_unchanged": 0, "skipped": 0, "price_records": 0}
    errors = []
    try:
        existing = {sid: pid for pid, sid in db.session.query(Product.id, Product.source_id).filter(Product.source == SOURCE)}
        generic_ids = dict(db.session.query(Generic.name_key, Generic.id))
        now = datetime.now()
        for m in iter_medicines(updated_since, max_pages=max_pages, sleep=sleep):
            f = to_product(m)
            if not f["source_id"] or not f["brand"]:
                counts["skipped"] += 1
                errors.append(f"medicine without id or brand: {str(m)[:120]}")
                continue
            p = db.session.get(Product, existing[f["source_id"]]) if f["source_id"] in existing else None
            if p and p.raw == m:
                counts["products_unchanged"] += 1
                continue
            if not p:
                p = Product(imported_at=now)
                db.session.add(p)
                counts["products_new"] += 1
            else:
                counts["products_updated"] += 1
                ProductIngredient.query.filter_by(product_id=p.id).delete()
            for k, v in f.items():
                setattr(p, k, v)
            p.imported_at = now
            db.session.flush()
            existing[f["source_id"]] = p.id
            parts = normalize.split_generic(p.generic)
            st = normalize.parse_strength(p.strength, len(parts))
            for pos, ing in enumerate(parts):
                key = " ".join(ing.casefold().split())
                if key not in generic_ids:
                    g = Generic(name=ing[:255], name_key=key[:255], source=SOURCE_NAME)
                    db.session.add(g)
                    db.session.flush()
                    generic_ids[key] = g.id
                val = st["values"][pos] if st["status"] == "parsed" else (None, None)
                db.session.add(ProductIngredient(product_id=p.id, position=pos, source_name=ing[:255],
                                                 generic_id=generic_ids[key], strength_value=val[0], strength_unit=val[1],
                                                 per=(st["per"] or "")[:40] or None,
                                                 salt=normalize.salt_moiety(normalize.strip_notes(ing)[0])[1][:60] or None))
            if p.price is not None:
                up, unit = pricing.normalized_price(p.package)
                db.session.add(PriceRecord(product_id=p.id, price=p.price, package=p.package, unit_price=up, unit=unit,
                                           source=p.price_source, price_date=p.price_updated, currency="BDT",
                                           price_kind="oushodh"))
                counts["price_records"] += 1
        run = db.session.get(ImportRun, rid)
        run.status, run.finished, run.counts, run.errors = "ok", datetime.now(), counts, errors[:500]
        db.session.commit()
        return run
    except Exception as e:
        db.session.rollback()
        run = db.session.get(ImportRun, rid)
        run.status, run.finished, run.counts, run.errors = "failed", datetime.now(), counts, [str(e)[:500]]
        db.session.commit()
        raise


@click.command("sync-oushodh")
@with_appcontext
@click.option("--since", default=None, help="Only medicines changed since this time, e.g. 2026-11-01T00:00:00Z")
@click.option("--max-pages", default=None, type=int, help="Stop after this many pages (500 medicines each)")
def sync_oushodh_command(since, max_pages):
    """Sync medicines from the Oushodh API (needs OUSHODH_API_KEY)."""
    if not configured():
        raise click.ClickException("Oushodh is disabled: it is an optional paid provider (free-first policy). "
                                   "Set ALLOW_PAID_PROVIDERS=1 and OUSHODH_API_KEY only if a licence is obtained.")
    try:
        run = sync(since, max_pages)
    except OushodhError as e:
        raise click.ClickException(str(e))
    click.echo(f"Import run {run.id}: {run.status} {run.counts}")
