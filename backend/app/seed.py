"""Medicine reference data: import pipeline, legacy clean-up and the labelled demo catalogue.

The previous MedEx/DGDA and DDInter datasets were removed. New datasets are loaded with:

    flask --app run import-catalog --products products.csv --generics generics.csv --interactions interactions.csv

CSV schemas (UTF-8, header row required; extra columns are ignored):
  products.csv     brand*, generic*, strength, form, manufacturer, price, package, price_source, price_updated, type
  generics.csv     name*, drug_class, therapeutic_class, indication, indication_text, pharmacology, side_effects,
                   precautions, contraindications, interactions, pregnancy, storage, source
  interactions.csv ingredient_a*, ingredient_b*, severity* (high|moderate|low), description*, source*
(* = required). The same functions back the admin "Data import" page.
"""
import csv
import html
import io
import re
from datetime import date

import click
from flask.cli import with_appcontext

from .models import DataReport, FoodInteraction, Generic, IngredientLimit, KnownInteraction, PrescriptionItem, Product, db
from . import pricing
from .pricing import first_price

TAG = re.compile(r"<[^>]+>")


def clean_html(text):
    text = TAG.sub(" ", text or "")
    return " ".join(html.unescape(text).split())


SCHEMAS = {
    "products": {"required": ["brand", "generic"],
                 "optional": ["strength", "form", "manufacturer", "price", "package", "price_source", "price_updated", "type"]},
    "generics": {"required": ["name"],
                 "optional": ["drug_class", "therapeutic_class", "indication", "indication_text", "pharmacology",
                              "side_effects", "precautions", "contraindications", "interactions", "pregnancy",
                              "storage", "source"]},
    "interactions": {"required": ["ingredient_a", "ingredient_b", "severity", "description", "source"], "optional": []},
    "limits": {"required": ["ingredient", "max_daily_mg", "source"], "optional": ["note"]},
    "food": {"required": ["ingredient", "food", "severity", "advice", "source"], "optional": []},
}
SEVERITIES = ("high", "moderate", "low")


class ImportError_(ValueError):
    pass


def _rows(text, kind):
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    cols = {(c or "").strip().lower() for c in (reader.fieldnames or [])}
    missing = [c for c in SCHEMAS[kind]["required"] if c not in cols]
    if missing:
        raise ImportError_(f"{kind}.csv is missing column(s): {', '.join(missing)}")
    for n, r in enumerate(reader, start=2):
        yield n, {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}


def import_products(text, source_label, replace=False):
    if replace:
        PrescriptionItem.query.update({"product_id": None})
        DataReport.query.update({"product_id": None})
        old = Product.query.filter(db.or_(Product.is_demo.is_(None), Product.is_demo.is_(False)))
        pricing.delete_history([p.id for p in old.with_entities(Product.id)])
        old.delete(synchronize_session=False)
    batch, errors = [], []
    for n, r in _rows(text, "products"):
        if not r.get("brand") or not r.get("generic"):
            errors.append(f"row {n}: brand and generic are required")
            continue
        price = r.get("price")
        try:
            price = float(price) if price else first_price(r.get("package"))
        except ValueError:
            errors.append(f"row {n}: price '{price}' is not a number")
            continue
        batch.append(dict(brand=r["brand"][:120], generic=r["generic"][:255], strength=r.get("strength", "")[:120],
                          form=r.get("form", "")[:80], maker=r.get("manufacturer", "")[:120],
                          type=(r.get("type") or "allopathic")[:20], price=price, package=r.get("package", "")[:255],
                          price_source=(r.get("price_source") or source_label)[:120],
                          price_updated=(r.get("price_updated") or date.today().isoformat())[:10],
                          source=source_label[:40], is_demo=False))
    db.session.bulk_insert_mappings(Product, batch, return_defaults=True)    # ids are needed for the price history
    pricing.record_prices_bulk(batch)
    return len(batch), errors


def import_generics(text, source_label, replace=False):
    if replace:
        Generic.query.delete()
    by_key = {g.name_key: g for g in Generic.query}
    n_new, errors = 0, []
    for n, r in _rows(text, "generics"):
        name = r.get("name", "")
        if not name:
            errors.append(f"row {n}: name is required")
            continue
        g = by_key.get(name.casefold()) or Generic(name=name[:255], name_key=name.casefold()[:255])
        if g.id is None and g.name_key not in by_key:
            db.session.add(g)
            by_key[g.name_key] = g
            n_new += 1
        g.drug_class, g.therapeutic_class = r.get("drug_class", "")[:255], r.get("therapeutic_class", "")[:255]
        g.indication = r.get("indication", "")[:255]
        for col, key in (("indication_text", "indication_text"), ("pharmacology", "pharmacology"),
                         ("side_effects", "side_effects"), ("precautions", "precautions"),
                         ("contraindication_text", "contraindications"), ("interaction_text", "interactions"),
                         ("pregnancy", "pregnancy"), ("storage", "storage")):
            setattr(g, col, clean_html(r.get(key)))
        g.source = (r.get("source") or source_label)[:120]
    return n_new, errors


