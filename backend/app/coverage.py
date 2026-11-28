"""Data coverage report, computed from the database and the import history (nothing estimated).

    flask --app run coverage-report            # writes docs/DATA_COVERAGE_REPORT.md and prints a summary
"""
import os
from collections import Counter
from datetime import datetime

import click
from flask.cli import with_appcontext

from . import bddrugbank_import, catalog_import, ddinter_import, normalize
from .models import (ClinicalInfo, DgdaRegistryEntry, Generic, ImportRun, KnownInteraction, PriceRecord, Product,
                     ProductIngredient, db)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCES = [
    ("BDDrugBank v1.0.0", "Primary catalogue", "Zenodo doi:10.5281/zenodo.20749707 (2025-09-27 MedEx snapshot)",
     "CC BY 4.0 (deposit). Derived from medex.com.bd; rights to redistribute the underlying label text are not "
     "confirmed: flagged for human review, not imported into production."),
    ("Hugging Face all-Bangladeshi-medicines", "Supplementary catalogue", "huggingface.co/datasets/Mahadih534/all-Bangladeshi-medicines (rev 9f2cde1)",
     "CC-BY-2.0 (dataset card). No provenance or date stated."),
    ("DDInter 2.0", "Local drug–drug interactions", "ddinter2.scbdd.com/download/ (8 ATC-group CSV files)",
     "CC BY-NC-SA 4.0: non-commercial use, attribution, ShareAlike."),
    ("DGDA registered drugs (DGHS FHIR / OCL)", "Registration verification", "fhir.dghs.gov.bd / tr.ocl.dghs.gov.bd",
     "Not determined: registry unreachable (HTTP 502)."),
    ("Oushodh API", "Optional paid provider (disabled)", "api.oushodh.dev", "Paid terms; not used (free-first policy)."),
]


def collect():
    q = db.session.query
    by_source = dict(q(Product.source, db.func.count(Product.id)).group_by(Product.source))
    active = dict(q(Product.source, db.func.count(Product.id)).filter(Product.superseded_by.is_(None)).group_by(Product.source))
    runs = {k: ImportRun.query.filter_by(kind=k, status="ok").order_by(ImportRun.id.desc()).first()
            for k in ("bddrugbank", "hf_catalog", "ddinter", "dgda", "dgda_match")}
    act = Product.active().filter(db.or_(Product.is_demo.is_(None), Product.is_demo.is_(False)))
    info_counts = {f: ClinicalInfo.query.filter(getattr(ClinicalInfo, f).isnot(None), getattr(ClinicalInfo, f) != "").count()
                   for f in ClinicalInfo.FIELDS}
    gm = dict(q(Generic.match_status, db.func.count(Generic.id)).group_by(Generic.match_status))
    rows = q(ProductIngredient.product_id, Generic.match_status).outerjoin(Generic, Generic.id == ProductIngredient.generic_id) \
        .join(Product, Product.id == ProductIngredient.product_id).filter(Product.superseded_by.is_(None)).all()
    per = {}
    for pid, st in rows:
        per.setdefault(pid, []).append(st in normalize.ACCEPTED)
    full = sum(1 for v in per.values() if all(v))
    part = sum(1 for v in per.values() if any(v) and not all(v))
    return {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "products_by_source": by_source, "active_by_source": active,
        "superseded": Product.query.filter(Product.superseded_by.isnot(None)).count(),
        "supersede_reasons": Counter((r or "").split(";")[0] for (r,) in q(Product.supersede_reason)
                                     .filter(Product.superseded_by.isnot(None))),
        "supersede_with_differences": Product.query.filter(Product.supersede_reason.like("%differs in%")).count(),
        "runs": {k: (r.to_dict() if r else None) for k, r in runs.items()},
        "active_products": act.count(),
        "unique_brands": act.with_entities(db.func.count(db.distinct(db.func.lower(Product.brand)))).scalar(),
        "unique_generic_strings": act.with_entities(db.func.count(db.distinct(db.func.lower(Product.generic)))).scalar(),
        "ingredients": Generic.query.count(),
        "manufacturers": act.with_entities(db.func.count(db.distinct(Product.maker))).scalar(),
        "dosage_forms": act.with_entities(db.func.count(db.distinct(Product.form))).scalar(),
        "therapeutic_classes": act.with_entities(db.func.count(db.distinct(Product.therapeutic_class))).filter(
            Product.therapeutic_class.isnot(None)).scalar(),
        "clinical_info_products": ClinicalInfo.query.count(), "clinical_fields": info_counts,
        "prices": dict(q(PriceRecord.price_kind, db.func.count(PriceRecord.id)).group_by(PriceRecord.price_kind)),
        "dgda": dict(q(db.func.coalesce(Product.dgda_status, "unverified"), db.func.count(Product.id))
                     .filter(Product.superseded_by.is_(None)).group_by(db.func.coalesce(Product.dgda_status, "unverified"))),
        "dgda_registry_entries": DgdaRegistryEntry.query.count(),
        "ddinter_records": KnownInteraction.query.filter_by(source=ddinter_import.SOURCE).count(),
        "ddinter_levels": dict(q(KnownInteraction.level_raw, db.func.count(KnownInteraction.id))
                               .filter_by(source=ddinter_import.SOURCE).group_by(KnownInteraction.level_raw)),
        "ingredient_matching": {k or "not_mapped": v for k, v in gm.items()},
        "products_interaction_mapped": {"all": full, "some": part, "none": len(per) - full - part, "total": len(per)},
    }


