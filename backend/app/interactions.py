"""Drug interaction check.

For every pair of medicines, evidence is collected in order of trust:
  1. Duplicate : both contain the same active ingredient (rule).
  2. Verified  : KnownInteraction records (imported dataset or admin-entered, with severity and source), and,
                 when the patient asks for it, the live DDInter and OpenFDA APIs.
  3. Documented: an imported monograph's interaction section names the other medicine or its class
                 ("mentioned", not graded).
  4. Predicted : only if an interaction-risk model is registered with set_predictor(). None is registered now:
                 the previous model was removed and a new one will be integrated later (docs/AI_INTEGRATION.md).
Nothing found = "unknown", never "safe".
"""
import re
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from flask import Blueprint, current_app, g, jsonify, request

from . import combo_rules, ddinter_import, enzyme_rules, extra_checks, normalize, risk, safety
from .ai import live_api
from .auth import error, login_required
from .models import ClinicalInfo, Generic, KnownInteraction, Medication, Notification, Prescription, Product, db, log

bp = Blueprint("interactions", __name__, url_prefix="/api/interactions")

_predictor = None
CONFIDENCE_THRESHOLD = 0.6
ORDER = ["low", "moderate", "high"]
LIVE_PAIR_LIMIT = 15  # live online lookups only when asked for, and only up to this many pairs
MAX_ITEMS = 10  # ১০টা ওষুধ = ৪৫টা জোড়া; এর বেশি হলে request ধীর হয়
MAX_REPORT = 20  # medicines checked together in one report (190 pairs; local checks stay fast, live ones switch off)


def normalize_level(lvl):
    l = (lvl or "").lower()
    if l in ("major", "high"):
        return "high"
    if l in ("minor", "low"):
        return "low"
    if l == "moderate":
        return "moderate"
    return "moderate" if l in ORDER else "unknown"


def set_predictor(fn):
    """AI risk model লাগানোর জায়গা: fn(generic_a, generic_b) -> {"category", "confidence"} বা None।"""
    global _predictor
    _predictor = fn


def ingredients(product):
    """'Paracetamol + Caffeine' → ['paracetamol', 'caffeine']"""
    return [x.strip().casefold() for x in product.generic.split("+") if x.strip()]


def mention(text, term):
    """text-এ term পুরো শব্দ হিসেবে থাকলে (বহুবচনসহ) সেই বাক্যটা ফেরত দেয়।"""
    if not text or len(term) < 4:
        return None
    m = re.search(r"(?<![\w])" + re.escape(term) + r"(?:s|es)?(?![\w])", text, re.IGNORECASE)
    if not m:
        return None
    start = max(text.rfind(".", 0, m.start()) + 1, m.start() - 220)
    end = text.find(".", m.end())
    end = len(text) if end == -1 else min(end + 1, m.end() + 220)
    return text[start:end].strip()


STOP = {"oral", "drugs", "drug", "preparations", "preparation", "other", "topical", "combined", "specific", "&", "and"}


def name_terms(gen):
    """'Warfarin Sodium' → ['warfarin sodium', 'warfarin']"""
    terms = [gen.name_key]
    first = gen.name_key.split()[0]
    if len(first) >= 5 and first != gen.name_key:
        terms.append(first)
    return terms


def class_term(gen):
    """'Oral Anti-coagulants' → 'anticoagulant' (monograph প্রায়ই শ্রেণির নাম লেখে)"""
    words = [w for w in (gen.drug_class or "").lower().replace("-", "").split() if w not in STOP]
    if not words or len(words) > 3:
        return None
    term = " ".join(words)
    term = term[:-1] if term.endswith("s") else term
    return term if len(term) >= 8 else None


