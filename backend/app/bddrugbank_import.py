"""BDDrugBank v1.0.0 — the primary medicine catalogue (free-first data policy).

Source: Mazumder SH, "BDDrugBank: A curated corpus of 24,725 medicines marketed in Bangladesh", Zenodo,
doi:10.5281/zenodo.20749707, version 1.0.0, licence CC BY 4.0. It is a snapshot of medex.com.bd taken on
2025-09-27 ("isDerivedFrom medex.com.bd"); its README asks users to comply with MedEx's terms. The CC BY 4.0 deposit
licence does not by itself confirm the right to redistribute the underlying MedEx label text, so:
  - every product keeps its MedEx URL, brand id and the original row (provenance);
  - the clinical label text is stored per product with license_status "review_required";
  - the import refuses to write to a non-SQLite (production) database unless --licence-reviewed is given.

    python scripts/data/download_sources.py          # downloads and checks the Zenodo zip (MD5)
    flask --app run import-bddrugbank [--dry-run]

Staging: every row is parsed and validated first (rejected rows are recorded with their reason in import_run);
only then are products upserted by (source "bddrugbank", MedEx brand id). Re-running adds nothing new.
After the import, Hugging Face rows that are the same product are marked superseded (kept, not deleted):
  - same MedEx brand id (deterministic; differences in brand/strength/form/maker are listed for review), or
  - no shared id but the same brand, strength, dosage form and manufacturer.
Different strengths, dosage forms or manufacturers are never merged.
"""
import ast
import csv
import hashlib
import io
import json
import os
import re
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import click
from flask.cli import with_appcontext

from . import catalog_import, normalize, pricing
from .models import ClinicalInfo, Generic, ImportRun, PriceRecord, Product, ProductIngredient, db

SOURCE = "bddrugbank"
SOURCE_NAME = "BDDrugBank v1.0.0 (Zenodo 10.5281/zenodo.20749707)"
LICENSE = "CC BY 4.0 (dataset); derived from medex.com.bd, label text rights under review"
DOI_URL = "https://doi.org/10.5281/zenodo.20749707"
SNAPSHOT_DATE = "2025-09-27"
PRICE_SOURCE = "BDDrugBank v1.0.0 (MedEx snapshot 2025-09-27)"
MEMBER = "medex_merged.csv"
REQUIRED = ["url", "name", "dosage_form", "generic_name", "strength", "manufacturer", "price", "therapeutic_class",
            "unit_price", "strip_price"]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_ZIP = os.path.join(ROOT, "data", "raw", "bddrugbank", "BDDrugBank_v1.0.0_zenodo.zip")
URL_ID = re.compile(r"^https://medex\.com\.bd/brands/(\d{1,9})/[^/\s]+$")
PER_UNIT_FAMILIES = {"tablet", "capsule", "suppository"}     # where the source's "unit price" is one dose unit


class BDDrugBankImportError(Exception):
    pass


def _clean(v, limit):
    return re.sub(r"\s+", " ", (v or "").strip())[:limit]


def _money(v):
    v = (v or "").replace(",", "").strip()
    try:
        x = float(v)
    except ValueError:
        return None
    return x if x > 0 else None


def stage(text):
    """Parse and validate. Returns (staged rows, rejected [(row number, reason)])."""
    csv.field_size_limit(50_000_000)
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
    if missing:
        raise BDDrugBankImportError(f"Not the BDDrugBank master table: missing column(s) {', '.join(missing)}")
    staged, rejected, seen = [], [], set()
    for n, r in enumerate(reader, start=2):
        m = URL_ID.match((r.get("url") or "").strip())
        why = ("no MedEx brand URL" if not m else "no brand name" if not (r.get("name") or "").strip()
               else "no generic name" if not normalize.split_generic(r.get("generic_name"))
               else "no dosage form" if not (r.get("dosage_form") or "").strip()
               else "no manufacturer" if not (r.get("manufacturer") or "").strip()
               else "duplicate MedEx brand id" if m.group(1) in seen else None)
        if why:
            rejected.append((n, why))
            continue
        seen.add(m.group(1))
        try:
            price_raw = ast.literal_eval(r["price"]) if (r.get("price") or "").strip() else {}
        except (ValueError, SyntaxError):
            price_raw = {}
        staged.append({"medex_id": m.group(1), "row": r, "price_raw": price_raw})
    return staged, rejected


