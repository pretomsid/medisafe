"""HTTP client for MedEx. Refuses to send anything unless the operator has recorded MedEx's written consent
(see sources/medex/__init__.py). Timeout, retries with backoff on network errors / 5xx / 429, and a minimum
interval between requests so the site is never hammered. A CAPTCHA / security-check page is never solved or
worked around: it raises "blocked" and no further request is sent for BLOCK_COOLDOWN seconds."""
import re
import logging
import threading
import time

import requests

from . import config, configured
from .exceptions import MedexError

log = logging.getLogger(__name__)
TIMEOUT = 15
MAX_RETRIES = 3
USER_AGENT = "MediSafe-academic/1.0 (authorized price lookup)"
_last = {"t": 0.0}
_throttle = threading.Lock()
_session = None
BLOCK_COOLDOWN = 30 * 60
_blocked = {"until": 0.0}
_CHALLENGE = re.compile(r"<title>[^<]*security check|captcha", re.I)


def is_challenge(text):
    """MedEx's anti-bot page ("Security Check | MedEx" with a CAPTCHA) instead of the requested page."""
    return bool(_CHALLENGE.search((text or "")[:20000]))


def _http(url):
    """GET url -> (status, text). Separate so tests replace it; never reached without authorization."""
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html"})
    r = _session.get(url, timeout=TIMEOUT)
    return r.status_code, r.text


def get(path, sleep=None, clock=None):
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    if not configured():
        raise MedexError("MedEx lookups are disabled: no written authorization recorded "
                         "(MEDEX_AUTHORIZED=1 and MEDEX_CONSENT_REF)", "not_authorized")
    if clock() < _blocked["until"]:
        raise MedexError("MedEx asked for a CAPTCHA earlier; lookups paused", "blocked")
    cfg = config()
    url = cfg["base"] + path
    for attempt in range(MAX_RETRIES + 1):
        with _throttle:
            wait = cfg["min_interval"] - (clock() - _last["t"])
            if wait > 0:
                sleep(wait)
            _last["t"] = clock()
        try:
            status, text = _http(url)
        except Exception as e:                       # timeout, DNS, connection reset
            log.warning("MedEx request failed (%s/%s): %s %s", attempt + 1, MAX_RETRIES + 1, url, e)
            if attempt == MAX_RETRIES:
                raise MedexError(f"MedEx unreachable: {e}", "unreachable")
            sleep(2 ** attempt)
            continue
        if status == 404:
            raise MedexError(f"MedEx page not found: {path}", "not_found")
        if (status == 429 or status >= 500) and attempt < MAX_RETRIES:
            log.warning("MedEx HTTP %s, retrying: %s", status, url)
            sleep(2 ** attempt)
            continue
        if status >= 400:
            raise MedexError(f"MedEx HTTP {status}", "http_error")
        if is_challenge(text):
            _blocked["until"] = clock() + BLOCK_COOLDOWN
            log.warning("MedEx returned a CAPTCHA/security check; pausing lookups for %ss", BLOCK_COOLDOWN)
            raise MedexError("MedEx asked for a CAPTCHA; not bypassed", "blocked")
        return url, text
    raise MedexError("MedEx unreachable after retries", "unreachable")