def documented(ings_a, ings_b):
    """A-এর monograph-এর interaction অংশে B-এর নাম বা B-এর drug class লেখা আছে কি না।"""
    found = []
    for a in ings_a:
        ga = Generic.query.filter_by(name_key=a).first()
        if not ga or not ga.interaction_text:
            continue
        text = ga.interaction_text.replace("-", "")
        for b in ings_b:
            gb = Generic.query.filter_by(name_key=b).first()
            terms = name_terms(gb) if gb else [b]
            hit = next((s for t in terms if (s := mention(text, t))), None)
            kind = "names"
            if not hit and gb and (ct := class_term(gb)):
                hit, kind = mention(text, ct), f"mentions the class of {gb.name} ({gb.drug_class})"
            if hit:
                label = f"names {gb.name if gb else b}" if kind == "names" else kind
                found.append(f"{ga.name} monograph {label}: “{hit}” (Source: {ga.source or 'imported monograph'})")
    return found


def label_mentions(a, b, ia, ib):
    """Sentences in product A's own label interaction section that name an ingredient of B (quoted, not graded)."""
    pid = getattr(a, "id", None)
    if not pid:
        return []
    info = ClinicalInfo.query.filter_by(product_id=pid).first()
    if not info or not info.interaction:
        return []
    text = info.interaction.replace("-", "")
    found = []
    for y in ib:
        names = {y, normalize.salt_moiety(normalize.strip_notes(y)[0])[0]}
        hit = next((s for t in sorted(names, key=len, reverse=True) if (s := mention(text, t))), None)
        if hit:
            found.append(f"{a.brand} product label names {y.title()}: “{hit}” (Source: {info.source}; "
                         f"label text as published, rights under review)")
    return found


def same_class(ia, ib):
    """Drug class shared by the two medicines (from imported monographs), e.g. two NSAIDs or two PPIs; else None."""
    def classes(ings):
        out = {}
        for i in ings:
            gm = Generic.query.filter_by(name_key=i).first()
            if gm and (gm.drug_class or "").strip():
                out[gm.drug_class.strip().casefold()] = gm.drug_class.strip()
        return out
    ca, cb = classes(ia), classes(ib)
    shared = sorted(set(ca) & set(cb))
    return ca[shared[0]] if shared else None


def lookup_key(ingredient):
    """Name used for interaction lookups: the mapped DDInter drug name when the ingredient's mapping is accepted
    (exact / normalized / verified synonym), otherwise the ingredient as written. Returns (key, mapping status)."""
    gm = Generic.query.filter_by(name_key=ingredient).first()
    if gm and gm.ddinter_name and gm.match_status in normalize.ACCEPTED:
        return gm.ddinter_name.casefold(), gm.match_status
    return ingredient, (gm.match_status if gm else "") or ""


def _sev_rank(cat):
    return {"low": 1, "ungraded": 2, "moderate": 3, "high": 4}.get(cat, 0)