def _package(form, unit, strip):
    """Package text the existing price parser understands. The source gives no pack sizes, so for liquids, creams,
    injections ... its "unit price" is a pack price of unknown size and is not converted to a per-ml price."""
    if unit is None:
        return None
    fam = normalize.norm_form(form)["family"]
    if fam in PER_UNIT_FAMILIES:
        return f"Unit Price: ৳ {unit:.2f}" + (f",(strip: ৳ {strip:.2f})" if strip else "")
    return f"Pack price: ৳ {unit:.2f} (pack size not given in source)"


def import_bddrugbank(text, *, file="", sha256="", retrieved_at="", triggered_by="cli", dry_run=False):
    run = ImportRun(source=SOURCE_NAME, kind="bddrugbank", file=file, sha256=sha256, revision="1.0.0",
                    triggered_by=triggered_by)
    db.session.add(run)
    db.session.commit()
    rid = run.id
    try:
        staged, rejected = stage(text)
        counts = _apply(staged, retrieved_at or SNAPSHOT_DATE)
        counts.update(supersede_hf())
        db.session.flush()
        counts.update(carry_hf_prices())
        counts.update(rows_read=len(staged) + len(rejected), rows_rejected=len(rejected))
        reasons = Counter(why for _, why in rejected)
        counts.update({f"rejected_{k.replace(' ', '_')}": v for k, v in reasons.items()})
        if dry_run:
            db.session.rollback()
        run = db.session.get(ImportRun, rid)
        run.counts = counts
        run.errors = [f"row {n}: {why}" for n, why in rejected][:500]
        run.status, run.finished = ("dry-run" if dry_run else "ok"), datetime.now()
        db.session.commit()
        return run
    except Exception as e:
        db.session.rollback()
        run = db.session.get(ImportRun, rid)
        run.status, run.finished, run.errors = "failed", datetime.now(), [str(e)[:500]]
        db.session.commit()
        if isinstance(e, BDDrugBankImportError):
            raise
        raise BDDrugBankImportError(f"Import failed and was rolled back: {e}") from e


