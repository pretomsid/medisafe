"""Register / login / logout। Session cookie দিয়ে কে login করা আছে মনে রাখা হয়।"""
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request, session

from werkzeug.security import check_password_hash, generate_password_hash

from .models import Notification, PasswordResetToken, PendingRegistration, User, db, log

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


# ---------- Registration with email verification (one-time code) ----------
# The account is only created once the code sent to the email address is entered. Until then the details wait in
# PendingRegistration with a salted hash of the code (never the code itself).
USERNAME = re.compile(r"^[a-z0-9_.]{3,30}$")
OTP_TTL = timedelta(minutes=5)          # a code works for 5 minutes
OTP_COOLDOWN = timedelta(seconds=60)    # wait before another code can be sent
OTP_MAX_SENDS = 5                       # codes per registration
OTP_MAX_ATTEMPTS = 5                    # wrong entries before the code stops working
PENDING_TTL = timedelta(hours=24)       # unfinished registrations are removed after a day


def _otp_hash(salt, code):
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


def _new_code(p):
    """Give the pending registration a fresh code (the previous one stops working). Returns the code."""
    code = f"{secrets.randbelow(10 ** 6):06d}"
    p.otp_salt = secrets.token_hex(16)
    p.otp_hash = _otp_hash(p.otp_salt, code)
    p.otp_expires = datetime.now() + OTP_TTL
    p.attempts = 0
    p.last_sent_at = datetime.now()
    return code


def mask_email(email):
    name, _, domain = email.partition("@")
    return f"{name[:1]}{'*' * max(len(name) - 1, 2)}@{domain}"


def _email_ready():
    """Codes can be delivered: SMTP is set, or this is a development machine (code goes to the server log)."""
    return bool(os.environ.get("SMTP_HOST")) or not os.environ.get("VERCEL")


