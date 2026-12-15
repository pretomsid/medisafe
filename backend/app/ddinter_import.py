"""DDInter 2.0 downloadable interaction data, stored locally (Priority 1, Milestone 4).

    flask --app run import-ddinter                 # data/raw/ddinter/*.csv (from scripts/data/download_sources.py)
    flask --app run map-ingredients                # (re)map catalogue ingredients to DDInter drug names only

Licence: DDInter 2.0 data is CC BY-NC-SA 4.0 (non-commercial use, attribution, share-alike). Every stored record
carries the licence and source URL, and the app shows them.

The download files have five columns (DDInterID_A, Drug_A, DDInterID_B, Drug_B, Level). They contain no mechanism
or management text, so none is stored or invented; the live DDInter lookup adds those when it is available.
Levels: Major -> high, Moderate -> moderate, Minor -> low, Unknown -> "unknown" (an interaction is recorded but not
graded; shown to patients as "interaction recorded, severity not graded", never as minor or safe).

Records are upserted by external id ("DDInterA|DDInterB"), so a re-import adds nothing new. A missing record is
never evidence that two medicines are safe together.
"""
import csv
import glob
import hashlib
import io
import json
import os
from datetime import datetime
from pathlib import Path

import click
from flask.cli import with_appcontext

from . import normalize
from .models import Generic, ImportRun, IngredientSynonym, KnownInteraction, db

SOURCE = "DDInter 2.0"
SOURCE_URL = "https://ddinter2.scbdd.com/"
LICENSE = "CC BY-NC-SA 4.0"
LEVELS = {"major": "high", "moderate": "moderate", "minor": "low", "unknown": "unknown"}
COLUMNS = ["DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level"]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DIR = os.path.join(ROOT, "data", "raw", "ddinter")


class DDInterImportError(Exception):
    pass


def read_files(texts):
    """texts: {file name: csv text}. Returns ({pair key: record}, {drug id: name}, errors)."""
    pairs, drugs, errors = {}, {}, []
    for fname, text in sorted(texts.items()):
        reader = csv.DictReader(io.StringIO(text))
        if [c for c in COLUMNS if c not in (reader.fieldnames or [])]:
            raise DDInterImportError(f"{fname}: not a DDInter 2.0 download (columns {reader.fieldnames})")
        for n, r in enumerate(reader, start=2):
            ida, idb = (r["DDInterID_A"] or "").strip(), (r["DDInterID_B"] or "").strip()
            na, nb = (r["Drug_A"] or "").strip(), (r["Drug_B"] or "").strip()
            level = (r["Level"] or "").strip()
            if not (ida and idb and na and nb) or level.lower() not in LEVELS:
                errors.append(f"{fname} row {n}: incomplete or unknown level '{level}'")
                continue
            drugs[ida], drugs[idb] = na, nb
            (a_id, a), (b_id, b) = sorted([(ida, na), (idb, nb)], key=lambda x: x[1].casefold())
            key = f"{a_id}|{b_id}"
            old = pairs.get(key)
            if old and old["level_raw"] != level:
                errors.append(f"{key}: conflicting levels {old['level_raw']} / {level} (kept the first)")
                continue
            pairs[key] = {"a": a, "b": b, "level_raw": level}
    return pairs, drugs, errors


def import_ddinter(texts, *, files_meta=None, retrieved_at="", triggered_by="cli", dry_run=False):
    run = ImportRun(source=f"{SOURCE} ({LICENSE})", kind="ddinter", file=", ".join(sorted(texts)),
                    sha256=",".join(m.get("sha256", "")[:12] for m in (files_meta or [])), triggered_by=triggered_by)
    db.session.add(run)
    db.session.commit()
    run_id = run.id
    try:
        pairs, drugs, errors = read_files(texts)
        when = (retrieved_at or datetime.now().isoformat(timespec="seconds"))[:25]
        existing = {x: (i, lvl) for i, x, lvl in db.session.query(KnownInteraction.id, KnownInteraction.external_id,
                                                                   KnownInteraction.level_raw)
                    .filter(KnownInteraction.source == SOURCE)}
        inserts, updates, unchanged = [], [], 0
        for key, p in pairs.items():
            row = dict(generic_a=p["a"].casefold()[:120], generic_b=p["b"].casefold()[:120],
                       severity=LEVELS[p["level_raw"].lower()], level_raw=p["level_raw"],
                       text=f"Recorded in DDInter 2.0 with level: {p['level_raw']}.", source=SOURCE,
                       external_id=key, source_url=SOURCE_URL, license=LICENSE, verified_at=when)
            if key not in existing:
                inserts.append(row)
            elif existing[key][1] != p["level_raw"]:
                updates.append({**row, "id": existing[key][0]})
            else:
                unchanged += 1
        db.session.bulk_insert_mappings(KnownInteraction, inserts)
        db.session.bulk_update_mappings(KnownInteraction, updates)
        mapped = map_ingredients(drugs)
        counts = {"unique_pairs": len(pairs), "drugs": len(drugs), "records_new": len(inserts),
                  "records_updated": len(updates), "records_unchanged": unchanged,
                  "records_missing_from_files": len(set(existing) - set(pairs)), "rows_skipped": len(errors),
                  **{f"levels_{k}": sum(1 for p in pairs.values() if p["level_raw"] == k) for k in
                     ("Major", "Moderate", "Minor", "Unknown")}, **{f"ingredients_{k}": v for k, v in mapped.items()}}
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
        if isinstance(e, DDInterImportError):
            raise
        raise DDInterImportError(f"Import failed and was rolled back: {e}") from e