def import_interactions(text, source_label, replace=False):
    if replace:
        KnownInteraction.query.delete()
    batch, errors = [], []
    for n, r in _rows(text, "interactions"):
        a, b = r.get("ingredient_a", "").casefold(), r.get("ingredient_b", "").casefold()
        sev = r.get("severity", "").lower()
        if not a or not b or a == b:
            errors.append(f"row {n}: two different ingredients are required")
            continue
        if sev not in SEVERITIES:
            errors.append(f"row {n}: severity must be high, moderate or low")
            continue
        if not r.get("description") or not r.get("source"):
            errors.append(f"row {n}: description and source are required")
            continue
        k1, k2 = sorted([a, b])
        batch.append(dict(generic_a=k1[:120], generic_b=k2[:120], severity=sev, text=r["description"][:255],
                          source=r["source"][:120]))
    db.session.bulk_insert_mappings(KnownInteraction, batch)
    return len(batch), errors


def import_limits(text, source_label, replace=False):
    """Published maximum daily doses (adult), one row per ingredient. Existing rows for an ingredient are updated."""
    if replace:
        IngredientLimit.query.delete()
    by_key = {r.ingredient: r for r in IngredientLimit.query}
    n_done, errors = 0, []
    for n, r in _rows(text, "limits"):
        ing = r.get("ingredient", "").casefold()
        try:
            mg = float(r.get("max_daily_mg") or "")
        except ValueError:
            errors.append(f"row {n}: max_daily_mg must be a number")
            continue
        if not ing or mg <= 0 or not r.get("source"):
            errors.append(f"row {n}: ingredient, a positive max_daily_mg and source are required")
            continue
        lim = by_key.get(ing[:120])
        if not lim:
            lim = IngredientLimit(ingredient=ing[:120])
            db.session.add(lim)
            by_key[lim.ingredient] = lim
        lim.max_daily_mg, lim.source, lim.note = mg, r["source"][:120], r.get("note", "")[:255]
        n_done += 1
    return n_done, errors


def import_food(text, source_label, replace=False):
    if replace:
        FoodInteraction.query.delete()
    batch, errors = [], []
    for n, r in _rows(text, "food"):
        sev = r.get("severity", "").lower()
        if not r.get("ingredient") or not r.get("food") or not r.get("advice") or not r.get("source"):
            errors.append(f"row {n}: ingredient, food, advice and source are required")
            continue
        if sev not in SEVERITIES:
            errors.append(f"row {n}: severity must be high, moderate or low")
            continue
        batch.append(dict(ingredient=r["ingredient"].casefold()[:120], food=r["food"][:120], severity=sev,
                          advice=r["advice"][:500], source=r["source"][:120]))
    db.session.bulk_insert_mappings(FoodInteraction, batch)
    return len(batch), errors


IMPORTERS = {"products": import_products, "generics": import_generics, "interactions": import_interactions,
             "limits": import_limits, "food": import_food}


@click.command("import-catalog")
@with_appcontext
@click.option("--products", type=click.Path(exists=True, dir_okay=False))
@click.option("--generics", type=click.Path(exists=True, dir_okay=False))
@click.option("--interactions", type=click.Path(exists=True, dir_okay=False))
@click.option("--limits", type=click.Path(exists=True, dir_okay=False), help="Maximum daily doses CSV")
@click.option("--food", type=click.Path(exists=True, dir_okay=False), help="Food/drink interactions CSV")
@click.option("--source", default="Imported dataset", help="Source label stored with every row")
@click.option("--replace", is_flag=True, help="Replace existing rows of each imported kind")
def import_catalog_command(products, generics, interactions, limits, food, source, replace):
    """Load a new medicine dataset from CSV files (see the schema at the top of seed.py)."""
    paths = {"products": products, "generics": generics, "interactions": interactions, "limits": limits, "food": food}
    if not any(paths.values()):
        raise click.UsageError("Give at least one of --products, --generics, --interactions, --limits, --food")
    for kind, fn in IMPORTERS.items():
        path = paths[kind]
        if not path:
            continue
        with open(path, encoding="utf-8-sig") as f:
            try:
                n, errors = fn(f.read(), source, replace)
            except ImportError_ as e:
                db.session.rollback()
                raise click.ClickException(str(e))
        click.echo(f"{kind}: imported {n:,} rows" + (f", skipped {len(errors)}" if errors else ""))
        for e in errors[:20]:
            click.echo(f"  {e}")
    db.session.commit()


# ---------- Removing the old datasets ----------
def clear_legacy_data():
    """Delete every catalogue/monograph/interaction row (the removed MedEx and DDInter data).
    Users, prescriptions, medicines, schedules and reports are kept; their catalogue links are cleared."""
    counts = {"products": Product.query.count(), "generics": Generic.query.count(),
              "interactions": KnownInteraction.query.count()}
    PrescriptionItem.query.update({"product_id": None})
    DataReport.query.update({"product_id": None})
    Product.query.delete()
    Generic.query.delete()
    KnownInteraction.query.delete()
    db.session.commit()
    return counts


