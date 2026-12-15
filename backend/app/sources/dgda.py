"""DGDA (Directorate General of Drug Administration) registered-drug registry: availability, import and matching.

The official registry is published by DGHS as a FHIR ValueSet and an OCL collection:
    https://fhir.dghs.gov.bd/core/ValueSet-dgda-registered-drugs.html
    https://tr.ocl.dghs.gov.bd/orgs/MoHFW/collections/dgda-registered-drugs-valueset/
Every check (2026-11-29, several times) returned HTTP 502, so the registry's actual codes and display format could
not be inspected. This module therefore relies only on the standard FHIR ValueSet JSON structure
(expansion.contains[] or compose.include[].concept[] with code / display), which any FHIR server returns, and
never assumes what a display string contains.

    flask --app run import-dgda-valueset path/to/ValueSet.json     # once a copy can be obtained
    flask --app run match-dgda                                    # propose matches for admin review

Verification status (product.dgda_status), kept separate from being in the catalogue:
    unverified         "Verification unavailable": not checked against the registry (the default)
    possible_match     automated matching found a candidate registry entry (dgda_ref = candidate code):
                       "Possible match — manual review required". Automation never sets more than this.
    verified_registry  "Verified registered": an admin confirmed the match and recorded the registry code
    not_matched        an admin checked and found no matching entry: "Not matched". This does NOT mean the
                       medicine is unregistered (names in the registry and on labels can differ)
    listed_oushodh     legacy: set by the optional paid Oushodh provider, which is disabled (free-first policy)
No registration number is ever generated; dgda_ref only ever holds a code read from the registry.
"""
import json
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import click
from flask.cli import with_appcontext

from .. import normalize
from ..models import DgdaRegistryEntry, ImportRun, Product, db

URLS = ["https://fhir.dghs.gov.bd/core/ValueSet-dgda-registered-drugs.html",
        "https://tr.ocl.dghs.gov.bd/orgs/MoHFW/collections/dgda-registered-drugs-valueset/"]
STATUSES = ("unverified", "possible_match", "verified_registry", "not_matched", "listed_oushodh")
LABELS = {"unverified": "Verification unavailable", "possible_match": "Possible match — manual review required",
          "verified_registry": "Verified registered", "not_matched": "Not matched (does not mean unregistered)",
          "listed_oushodh": "Listed as DGDA-registered by Oushodh"}
ADMIN_SETTABLE = ("unverified", "verified_registry", "not_matched")
_CACHE = {"at": 0, "result": None}


def _probe(url, timeout=8):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "MediSafe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


def status(force=False, probe=_probe):
    """{"available": bool, "checked_at", "details": {url: http status or None}, "entries": stored entries}."""
    if not force and _CACHE["result"] and time.time() - _CACHE["at"] < 600:
        return _CACHE["result"]
    details = {u: probe(u) for u in URLS}
    ok = any(s and 200 <= s < 400 for s in details.values())
    res = {"available": ok, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "details": details,
           "message": None if ok else "The DGDA registry (DGHS FHIR / OCL) is not answering, so registry verification is unavailable."}
    _CACHE.update(at=time.time(), result=res)
    return res


def validate_verification(status_value, ref):
    """Error message or None, for an admin setting a product's registry status."""
    if status_value not in ADMIN_SETTABLE:
        return f"Status must be one of: {', '.join(ADMIN_SETTABLE)}"
    if status_value == "verified_registry" and not (ref or "").strip():
        return "Give the DGDA registry code you checked"
    return None


# ---------- FHIR ValueSet import (standard structure only) ----------
def parse_valueset(doc):
    """Concepts from a FHIR ValueSet resource: expansion.contains[] (recursively) or compose.include[].concept[]."""
    if not isinstance(doc, dict) or doc.get("resourceType") != "ValueSet":
        raise ValueError("Not a FHIR ValueSet resource (resourceType must be 'ValueSet')")
    out = []

    def walk(items, system):
        for c in items or []:
            if c.get("code"):
                out.append({"code": str(c["code"])[:120], "display": (c.get("display") or "")[:500],
                            "system": (c.get("system") or system or "")[:255]})
            walk(c.get("contains"), c.get("system") or system)
    walk((doc.get("expansion") or {}).get("contains"), None)
    for inc in (doc.get("compose") or {}).get("include") or []:
        walk(inc.get("concept"), inc.get("system"))
    return out, {"url": doc.get("url") or "", "version": doc.get("version") or "", "name": doc.get("name") or ""}


