"""Comparison keys for matching a MedEx page to a catalogue product. Reuses the catalogue's own normalisers."""
import re

from ... import normalize


def name_key(s):
    return normalize.norm_name(s or "")


def strength_key(s):
    return re.sub(r"\s+", "", (s or "").lower())


def form_key(s):
    """'Tablet (Extended Release)' -> 'tablet-mr'; 'Tab' -> 'tablet'; '' -> ''."""
    f = normalize.norm_form(s or "")
    return f["family"] + ("-mr" if f["modified_release"] else "") if f["family"] else ""


def maker_key(s):
    """"Beximco Pharmaceuticals Ltd." and "Beximco Pharma" -> "beximco"."""
    words = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split()
    stop = {"ltd", "limited", "pharmaceuticals", "pharmaceutical", "pharma", "laboratories", "laboratory", "labs",
            "industries", "plc", "co", "company", "bangladesh", "bd"}
    return " ".join(w for w in words if w not in stop)