def check_pair(a, b, live=True):
    """Every ingredient of A against every ingredient of B (combinations are fully expanded)."""
    ia, ib = ingredients(a), ingredients(b)
    result = {"a": a.brand, "b": b.brand, "category": "unknown", "predicted": None, "verified": [],
              "management": None, "references": [], "basis": "none", "records": [], "conflict": False,
              "mapping_uncertain": [], "sources_unavailable": []}
    ka = {x: lookup_key(x) for x in ia}
    kb = {y: lookup_key(y) for y in ib}
    for name, (_, status) in list(ka.items()) + list(kb.items()):
        if status in (normalize.CANDIDATE, normalize.UNMATCHED) and name.title() not in result["mapping_uncertain"]:
            result["mapping_uncertain"].append(name.title())

    # 1. The same active ingredient in both (e.g. two paracetamol brands): too much of one substance
    def names(x, key):
        """Every name the ingredient is known by: as written, without salt/notes, and its mapped name."""
        base = normalize.strip_notes(x)[0]
        out = {x, normalize.norm_name(base), normalize.salt_moiety(base)[0]}
        if key[1] in normalize.ACCEPTED:
            out.add(key[0])
        syn = normalize.VERIFIED_SYNONYMS.get(normalize.salt_moiety(base)[0])
        if syn:
            out.add(syn)
        return out
    ma = {x: names(x, ka[x]) for x in ia}
    mb = {y: names(y, kb[y]) for y in ib}
    same = sorted({x for x in ia for y in ib if ma[x] & mb[y]} | {y for y in ib for x in ia if ma[x] & mb[y]})
    if same:
        result["category"] = "duplicate"
        result["basis"] = "rule"
        result["verified"].append(f"Both medicines contain {', '.join(sorted({s.title() for s in same}))}. Taking "
                                  f"both may exceed the safe dose (therapeutic duplication rule).")
        result["references"] = [{
            "citation": "World Health Organization (WHO) Guidelines for ATC/DDD Therapeutic Duplication Screening",
            "source": "Clinical Pharmacy Practice Guidelines", "link": None}]

    # 2. Verified local records for every remaining ingredient pair: admin-entered first, then DDInter 2.0 local
    worst = None
    per_pair = {}
    for x in ia:
        for y in ib:
            if ma[x] & mb[y]:
                continue
            keys = {tuple(sorted([x, y])), tuple(sorted([ka[x][0], kb[y][0]]))}
            rows = []
            for k1, k2 in keys:
                rows += KnownInteraction.query.filter_by(generic_a=k1, generic_b=k2).all()
            for r in sorted(rows, key=lambda r: (r.source == ddinter_import.SOURCE, r.id)):
                sev = "ungraded" if (r.severity or "").lower() == "unknown" else normalize_level(r.severity)
                label = "Interaction recorded, severity not graded" if sev == "ungraded" else r.severity.title()
                pair = f"{x.title()} + {y.title()}"
                lic = f", {r.license}" if r.license else ""
                result["verified"].append(f"{pair}: {label}. {r.text} (Source: {r.source}{lic})")
                result["records"].append({"pair": pair, "severity": sev, "level_raw": r.level_raw or r.severity,
                                          "source": r.source, "license": r.license or "", "source_url": r.source_url or "",
                                          "mechanism": r.mechanism or "", "management": r.management or "",
                                          "external_id": r.external_id or "", "verified_at": r.verified_at or ""})
                per_pair.setdefault(pair, set()).add(sev)
                if r.management and not result["management"]:
                    result["management"] = r.management
                if worst is None or _sev_rank(sev) > _sev_rank(worst):
                    worst = sev
    # different sources grade the same pair differently: show every record, flag the conflict, never merge silently
    result["conflict"] = any(len(v) > 1 for v in per_pair.values())
    if worst and (result["category"] != "duplicate" or worst == "high"):
        result["category"] = worst

    # 3. Live DDInter (optional cross-check; every ingredient pair, a few at most)
    ddinter_live = None
    tried = 0
    for x in (ia if live else []):
        for y in ib:
            if ma[x] & mb[y] or tried >= 4:
                continue
            tried += 1
            hit = live_api.check_ddinter_live_interaction(ka[x][0], kb[y][0])
            if hit is None and live_api.recently_failed("ddinter"):
                if "DDInter live" not in result["sources_unavailable"]:
                    result["sources_unavailable"].append("DDInter live")
                continue
            if not hit:
                continue
            ddinter_live = ddinter_live or hit
            pair = f"{x.title()} + {y.title()}"
            if hit.get("description") and not any(hit["description"][:40] in v for v in result["verified"]):
                result["verified"].append(f"{pair}: {hit['category'].title()}: {hit['description']} (Source: {hit['source']})")
            cat = normalize_level(hit["category"])
            if any(rec["pair"] == pair and rec["severity"] != cat for rec in result["records"]):
                result["conflict"] = True
            result["records"].append({"pair": pair, "severity": cat, "level_raw": hit["category"], "source": hit["source"],
                                      "license": "", "source_url": hit.get("detail_url") or "", "mechanism": "",
                                      "management": hit.get("management") or "", "external_id": str(hit.get("interaction_id") or ""),
                                      "verified_at": "live"})
            if cat in ORDER and _sev_rank(cat) > _sev_rank(result["category"]) and (result["category"] != "duplicate" or cat == "high"):
                result["category"] = cat
            if hit.get("management"):
                result["management"] = result["management"] or hit["management"]

    # 3. Documented (imported monographs, and each product's own label text)
    docs = documented(ia, ib) + documented(ib, ia) + label_mentions(a, b, ia, ib) + label_mentions(b, a, ib, ia)
    if docs:
        if result["category"] == "unknown":
            result["category"] = "documented"
        result["verified"].extend(docs[:3])

    # 4. Optional interaction-risk model (integration hook; nothing is registered at the moment)
    best = predict_pair(ia, ib)
    if best:
        # A model estimate never overrides a verified severity; it only grades pairs with no verified grade.
        if result["category"] in ("unknown", "documented"):
            result["category"] = best["category"]
            result["basis"] = "predicted"
        result["predicted"] = (f"{best['category'].title()} (confidence {best['confidence']:.0%}; "
                               f"{best['a'].title()} + {best['b'].title()}; model estimate)")

    # 5. OpenFDA Live Drug Interactions
    for x in (ia if live else []):
        for y in ib:
            if ma[x] & mb[y]:  # the same ingredient: already the duplicate rule, not an interaction
                continue
            fda = live_api.check_openfda_interaction(x, y)
            if fda:
                result["verified"].append(f"{fda['category'].title()}: {fda['snippet']} (Source: {fda['source']})")
                cat = normalize_level(fda["category"])
                if result["category"] == "duplicate" and cat != "high":  # a duplicate is only outranked by "high"
                    break
                if cat in ORDER and (result["category"] not in ORDER or ORDER.index(cat) > ORDER.index(result["category"])):
                    result["category"] = cat
                break

    # 6. Same drug class (therapeutic duplication by class), from imported monographs
    cls = same_class(ia, ib)
    if cls:
        result["same_class"] = cls
        result["verified"].insert(0, f"Both medicines are in the same drug class ({cls}). Taking two medicines of "
                                     f"the same class together is often unintended: check with your pharmacist.")
        if result["category"] in ("unknown", "documented"):   # verified grades and duplicates are kept
            result["category"] = "class_duplicate"
            result["basis"] = "rule"

    if result["basis"] == "none" and (result["category"] in ORDER or result["category"] == "ungraded"):
        result["basis"] = "verified"
    elif result["basis"] == "none" and result["category"] == "documented":
        result["basis"] = "documented"
    # Build primary literature references and guidelines for clinical evidence
    result["references"] = live_api.build_interaction_references(result["verified"], ddinter_live=ddinter_live)
    # liver-enzyme (CYP) interactions from the FDA table: why a pair interacts, and a stronger grade than recorded
    # when the FDA definitions say so (every page reads "category", so it is raised here too; what was recorded
    # stays in category_recorded for the plain-language reason)
    enz = enzyme_rules.check(ia, ib)
    result["enzyme"] = enz
    if enz and result["category"] != "duplicate":
        cat = {"high": "high", "medium": "moderate"}[enz[0]["level"]]
        if _sev_rank(cat) > _sev_rank(result["category"]):
            result["category_recorded"] = result["category"]
            result["category"] = cat
            result["basis"] = "rule"
            src = enzyme_rules.source()
            result["verified"].insert(0, f"{enz[0]['why']} ({enz[0]['evidence']} Source: {src['citation']} {src['url']})")
            result["references"] = live_api.build_interaction_references(result["verified"], ddinter_live=ddinter_live)
    result["assessment"] = risk.assess(result, a, b, ia, ib)     # high / medium / low / unknown, in plain words
    return result