def _apply(staged, retrieved_at):
    now = datetime.now()
    c = Counter()
    hf_type = dict(db.session.query(Product.source_id, Product.type).filter(Product.source == catalog_import.HF_SOURCE))
    generic_ids = dict(db.session.query(Generic.name_key, Generic.id))
    new_generics = {}
    for s in staged:
        for ing in normalize.split_generic(s["row"]["generic_name"]):
            k = catalog_import.name_key(ing)
            if k not in generic_ids and k not in new_generics:
                new_generics[k] = dict(name=_clean(ing, 255), name_key=k[:255], source=SOURCE_NAME)
    if new_generics:
        batch = list(new_generics.values())
        db.session.bulk_insert_mappings(Generic, batch, return_defaults=True)
        generic_ids.update({g["name_key"]: g["id"] for g in batch})
    c["generics_new"] = len(new_generics)

    existing = {sid: (pid, raw) for pid, sid, raw in
                db.session.query(Product.id, Product.source_id, Product.raw).filter(Product.source == SOURCE)}
    inserts, updates = [], []
    for s in staged:
        r = s["row"]
        unit, strip = _money(r.get("unit_price")), _money(r.get("strip_price"))
        package = _package(r["dosage_form"], unit, strip)
        fields = dict(source=SOURCE, source_id=s["medex_id"], brand=_clean(r["name"], 120),
                      generic=_clean(r["generic_name"], 255), strength=_clean(r["strength"], 120),
                      form=_clean(r["dosage_form"], 80), maker=_clean(r["manufacturer"], 120),
                      type=(hf_type.get(s["medex_id"]) or "")[:20], therapeutic_class=_clean(r["therapeutic_class"], 255) or None,
                      price=unit, package=package, price_source=PRICE_SOURCE if unit is not None else None,
                      price_updated=SNAPSHOT_DATE if unit is not None else None, source_url=r["url"].strip()[:255],
                      slug=r["url"].rstrip("/").rsplit("/", 1)[-1][:120], retrieved_at=retrieved_at[:25],
                      raw={k: v for k, v in r.items() if k not in ClinicalInfo.FIELDS}, is_demo=False,
                      dgda_status="unverified")
        s["fields"] = fields
        if s["medex_id"] not in existing:
            inserts.append({**fields, "imported_at": now})
        elif existing[s["medex_id"]][1] != fields["raw"]:
            updates.append({**fields, "id": existing[s["medex_id"]][0], "imported_at": now})
        else:
            c["products_unchanged"] += 1
    if inserts:
        db.session.bulk_insert_mappings(Product, inserts, return_defaults=True)
    old_pkg = {}
    if updates:
        ids = [u["id"] for u in updates]
        old_pkg = dict(db.session.query(Product.id, Product.package).filter(Product.id.in_(ids)))
        db.session.bulk_update_mappings(Product, updates)
        for i in range(0, len(ids), 500):
            ProductIngredient.query.filter(ProductIngredient.product_id.in_(ids[i:i + 500])).delete(synchronize_session=False)
            ClinicalInfo.query.filter(ClinicalInfo.product_id.in_(ids[i:i + 500])).delete(synchronize_session=False)
    c["products_new"], c["products_updated"] = len(inserts), len(updates)
    by_id = {p["source_id"]: p for p in inserts + updates}

    ing_rows, price_rows, info_rows = [], [], []
    for s in staged:
        p = by_id.get(s["medex_id"])
        if not p:
            continue
        r = s["row"]
        parts = normalize.split_generic(p["generic"])
        if len(parts) > 1:
            c["combination_products"] += 1
        st = normalize.parse_strength(p["strength"], len(parts))
        c[f"strength_{st['status']}"] += 1
        for pos, ing in enumerate(parts):
            _, salt = normalize.salt_moiety(normalize.strip_notes(ing)[0])
            val = st["values"][pos] if st["status"] == "parsed" else (None, None)
            ing_rows.append(dict(product_id=p["id"], position=pos, source_name=_clean(ing, 255),
                                 generic_id=generic_ids.get(catalog_import.name_key(ing)), salt=salt[:60] or None,
                                 strength_value=val[0], strength_unit=val[1], per=(st["per"] or "")[:40] or None))
        texts = {f: (r.get(f) or "").strip() or None for f in ClinicalInfo.FIELDS}
        if any(texts.values()):
            info_rows.append(dict(product_id=p["id"], source=SOURCE_NAME, source_url=p["source_url"],
                                  retrieved_at=SNAPSHOT_DATE, license=LICENSE, license_status="review_required", **texts))
        if p["package"] and old_pkg.get(p["id"]) != p["package"]:
            up, unit = pricing.normalized_price(p["package"])
            price_rows.append(dict(product_id=p["id"], price=p["price"], package=p["package"], unit_price=up, unit=unit,
                                   source=PRICE_SOURCE, price_date=SNAPSHOT_DATE, currency="BDT",
                                   price_kind="listed_dataset", created=now))
    db.session.bulk_insert_mappings(ProductIngredient, ing_rows)
    db.session.bulk_insert_mappings(ClinicalInfo, info_rows)
    db.session.bulk_insert_mappings(PriceRecord, price_rows)
    c.update(ingredient_rows=len(ing_rows), clinical_info_rows=len(info_rows), price_records=len(price_rows))
    groups = Counter(normalize.duplicate_key(s["fields"]["brand"], s["fields"]["strength"], s["fields"]["form"],
                                             s["fields"]["maker"]) for s in staged)
    c["suspected_duplicate_groups"] = sum(1 for v in groups.values() if v > 1)
    return dict(c)


def supersede_hf():
    """Mark Hugging Face rows that describe a BDDrugBank product as superseded (kept, never deleted)."""
    bd = {sid: (pid, b, st, f, m) for pid, sid, b, st, f, m in db.session.query(
        Product.id, Product.source_id, Product.brand, Product.strength, Product.form, Product.maker)
        .filter(Product.source == SOURCE)}
    by_key = {}
    for sid, (pid, b, st, f, m) in bd.items():
        by_key.setdefault(normalize.duplicate_key(b, st, f, m), pid)
    c = Counter()
    updates = []
    for pid, sid, b, st, f, m, sup in db.session.query(Product.id, Product.source_id, Product.brand, Product.strength,
                                                         Product.form, Product.maker, Product.superseded_by) \
            .filter(Product.source == catalog_import.HF_SOURCE):
        target, reason = None, None
        if sid in bd:
            target = bd[sid][0]
            diff = [n for n, x, y in zip(("brand", "strength", "dosage form", "manufacturer"), (b, st, f, m), bd[sid][1:])
                    if normalize.norm_name(x) != normalize.norm_name(y)]
            reason = "same MedEx brand id" + (f"; differs in {', '.join(diff)} (review)" if diff else "")
            c["hf_same_medex_id" + ("_with_differences" if diff else "")] += 1
        elif (k := normalize.duplicate_key(b, st, f, m)) in by_key:
            target, reason = by_key[k], "same brand, strength, dosage form and manufacturer"
            c["hf_same_attributes"] += 1
        else:
            c["hf_only_kept_active"] += 1
        if target != sup:
            updates.append({"id": pid, "superseded_by": target, "supersede_reason": (reason or None) and reason[:160]})
    db.session.bulk_update_mappings(Product, updates)
    return dict(c)