def _send_code(email, code, name):
    """Email the code. Without SMTP on a development machine it is written to the server log instead."""
    if not os.environ.get("SMTP_HOST"):
        current_app.logger.warning("Email verification code for %s (email not configured): %s", email, code)
        return True
    from .mail import otp_email
    subject, text, html = otp_email(code, name, int(OTP_TTL.total_seconds() // 60))
    return send_mail(email, subject, text, html)


def _deliver(p, code):
    """Send the code; on failure answer 502 and keep the registration so the user can ask for another code."""
    try:
        if _send_code(p.email, code, p.name):
            return None
    except Exception:
        current_app.logger.exception("Verification email failed")
    return error("We couldn't send the verification email. Check the address, then use \"Resend code\" in a "
                 "minute.", 502)


@bp.post("/register")
def register():
    d = request.get_json(silent=True) or {}
    name, email, pw = (d.get("name") or "").strip(), (d.get("email") or "").strip().lower(), d.get("password") or ""
    username = (d.get("username") or "").strip().lower()
    phone = (d.get("phone") or "").strip()
    if not name or len(name) > 120 or len(email) > 120 or not EMAIL.match(email):
        return error("Name and a valid email are required")
    if not USERNAME.match(username):
        return error("Username must be 3 to 30 characters: letters, numbers, dot or underscore")
    if "confirm" in d and d.get("confirm") != pw:
        return error("The passwords don't match")
    if msg := password_problem(pw) or phone_problem(phone):
        return error(msg)
    if User.query.filter_by(email=email).first():
        return error("This email is already registered. Log in instead.", 409)
    if User.query.filter(db.func.lower(User.username) == username).first() or \
            PendingRegistration.query.filter(PendingRegistration.username == username,
                                             PendingRegistration.email != email).first():
        return error("This username is taken. Choose another one.", 409)
    if not _email_ready():
        return error("Email is not configured on this server, so new accounts can't be verified yet. Please try "
                     "again later.", 503)
    PendingRegistration.query.filter(PendingRegistration.created < datetime.now() - PENDING_TTL).delete()
    p = PendingRegistration.query.filter_by(email=email).first()
    if p and p.last_sent_at > datetime.now() - OTP_COOLDOWN:
        wait = int((p.last_sent_at + OTP_COOLDOWN - datetime.now()).total_seconds()) + 1
        return error(f"A code was just sent. You can ask for another one in {wait} seconds.", 429)
    if not p:
        p = PendingRegistration(email=email, sends=0)
        db.session.add(p)
    p.username, p.name, p.phone = username, name, phone or None
    p.password_hash = generate_password_hash(pw)
    p.sends = (p.sends or 0) + 1
    code = _new_code(p)
    db.session.commit()
    if failed := _deliver(p, code):
        return failed
    return jsonify(ok=True, pending=True, email=email, email_masked=mask_email(email),
                   expires_in=int(OTP_TTL.total_seconds()), resend_in=int(OTP_COOLDOWN.total_seconds())), 202


def _complete(p):
    """Create the verified account from a pending registration and log the user in."""
    user = User(name=p.name, email=p.email, username=p.username, phone=p.phone, allergies=[], conditions=[],
                password_hash=p.password_hash, email_verified=True, email_verified_at=datetime.now())
    db.session.add(user)
    db.session.flush()
    db.session.add(Notification(user_id=user.id, type="System", title="Welcome to MediSafe",
                                text="Complete your medical profile."))
    log(user.id, "Created account (email verified)")
    db.session.delete(p)               # the code can never be used again
    db.session.commit()
    return user


@bp.post("/verify-email")
def verify_email():
    """Finish registration with the emailed code: creates the verified account and logs in."""
    d = request.get_json(silent=True) or {}
    email, code = (d.get("email") or "").strip().lower(), re.sub(r"\s", "", str(d.get("code") or ""))
    p = PendingRegistration.query.filter_by(email=email).first() if email else None
    if not p:
        return error("No registration is waiting for this email. Register again.", 404)
    if (p.attempts or 0) >= OTP_MAX_ATTEMPTS:
        return error("Too many wrong codes. Ask for a new code.", 429)
    if p.otp_expires < datetime.now():
        return error("This code has expired. Ask for a new code.", 410)
    if not re.fullmatch(r"\d{6}", code) or not hmac.compare_digest(_otp_hash(p.otp_salt, code), p.otp_hash):
        p.attempts = (p.attempts or 0) + 1
        db.session.commit()
        left = OTP_MAX_ATTEMPTS - p.attempts
        return error("Wrong code. " + (f"{left} tries left." if left else "Ask for a new code."), 400 if left else 429)
    if User.query.filter_by(email=p.email).first():          # registered meanwhile some other way
        db.session.delete(p)
        db.session.commit()
        return error("This email is already registered. Log in instead.", 409)
    user = _complete(p)
    session.clear()
    session.permanent = True
    session["uid"] = user.id
    return jsonify(ok=True), 201


@bp.post("/resend-otp")
def resend_otp():
    """Always answers the same way for unknown emails, so it can't be used to find out who is registering."""
    email = ((request.get_json(silent=True) or {}).get("email") or "").strip().lower()
    p = PendingRegistration.query.filter_by(email=email).first() if email else None
    if not p:
        return jsonify(ok=True, resend_in=int(OTP_COOLDOWN.total_seconds()))
    if p.last_sent_at > datetime.now() - OTP_COOLDOWN:
        wait = int((p.last_sent_at + OTP_COOLDOWN - datetime.now()).total_seconds()) + 1
        return jsonify(error=f"Please wait {wait} seconds before asking for another code.", resend_in=wait), 429
    if (p.sends or 0) >= OTP_MAX_SENDS:
        return error("Too many codes were sent for this registration. Wait a while, then register again.", 429)
    p.sends = (p.sends or 0) + 1
    code = _new_code(p)
    db.session.commit()
    if failed := _deliver(p, code):
        return failed
    return jsonify(ok=True, expires_in=int(OTP_TTL.total_seconds()), resend_in=int(OTP_COOLDOWN.total_seconds()))


@bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    login_id = (d.get("login") or d.get("email") or "").strip().lower()     # email or username
    key = (request.remote_addr, login_id)
    if _too_many(key):
        return error("Too many failed attempts. Please wait 15 minutes and try again.", 429)
    user = (User.query.filter_by(email=login_id).first() if "@" in login_id else
            User.query.filter(db.func.lower(User.username) == login_id).first()) if login_id else None
    if not user or not user.check_password(d.get("password") or ""):
        _fails.setdefault(key, []).append(time.time())
        p = PendingRegistration.query.filter((PendingRegistration.email == login_id)
                                             | (PendingRegistration.username == login_id)).first()
        if p and check_password_hash(p.password_hash, d.get("password") or ""):   # only told with the right password
            return jsonify(error="This email address isn't verified yet. Enter the code we emailed you.",
                           unverified=True, email=p.email, email_masked=mask_email(p.email)), 403
        return error("Incorrect email, username or password", 401)  # কোনটা ভুল তা বলা হয় না (security)
    if user.disabled:
        return error("This account has been disabled. Contact the MediSafe team.", 403)
    if not user.email_verified:
        return error("This email address isn't verified yet. Finish registration with the code we emailed you.", 403)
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


def send_mail(to, subject, text, html=None):
    """Send an email through SMTP (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM; Gmail works with an
    App password). Returns False when email is not configured. Raises on delivery errors."""
    host = os.environ.get("SMTP_HOST")
    if not host:
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER") or "no-reply@medisafe.local"
    msg["To"] = to
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=15) as s:
        s.starttls()
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        s.send_message(msg)
    return True


def _send_reset_email(to, link):
    return send_mail(to, "Reset your MediSafe password",
                     "Someone asked to reset the password for your MediSafe account.\n\n"
                     f"Open this link within 30 minutes to choose a new password:\n{link}\n\n"
                     "If this wasn't you, ignore this email; your password stays the same.")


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


import click  # noqa: E402  (CLI below)
from flask.cli import with_appcontext  # noqa: E402


@click.command("confirm-registration")
@with_appcontext
@click.argument("email")
def confirm_registration_command(email):
    """Finish a registration that is waiting for its email code, without the code (operator use, and the browser
    test scripts):  flask --app run confirm-registration someone@example.com"""
    p = PendingRegistration.query.filter_by(email=email.strip().lower()).first()
    if not p:
        raise click.ClickException("No registration is waiting for that email.")
    if User.query.filter_by(email=p.email).first():
        raise click.ClickException("That email is already registered.")
    user = _complete(p)
    click.echo(f"{user.email} ({user.username}) is now registered and verified")