def predict_pair(ia, ib):
    if not _predictor:
        return None
    best = None
    for x in ia:
        for y in ib:
            p = _predictor(x, y)
            if not p or p["confidence"] < CONFIDENCE_THRESHOLD:
                continue
            if best is None or ORDER.index(p["category"]) > ORDER.index(best["category"]):
                best = {**p, "a": x, "b": y}
    return best


@bp.post("/check")
@login_required
def check():
    ids = (request.get_json(silent=True) or {}).get("items") or []
    if not isinstance(ids, list):
        return error("items must be a list of medicine ids")
    ids = list(dict.fromkeys(int(i) for i in ids if str(i).isdigit()))
    if len(ids) > MAX_ITEMS:
        return error(f"Select at most {MAX_ITEMS} medicines at a time")
    products = [p for p in (db.session.get(Product, i) for i in ids) if p]
    if not products:
        return error("Select at least one medicine from the catalog")
    pairs = [check_pair(products[i], products[j])
             for i in range(len(products)) for j in range(i + 1, len(products))]
    warnings = safety.screen(g.user, [(p.brand, ingredients(p), p.id) for p in products])
    log(g.user.id, "Ran interaction check: " + ", ".join(p.brand for p in products))
    db.session.commit()
    return jsonify(connected=_predictor is not None, pairs=pairs, safety=warnings,
                   live_apis=live_api.get_live_apis_status())