def ddinter_drugs_from_db():
    """{id: name} of DDInter drugs already stored (used to re-map ingredients without the files)."""
    names = {}
    for x, a, b in db.session.query(KnownInteraction.external_id, KnownInteraction.generic_a,
                                    KnownInteraction.generic_b).filter(KnownInteraction.source == SOURCE):
        ia, ib = (x or "|").split("|", 1)
        names[ia], names[ib] = a, b
    # records store lower case for lookups; DDInter writes names in sentence case ("Acetylsalicylic acid")
    return {i: n[:1].upper() + n[1:] for i, n in names.items()}


def map_ingredients(drugs):
    """Map every catalogue ingredient (Generic) to a DDInter drug name with a graded match.
    Admin-reviewed mappings (match_reviewed_by set) are kept; admin-verified synonyms are used."""
    index = normalize.build_index(drugs.values())
    id_of = {n.casefold(): i for i, n in drugs.items()}
    synonyms = {s.name_key: s.target for s in IngredientSynonym.query.filter_by(status="verified")}
    rejected = {(s.name_key, s.target.casefold()) for s in IngredientSynonym.query.filter_by(status="rejected")}
    counts = {g: 0 for g in normalize.GRADES}
    updates = []
    for g in Generic.query.with_entities(Generic.id, Generic.name, Generic.name_key, Generic.match_reviewed_by):
        if g.match_reviewed_by:
            continue
        m = normalize.match_ingredient(g.name, index, synonyms=synonyms)
        status = m["status"]
        if status == normalize.CANDIDATE and (g.name_key, (m["target"] or "").casefold()) in rejected:
            status, m["target"], m["method"] = normalize.UNMATCHED, None, "look-alike rejected by admin"
        counts[status] += 1
        updates.append({"id": g.id, "ddinter_name": m["target"], "match_status": status, "match_method": m["method"][:80],
                        "ddinter_id": id_of.get((m["target"] or "").casefold())})
    db.session.bulk_update_mappings(Generic, updates)
    return counts


def _read_dir(path):
    files = sorted(glob.glob(os.path.join(path, "ddinter_downloads_code_*.csv")))
    if not files:
        raise click.ClickException(f"No DDInter files in {path}. Run: python scripts/data/download_sources.py")
    texts, metas = {}, []
    manifest = os.path.join(ROOT, "data", "raw", "MANIFEST.json")
    man = json.loads(Path(manifest).read_text(encoding="utf-8")) if os.path.exists(manifest) else {}
    retrieved = ""
    for f in files:
        data = open(f, "rb").read()
        sha = hashlib.sha256(data).hexdigest()
        texts[os.path.basename(f)] = data.decode("utf-8-sig")
        entry = next((e for e in man.values() if e.get("sha256") == sha), {})
        retrieved = retrieved or entry.get("retrieved_at", "")
        metas.append({"sha256": sha})
    return texts, metas, retrieved


@click.command("import-ddinter")
@with_appcontext
@click.argument("path", required=False, default=DEFAULT_DIR)
@click.option("--dry-run", is_flag=True)
def import_ddinter_command(path, dry_run):
    """Import or update the DDInter 2.0 interaction files (CC BY-NC-SA 4.0) and map catalogue ingredients."""
    texts, metas, retrieved = _read_dir(path)
    try:
        run = import_ddinter(texts, files_meta=metas, retrieved_at=retrieved, dry_run=dry_run)
    except DDInterImportError as e:
        raise click.ClickException(str(e))
    click.echo(f"Import run {run.id}: {run.status}")
    for k, v in sorted((run.counts or {}).items()):
        click.echo(f"  {k}: {v}")
    for e in (run.errors or [])[:10]:
        click.echo(f"  ! {e}")


@click.command("map-ingredients")
@with_appcontext
def map_ingredients_command():
    """Re-map catalogue ingredients to the stored DDInter drug names (after new imports or reviewed synonyms)."""
    counts = map_ingredients(ddinter_drugs_from_db())
    db.session.commit()
    for k, v in counts.items():
        click.echo(f"  {k}: {v}")
