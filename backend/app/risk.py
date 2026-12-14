"""Plain-language risk assessment of one checked pair (interactions.check_pair), for people without medical training.

Every result is one of: high / medium / low / unknown. It is derived only from what the checker found:
  - high    : a recorded serious (major) interaction, or the same active ingredient in both (accidental double dose)
  - medium  : a recorded moderate or ungraded interaction; a product label that names the combination; or two
              medicines of the same therapeutic class where a product label warns about combining them (quoted)
  - low     : a recorded minor interaction, or nothing recorded while every ingredient is matched to the
              interaction database ("no significant interaction recorded", never "safe")
  - unknown : nothing recorded and an ingredient could not be matched reliably, so the pair couldn't be checked
A liver-enzyme rule from the U.S. FDA CYP table (enzyme_rules.py) can raise the grade: strong inhibitor/inducer +
sensitive medicine = high, the 2-5x cases = medium. The higher of the recorded grade and the FDA rule is shown, with
both reasons; the enzyme explanation ("why") is shown even when a record already gives the grade.
No percentage is given: there is no calibrated model, and a severity grade is not a probability of harm.
The "possible risks" are a fixed vocabulary, each shown only when the source text of that pair contains its
keywords; the source sentences stay available as details. Nothing here is generated or guessed.
"""
import re

from .models import ClinicalInfo, Generic, Product, db

LEVEL = {"unknown": 0, "low": 1, "medium": 2, "high": 3}

# (shown to the patient, keywords looked for in the source text of the pair)
RISK_TERMS = [
    ("Bleeding", r"bleed|h(?:a)?emorrhag|anticoagula|\binr\b|antiplatelet|prothrombin"),
    ("Drowsiness or slowed breathing", r"sedat|drows|cns depress|respiratory depress"),
    ("Liver damage", r"hepat|\bliver\b"),
    ("Kidney damage", r"\brenal\b|kidney|nephrotox"),
    ("Heart rhythm problems", r"\bqt\b|qtc|torsade|arrhythm"),
    ("Low blood pressure", r"hypotens|blood pressure (?:may )?(?:fall|drop|decrease)"),
    ("High potassium", r"hyperkal"),
    ("Low blood sugar", r"hypoglyc"),
    ("Serotonin syndrome", r"serotonin syndrome"),
    ("Stomach ulcer or irritation", r"\bulcer|gastrointestinal (?:bleed|irritat|toxic|side)|\bgi (?:bleed|toxic)"),
    ("Muscle damage", r"myopath|rhabdomyoly"),
    ("A medicine may work less well", r"(?:decreas|reduc|lower)\w*\s+(?:the\s+)?(?:\w+\s+){0,2}"
                                      r"(?:effect|efficacy|absorption|bioavailability|concentration|level)"),
    ("Higher level of a medicine in the blood", r"(?:increas|rais|elevat)\w*\s+(?:the\s+)?(?:\w+\s+){0,2}"
                                                r"(?:concentration|level|exposure|auc)\b"),
]
_TERMS = [(label, re.compile(rx, re.I)) for label, rx in RISK_TERMS]

NEXT_STEP = {
    "high": "Talk to your doctor or pharmacist before taking these together. Don't stop or change any medicine "
            "on your own.",
    "medium": "Ask your doctor or pharmacist whether these can be taken together, or whether you need monitoring "
              "or different timing.",
    "low": "No action is needed from this check. Always tell your doctor or pharmacist every medicine you take.",
    "unknown": "MediSafe couldn't check this pair reliably. Ask your pharmacist.",
}

# words too general to stand for a class on their own ("other acid secretion inhibitors" is not about PPIs)
GENERIC_HEADS = {"inhibitor", "inhibitors", "blocker", "blockers", "antagonist", "antagonists", "agonist", "agonists",
                 "drugs", "preparations", "agents", "analogue", "analogues", "derivatives"}
CLASS_STOP = {"drugs", "drug", "preparations", "preparation", "agents", "agent", "combined", "specific", "other",
              "and", "for", "used", "of", "the", "with", "combination"}


def risks_in(texts):
    """The fixed risk terms whose keywords appear in the source texts (in vocabulary order)."""
    blob = " ".join(t for t in texts if t)
    return [label for label, rx in _TERMS if rx.search(blob)]


def _product_for(item):
    """Catalogue product behind a checked item: the item itself, its id, or one sold with the same generic."""
    if isinstance(item, Product):
        return item
    pid = getattr(item, "id", None)
    if pid:
        return db.session.get(Product, pid)
    gen = (getattr(item, "generic", "") or "").strip()
    return Product.active().filter(Product.generic == gen, Product.therapeutic_class.isnot(None)).first() if gen else None


def classes_of(item, ingredients):
    """Therapeutic classes of a medicine: those the catalogue gives any product with the same generic (some products
    of a brand lack the field), and its ingredients' monograph drug class."""
    out = {}
    gen = (getattr(item, "generic", "") or "").strip()
    rows = Product.active().with_entities(Product.therapeutic_class).filter(
        Product.generic == gen, Product.therapeutic_class.isnot(None)).distinct().limit(10).all() if gen else []
    for (tc,) in rows:
        for c in tc.split(","):
            if c.strip():
                out[c.strip().casefold()] = c.strip()
    for i in ingredients:
        gm = Generic.query.filter_by(name_key=i).first()
        if gm and (gm.drug_class or "").strip():
            out.setdefault(gm.drug_class.strip().casefold(), gm.drug_class.strip())
    return out


