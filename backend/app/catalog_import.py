"""Import of the Hugging Face "all-Bangladeshi-medicines" catalogue (Priority 1, Milestone 3).

    flask --app run import-hf-catalog                     # data/raw/hf/medicine.csv (from download_sources.py)
    flask --app run import-hf-catalog path/to/medicine.csv --dry-run

What it does, in one transaction:
  - checks the CSV has the expected columns, skips (and lists) rows without a brand id, brand or generic;
  - upserts products by (source, source record id = "brand id"): new rows are added, changed rows updated, unchanged
    rows left alone, so running it twice adds nothing the second time; rows missing from a newer file are only
    counted, never deleted;
  - stores the original row (`raw`), slug, retrieval time and source on each product;
  - splits each generic into ingredients (one `product_ingredient` row each, with a per-ingredient strength only when
    the strength text lines up) and creates a name-only `generic` row for new ingredients (no clinical text);
  - keeps the listed price text and adds a price-history row marked "listed in the dataset, date unknown".

Never touches users, prescriptions, medications or any other patient table. Every run is recorded in `import_run`
(file, SHA-256, revision, counts, errors), including failed and dry runs.
"""
import csv
import hashlib
import io
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import click
from flask.cli import with_appcontext

from . import normalize, pricing
from .models import Generic, ImportRun, PriceRecord, Product, ProductIngredient, db

HF_SOURCE = "hf-abm"                                     # Product.source label
HF_SOURCE_NAME = "Hugging Face all-Bangladeshi-medicines (CC-BY-2.0)"
HF_URL = "https://huggingface.co/datasets/Mahadih534/all-Bangladeshi-medicines"
HF_PRICE_SOURCE = "Listed in HF all-Bangladeshi-medicines (CC-BY-2.0); price date unknown"
HF_COLUMNS = ["brand id", "brand name", "type", "slug", "dosage form", "generic", "strength", "manufacturer",
              "package container", "Package Size"]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_PATH = os.path.join(ROOT, "data", "raw", "hf", "medicine.csv")


class CatalogImportError(Exception):
    pass


def name_key(name):
    """Same key the app already uses to find a generic's monograph (lower case, single spaces)."""
    return re.sub(r"\s+", " ", (name or "").strip().casefold())


def _clean(v, limit):
    return re.sub(r"\s+", " ", (v or "").strip())[:limit]


def parse_rows(text):
    reader = csv.DictReader(io.StringIO(text))
    cols = reader.fieldnames or []
    missing = [c for c in HF_COLUMNS if c not in cols]
    if missing:
        raise CatalogImportError(f"Not the expected HF catalogue file: missing column(s) {', '.join(missing)}")
    good, errors = [], []
    for n, r in enumerate(reader, start=2):
        bid = (r.get("brand id") or "").strip()
        if not re.fullmatch(r"\d{1,10}", bid):
            errors.append(f"row {n}: brand id '{bid}' is not a number")
            continue
        if not (r.get("brand name") or "").strip():
            errors.append(f"row {n} (brand id {bid}): no brand name")
            continue
        if not normalize.split_generic(r.get("generic")):
            errors.append(f"row {n} (brand id {bid}, {r['brand name'].strip()}): no generic / ingredient")
            continue
        good.append({c: (r.get(c) or "") for c in HF_COLUMNS})
    return good, errors


def _product_fields(r, retrieved_at):
    package = _clean(r["package container"], 255)
    return dict(source=HF_SOURCE, source_id=r["brand id"].strip(), brand=_clean(r["brand name"], 120),
                generic=_clean(r["generic"], 255), strength=_clean(r["strength"], 120), form=_clean(r["dosage form"], 80),
                maker=_clean(r["manufacturer"], 120), type=_clean(r["type"], 20) or "allopathic", package=package or None,
                price=pricing.first_price(package), price_source=HF_PRICE_SOURCE, price_updated=None,
                slug=_clean(r["slug"], 120), source_url=HF_URL, retrieved_at=retrieved_at, raw=r, is_demo=False)


def import_hf_catalog(text, *, file="", sha256="", revision="", retrieved_at="", triggered_by="cli", dry_run=False):
    """Returns the ImportRun. Raises CatalogImportError for a wrong file (nothing is changed then)."""
    run = ImportRun(source=HF_SOURCE_NAME, kind="hf_catalog", file=file, sha256=sha256, revision=revision,
                    triggered_by=triggered_by)
    db.session.add(run)
    db.session.commit()
    run_id = run.id
    try:
        rows, errors = parse_rows(text)
        counts = _apply(rows, retrieved_at or datetime.now().isoformat(timespec="seconds"))
        counts.update(rows_read=len(rows) + len(errors), rows_skipped=len(errors))
        if dry_run:
            db.session.rollback()
        run = db.session.get(ImportRun, run_id)
        run.counts, run.errors = counts, errors[:500]
        run.status, run.finished = ("dry-run" if dry_run else "ok"), datetime.now()
        db.session.commit()
        return run
    except Exception as e:
        db.session.rollback()
        run = db.session.get(ImportRun, run_id)
        run.status, run.finished, run.errors = "failed", datetime.now(), [str(e)[:500]]
        db.session.commit()
        if isinstance(e, CatalogImportError):
            raise
        raise CatalogImportError(f"Import failed and was rolled back: {e}") from e


