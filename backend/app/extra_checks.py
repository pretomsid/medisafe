"""Extra safety checks from the MediSafe brief: total daily dose and food/drink interactions.

Both only use published data stored with its source (IngredientLimit, FoodInteraction) or label text quoted as
published. Without data the result says so ("no limit data"); nothing is ever reported as safe.
"""
import re

from . import rx_parse
from .models import FoodInteraction, IngredientLimit

_STRENGTH = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|g|gm|mcg|µg)\b", re.I)
_TO_MG = {"mg": 1.0, "g": 1000.0, "gm": 1000.0, "mcg": 0.001, "µg": 0.001}
FOOD_WORDS = re.compile(r"\b(food|meals?|empty stomach|alcohol|ethanol|grapefruit|milk|dairy|antacids?|caffeine|"
                        r"juice|tyramine|cheese)\b", re.I)


def strength_mg(strength, n_ingredients):
    """'500 mg' -> [500]; '500 mg+65 mg' -> [500, 65]. Per-volume strengths ('120 mg/5 ml') and anything that
    doesn't line up with the ingredient list return None (can't be added up safely)."""
    s = strength or ""
    if "/" in s:
        return None
    vals = [float(v) * _TO_MG[u.lower()] for v, u in _STRENGTH.findall(s)]
    return vals if vals and len(vals) == n_ingredients else None


def units_per_day(slots=None, pattern=None, freq=None):
    """From reminder slots, a confirmed schedule, or an explicit 1+0+1 notation. None if not explicit."""
    if slots:
        total = sum(float(s.get("qty") or 0) for s in slots)
        return total or None
    if pattern:
        total = sum(float(v or 0) for v in pattern.values())
        return total or None
    pat = rx_parse.parse_pattern(freq or "")
    return sum(pat.values()) or None if pat else None


def dose_checks(doses):
    """doses: [{"name", "origin", "ingredients": [..lowercase..], "strength", "per_day"}].
    Returns (checks with a published limit, ingredient names with a computable total but no limit data)."""
    totals = {}
    for d in doses:
        mgs = strength_mg(d.get("strength"), len(d["ingredients"]))
        if not mgs or not d.get("per_day"):
            continue
        for ing, mg in zip(d["ingredients"], mgs):
            t = totals.setdefault(ing, {"total": 0.0, "parts": []})
            t["total"] += mg * d["per_day"]
            t["parts"].append({"name": d["name"], "origin": d["origin"], "mg_per_day": round(mg * d["per_day"], 2)})
    checks, no_limit = [], []
    for ing, t in totals.items():
        lim = IngredientLimit.query.filter_by(ingredient=ing).first()
        if not lim:
            no_limit.append(ing.title())
            continue
        checks.append({"ingredient": ing.title(), "total_mg": round(t["total"], 2), "limit_mg": lim.max_daily_mg,
                       "over": t["total"] > lim.max_daily_mg, "source": lim.source, "note": lim.note or "",
                       "parts": t["parts"]})
    checks.sort(key=lambda c: (not c["over"], c["ingredient"]))
    return checks, sorted(no_limit)


def food_checks(items):
    """items: [(medicine name, [lowercase ingredients])] -> recorded food/drink interactions for them."""
    out, seen = [], set()
    for name, ings in items:
        for ing in ings:
            for r in FoodInteraction.query.filter_by(ingredient=ing):
                key = (name, r.id)
                if key not in seen:
                    seen.add(key)
                    out.append({"medicine": name, **r.to_dict()})
    order = {"high": 0, "moderate": 1, "low": 2}
    return sorted(out, key=lambda x: (order.get(x["severity"], 3), x["medicine"]))


def label_food_mentions(label):
    """Sentences in a published drug label that mention food, meals, alcohol, grapefruit, dairy … (quoted as is)."""
    if not label or not label.get("found"):
        return []
    found = []
    for sec in label.get("sections", []):
        for sentence in re.split(r"(?<=[.!?])\s+", sec.get("text") or ""):
            if FOOD_WORDS.search(sentence) and 20 <= len(sentence) <= 400 and sentence not in found:
                found.append(sentence.strip())
            if len(found) >= 6:
                return found
    return found
