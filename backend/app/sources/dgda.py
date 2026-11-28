"""DGDA (Directorate General of Drug Administration) registry: availability check and verification rules.

The official registry is published through DGHS:
    https://fhir.dghs.gov.bd/core/ValueSet-dgda-registered-drugs.html
    https://tr.ocl.dghs.gov.bd/orgs/MoHFW/collections/dgda-registered-drugs-valueset/
Both returned HTTP 502 on every check on 2026-11-29, so its contents, size, access method and licence could not be
verified. This module therefore only checks whether the registry answers; it does not guess a query format.

Verification rules (product.dgda_status):
    unverified         default
    listed_oushodh     Oushodh says the product is in its DGDA import ("Listed as DGDA-registered by Oushodh")
    verified_registry  matched to a registry record; requires the registry reference (dgda_ref) and date. Set only
                       by an admin who checked the registry (PUT /api/admin/products/<id>/verification) or by a
                       future registry import, never because a product appears in another database
    not_found          an admin checked the registry and could not find it
"""
import time
import urllib.request

URLS = ["https://fhir.dghs.gov.bd/core/ValueSet-dgda-registered-drugs.html",
        "https://tr.ocl.dghs.gov.bd/orgs/MoHFW/collections/dgda-registered-drugs-valueset/"]
STATUSES = ("unverified", "listed_oushodh", "verified_registry", "not_found")
LABELS = {"unverified": "Unverified", "listed_oushodh": "Listed as DGDA-registered by Oushodh",
          "verified_registry": "Verified in the DGDA registry", "not_found": "Not found in the DGDA registry"}
_CACHE = {"at": 0, "result": None}


def _probe(url, timeout=8):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "MediSafe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


def status(force=False, probe=_probe):
    """{"available": bool, "checked_at", "details": {url: http status or None}}; cached for 10 minutes."""
    if not force and _CACHE["result"] and time.time() - _CACHE["at"] < 600:
        return _CACHE["result"]
    details = {u: probe(u) for u in URLS}
    res = {"available": any(s and 200 <= s < 400 for s in details.values()),
           "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "details": details,
           "message": None if any(s and 200 <= s < 400 for s in details.values()) else
           "The DGDA registry (DGHS FHIR / OCL) is not answering, so registry verification is unavailable."}
    _CACHE.update(at=time.time(), result=res)
    return res


def validate_verification(status_value, ref):
    """Returns an error message or None. verified_registry needs a registry reference."""
    if status_value not in STATUSES:
        return f"Status must be one of: {', '.join(STATUSES)}"
    if status_value == "listed_oushodh":
        return "listed_oushodh is set only by the Oushodh sync"
    if status_value == "verified_registry" and not (ref or "").strip():
        return "Give the DGDA registry reference (registration number or registry code) you checked"
    return None
