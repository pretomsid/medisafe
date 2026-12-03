"""Turn prescription text into structured fields, conservatively.

Only explicit notation is converted. Anything ambiguous returns None, so the review screen shows it as
"not specified" and the patient fills it in from the paper. Nothing here guesses a dose, time or duration.

  "1+0+1"   -> morning 1, noon 0, night 1      (Bangladeshi 3-part notation: morning + noon + night)
  "1+0+0+1" -> morning, noon, evening, night
  "½+0+½"   -> 0.5 each
  "HS"      -> night 1 (hora somni = at bedtime)
  "BD", "TDS", "twice daily" -> None (how many per day is clear, but the times are not)
"""
import re

FRACTIONS = {"½": 0.5, "1/2": 0.5, "¼": 0.25, "1/4": 0.25, "¾": 0.75, "3/4": 0.75}
_NUM = r"(?:\d+(?:\.\d+)?|½|¼|¾|1/2|1/4|3/4)"
PATTERN = re.compile(rf"^\s*({_NUM})\s*[+\-]\s*({_NUM})\s*[+\-]\s*({_NUM})(?:\s*[+\-]\s*({_NUM}))?\s*$")


def _num(s):
    return FRACTIONS.get(s, None) if s in FRACTIONS else float(s)


def parse_pattern(freq):
    """Returns {"morning", "noon", "evening", "night"} (units per slot) or None."""
    f = (freq or "").strip()
    if not f:
        return None
    m = PATTERN.match(f)
    if m:
        a, b, c, d = m.groups()
        vals = [_num(a), _num(b), _num(c)] + ([_num(d)] if d else [])
        if any(v > 10 for v in vals):
            return None
        if d:
            return dict(zip(("morning", "noon", "evening", "night"), vals))
        return {"morning": vals[0], "noon": vals[1], "evening": 0.0, "night": vals[2]}
    if re.fullmatch(r"(?i)h\.?s\.?|at bed ?time|bedtime", f):
        return {"morning": 0.0, "noon": 0.0, "evening": 0.0, "night": 1.0}
    return None


DURATION = re.compile(r"(?i)^\s*(?:for\s+)?(\d{1,3})\s*(d|day|days|din|w|wk|wks|week|weeks)\b")


def parse_duration(text):
    """'7 days' -> 7, '2 weeks' -> 14. Months, 'continue', 'until review' -> None (not a fixed number of days)."""
    m = DURATION.search(text or "")
    if not m:
        return None
    n = int(m.group(1))
    days = n * 7 if m.group(2).lower().startswith("w") else n
    return days if 0 < days <= 366 else None


def parse_meal(*texts):
    t = " ".join(x for x in texts if x).lower()
    if re.search(r"\b(after (meal|food|eating|breakfast|lunch|dinner)s?|p\.?\s?c\.?|khawar pore)\b|খাবারের পর", t):
        return "after"
    if re.search(r"\b(before (meal|food|eating|breakfast|lunch|dinner)s?|a\.?\s?c\.?|empty stomach|khali pete)\b|খাবারের আগে|খালি পেটে", t):
        return "before"
    return ""


def draft_item(m, position=0):
    """Extractor output (one medicine) -> editable item for the review screen."""
    match = m.get("match") or {}
    freq = (m.get("frequency") or "").strip()
    pattern = parse_pattern(freq)
    dur = (m.get("duration") or "").strip()
    return {
        "position": position,
        "raw_text": (m.get("raw") or "")[:255],
        "name": (m.get("name") or "").strip()[:120],
        "product_id": match.get("id"),
        "generic": match.get("generic") or "",
        "strength": (m.get("strength") or match.get("strength") or "")[:60],
        "form": match.get("form") or "",
        "dose": (m.get("dose") or "")[:60],
        "frequency": freq[:60],
        "pattern": pattern,
        "duration_text": dur[:60],
        "duration_days": parse_duration(dur),
        "meal": parse_meal(m.get("instructions"), freq, m.get("raw")),
        "instructions": (m.get("instructions") or "")[:255],
        # unsure if the reader said so, the name isn't in the catalogue, or the brand has several products
        # (e.g. capsule and injection) that the written strength doesn't tell apart
        "uncertain": bool(m.get("uncertain")) or not match or bool(match.get("ambiguous")),
        "matched": bool(match),
        # a catalogue brand close to a misread name; only applied if the patient accepts it
        "suggestion": _suggestion(m),
    }


def _suggestion(m):
    sm = m.get("suggestion_match") or {}
    if not m.get("suggestion") or not sm.get("id"):
        return None
    return {"name": m["suggestion"], "product_id": sm["id"], "generic": sm.get("generic") or "",
            "form": sm.get("form") or "", "strength": sm.get("strength") or ""}