# ---------- নতুন ওষুধ যোগ করলে নিজে থেকে check (proposal workflow step 4) ----------
_FORM_PREFIX = re.compile(r"^(?:tab|tablet|cap|capsule|syp|syr|syrup|susp|inj|ed|eye|oint|cr|gel|drop)s?\.?\s+", re.I)
_TRAILING = re.compile(r"\s+(?:\d+(?:\.\d+)?\s*(?:mg|mcg|g|gm|ml|iu|%)\b.*|\d+(?:\.\d+)?\s*$|"
                       r"(?:tab|tablet|cap|capsule|syrup|syp|suspension|drops?|injection|cream|ointment)s?\.?\s*$)", re.I)


def brand_lookup(name):
    """A written medicine name -> catalogue product, or None. Tries the name as written, then without a leading
    form word or a trailing strength ("Tab. Napa 500 mg" -> "Napa"), then brands that start with it, but only when
    every such brand has the same active ingredients (a different medicine is never guessed)."""
    name = (name or "").strip()
    if len(name) < 2:
        return None
    tries = [name]
    cleaned = _TRAILING.sub("", _FORM_PREFIX.sub("", name)).strip()
    if cleaned and cleaned.lower() != name.lower():
        tries.append(cleaned)
    for t in tries:
        p = Product.active().filter(db.func.lower(Product.brand) == t.lower()).first()
        if p:
            return p
    base = tries[-1]
    if len(base) < 4:
        return None
    rows = Product.active().filter(Product.brand.ilike(base.replace("%", "") + "%")).limit(50).all()
    gens = {(r.generic or "").strip().casefold() for r in rows}
    return rows[0] if rows and len(gens) == 1 and "" not in gens else None


def as_item(med):
    """রোগীর Medication → check_pair যা বোঝে (brand + generic)। Catalog-এ brand মিললে সেটার generic,
    না মিললে রোগীর লেখা active ingredient।"""
    name = (med.name or "").strip()
    p = brand_lookup(name)
    brand_product = p                                   # its label and therapeutic class are used in the checks
    generic = p.generic if p else (med.ingredient or "")
    if not generic.strip() and len(name) >= 4:
        # the patient typed a generic name (e.g. "Amoxicillin") rather than a brand
        key = name.casefold()
        gm = (Generic.query.filter_by(name_key=key).first()
              # "Amoxicillin" -> "Amoxicillin Trihydrate" (salt form), never a "+" combination product
              or Generic.query.filter(Generic.name_key.like(key + " %"), ~Generic.name_key.contains("+"))
              .order_by(db.func.length(Generic.name_key)).first())
        if gm:
            generic = gm.name
        else:   # or a generic that a catalogue product lists (no monograph imported for it)
            p = Product.active().filter(db.func.lower(Product.generic) == key).first()
            generic = p.generic if p else ""
    if not generic.strip():
        return None
    return SimpleNamespace(brand=med.name, generic=generic, id=brand_product.id if brand_product else None,
                           therapeutic_class=brand_product.therapeutic_class if brand_product else None,
                           form=brand_product.form if brand_product else None)


