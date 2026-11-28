"""Request rate limiting for write, upload, sign-in and AI endpoints.

Fixed one-minute windows, counted per logged-in user (or per IP address before login). Counters are stored in the
database (RateCounter), so the limit holds across Vercel serverless instances; old windows are deleted as new ones
start. Read-only GET requests are not limited. Disabled in tests unless RATELIMIT_ENABLED is set.

Over the limit -> 429 with a Retry-After header and a plain message.
"""
import re
import time

from flask import current_app, jsonify, request, session

from .models import RateCounter, db

WINDOW = 60  # seconds

# (bucket, requests per minute, matcher). The first matching rule applies; anything else that writes = "write".
RULES = [
    ("auth", 20, re.compile(r"^/api/auth/(login|register|forgot|reset)$")),
    ("ai", 10, re.compile(r"^/api/(assistant|records/\d+/extract)$")),
    ("upload", 15, re.compile(r"^/api/(records|user/photo|admin/import)$")),
    ("report", 20, re.compile(r"^/api/(interactions/(check|report)(\.pdf)?|prices/estimate)$")),
]
WRITE_LIMIT = 120
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def client_ip():
    # Vercel puts the real client address in X-Real-IP (set by its edge, not by the client). Locally: remote_addr.
    return (request.headers.get("X-Real-IP") or request.remote_addr or "unknown")[:45]


def rule_for(path, method):
    if method not in WRITE_METHODS or not path.startswith("/api/"):
        return None
    for name, limit, rx in RULES:
        if rx.match(path):
            return name, limit
    return "write", WRITE_LIMIT


def check():
    """before_request hook. Returns a 429 response or None."""
    if not current_app.config.get("RATELIMIT_ENABLED", True):
        return None
    rule = rule_for(request.path, request.method)
    if not rule:
        return None
    name, limit = rule
    who = f"u{session['uid']}" if session.get("uid") else f"ip{client_ip()}"
    window = int(time.time() // WINDOW)
    key = f"{name}:{who}"[:120]
    try:
        row = RateCounter.query.filter_by(key=key, window=window).first()
        if row is None:
            RateCounter.query.filter(RateCounter.window < window - 1).delete(synchronize_session=False)
            row = RateCounter(key=key, window=window, count=0)
            db.session.add(row)
        row.count += 1
        count = row.count
        db.session.commit()
    except Exception:            # never block a request because the counter couldn't be written
        db.session.rollback()
        return None
    if count > limit:
        resp = jsonify(error="Too many requests. Please wait a minute and try again.")
        resp.status_code = 429
        resp.headers["Retry-After"] = str(WINDOW - int(time.time()) % WINDOW)
        return resp
    return None
