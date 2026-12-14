"""Hybrid medicine catalogue: the existing dataset stays the base and is updated only from verified MedEx pages.

    run(limit=..., new_ids=..., dry_run=...)   one paced sync run; returns the SyncRun row with its counts

What a run does with each catalogue product (oldest attempt first, never-tried first):
  1. verified match     MedEx page agrees on brand + strength + dosage form (+ generic and manufacturer when both
                        state them, see service.verify) -> price updated, old price kept in the price history,
                        blank fields filled. A price that did not change is only confirmed (no new history row).
  2. not found          no MedEx page known, page gone (404) or the page is another product -> record left exactly
                        as it is. It is NOT marked unavailable or discontinued.
  3. new medicine       a MedEx brand id not in the catalogue (given by the operator, or from the CC-BY id table)
                        is added only if every identifying field and a price are present and no product with the
                        same brand + strength + form + manufacturer (or the same MedEx id) exists.
  4. incomplete or      no readable price, a zero/negative amount, a price in another unit (per tablet vs per ml)
     suspicious data    or a change of more than SUSPICIOUS_FACTOR times -> nothing is written; held for review.

Never: delete a record, blank or zero a price, overwrite a field with an empty value, update a product the page
does not verify against, or modify a dataset file (data/raw, the bundled training/evaluation data): only database
rows are written.

Access: nothing is requested unless MedEx's written consent is recorded (medex.configured()). The client keeps its
minimum interval between requests; a CAPTCHA / security check ends the run at once (client.get then pauses all
lookups for 30 minutes). It is never solved or worked around. MAX_CONSECUTIVE_FAILURES network errors in a row also
end the run. Each product is committed on its own, so a run that stops keeps what it finished and the next run
continues from the products not yet tried.
"""
import logging
import os
from datetime import datetime

import click
from flask.cli import with_appcontext

from ... import normalize, pricing
from ...models import PriceRecord, Product, SyncRun, db
from . import SOURCE, SOURCE_NAME, client, configured
from .exceptions import MedexError
from .parser import parse_brand_page
from .service import ID_SOURCES, KIND, _brand_ids, brand_path, verify

log = logging.getLogger(__name__)

SUSPICIOUS_FACTOR = 5.0            # a listed price rarely moves 5x between two looks: held for review instead
MAX_CONSECUTIVE_FAILURES = 3
DETAILS_CAP = 500
STATUS_LABELS = {"original": "Original dataset", "scraped_update": "Original dataset, price updated from MedEx",
                 "scraped_new": "Added from MedEx"}

# outcome -> report bucket
MATCHED = ("updated", "unchanged", "incomplete", "suspicious")
UNMATCHED = ("no_page", "not_found", "mismatch")
FAILED = ("unreachable", "http_error", "parse_error", "error", "blocked")