def markdown(d):
    L = ["# MediSafe data coverage report", "",
         f"Generated {d['generated']} by `flask --app run coverage-report` from the database and the import history. "
         "Every number is a count of stored records; nothing is estimated.", "",
         "## Sources and licences", "", "| Source | Role | Where from | Licence / status |", "|---|---|---|---|"]
    L += [f"| {a} | {b} | {c} | {e} |" for a, b, c, e in SOURCES]
    bdr, hfr, ddr = d["runs"]["bddrugbank"], d["runs"]["hf_catalog"], d["runs"]["ddinter"]

    def rc(run, k):
        return f"{run['counts'].get(k, 0):,}" if run else "—"
    L += ["", "## Imports (latest successful run per source)", "",
          "| | BDDrugBank | Hugging Face | DDInter 2.0 |", "|---|---|---|---|",
          f"| Raw records read | {rc(bdr, 'rows_read')} | {rc(hfr, 'rows_read')} | {rc(ddr, 'unique_pairs')} unique pairs |",
          f"| Rejected (with reasons in the import history) | {rc(bdr, 'rows_rejected')} | {rc(hfr, 'rows_skipped')} | {rc(ddr, 'rows_skipped')} |",
          f"| Records stored | {d['products_by_source'].get('bddrugbank', 0):,} products | {d['products_by_source'].get('hf-abm', 0):,} products | {d['ddinter_records']:,} interaction records |",
          f"| Of which shown (not superseded) | {d['active_by_source'].get('bddrugbank', 0):,} | {d['active_by_source'].get('hf-abm', 0):,} | — |",
          f"| Duplicate groups inside the file (same brand, strength, form, maker) | {rc(bdr, 'suspected_duplicate_groups')} | {rc(hfr, 'suspected_duplicate_groups')} | — |",
          "", "**Supplementary HF rows that duplicate a BDDrugBank product** (kept for provenance, superseded, not shown):", ""]
    L += [f"- {k or 'other'}: {v:,}" for k, v in sorted(d["supersede_reasons"].items())]
    L += [f"- of which the same MedEx id with a differing brand, strength, form or manufacturer (listed for review): {d['supersede_with_differences']:,}",
          "", "## Catalogue shown to patients (DEMO products excluded)", "", "| | Count |", "|---|---|",
          f"| Products | {d['active_products']:,} |", f"| Unique brand names | {d['unique_brands']:,} |",
          f"| Unique generic / combination strings | {d['unique_generic_strings']:,} |",
          f"| Ingredients (all sources) | {d['ingredients']:,} |", f"| Manufacturers | {d['manufacturers']:,} |",
          f"| Dosage forms | {d['dosage_forms']:,} |", f"| Therapeutic classes | {d['therapeutic_classes']:,} |",
          "", "## Clinical label information (BDDrugBank, per product, licence review required)", "",
          f"Products with any label text: {d['clinical_info_products']:,}", "", "| Field | Products with it |", "|---|---|"]
    names = {"indications": "Indications", "dosage": "Dosage", "contraindications": "Contraindications",
             "side_effects": "Adverse effects", "precautions": "Warnings and precautions", "interaction": "Interactions (label text)",
             "pharmacology": "Pharmacology", "pregnancy_lactation": "Pregnancy and lactation", "overdose": "Overdose",
             "storage": "Storage", "composition": "Composition"}
    L += [f"| {names[f]} | {d['clinical_fields'][f]:,} |" for f in names]
    L += ["", "## Registration verification (DGDA)", "", f"Registry entries stored: {d['dgda_registry_entries']:,} "
          "(the registry could not be downloaded: HTTP 502).", "", "| Status | Products |", "|---|---|"]
    L += [f"| {k} | {v:,} |" for k, v in sorted(d["dgda"].items())]
    L += ["", "Verified registered: only set by an admin with a registry code. \"Verification unavailable\" is not "
          "\"unregistered\".", "", "## Drug–drug interactions", "",
          f"DDInter 2.0 records: {d['ddinter_records']:,}", ""] + [f"- {k}: {v:,}" for k, v in sorted(d["ddinter_levels"].items())]
    m = d["products_interaction_mapped"]
    L += ["", "Ingredient names matched to DDInter:", ""] + [f"- {k}: {v:,}" for k, v in sorted(d["ingredient_matching"].items())]
    L += ["", f"Products whose every ingredient is matched: {m['all']:,} of {m['total']:,}; some: {m['some']:,}; none: {m['none']:,}. "
          "A product with no matched ingredient shows \"no interaction data\", never \"safe\".", "",
          "## Prices", ""] + [f"- {k}: {v:,} price records" for k, v in sorted(d["prices"].items())]
    return "\n".join(L) + "\n"


@click.command("coverage-report")
@with_appcontext
@click.option("--out", default=os.path.join(ROOT, "docs", "DATA_COVERAGE_REPORT.md"))
def coverage_report_command(out):
    """Write the data coverage report (docs/DATA_COVERAGE_REPORT.md)."""
    d = collect()
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(markdown(d))
    click.echo(f"Wrote {out}: {d['active_products']:,} products shown, {d['ddinter_records']:,} DDInter records")
