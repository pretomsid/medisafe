"""MedEx (medex.com.bd) price adapter: DISABLED unless MediSafe has MedEx's written permission.

MedEx's Terms of Use (sec. 2a/2b) forbid bots, crawlers and data extraction without express written consent, and
MedEx offers no public API. So this adapter never sends a request unless an operator sets BOTH:

    MEDEX_AUTHORIZED=1
    MEDEX_CONSENT_REF=<reference to MedEx's written consent, e.g. "email 2026-12-10 from ...">

Optional: MEDEX_BASE_URL (default https://medex.com.bd), MEDEX_CACHE_DAYS (default 7), MEDEX_MIN_INTERVAL
(seconds between requests, default 2).

Without them the cost calculator keeps using the listed prices already in the catalogue (CC-BY snapshot).
Development and tests use hand-made HTML fixtures (tests/fixtures/medex), never the live site.
"""
import os

SOURCE = "medex"
SOURCE_NAME = "MedEx (medex.com.bd, authorized)"
DEFAULT_BASE = "https://medex.com.bd"


def config():
    def _num(name, default):
        try:
            return float(os.environ.get(name, default))
        except ValueError:
            return float(default)
    return {"authorized": os.environ.get("MEDEX_AUTHORIZED") == "1",
            "consent_ref": os.environ.get("MEDEX_CONSENT_REF", "").strip(),
            "base": os.environ.get("MEDEX_BASE_URL", DEFAULT_BASE).rstrip("/"),
            "cache_days": _num("MEDEX_CACHE_DAYS", 7),
            "min_interval": _num("MEDEX_MIN_INTERVAL", 2)}


def configured():
    c = config()
    return c["authorized"] and bool(c["consent_ref"])
