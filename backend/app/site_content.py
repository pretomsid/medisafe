"""Public endpoints that remain after the admin panel was removed (2026-12-15):

    GET /api/content/<faq|about>    site text saved earlier (null = the website's built-in text)
    GET /api/cron/medex-sync        scheduled MedEx catalogue sync (Vercel cron, CRON_SECRET, off by default)
"""
import hmac
import os

from flask import Blueprint, jsonify, request

from .auth import error
from .models import SiteContent

public = Blueprint("site_content", __name__, url_prefix="/api")


@public.get("/content/<any(faq, about):key>")
def get_content(key):
    """Public: the saved text, or null so the website shows its built-in text."""
    c = SiteContent.query.filter_by(key=key).first()
    resp = jsonify(c.to_dict() if c else {"key": key, "value": None, "updated": ""})
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@public.get("/cron/medex-sync")
def medex_sync_cron():
    """Scheduled MedEx sync (Vercel cron). Needs the CRON_SECRET bearer token, MEDEX_SYNC_ENABLED=1 and MedEx's
    written consent; otherwise nothing is requested."""
    from .sources.medex import sync
    secret = os.environ.get("CRON_SECRET", "")
    given = request.headers.get("Authorization", "")
    if not secret or not hmac.compare_digest(given.encode(), f"Bearer {secret}".encode()):
        return error("Not allowed", 401)
    cfg = sync.schedule_config()
    if not cfg["enabled"]:
        return jsonify(ran=False, reason="scheduled sync is off (MEDEX_SYNC_ENABLED is not 1)")
    if not cfg["authorized"]:
        return jsonify(ran=False, reason="MedEx written consent is not recorded")
    rec = sync.run(limit=cfg["batch"], trigger="schedule")
    return jsonify(ran=True, **rec.to_dict())