def carry_hf_prices():
    """BDDrugBank gives no pack size for liquids, creams, drops ... ("Pack price: ৳ 337 (pack size not given)"), so
    no per-ml price can be worked out. When the superseded Hugging Face row of the same product (same MedEx id or
    same brand/strength/form/maker, with no differences) has a usable pack text ("5 ml drop: ৳ 337"), its price
    is used instead, with its own source. Tablets keep the BDDrugBank unit price."""
    c = Counter()
    rows = (db.session.query(Product).filter(Product.source == SOURCE, Product.superseded_by.is_(None)).all())
    unusable = {p.id: p for p in rows if pricing.normalized_price(p.package)[0] is None}
    if not unusable:
        return {"prices_carried_from_hf": 0}
    olds = Product.query.filter(Product.source == catalog_import.HF_SOURCE, Product.superseded_by.isnot(None)).all()
    for h in olds:
        p = unusable.get(h.superseded_by)
        if not p or pricing.normalized_price(h.package)[0] is None:
            continue
        reason = h.supersede_reason or ""
        if "differs" in reason:
            # same MedEx id, only the company name written differently (renames, "Ltd."): the same pack when the
            # pack price is exactly the same; a different strength, form or brand is never carried over
            same_price = h.price is not None and p.price is not None and abs(pricing.first_price(h.package) - p.price) < 0.005
            if not (reason.endswith("differs in manufacturer (review)") and same_price):
                continue
        p.package, p.price = h.package, h.price
        p.price_source, p.price_updated = h.price_source, h.price_updated
        if h.price_source and "DGDA" in h.price_source:
            p.source_url, p.retrieved_at = h.source_url, h.retrieved_at
        pricing.record_price(p)
        del unusable[p.id]
        c["prices_carried_from_hf"] += 1
    c["prices_still_without_pack_size"] = len(unusable)
    return dict(c)


@click.command("carry-hf-prices")
@with_appcontext
@click.option("--dry-run", is_flag=True)
def carry_hf_prices_command(dry_run):
    """Re-use the older dataset's pack prices for BDDrugBank products whose pack size is unknown (also run by the
    BDDrugBank import)."""
    counts = carry_hf_prices()
    db.session.rollback() if dry_run else db.session.commit()
    for k, v in sorted(counts.items()):
        click.echo(f"  {k}: {v}")


def file_text(path):
    """medex_merged.csv from the Zenodo zip (or a plain CSV), with the file's SHA-256 and MANIFEST retrieval time."""
    data = open(path, "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    if path.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if MEMBER not in z.namelist():
                raise BDDrugBankImportError(f"{MEMBER} is not in {os.path.basename(path)}")
            text = z.read(MEMBER).decode("utf-8-sig")
    else:
        text = data.decode("utf-8-sig")
    retrieved = ""
    manifest = os.path.join(ROOT, "data", "raw", "MANIFEST.json")
    if os.path.exists(manifest):
        retrieved = next((e.get("retrieved_at", "") for e in json.loads(Path(manifest).read_text(encoding="utf-8")).values()
                          if e.get("sha256") == sha), "")
    return text, sha, retrieved


@click.command("import-bddrugbank")
@with_appcontext
@click.argument("path", required=False, default=DEFAULT_ZIP)
@click.option("--dry-run", is_flag=True, help="Validate and count everything, then roll back")
@click.option("--licence-reviewed", is_flag=True,
              help="Required for a non-SQLite (production) database: a person has reviewed the MedEx-derived content rights")
def import_bddrugbank_command(path, dry_run, licence_reviewed):
    """Import or update BDDrugBank v1.0.0 (primary catalogue), then mark duplicate HF rows as superseded."""
    if db.engine.dialect.name != "sqlite" and not licence_reviewed and not dry_run:
        raise click.ClickException("BDDrugBank is derived from medex.com.bd and its label-text rights need a human "
                                   "review before it goes into a production database. Re-run with --licence-reviewed "
                                   "once that review is done.")
    if not os.path.exists(path):
        raise click.ClickException(f"{path} not found. Run: python scripts/data/download_sources.py")
    try:
        text, sha, retrieved = file_text(path)
        run = import_bddrugbank(text, file=os.path.basename(path), sha256=sha, retrieved_at=retrieved, dry_run=dry_run)
    except BDDrugBankImportError as e:
        raise click.ClickException(str(e))
    click.echo(f"Import run {run.id}: {run.status}")
    for k, v in sorted((run.counts or {}).items()):
        click.echo(f"  {k}: {v}")
    for e in (run.errors or [])[:10]:
        click.echo(f"  ! {e}")