def _apply(rows, retrieved_at):
    now = datetime.now()
    c = Counter()
    # ---- generics (one per distinct ingredient name; name only, no clinical text) ----
    generic_ids = dict(db.session.query(Generic.name_key, Generic.id))
    new_generics = {}
    for r in rows:
        for ing in normalize.split_generic(r["generic"]):
            k = name_key(ing)
            if k not in generic_ids and k not in new_generics:
                new_generics[k] = dict(name=_clean(ing, 255), name_key=k[:255], source=HF_SOURCE_NAME)
    if new_generics:
        batch = list(new_generics.values())
        db.session.bulk_insert_mappings(Generic, batch, return_defaults=True)
        generic_ids.update({g["name_key"]: g["id"] for g in batch})
    c["generics_new"] = len(new_generics)

    # ---- products: insert new, update changed, leave unchanged ----
    existing = {sid: (pid, raw) for pid, sid, raw in
                db.session.query(Product.id, Product.source_id, Product.raw).filter(Product.source == HF_SOURCE)}
    seen = set()
    inserts, updates, touched = [], [], []
    for r in rows:
        sid = r["brand id"].strip()
        if sid in seen:
            c["duplicate_brand_id_in_file"] += 1
            continue
        seen.add(sid)
        fields = _product_fields(r, retrieved_at)
        if sid not in existing:
            inserts.append({**fields, "imported_at": now})
        elif existing[sid][1] != r:
            updates.append({**fields, "id": existing[sid][0], "imported_at": now})
        else:
            c["products_unchanged"] += 1
    if inserts:
        db.session.bulk_insert_mappings(Product, inserts, return_defaults=True)
    if updates:
        old_pkg = dict(db.session.query(Product.id, Product.package).filter(Product.id.in_([u["id"] for u in updates])))
        db.session.bulk_update_mappings(Product, updates)
        ids = [u["id"] for u in updates]
        for i in range(0, len(ids), 500):
            ProductIngredient.query.filter(ProductIngredient.product_id.in_(ids[i:i + 500])).delete(synchronize_session=False)
    else:
        old_pkg = {}
    c["products_new"], c["products_updated"] = len(inserts), len(updates)
    c["products_missing_from_file"] = len(set(existing) - seen)

    # ---- ingredients and prices for new/changed products ----
    ing_rows, price_rows = [], []
    strength = Counter()
    for p in inserts + updates:
        parts = normalize.split_generic(p["generic"])
        if len(parts) > 1:
            c["combination_products"] += 1
        st = normalize.parse_strength(p["strength"], len(parts))
        strength[st["status"]] += 1
        for pos, ing in enumerate(parts):
            base, _ = normalize.strip_notes(ing)
            _, salt = normalize.salt_moiety(base)
            val = st["values"][pos] if st["status"] == "parsed" else (None, None)
            ing_rows.append(dict(product_id=p["id"], position=pos, source_name=_clean(ing, 255),
                                 generic_id=generic_ids.get(name_key(ing)), salt=salt[:60] or None,
                                 strength_value=val[0], strength_unit=val[1], per=(st["per"] or None) and st["per"][:40]))
        if p["package"] and (p["id"] not in old_pkg or old_pkg[p["id"]] != p["package"]):
            up, unit = pricing.normalized_price(p["package"])
            price_rows.append(dict(product_id=p["id"], price=p["price"], package=p["package"], unit_price=up, unit=unit,
                                   source=HF_PRICE_SOURCE, price_date=None, currency="BDT", price_kind="listed_dataset",
                                   created=now))
    db.session.bulk_insert_mappings(ProductIngredient, ing_rows)
    db.session.bulk_insert_mappings(PriceRecord, price_rows)
    c["ingredient_rows"], c["price_records"] = len(ing_rows), len(price_rows)
    c.update({f"strength_{k}": v for k, v in strength.items()})

    # suspected duplicates (same brand, strength, form, maker under different ids): counted, reviewed by admins
    groups = defaultdict(int)
    for r in rows:
        groups[normalize.duplicate_key(r["brand name"], r["strength"], r["dosage form"], r["manufacturer"])] += 1
    c["suspected_duplicate_groups"] = sum(1 for v in groups.values() if v > 1)
    return dict(c)


def file_meta(path):
    """SHA-256 of the file, plus revision / retrieval time from data/raw/MANIFEST.json when it describes this file."""
    data = open(path, "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    meta = {"sha256": sha, "revision": "", "retrieved_at": ""}
    manifest = os.path.join(ROOT, "data", "raw", "MANIFEST.json")
    if os.path.exists(manifest):
        for entry in json.loads(Path(manifest).read_text(encoding="utf-8")).values():
            if entry.get("sha256") == sha:
                meta.update(revision=entry.get("revision", ""), retrieved_at=entry.get("retrieved_at", ""))
    return data, meta


@click.command("import-hf-catalog")
@with_appcontext
@click.argument("path", required=False, default=DEFAULT_PATH)
@click.option("--dry-run", is_flag=True, help="Check and count everything, then roll back")
def import_hf_catalog_command(path, dry_run):
    """Import or update the HF all-Bangladeshi-medicines catalogue (duplicate-safe)."""
    if not os.path.exists(path):
        raise click.ClickException(f"{path} not found. Run: python scripts/data/download_sources.py")
    data, meta = file_meta(path)
    try:
        run = import_hf_catalog(data.decode("utf-8-sig"), file=os.path.basename(path), dry_run=dry_run, **meta)
    except CatalogImportError as e:
        raise click.ClickException(str(e))
    click.echo(f"Import run {run.id}: {run.status}")
    for k, v in sorted((run.counts or {}).items()):
        click.echo(f"  {k}: {v}")
    if run.errors:
        click.echo(f"  skipped rows ({len(run.errors)}):")
        for e in run.errors[:10]:
            click.echo(f"    {e}")
