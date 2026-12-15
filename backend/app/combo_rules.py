"""Combined-effect checks: risks that build up when several medicines with the same kind of effect are taken together.

Pair checks look at two medicines at a time. Some published warnings are about a group: an ACE inhibitor/ARB + a
diuretic + an NSAID together ("triple whammy", kidney injury), an opioid + benzodiazepine + gabapentinoid (breathing),
two or more serotonergic medicines (serotonin syndrome)... The rules and their sources are in
app/data/combination_rules.json. A rule fires only when its groups are covered by at least two different medicines
(one combination tablet is not checked against itself). No rule found means only that: never "safe".
"""
import json
import logging
import os
from functools import lru_cache

from . import normalize

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "combination_rules.json")
# extra trailing words that only describe the salt/ester form in catalogue names ("rizatriptan benzoate")
_EXTRA_SALT = {"benzoate", "etexilate", "diethylamine", "polistirex", "chloride", "bicarbonate", "monohydrate"}
# skin, eye, ear and nose products: too little reaches the blood for these whole-body warnings
_LOCAL_FORMS = ("gel", "cream", "ointment", "lotion", "eye", "ear", "nasal", "ophthalmic", "otic", "topical",
                "patch", "spray", "shampoo", "soap", "mouthwash", "vaginal", "lozenge", "plaster")


@lru_cache(maxsize=1)
def rules():
    try:
        with open(PATH, encoding="utf-8") as f:
            out = json.load(f).get("rules", [])
        for r in out:
            # a group whose medicines come from an evidence file (e.g. FDA labels that warn about QT prolongation):
            # every listed medicine keeps the link to its own label
            for g, fname in r.get("group_files", {}).items():
                with open(os.path.join(os.path.dirname(PATH), fname), encoding="utf-8") as f:
                    meds = json.load(f).get("medicines", {})
                r.setdefault("groups", {})[g] = sorted(meds)
                r.setdefault("evidence", {}).update({key(n): v.get("url") for n, v in meds.items()})
        return out
    except (OSError, ValueError):
        # never break the whole checker: without the file the combined-effect check simply finds nothing
        logging.getLogger(__name__).exception("combination_rules.json could not be read: combined-effect check off")
        return []


def key(name):
    """'Losartan Potassium' -> 'losartan'; 'Rizatriptan Benzoate' -> 'rizatriptan'; 'Potassium Chloride' ->
    'potassium'. Uses the verified synonyms so U.S./British names meet."""
    words = normalize.salt_moiety(normalize.strip_notes(name or "")[0])[0].split(" ")
    while len(words) > 1 and words[-1] in _EXTRA_SALT:
        words.pop()
    base = " ".join(words).replace("st. john", "st john")
    return normalize.VERIFIED_SYNONYMS.get(base, base)


def is_local(form):
    f = (form or "").casefold()
    return any(w in f for w in _LOCAL_FORMS)


def check(items):
    """items: [(medicine name, [ingredient names], form or None)]. Returns the combined-effect findings, most
    severe first: {id, title, severity, risk, next_step, members: [{group, medicines}], medicines, source, url}."""
    meds = [(name, {key(i) for i in ings if i}) for name, ings, form in items if not is_local(form)]
    out = []
    for r in rules():
        groups = {g: {key(n) for n in names} for g, names in r.get("groups", {}).items()}
        members = []
        for g, names in groups.items():
            hit = [(name, sorted(ks & names)) for name, ks in meds if ks & names]
            if hit:
                ev = r.get("evidence", {})
                members.append({"group": g, "medicines": [n for n, _ in hit],
                                "evidence": [{"medicine": n, "ingredient": i, "url": ev[i]}
                                             for n, ks in hit for i in ks if ev.get(i)]})
        involved = sorted({m for x in members for m in x["medicines"]})
        present = {x["group"] for x in members}
        if (len(present) < r.get("min_groups", 2) or len(involved) < r.get("min_medicines", 2)
                or not set(r.get("required", [])) <= present):
            continue
        if len(groups) > 1 and not _spread(members, r.get("min_groups", 2)):
            continue
        out.append({"id": r["id"], "title": r["title"], "severity": r["severity"], "risk": r["risk"],
                    "next_step": r["next_step"], "members": members, "medicines": involved,
                    "source": r["source"], "url": r["url"], "more_urls": r.get("more_urls", [])})
    order = {"high": 0, "moderate": 1}
    return sorted(out, key=lambda f: (order.get(f["severity"], 2), -len(f["medicines"])))


def _spread(members, need):
    """At least two medicines must contribute: no single medicine (e.g. one combination tablet) may cover `need`
    groups by itself, since that is one product's own make-up, not a combination the patient is taking."""
    per_med = {}
    for x in members:
        for m in x["medicines"]:
            per_med.setdefault(m, set()).add(x["group"])
    return all(len(g) < need for g in per_med.values())
