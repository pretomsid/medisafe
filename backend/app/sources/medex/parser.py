"""MedEx brand page HTML -> MedexBrand (BeautifulSoup).

Selectors rely on what a brand page states, not on layout classes alone: labelled blocks (title="Generic Name",
"Strength", "Manufactured by"), links to /generics/ and /companies/, and Taka amounts. Any field the page doesn't
show stays empty. If the brand name or every price-independent identifier is missing, the page is treated as a
structure change and MedexParseError is raised instead of returning half-read data.
"""
import re

from bs4 import BeautifulSoup

from .exceptions import MedexParseError
from .schemas import MedexBrand, PackPrice

_TAKA = r"৳\s*([\d,]+(?:\.\d+)?)"
UNIT_PRICE = re.compile(r"Unit\s*Price\s*:?\s*" + _TAKA, re.I)
PACK = re.compile(r"([^:,()৳\n]{1,40}?)\s*:\s*" + _TAKA)
PACK_SIZE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:'s|’s)?\s*([a-zA-Z ]*)", re.I)
UNIT_WORDS = {"ml": "ml", "gm": "gm", "g": "gm", "mg": "mg", "iu": "IU", "metered doses": "dose", "metered dose": "dose",
              "metered sprays": "dose", "metered spray": "dose", "doses": "dose", "dose": "dose"}


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _money(s):
    return float(s.replace(",", ""))


def _labelled(soup, *titles):
    for t in titles:
        el = soup.find(attrs={"title": re.compile(rf"^\s*{re.escape(t)}\s*$", re.I)})
        if el:
            return _clean(el.get_text(" "))
    return ""


def _link_text(soup, part):
    a = soup.find("a", href=re.compile(part))
    return _clean(a.get_text(" ")) if a else ""


def parse_pack_label(label):
    """"20's pack" -> (20, "unit"); "100 ml bottle" -> (100, "ml"); "Box" -> (None, "pack")."""
    mx = re.match(r"^\s*(\d+)\s*[xX×]\s*(\d+)\s*$", label)      # "51 x 10" = 51 strips of 10
    if mx:
        return float(int(mx.group(1)) * int(mx.group(2))), "unit"
    m = PACK_SIZE.match(label)
    if not m:
        return None, "pack"
    size, rest = float(m.group(1)), m.group(2).strip().lower()
    for word, unit in sorted(UNIT_WORDS.items(), key=lambda kv: -len(kv[0])):
        if rest.startswith(word):
            return size, unit
    return size, "unit"          # "20's pack", "10 tablets": count of tablets/capsules


def parse_prices(text):
    """Package text -> (unit_price or None, [PackPrice]). Only amounts written next to a label are read."""
    # drop bracketed notes without a price ("60 ml bottle (Banana flavour): ৳ 35"); keep "(51 x 10: ৳ 612.00)"
    text = re.sub(r"\([^()৳]*\)", " ", text or "")
    m = UNIT_PRICE.search(text)
    unit_price = _money(m.group(1)) if m else None
    packs = []
    for pm in PACK.finditer(text):
        label = _clean(pm.group(1)).lstrip("(").strip()
        if not label or re.match(r"(?i)unit\s*price", label):
            continue
        size, unit = parse_pack_label(label)
        packs.append(PackPrice(label=label, size=size, unit=unit, price=_money(pm.group(2))))
    return unit_price, packs


def parse_brand_page(html, url=""):
    if not html or not html.strip():
        raise MedexParseError("Empty page")
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    if not h1:
        raise MedexParseError("No brand heading (h1) found: page structure changed or not a brand page")
    smalls = h1.find_all("small")            # MedEx repeats the form for desktop and mobile layouts
    dosage_form = _clean(smalls[0].get_text(" ")) if smalls else ""
    for sm in smalls:
        sm.extract()
    brand = _clean(h1.get_text(" "))
    generic = _labelled(soup, "Generic Name") or _link_text(soup, r"/generics/")
    strength = _labelled(soup, "Strength")
    maker = _labelled(soup, "Manufactured by", "Manufacturer") or _link_text(soup, r"/companies/")
    dosage_form = dosage_form or _labelled(soup, "Dosage Form")
    if not brand or not (generic or strength or maker):
        raise MedexParseError("Brand page fields not found: page structure changed")
    blocks = soup.select("[class*=package-container]") or [soup]
    unit_price, packs = parse_prices(" , ".join(b.get_text(" ") for b in blocks))
    return MedexBrand(brand=brand, generic=generic, strength=strength, dosage_form=dosage_form, manufacturer=maker,
                      unit_price=unit_price, packs=packs, source_url=url)