def import_valueset(doc, file="", triggered_by="cli"):
    concepts, meta = parse_valueset(doc)
    run = ImportRun(source="DGDA registered drugs (DGHS FHIR ValueSet)", kind="dgda", file=file,
                    revision=meta["version"], triggered_by=triggered_by)
    db.session.add(run)
    have = {e.code: e for e in DgdaRegistryEntry.query}
    now = datetime.now().isoformat(timespec="seconds")
    new = upd = 0
    for c in concepts:
        e = have.get(c["code"])
        if not e:
            db.session.add(DgdaRegistryEntry(code=c["code"], display=c["display"], system=c["system"],
                                             valueset_url=meta["url"][:255], valueset_version=meta["version"][:60],
                                             retrieved_at=now))
            new += 1
        elif (e.display, e.system) != (c["display"], c["system"]):
            e.display, e.system, e.retrieved_at = c["display"], c["system"], now
            upd += 1
    run.status, run.finished = "ok", datetime.now()
    run.counts = {"concepts": len(concepts), "entries_new": new, "entries_updated": upd}
    db.session.commit()
    return run


# ---------- matching ----------
def _tokens(s):
    return set(re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", normalize.norm_name(s)))


def candidate_for(product, entries):
    """A registry entry whose display contains the product's brand words AND its strength numbers, or None.
    This only proposes a candidate; a person decides."""
    brand = _tokens(product.brand)
    nums = set(re.findall(r"\d+(?:\.\d+)?", product.strength or ""))
    if not brand:
        return None
    # the brand's words must all appear, and the entry's numbers must be exactly the product's strength numbers:
    # "Napa 500 mg" must not match "Napa Extra 500 mg+65 mg"
    hits = [e for e in entries if brand <= e["tokens"] and e["numbers"] == nums]
    return hits[0] if len(hits) == 1 else None          # several candidates: too uncertain, leave it


def match_products(triggered_by="cli"):
    entries = [{"code": e.code, "tokens": _tokens(e.display),
                "numbers": set(re.findall(r"\d+(?:\.\d+)?", e.display or ""))} for e in DgdaRegistryEntry.query]
    run = ImportRun(source="DGDA registry matching", kind="dgda_match", triggered_by=triggered_by)
    db.session.add(run)
    counts = {"checked": 0, "possible_match": 0, "no_candidate": 0, "skipped_reviewed": 0}
    if not entries:
        run.status, run.finished, run.counts = "failed", datetime.now(), counts
        run.errors = ["No registry entries stored: import the DGDA ValueSet first"]
        db.session.commit()
        return run
    for p in Product.active().filter(db.or_(Product.is_demo.is_(None), Product.is_demo.is_(False))):
        counts["checked"] += 1
        if p.dgda_status in ("verified_registry", "not_matched"):
            counts["skipped_reviewed"] += 1          # an admin's decision is never overwritten
            continue
        c = candidate_for(p, entries)
        if c:
            p.dgda_status, p.dgda_ref, p.dgda_checked_at = "possible_match", c["code"], datetime.now().date().isoformat()
            counts["possible_match"] += 1
        else:
            counts["no_candidate"] += 1               # stays "unverified" (verification unavailable), never "unregistered"
    run.status, run.finished, run.counts = "ok", datetime.now(), counts
    db.session.commit()
    return run


@click.command("import-dgda-valueset")
@with_appcontext
@click.argument("path")
def import_dgda_valueset_command(path):
    """Import a DGDA registered-drugs FHIR ValueSet JSON file (when the registry can be downloaded)."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        run = import_valueset(doc, file=path)
    except (OSError, ValueError) as e:
        raise click.ClickException(str(e))
    click.echo(f"Import run {run.id}: {run.counts}")


@click.command("match-dgda")
@with_appcontext
def match_dgda_command():
    """Propose registry matches (status possible_match) for admin review. Never marks anything verified."""
    run = match_products()
    click.echo(f"Run {run.id}: {run.status} {run.counts} {run.errors or ''}")