def _class_keys(cls):
    """Words a label uses for a class: the abbreviation in brackets ("NSAIDs") and the last meaningful word
    ("Proton Pump Inhibitor" -> "inhibitor" is too broad, so the whole phrase is used when it has 2-3 words)."""
    keys = [m.lower().rstrip("s") for m in re.findall(r"\(([A-Za-z]{2,10})\)", cls)]
    words = [w for w in re.findall(r"[a-z][a-z-]+", re.sub(r"\(.*?\)", "", cls.lower())) if w not in CLASS_STOP]
    if words:
        keys.append(" ".join(words[-3:]).rstrip("s"))
        if words[-1] not in GENERIC_HEADS:
            keys.append(words[-1].rstrip("s"))
    return [k for k in dict.fromkeys(keys) if len(k) >= 4]


def class_warning(item, cls):
    """A sentence in the medicine's own label that warns about combining it with OTHER medicines of the class."""
    p = _product_for(item)
    info = ClinicalInfo.query.filter_by(product_id=p.id).first() if p else None
    if not info:
        return None
    for key in _class_keys(cls):
        rx = re.compile(r"\bother\s+(?:[\w-]+\s+){0,3}?" + re.escape(key).replace(r"\ ", r"\s+") + r"\w*", re.I)
        for field in (info.interaction, info.precautions, info.contraindications):
            if not field:
                continue
            m = rx.search(field)
            if m:
                start = max(field.rfind(".", 0, m.start()) + 1, m.start() - 220)
                end = field.find(".", m.end())
                return f"{p.brand} label: “{field[start:end if end != -1 else m.end() + 200].strip()}.”"
    return None


def assess(pair, a, b, ia, ib):
    """{risk, level, reason, reason_kind, risks, next_step, same_class, class_evidence, confidence}."""
    cat = pair.get("category_recorded") or pair.get("category")      # the grade from records, before the FDA rule
    texts = list(pair.get("verified") or []) + [pair.get("management") or ""] + \
        [r.get("mechanism") or "" for r in pair.get("records") or []] + \
        [r.get("management") or "" for r in pair.get("records") or []]
    ca, cb = classes_of(a, ia), classes_of(b, ib)
    # most specific first: a named group with an abbreviation ("... (NSAIDs)"), then the longest name
    shared = sorted((ca[k] for k in set(ca) & set(cb)), key=lambda c: ("(" not in c, -len(c)))
    same_cls = shared[0] if shared else None
    evidence = None
    if same_cls:
        evidence = class_warning(a, same_cls) or class_warning(b, same_cls)
    unmapped = pair.get("mapping_uncertain") or []
    risks = risks_in(texts)
    if cat == "duplicate":
        same = re.search(r"Both medicines contain (.+?)\. ", " ".join(pair.get("verified") or []) + " ")
        ing = same.group(1) if same else "the same active ingredient"
        risk, kind = "high", "duplicate"
        reason = (f"Both contain {ing}. Taking both can add up to too much of it (an accidental double dose).")
        risks = ["Too much of the same medicine (overdose)"] + [r for r in risks if r != "Too much of the same medicine (overdose)"]
    elif cat == "high":
        risk, kind, reason = "high", "interaction", "A serious interaction between these medicines is recorded."
    elif cat in ("moderate", "ungraded"):
        risk, kind = "medium", "interaction"
        reason = ("An interaction between these medicines is recorded." if cat == "moderate" else
                  "An interaction is recorded, but its severity isn't graded.")
    elif cat == "low":
        risk, kind, reason = "low", "interaction", "A minor interaction is recorded."
    elif same_cls and evidence:
        risk, kind = "medium", "same_class"
        reason = f"Both are {same_cls}. The product label warns about taking it with other medicines of this group."
        risks = risks or risks_in([evidence]) or ["Stronger shared effects and side effects"]
    elif cat == "documented":
        risk, kind, reason = "medium", "label", "A product label or monograph names this combination."
    elif unmapped:
        risk, kind = "unknown", "no_data"
        reason = (f"{', '.join(unmapped)} couldn't be matched reliably to the interaction database, so this pair "
                  "couldn't be checked.")
    else:
        risk, kind = "low", "none_recorded"
        reason = "No significant interaction is recorded in the data checked. This is not a guarantee of safety."
    # FDA liver-enzyme rule: raises the grade when it is stronger than what is recorded; always explains "why"
    enzyme = pair.get("enzyme") or []
    why = [h["why"] for h in enzyme]
    if enzyme and kind != "duplicate" and LEVEL[enzyme[0]["level"]] > LEVEL[risk]:
        top = enzyme[0]
        risk, kind = top["level"], "enzyme"
        reason = (f"{top['modulator']} changes how the body clears {top['affected']}, which is a known and "
                  f"significant effect (U.S. FDA).")
        if cat in ("low", "moderate", "ungraded", "documented"):
            reason += " A milder interaction is also recorded."
    for h in enzyme:
        if h["risk"] not in risks:
            risks.append(h["risk"])
    note = None
    if same_cls and kind not in ("same_class", "duplicate"):
        note = (f"Both are {same_cls}. Medicines of the same group can have overlapping effects; no specific "
                "warning about this combination was found.")
    return {"risk": risk, "level": LEVEL[risk], "reason": reason, "reason_kind": kind, "risks": risks, "why": why,
            "enzyme_evidence": [h["evidence"] for h in enzyme],
            "next_step": NEXT_STEP[risk], "same_class": same_cls, "class_evidence": evidence, "class_note": note,
            # where the grade comes from; never a probability
            "basis": {"duplicate": "MediSafe rule (same active ingredient)", "interaction": "Recorded severity",
                      "same_class": "Product label warning", "label": "Product label / monograph",
                      "enzyme": "U.S. FDA table of liver-enzyme (CYP) inhibitors, inducers and sensitive medicines",
                      "none_recorded": "No record found", "no_data": "Not enough data"}[kind]}
