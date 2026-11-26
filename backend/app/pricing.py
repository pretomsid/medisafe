"""Package price parsing. Plain text rules, no dataset or model involved.

Pack descriptions look like "Unit Price: ৳ 1.20,(20's pack: ৳ 24.00)", "100 ml bottle: ৳ 40.00",
"15 gm tube: ৳ 120" or "200 metered doses: ৳ 350". Prices are only compared when both products
are priced in the same unit (per tablet/capsule, ml, gm or dose).
"""
import re

_UNIT_PRICE = re.compile(r"Unit Price:\s*৳\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_PACK_PRICE = re.compile(r"^\s*([\d.]+)\s*(ml|gm|mg|iu|metered doses?|metered sprays?|tablets?)\b[^:]*:\s*৳\s*([\d,]+(?:\.\d+)?)",
                         re.IGNORECASE)
_FIRST_PRICE = re.compile(r"৳\s*([\d,]+(?:\.\d+)?)")
_UNIT_NAME = {"ml": "ml", "gm": "gm", "mg": "mg", "iu": "IU", "tablet": "tablet", "tablets": "tablet",
              "metered dose": "dose", "metered doses": "dose", "metered spray": "dose", "metered sprays": "dose"}


def normalized_price(package):
    """'100 ml bottle: ৳ 40.12' -> (0.4012, 'ml'); 'Unit Price: ৳ 1.20' -> (1.2, 'unit'); unknown -> (None, None)."""
    text = package or ""
    m = _UNIT_PRICE.search(text)
    if m:
        return float(m.group(1).replace(",", "")), "unit"
    m = _PACK_PRICE.search(text)
    if m:
        size, unit, price = float(m.group(1)), m.group(2).lower(), float(m.group(3).replace(",", ""))
        if size > 0:
            return price / size, _UNIT_NAME.get(unit, unit)
    return None, None


def first_price(package):
    """First Taka amount in a pack description, or None."""
    m = _FIRST_PRICE.search(package or "")
    return float(m.group(1).replace(",", "")) if m else None