def screen_medication(user, med, others):
    """নতুন/বদলানো ওষুধ বনাম রোগীর অন্য current ওষুধ + allergy/condition। ঝুঁকি পেলে Notification।"""
    item = as_item(med)
    if not item:
        return []
    found = []
    for other in others:
        o = as_item(other)
        if not o:
            continue
        r = check_pair(item, o, live=False)   # automatic screen: local verified data only, never slow network calls
        if r["category"] != "unknown":
            label = r["category"].title() if r["category"] in ORDER else r["category"]
            if r.get("basis") == "predicted":   # say plainly that this is a model estimate, not a record
                found.append({"title": f"Model estimate (not verified): {item.brand} + {o.brand}",
                              "text": f"{label} risk estimated by a statistical model; no verified record. "
                                      f"Ask your pharmacist. ({r['predicted']})"[:255]})
            else:
                found.append({"title": f"Possible interaction: {item.brand} + {o.brand}",
                              "text": f"{label}. {(r['verified'] or [r['predicted'] or ''])[0]}"[:255]})
    for w in safety.screen(user, [(item.brand, ingredients(item), getattr(item, "id", None))]):
        found.append({"title": f"{w['kind'].title()} warning: {item.brand}", "text": w["text"][:255]})
    for f in found:
        exists = Notification.query.filter_by(user_id=user.id, title=f["title"][:200], read=False).first()
        if not exists:
            db.session.add(Notification(user_id=user.id, type="Interaction", title=f["title"][:200], text=f["text"]))
    return found


# ---------- Safety report: সব current ওষুধ (নিজে দেওয়া + prescription থেকে) একসাথে বিশ্লেষণ ----------
class ReportError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@bp.post("/report")
@login_required
def report():
    try:
        return jsonify(build_report(request.get_json(silent=True) or {}))
    except ReportError as e:
        return error(str(e), e.status)


@bp.post("/report.pdf")
@login_required
def report_pdf():
    """The same safety report as a downloadable PDF (made on the server, owner only, never cached)."""
    from . import pdf
    d = request.get_json(silent=True) or {}
    try:
        rep = build_report(d)
    except ReportError as e:
        return error(str(e), e.status)
    return pdf.send(pdf.safety_report(rep, g.user), f"medisafe-safety-report-{rep['checked_at']}.pdf")


