"""Register / login / logout। Session cookie দিয়ে কে login করা আছে মনে রাখা হয়।"""
import hashlib
import os
import re
import secrets
import smtplib
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request, session

from .models import Notification, PasswordResetToken, User, db, log

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = db.session.get(User, session.get("uid")) if session.get("uid") else None
        if not user or user.disabled:
            return jsonify(error="Please log in"), 401
        g.user = user
        return fn(*args, **kwargs)
    wrapper.auth = "login"           # read by the API reference generator (api_doc.py)
    return wrapper


def admin_required(fn):
    """Logged in AND role == admin. Patients get 403, never admin data."""
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if (g.user.role or "patient") != "admin":
            return jsonify(error="Admin access required"), 403
        return fn(*args, **kwargs)
    wrapper.auth = "admin"
    return wrapper


def error(msg, code=400):
    return jsonify(error=msg), code


EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BD_PHONE = re.compile(r"^(\+?88)?01[3-9]\d{8}$")


def password_problem(pw):
    """Frontend-এর নিয়মের সাথে একই: ৮+ অক্ষর, অন্তত একটা অক্ষর আর একটা সংখ্যা।"""
    if len(pw) < 8 or len(pw) > 128 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Password must be 8+ characters with at least one letter and one number"


def phone_problem(phone):
    if phone and not BD_PHONE.match(re.sub(r"[\s-]", "", phone)):
        return "Enter a valid Bangladeshi phone number"


# ---- Login brute-force সুরক্ষা: একই IP + email থেকে ১৫ মিনিটে ৫ বার ভুল হলে কিছুক্ষণ বন্ধ ----
MAX_FAILS, WINDOW = 5, 15 * 60
_fails = {}


def _too_many(key):
    now = time.time()
    _fails[key] = [t for t in _fails.get(key, []) if now - t < WINDOW]
    return len(_fails[key]) >= MAX_FAILS


@bp.post("/register")
def register():
    d = request.get_json(silent=True) or {}
    name, email, pw = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower(), d.get("password") or ""
    phone = (d.get("phone") or "").strip()
    if not name or len(name) > 120 or len(email) > 120 or not EMAIL.match(email):
        return error("Name and a valid email are required")
    if msg := password_problem(pw) or phone_problem(phone):
        return error(msg)
    if User.query.filter_by(email=email).first():
        return error("This email is already registered", 409)
    user = User(name=name, email=email, phone=phone or None, allergies=[], conditions=[])
    user.set_password(pw)
    db.session.add(user)
    db.session.flush()
    db.session.add(Notification(user_id=user.id, type="System", title="Welcome to MediSafe",
                                text="Complete your medical profile."))
    log(user.id, "Created account")
    db.session.commit()
    session.clear()
    session.permanent = True
    session["uid"] = user.id
    return jsonify(ok=True), 201


@bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    key = (request.remote_addr, email)
    if _too_many(key):
        return error("Too many failed attempts. Please wait 15 minutes and try again.", 429)
    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(d.get("password") or ""):
        _fails.setdefault(key, []).append(time.time())
        return error("Incorrect email or password", 401)  # কোনটা ভুল তা বলা হয় না (security)
    if user.disabled:
        return error("This account has been disabled. Contact the MediSafe team.", 403)
    _fails.pop(key, None)
    session.clear()
    session.permanent = True
    session["uid"] = user.id
    return jsonify(ok=True)


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.post("/change-password")
@login_required
def change_password():
    d = request.get_json(silent=True) or {}
    if not g.user.check_password(d.get("current") or ""):
        return error("Current password is incorrect")
    if msg := password_problem(d.get("new") or ""):
        return error(msg)
    g.user.set_password(d["new"])
    db.session.commit()
    return jsonify(ok=True)


# ---------- Forgot / reset password ----------
RESET_TTL = timedelta(minutes=30)


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _send_reset_email(to, link):
    """Sends with SMTP when SMTP_HOST is set. Returns False when email is not configured."""
    host = os.environ.get("SMTP_HOST")
    if not host:
        return False
    msg = EmailMessage()
    msg["Subject"] = "Reset your MediSafe password"
    msg["From"] = os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER") or "no-reply@medisafe.local"
    msg["To"] = to
    msg.set_content("Someone asked to reset the password for your MediSafe account.\n\n"
                    f"Open this link within 30 minutes to choose a new password:\n{link}\n\n"
                    "If this wasn't you, ignore this email; your password stays the same.")
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=10) as s:
        s.starttls()
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        s.send_message(msg)
    return True


@bp.post("/forgot")
def forgot():
    """Always answers the same way, so it can't be used to find out which emails are registered."""
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    if not EMAIL.match(email) or len(email) > 120:
        return error("Enter a valid email address")
    key = ("forgot", request.remote_addr)
    if _too_many(key):
        return error("Too many requests. Please wait 15 minutes and try again.", 429)
    _fails.setdefault(key, []).append(time.time())
    configured = bool(os.environ.get("SMTP_HOST"))
    user = User.query.filter_by(email=email).first()
    if user and not user.disabled:
        token = secrets.token_urlsafe(32)
        PasswordResetToken.query.filter_by(user_id=user.id, used=False).update({"used": True})
        db.session.add(PasswordResetToken(user_id=user.id, token_hash=_hash(token), expires=datetime.now() + RESET_TTL))
        db.session.commit()
        base = (os.environ.get("APP_URL") or request.host_url).rstrip("/")
        link = f"{base}/reset-password/?token={token}"
        try:
            sent = _send_reset_email(email, link)
        except Exception:
            current_app.logger.exception("Password reset email failed")
            sent = False
        if not sent:
            # Development fallback: the link goes to the server log only, never to the HTTP response.
            current_app.logger.warning("Password reset link (email not configured): %s", link)
    msg = ("If an account exists for this email, we've sent a link to reset the password." if configured else
           "If an account exists for this email, a reset link has been created. Email sending is not configured "
           "on this server, so ask the administrator for the link from the server log.")
    return jsonify(ok=True, message=msg)


@bp.post("/reset")
def reset():
    d = request.get_json(silent=True) or {}
    token, pw = str(d.get("token") or ""), d.get("password") or ""
    row = PasswordResetToken.query.filter_by(token_hash=_hash(token)).first() if token else None
    if not row or row.used or row.expires < datetime.now():
        return error("This reset link is invalid or has expired. Request a new one.")
    if msg := password_problem(pw):
        return error(msg)
    user = db.session.get(User, row.user_id)
    user.set_password(pw)
    row.used = True
    log(user.id, "Reset password")
    db.session.commit()
    _fails.pop((request.remote_addr, user.email), None)
    return jsonify(ok=True)
