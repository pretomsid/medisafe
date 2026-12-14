"""Interactions explained by liver enzymes (CYP), from the U.S. FDA table of substrates, inhibitors and inducers.

Many serious interactions happen because one medicine changes how fast the liver breaks down another:
  - an INHIBITOR slows the enzyme down, so a medicine that depends on it builds up in the blood (more side effects);
  - an INDUCER speeds the enzyme up, so that medicine's level falls (it may stop working).
The FDA table (app/data/fda_cyp_table.json, public domain) names which medicines are strong or moderate inhibitors
and inducers of each enzyme, and which medicines are "sensitive" to them (blood level up >=5-fold with a strong
inhibitor) or "moderately sensitive" (2 to <5-fold). The grade below follows those FDA definitions only:

    strong inhibitor   + sensitive substrate             -> high   (level >=5x)
    strong inhibitor   + moderately sensitive substrate  -> medium (level 2-5x)
    moderate inhibitor + sensitive substrate             -> medium (level 2-5x)
    strong inducer     + sensitive substrate             -> high   (level down >=80%)
    strong inducer     + moderately sensitive substrate  -> medium
    moderate inducer   + sensitive substrate             -> medium (level down 50-80%)

Exceptions written in the FDA footnotes are applied (ciprofloxacin acts strongly on tizanidine-like CYP1A2
substrates; ritonavir/cobicistat "boosting" of HIV medicines is intended). A medicine that isn't in the table gives
no result: that means "not in this table", never "no interaction". Nothing here is predicted or generated.
"""
import json
import logging
import os
from functools import lru_cache

from . import normalize

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fda_cyp_table.json")
RANK = {"medium": 2, "high": 3}
ENZYME_PLAIN = {"CYP3A": "CYP3A", "CYP2D6": "CYP2D6", "CYP2C19": "CYP2C19", "CYP2C9": "CYP2C9", "CYP2C8": "CYP2C8",
                "CYP2B6": "CYP2B6", "CYP1A2": "CYP1A2"}


@lru_cache(maxsize=1)
def table():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        # never break the whole checker: without the table the rule simply finds nothing (and says so in the log)
        logging.getLogger(__name__).exception("FDA CYP table could not be read: the enzyme rule is off")
        return {"enzymes": {}, "footnote_rules": {"strong_for_sensitive": {}, "intended_boosting": {"boosters": [], "boosted": []}},
                "source": "", "url": "", "content_current_as_of": "", "retrieved": "", "licence": ""}


def _key(name):
    """FDA names are U.S. names: 'rifampicin' -> 'rifampin' via the verified synonyms; salts and notes removed."""
    base = normalize.salt_moiety(normalize.strip_notes(name or "")[0])[0]
    base = base.replace("st. john", "st john").replace("st.john", "st john")
    return normalize.VERIFIED_SYNONYMS.get(base, base)


def _grade(mod_strength, sub_kind):
    if mod_strength == "strong" and sub_kind == "sensitive":
        return "high"
    if mod_strength == "strong" or sub_kind == "sensitive":
        return "medium"
    return None                  # moderate modulator + moderately sensitive substrate: not graded by this rule


def _explain(kind, mod, sub, enzyme, grade):
    m, s = mod.title(), sub.title()
    if kind == "inhibitor":
        size = "5 times or more" if grade == "high" else "2 to 5 times"
        return (f"{m} slows down a liver enzyme ({enzyme}) that the body uses to clear {s}. {s} can build up to "
                f"{size} its usual level in the blood, which makes its side effects more likely.")
    size = "by 80% or more" if grade == "high" else "by about half or more"
    return (f"{m} speeds up a liver enzyme ({enzyme}) that the body uses to clear {s}. The level of {s} in the blood "
            f"can fall {size}, so it may not work as well as it should.")


def _one_way(mods, subs):
    """mods: ingredients that may change the enzyme; subs: ingredients that may be affected. Returns hits."""
    t = table()
    strong_for_sensitive = t["footnote_rules"]["strong_for_sensitive"]
    boost = t["footnote_rules"]["intended_boosting"]
    hits = []
    for mod_raw in mods:
        mk = _key(mod_raw)
        for sub_raw in subs:
            sk = _key(sub_raw)
            if not mk or not sk or mk == sk:
                continue
            if mk in boost["boosters"] and sk in boost["boosted"]:
                continue                                  # intended boosting (FDA footnote 6)
            for enzyme, e in t["enzymes"].items():
                sub_kind = "sensitive" if sk in e["sensitive"] else "moderate_sensitive" if sk in e["moderate_sensitive"] else None
                if not sub_kind:
                    continue
                for kind in ("inhibitor", "inducer"):
                    strength = ("strong" if mk in e[f"strong_{kind}"] else "moderate" if mk in e[f"moderate_{kind}"] else None)
                    footnote = None
                    if kind == "inhibitor" and strength == "moderate" and sub_kind == "sensitive" \
                            and mk in strong_for_sensitive.get(enzyme, []):
                        strength, footnote = "strong", strong_for_sensitive["_why"]
                    grade = _grade(strength, sub_kind) if strength else None
                    if not grade:
                        continue
                    hits.append({
                        "level": grade, "enzyme": enzyme, "kind": kind, "modulator": mk.title(), "affected": sk.title(),
                        "strength": strength, "sensitivity": sub_kind,
                        "why": _explain(kind, mk, sk, ENZYME_PLAIN[enzyme], grade),
                        "risk": "Higher level of a medicine in the blood" if kind == "inhibitor" else "A medicine may work less well",
                        "evidence": (f"FDA table: {mk} is a {strength} {enzyme} {kind}; {sk} is a "
                                     f"{'sensitive' if sub_kind == 'sensitive' else 'moderately sensitive'} {enzyme} substrate."
                                     + (f" {footnote}" if footnote else "")),
                    })
    return hits


def check(ia, ib):
    """Enzyme-based hits between the ingredients of two medicines, strongest first (both directions)."""
    hits = _one_way(ia, ib) + _one_way(ib, ia)
    seen, out = set(), []
    for h in sorted(hits, key=lambda h: -RANK[h["level"]]):
        k = (h["modulator"], h["affected"], h["kind"])
        if k not in seen:                                # one line per pair and direction (strongest enzyme)
            seen.add(k)
            out.append(h)
    return out


def source():
    t = table()
    return {"citation": t["source"], "url": t["url"], "current_as_of": t["content_current_as_of"],
            "retrieved": t["retrieved"], "licence": t["licence"]}