def build_report(d):
    """রোগীর সব current ওষুধ + (ঐচ্ছিক) prescription-এর নতুন ওষুধ: প্রতিটা জোড়ার interaction, duplicate আর
    allergy/condition ঝুঁকি। "extra" = এখনো list-এ যোগ না হওয়া ওষুধ (prescription review-এর সময়)।"""
    extra = d.get("extra") or []
    if not isinstance(extra, list) or len(extra) > 30:
        raise ReportError("extra must be a list of at most 30 medicines")
    rx_ids = d.get("prescription_ids") or []
    if not isinstance(rx_ids, list) or len(rx_ids) > 10:
        raise ReportError("prescription_ids must be a list of at most 10 prescriptions")
    entries, seen = [], {}   # (item, name, source code, origin label); seen: name -> index in entries
    origins = {}             # name -> every list it appears in (a medicine listed twice may be taken twice)
    linked_items = set()     # prescription items already added to "My medicines" (same medicine, not a repeat)

    doses = []               # strength + units/day per listed medicine, for the total daily dose check

    def add(item, name, src, origin, item_id=None, strength=None, per_day=None):
        key = (name or "").strip().lower()
        if not name:
            return
        if item and per_day and (item_id is None or item_id not in linked_items):
            doses.append({"name": name, "origin": origin, "ingredients": ingredients(item), "strength": strength,
                          "per_day": per_day})
        # a medicine typed in by hand that is already listed is the same medicine, not a second copy of it
        if (item_id is None or item_id not in linked_items) and not (src == "manual" and key in seen):
            origins.setdefault(key, {"name": name, "origins": []})["origins"].append(origin)
        if key not in seen:
            seen[key] = len(entries)
            entries.append((item, name, src, origin))
        elif item and not entries[seen[key]][0]:
            # the same name listed again with its active ingredient (e.g. supplied on the checker for a medicine
            # that isn't in the catalogue): the listed medicine can now be checked
            _, n0, s0, o0 = entries[seen[key]]
            entries[seen[key]] = (item, n0, s0, o0)

    if d.get("include_current", True):
        for m in Medication.query.filter_by(user_id=g.user.id, status="Current"):
            if m.prescription_item_id:
                linked_items.add(m.prescription_item_id)
            add(as_item(m), m.name, "current", "Current medicines", strength=m.strength,
                per_day=extra_checks.units_per_day(slots=m.slots, freq=m.freq))
    for rid in rx_ids:
        rx = Prescription.query.filter_by(id=int(rid) if str(rid).isdigit() else -1, user_id=g.user.id).first()
        if not rx:
            raise ReportError("Prescription not found", 404)
        for it in rx.items:
            add(as_item(SimpleNamespace(name=it.name, ingredient=it.generic or "")), it.name, "prescription",
                f"{rx.title} ({rx.rx_date or 'no date'})", item_id=it.id, strength=it.strength,
                per_day=extra_checks.units_per_day(pattern=it.pattern(), freq=it.frequency))
    for x in extra:
        if not isinstance(x, dict):
            continue
        name = str(x.get("name") or "").strip()[:120]
        add(as_item(SimpleNamespace(name=name, ingredient=str(x.get("ingredient") or "")[:120])), name,
            str(x.get("source") or "prescription") if x.get("source") in ("manual", "prescription") else "prescription",
            "Added manually" if x.get("source") == "manual" else "This prescription")
    repeats = [v for v in origins.values() if len(v["origins"]) > 1]
    checked = [(it, n, src, o) for it, n, src, o in entries if it]
    unmatched = [n for it, n, _, _ in entries if not it]
    truncated = len(checked) > MAX_REPORT
    checked = checked[:MAX_REPORT]
    idx = [(i, j) for i in range(len(checked)) for j in range(i + 1, len(checked))]
    # The default is fast (local verified database + monographs + model, well under a second). Live DDInter/OpenFDA
    # lookups take seconds per pair, so they only run when the client asks (live: true) and the list is short.
    live = bool(d.get("live")) and len(idx) <= LIVE_PAIR_LIMIT
    app = current_app._get_current_object()

    def one(ij):
        with app.app_context():          # each worker thread needs its own app/db context
            r = check_pair(checked[ij[0]][0], checked[ij[1]][0], live=live)
        r["a_source"], r["b_source"] = checked[ij[0]][2], checked[ij[1]][2]
        r["a_origin"], r["b_origin"] = checked[ij[0]][3], checked[ij[1]][3]
        return r

    if live:   # network-bound: run the slow live lookups in parallel
        with ThreadPoolExecutor(max_workers=6) as pool:
            pairs = list(pool.map(one, idx))
    else:      # local database only: fast, and SQLite connections must not be shared between threads
        pairs = [one(ij) for ij in idx]
    warnings = safety.screen(g.user, [(it.brand, ingredients(it), getattr(it, "id", None))
                                      for it, _, _, _ in checked])
    dose, no_limit = extra_checks.dose_checks(doses)
    food = extra_checks.food_checks([(it.brand, ingredients(it)) for it, _, _, _ in checked])
    # risks that add up across three or more medicines (pairs alone don't show "these together")
    combos = combo_rules.check([(n, ingredients(it), getattr(it, "form", None)) for it, n, _, _ in checked])
    over = any(c["over"] for c in dose)
    counts = {k: sum(1 for p in pairs if p["category"] == k)
              for k in ("high", "moderate", "ungraded", "low", "duplicate", "class_duplicate", "documented", "unknown")}
    counts["combination"] = len(combos)
    food_serious = any(f["severity"] in ("high", "moderate") for f in food)
    combo_high = any(c["severity"] == "high" for c in combos)
    level = ("high" if counts["high"] or counts["duplicate"] or over or combo_high
             else "moderate" if counts["moderate"] or counts["ungraded"] or counts["class_duplicate"] or warnings or repeats or food_serious or combos
             else "low" if counts["low"] or counts["documented"] or food else "none")
    if d.get("log"):   # only explicit checks are recorded; the live preview while editing must not write
        log(g.user.id, f"Ran safety report on {len(checked)} medicines")
        db.session.commit()
    return dict(connected=_predictor is not None, checked_at=date.today().isoformat(),
                   total=len(entries),          # every distinct medicine sent; "medicines" = the ones checked
                   medicines=[{"name": n, "source": src, "origin": o} for _, n, src, o in checked],
                   unmatched=unmatched, truncated=truncated, repeats=repeats, pairs=pairs, safety=warnings, counts=counts,
                   dose_checks=dose, dose_no_limit=no_limit, food=food, combinations=combos,
                   level=level, live_checked=live, live_apis=live_api.get_live_apis_status())