class _Stop(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


def _iso(now):
    return now.isoformat(timespec="seconds")


def _fit_package(package):
    """Product.package holds 255 characters: cut at a whole pack entry, never in the middle of an amount."""
    if len(package) <= 255:
        return package
    return package[:255].rsplit(",", 1)[0]


def check_price(product, page):
    """(package, problem): problem is None when the page's price may replace the stored one, else
    "incomplete" (no readable price) or "suspicious" (with the reason)."""
    package = _fit_package(page.package_text())
    up, unit = pricing.normalized_price(package)
    first = pricing.first_price(package)
    if up is None or first is None:
        return package, ("incomplete", "the page shows no readable price")
    if up <= 0 or first <= 0 or any(p.price <= 0 for p in page.packs):
        return package, ("suspicious", "a listed amount is zero or negative")
    if product is not None:
        old_up, old_unit = pricing.normalized_price(product.package)
        if old_up is not None and old_unit and unit != old_unit:
            return package, ("suspicious", f"price unit changed ({old_unit} -> {unit})")
        if old_up and (up / old_up > SUSPICIOUS_FACTOR or old_up / up > SUSPICIOUS_FACTOR):
            return package, ("suspicious", f"price changed from {old_up:g} to {up:g} per {unit}")
    return package, None


def _history(product, package, now):
    """Price history row (also the MedEx quote cache, see service._cached)."""
    up, unit = pricing.normalized_price(package)
    db.session.add(PriceRecord(product_id=product.id, price=pricing.first_price(package), package=package,
                               unit_price=up, unit=unit, source=SOURCE_NAME, price_date=now.date().isoformat(),
                               currency="BDT", price_kind=KIND, created=now))


def apply_page(product, page, url, now, dry_run=False):
    """Case 1 / 4 for a page already fetched. Returns (outcome, note). Writes only when the outcome is
    "updated" or "unchanged" and dry_run is off."""
    bad = verify(page, product)
    if bad:
        return "mismatch", "differs in " + ", ".join(bad)
    package, problem = check_price(product, page)
    if problem:
        return problem
    fills = {a: v for a, v in (("maker", page.manufacturer), ("form", page.dosage_form), ("strength", page.strength))
             if v and not (getattr(product, a) or "").strip()}
    same = (product.package or "") == package and product.price == pricing.first_price(package)
    if dry_run:
        return ("unchanged" if same else "updated"), ""
    for a, v in fills.items():
        setattr(product, a, v[:120] if a != "form" else v[:80])
    if not product.source_url:
        product.source_url = url[:255]
    if same:
        # the stored price is still what MedEx lists: confirm it, no new history row unless the source changes
        if product.price_source != SOURCE_NAME:
            product.price_source, product.price_updated = SOURCE_NAME, now.date().isoformat()
            _history(product, package, now)
        else:
            product.price_updated = now.date().isoformat()
        return "unchanged", ""
    pricing.record_price(product)          # the old price stays in the history (older imports may lack a row)
    old = product.package
    product.package, product.price = package, pricing.first_price(package)
    product.price_source, product.price_updated = SOURCE_NAME, now.date().isoformat()
    product.last_price_update = _iso(now)
    if (product.data_status or "original") == "original":
        product.data_status = "scraped_update"
    _history(product, package, now)
    return "updated", f"was: {old or 'no price'}"


def _fetch(path):
    """(url, page) or raises MedexError. A CAPTCHA or a missing authorization ends the whole run."""
    try:
        url, html = client.get(path)
        return url, parse_brand_page(html, url)
    except MedexError as e:
        if e.code in ("blocked", "not_authorized"):
            raise _Stop("stopped_blocked" if e.code == "blocked" else "not_authorized") from e
        raise


def sync_product(product, now, dry_run=False):
    """One catalogue product. Returns (outcome, note). The record is never removed or blanked."""
    path = brand_path(product)
    if not path:
        return "no_page", "no MedEx brand id known"
    try:
        url, page = _fetch(path)
    except MedexError as e:
        return e.code, str(e)
    return apply_page(product, page, url, now, dry_run)


def _same_product(page):
    """Existing active product the page describes: same brand + strength + form + manufacturer, or a product
    that verify() accepts. Used so a new MedEx id never duplicates a catalogue record."""
    key = normalize.duplicate_key(page.brand, page.strength, page.dosage_form, page.manufacturer)
    for p in Product.active().filter(db.func.lower(Product.brand) == page.brand.strip().lower()).limit(200):
        if normalize.duplicate_key(p.brand, p.strength, p.form, p.maker) == key or not verify(page, p):
            return p
    return None


def add_new(brand_id, now, dry_run=False):
    """Case 3 for one MedEx brand id. Returns (outcome, note, product_or_None)."""
    bid = str(brand_id).strip()
    if not bid.isdigit():
        return "rejected", "not a MedEx brand id", None
    have = Product.query.filter(Product.source.in_(ID_SOURCES), Product.source_id == bid).first()
    if have:
        return "duplicate", f"already in the catalogue (product {have.id})", have
    try:
        url, page = _fetch(f"/brands/{bid}")
    except MedexError as e:
        return e.code, str(e), None
    missing = [f for f, v in (("brand", page.brand), ("generic", page.generic), ("strength", page.strength),
                              ("dosage form", page.dosage_form), ("manufacturer", page.manufacturer)) if not v]
    if missing:
        return "incomplete", "missing " + ", ".join(missing), None
    package, problem = check_price(None, page)
    if problem:
        return problem[0], problem[1], None
    dup = _same_product(page)
    if dup:
        return "duplicate", f"same medicine as product {dup.id}", dup
    if dry_run:
        return "added", "", None
    kin = Product.active().filter(Product.generic.isnot(None)).filter(
        db.func.lower(Product.generic) == page.generic.strip().lower(), Product.type.isnot(None)).first()
    p = Product(source=SOURCE, source_id=bid, brand=page.brand[:120], generic=page.generic[:255],
                strength=page.strength[:120], form=page.dosage_form[:80], maker=page.manufacturer[:120],
                type=kin.type if kin else None,        # not shown on the page: copied only from the same generic
                package=package, price=pricing.first_price(package), price_source=SOURCE_NAME,
                price_updated=now.date().isoformat(), source_url=url[:255], retrieved_at=_iso(now), imported_at=now,
                raw={"medex_brand_id": bid, "brand": page.brand, "generic": page.generic, "strength": page.strength,
                     "dosage_form": page.dosage_form, "manufacturer": page.manufacturer, "package": package},
                is_demo=False, data_status="scraped_new", last_price_update=_iso(now), last_scrape_attempt=_iso(now),
                last_scrape_result="added")
    db.session.add(p)
    db.session.flush()
    _history(p, package, now)
    return "added", "", p


def known_new_ids(limit=None):
    """MedEx brand ids in the CC-BY id table that no catalogue product carries yet."""
    have = {sid for (sid,) in db.session.query(Product.source_id).filter(Product.source.in_(ID_SOURCES))}
    ids = sorted({str(v) for v in _brand_ids().values()} - have, key=int)
    return ids[:limit] if limit else ids


def _queue(limit):
    """Products to look at: real (not demo), not superseded, never-tried first, then the longest ago."""
    q = (Product.active().filter(Product.is_demo.isnot(True))
         .filter(db.or_(Product.last_scrape_result.is_(None), Product.last_scrape_result != "no_page"))
         .order_by(Product.last_scrape_attempt.is_(None).desc(), Product.last_scrape_attempt, Product.id))
    return [pid for (pid,) in q.with_entities(Product.id).limit(limit * 20 + 100)]


def original_total():
    return Product.active().filter(Product.is_demo.isnot(True),
                                   db.or_(Product.data_status.is_(None), Product.data_status != "scraped_new")).count()


def run(limit=10, new_ids=(), dry_run=False, trigger="cli", now=None):
    """One sync run over at most `limit` existing products (each one MedEx request) plus the given new ids.
    Returns the saved SyncRun (in a dry run nothing else is written)."""
    now = now or datetime.now()
    counts = {k: 0 for k in ("total_original", "attempted", "matched", "updated", "unchanged", "unmatched",
                             "held_for_review", "failed", "new_checked", "new_added", "new_duplicates",
                             "new_rejected")}
    counts["unmatched_by_reason"] = {k: 0 for k in UNMATCHED}
    counts["total_original"] = original_total()
    details = []
    rec = SyncRun(started=now, trigger=trigger, dry_run=dry_run)
    if not configured():
        rec.status, rec.finished, rec.counts, rec.details = "not_authorized", datetime.now(), counts, []
        db.session.add(rec)
        db.session.commit()
        return rec

    def note(kind, pid, brand, outcome, text):
        if len(details) < DETAILS_CAP:
            details.append({"kind": kind, "product_id": pid, "brand": brand, "outcome": outcome, "note": text})

    status, fails = "done", 0
    try:
        for pid in _queue(limit):
            if counts["attempted"] >= limit:
                break
            p = db.session.get(Product, pid)
            try:
                outcome, text = sync_product(p, now, dry_run)
            except _Stop:
                raise
            except Exception as e:             # anything unexpected: the product is left as it was
                db.session.rollback()
                log.exception("MedEx sync failed for product %s", pid)
                p, outcome, text = db.session.get(Product, pid), "error", type(e).__name__
            if outcome != "no_page":
                counts["attempted"] += 1
            if outcome in MATCHED:
                counts["matched"] += 1
            if outcome == "updated":
                counts["updated"] += 1
            elif outcome == "unchanged":
                counts["unchanged"] += 1
            elif outcome in ("incomplete", "suspicious"):
                counts["held_for_review"] += 1
            elif outcome in UNMATCHED:
                counts["unmatched"] += 1
                counts["unmatched_by_reason"][outcome] += 1
            else:
                counts["failed"] += 1
            fails = fails + 1 if outcome in ("unreachable", "http_error", "error") else 0
            if not dry_run and p is not None:
                if outcome != "no_page":
                    p.last_scrape_attempt = _iso(now)
                p.last_scrape_result = outcome
                db.session.commit()
            if outcome not in ("unchanged",):
                note("existing", pid, p.brand if p else "", outcome, text)
            if fails >= MAX_CONSECUTIVE_FAILURES:
                status = "stopped_failures"
                break
        if status == "done":
            for bid in new_ids:
                counts["new_checked"] += 1
                try:
                    outcome, text, p = add_new(bid, now, dry_run)
                except _Stop:
                    raise
                except Exception as e:
                    db.session.rollback()
                    log.exception("MedEx sync could not add brand %s", bid)
                    outcome, text, p = "error", type(e).__name__, None
                key = {"added": "new_added", "duplicate": "new_duplicates"}.get(outcome, "new_rejected")
                counts[key] += 1
                if outcome in FAILED:
                    counts["failed"] += 1
                if not dry_run:
                    db.session.commit()
                note("new", p.id if p is not None else None, f"MedEx brand {bid}", outcome, text)
    except _Stop as s:
        db.session.rollback()
        status = s.status
        log.warning("MedEx sync stopped: %s", status)
    rec.status, rec.finished, rec.counts, rec.details = status, datetime.now(), counts, details
    db.session.add(rec)
    db.session.commit()
    return rec


def summary_lines(rec):
    c = rec.counts or {}
    u = c.get("unmatched_by_reason", {})
    return [f"Run {rec.id} ({'dry run, nothing written' if rec.dry_run else 'applied'}): {rec.status}",
            f"  Total original records:   {c.get('total_original', 0)}",
            f"  Looked up on MedEx:       {c.get('attempted', 0)}",
            f"  Matched (verified):       {c.get('matched', 0)}",
            f"  Updated:                  {c.get('updated', 0)}  (unchanged: {c.get('unchanged', 0)})",
            f"  Held for review:          {c.get('held_for_review', 0)}  (incomplete or suspicious, not written)",
            f"  Unmatched (left as is):   {c.get('unmatched', 0)}  (no page known {u.get('no_page', 0)}, "
            f"not on MedEx {u.get('not_found', 0)}, different product {u.get('mismatch', 0)})",
            f"  New medicines added:      {c.get('new_added', 0)}  (checked {c.get('new_checked', 0)}, "
            f"duplicates {c.get('new_duplicates', 0)}, rejected {c.get('new_rejected', 0)})",
            f"  Failed:                   {c.get('failed', 0)}"]


# ---------- scheduling ----------
def schedule_config():
    """The scheduled run (Vercel cron -> /api/cron/medex-sync) is off unless MEDEX_SYNC_ENABLED=1, on top of the
    written-consent gate. MEDEX_SYNC_BATCH products per run (default 10, at most 50)."""
    try:
        batch = int(os.environ.get("MEDEX_SYNC_BATCH", "10"))
    except ValueError:
        batch = 10
    return {"enabled": os.environ.get("MEDEX_SYNC_ENABLED") == "1", "authorized": configured(),
            "batch": max(1, min(batch, 50))}


# ---------- CLI ----------


@click.command("sync-medex")
@click.option("--limit", default=10, show_default=True, help="Existing products to look up (one MedEx request each).")
@click.option("--new-ids", default="", help="Comma-separated MedEx brand ids to add as new medicines.")
@click.option("--new-from-id-table", default=0, show_default=True,
              help="Also try this many MedEx brand ids from the CC-BY id table that the catalogue lacks.")
@click.option("--dry-run", is_flag=True, help="Fetch and compare, but write nothing to the catalogue.")
@with_appcontext
def sync_medex_command(limit, new_ids, new_from_id_table, dry_run):
    """Update the catalogue from verified MedEx pages (needs MEDEX_AUTHORIZED=1 and MEDEX_CONSENT_REF)."""
    ids = [x.strip() for x in new_ids.split(",") if x.strip()]
    if new_from_id_table:
        ids += [i for i in known_new_ids(new_from_id_table) if i not in ids]
    rec = run(limit=max(0, limit), new_ids=ids, dry_run=dry_run, trigger="cli")
    for line in summary_lines(rec):
        click.echo(line)
    if rec.status == "not_authorized":
        click.echo("Nothing was requested: MedEx's written consent is not recorded (MEDEX_AUTHORIZED, MEDEX_CONSENT_REF).")
    elif rec.status == "stopped_blocked":
        click.echo("MedEx answered with a security check (CAPTCHA). The run stopped; it is not bypassed.")