@click.command("clear-legacy-data")
@with_appcontext
@click.option("--yes", is_flag=True, help="Don't ask for confirmation")
def clear_legacy_data_command(yes):
    """Remove all medicine reference data (products, monographs, interaction records). User data is kept."""
    if not yes:
        click.confirm("Delete all products, monographs and interaction records? User data is kept.", abort=True)
    c = clear_legacy_data()
    click.echo(f"Removed {c['products']:,} products, {c['generics']:,} monographs, {c['interactions']:,} interaction records")


# ---------- Labelled demo catalogue ----------
# Fictional brands and manufacturers with fictional prices, for demonstrating search, prices and brand comparison.
# Generic names are real so the live OpenFDA lookup can show real label information. No invented medical facts:
# no demo monographs and no demo interaction records.
DEMO_SOURCE = "DEMO DATA: fictional brands and prices"
DEMO_PRODUCTS = [
    # brand, generic, strength, form, manufacturer, package
    ("DEMO Paramol", "Paracetamol", "500 mg", "Tablet", "Demo Pharma Ltd.", "Unit Price: ৳ 1.20,(100's pack: ৳ 120.00)"),
    ("DEMO Feverin", "Paracetamol", "500 mg", "Tablet", "Sample Labs Ltd.", "Unit Price: ৳ 0.90,(200's pack: ৳ 180.00)"),
    ("DEMO Pyrex", "Paracetamol", "500 mg", "Tablet", "Example Healthcare", "Unit Price: ৳ 1.50,(50's pack: ৳ 75.00)"),
    ("DEMO Paramol Syrup", "Paracetamol", "120 mg/5 ml", "Syrup", "Demo Pharma Ltd.", "100 ml bottle: ৳ 35.00"),
    ("DEMO Omez", "Omeprazole", "20 mg", "Capsule", "Demo Pharma Ltd.", "Unit Price: ৳ 5.00,(30's pack: ৳ 150.00)"),
    ("DEMO Gastrolok", "Omeprazole", "20 mg", "Capsule", "Sample Labs Ltd.", "Unit Price: ৳ 4.00,(40's pack: ৳ 160.00)"),
    ("DEMO Amoxa", "Amoxicillin", "500 mg", "Capsule", "Example Healthcare", "Unit Price: ৳ 8.00,(20's pack: ৳ 160.00)"),
    ("DEMO Moxcil", "Amoxicillin", "500 mg", "Capsule", "Demo Pharma Ltd.", "Unit Price: ৳ 7.00,(24's pack: ৳ 168.00)"),
    ("DEMO Metfo", "Metformin", "500 mg", "Tablet", "Sample Labs Ltd.", "Unit Price: ৳ 3.00,(50's pack: ৳ 150.00)"),
    ("DEMO Glucofit", "Metformin", "500 mg", "Tablet", "Example Healthcare", "Unit Price: ৳ 3.50,(30's pack: ৳ 105.00)"),
    ("DEMO Amlo", "Amlodipine", "5 mg", "Tablet", "Demo Pharma Ltd.", "Unit Price: ৳ 4.00,(30's pack: ৳ 120.00)"),
    ("DEMO Ibufen", "Ibuprofen", "400 mg", "Tablet", "Sample Labs Ltd.", "Unit Price: ৳ 2.00,(50's pack: ৳ 100.00)"),
]


def load_demo_data():
    remove_demo_data()
    today = date.today().isoformat()
    for brand, generic, strength, form, maker, package in DEMO_PRODUCTS:
        db.session.add(Product(brand=brand, generic=generic, strength=strength, form=form, maker=maker,
                               type="allopathic", price=first_price(package), package=package,
                               price_source=DEMO_SOURCE, price_updated=today, source="demo", is_demo=True))
    db.session.flush()
    for p in Product.query.filter_by(is_demo=True):
        pricing.record_price(p)
    db.session.commit()
    return len(DEMO_PRODUCTS)


def remove_demo_data():
    ids = [p.id for p in Product.query.filter_by(is_demo=True)]
    if ids:
        PrescriptionItem.query.filter(PrescriptionItem.product_id.in_(ids)).update({"product_id": None}, synchronize_session=False)
        DataReport.query.filter(DataReport.product_id.in_(ids)).update({"product_id": None}, synchronize_session=False)
        pricing.delete_history(ids)
        Product.query.filter(Product.id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return len(ids)


@click.command("demo-data")
@with_appcontext
@click.argument("action", type=click.Choice(["load", "remove"]))
def demo_data_command(action):
    """Load or remove the clearly labelled demo catalogue."""
    if action == "load":
        click.echo(f"Loaded {load_demo_data()} demo products (fictional, labelled DEMO)")
    else:
        click.echo(f"Removed {remove_demo_data()} demo products")


@click.command("check-live-apis")
@with_appcontext
def check_live_apis_command():
    from .ai import live_api
    status = live_api.get_live_apis_status()
    click.echo("=== MediSafe Live External APIs Status ===")
    for k, v in status.items():
        click.echo(f"[{v['name']}] Provider: {v['provider']} | Tier: {v['tier']} | Connected: {v['connected']}")
        click.echo(f"  Capabilities: {', '.join(v['capabilities'])}")
