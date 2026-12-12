"""Registration with an email verification code (app/auth.py): the account only exists after the code is entered.
Mail is replaced by an in-memory outbox; the clock is moved forward by patching auth.datetime."""
from datetime import datetime as real_datetime, timedelta

import pytest

from app import auth
from app.models import PendingRegistration, User
from test_api import client, no_network, reset_login_limits  # noqa: F401  (pytest fixtures)

FORM = {"name": "Rina Akter", "username": "rina_a", "email": "rina@test.com", "password": "secret123",
        "confirm": "secret123"}


@pytest.fixture(autouse=True)
def app_ctx(client):
    """Database queries in these tests need the app's context."""
    with client.application.app_context():
        yield


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(auth, "_send_code", lambda email, code, name: sent.append((email, code)) or True)
    return sent


@pytest.fixture
def clock(monkeypatch):
    """auth.datetime.now() returns real time plus `shift`."""
    state = {"shift": timedelta(0)}

    class Clock(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime.now(tz) + state["shift"]
    monkeypatch.setattr(auth, "datetime", Clock)
    return state


def register(c, **kw):
    return c.post("/api/auth/register", json={**FORM, **kw})


def verify(c, code, email="rina@test.com"):
    return c.post("/api/auth/verify-email", json={"email": email, "code": code})


def test_account_exists_only_after_the_code(client, outbox):
    r = register(client)
    assert r.status_code == 202 and r.get_json()["pending"] and r.get_json()["email_masked"] == "r***@test.com"
    assert User.query.filter_by(email="rina@test.com").first() is None            # not registered yet
    assert client.get("/api/user").status_code == 401                              # and not logged in
    email, code = outbox[-1]
    assert email == "rina@test.com" and len(code) == 6 and code.isdigit()
    p = PendingRegistration.query.one()
    assert code not in (p.otp_hash, p.otp_salt) and p.password_hash != "secret123"   # nothing stored in plain text
    r = verify(client, code)
    assert r.status_code == 201
    u = User.query.filter_by(email="rina@test.com").one()
    assert u.email_verified and u.username == "rina_a" and u.email_verified_at
    assert client.get("/api/user").get_json()["username"] == "rina_a"              # logged in
    assert PendingRegistration.query.count() == 0
    assert verify(client, code).status_code == 404                                  # a used code can't be reused


def test_wrong_codes_are_limited(client, outbox):
    register(client)
    code = outbox[-1][1]
    wrong = "000000" if code != "000000" else "111111"
    for left in (4, 3, 2, 1):
        r = verify(client, wrong)
        assert r.status_code == 400 and f"{left} tries left" in r.get_json()["error"]
    assert verify(client, wrong).status_code == 429
    assert verify(client, code).status_code == 429                                  # even the right code is now void
    assert User.query.count() == 0


def test_code_expires_after_five_minutes(client, outbox, clock):
    register(client)
    code = outbox[-1][1]
    clock["shift"] = timedelta(minutes=5, seconds=1)
    r = verify(client, code)
    assert r.status_code == 410 and "expired" in r.get_json()["error"]


def test_resend_cooldown_and_old_code_stops_working(client, outbox, clock):
    register(client)
    first = outbox[-1][1]
    r = client.post("/api/auth/resend-otp", json={"email": "rina@test.com"})
    assert r.status_code == 429 and r.get_json()["resend_in"] > 0                 # cooldown
    clock["shift"] = timedelta(seconds=61)
    assert client.post("/api/auth/resend-otp", json={"email": "rina@test.com"}).status_code == 200
    second = outbox[-1][1]
    if first != second:
        assert verify(client, first).status_code == 400                             # replaced code is dead
    assert verify(client, second).status_code == 201
    # unknown emails get the same answer (no account discovery)
    assert client.post("/api/auth/resend-otp", json={"email": "nobody@test.com"}).status_code == 200


def test_resend_limit(client, outbox, clock):
    register(client)
    for i in range(1, 5):
        clock["shift"] = timedelta(seconds=61 * i)
        assert client.post("/api/auth/resend-otp", json={"email": "rina@test.com"}).status_code == 200
    clock["shift"] = timedelta(seconds=61 * 6)
    assert client.post("/api/auth/resend-otp", json={"email": "rina@test.com"}).status_code == 429


def test_validation_and_uniqueness(client, outbox):
    assert register(client, username="ab").status_code == 400                       # too short
    assert register(client, username="Bad Name!").status_code == 400
    assert register(client, confirm="different1").status_code == 400
    assert register(client, password="short").status_code == 400
    register(client)
    verify(client, outbox[-1][1])
    client.post("/api/auth/logout")
    assert register(client).status_code == 409                                       # email taken
    assert register(client, email="other@test.com").status_code == 409              # username taken
    assert register(client, email="other@test.com", username="RINA_A").status_code == 409   # case-insensitive


def test_login_with_username_or_email_and_no_code_each_time(client, outbox):
    register(client)
    verify(client, outbox[-1][1])
    client.post("/api/auth/logout")
    sent = len(outbox)
    assert client.post("/api/auth/login", json={"login": "rina_a", "password": "secret123"}).status_code == 200
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"login": "RINA@test.com", "password": "secret123"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "rina@test.com", "password": "secret123"}).status_code == 200
    assert len(outbox) == sent                                                       # login sends no code
    r = client.post("/api/auth/login", json={"login": "rina_a", "password": "wrong"})
    assert r.status_code == 401 and "Incorrect" in r.get_json()["error"]


def test_unverified_registration_cannot_log_in(client, outbox):
    register(client)
    r = client.post("/api/auth/login", json={"login": "rina@test.com", "password": "secret123"})
    assert r.status_code == 403 and r.get_json()["unverified"] is True
    # with a wrong password nothing about the pending registration is revealed
    assert client.post("/api/auth/login", json={"login": "rina@test.com", "password": "nope12345"}).status_code == 401


def test_legacy_accounts_keep_working(client):
    from app.models import db
    u = User(name="Old", email="old@test.com", allergies=[], conditions=[], email_verified=None)
    u.set_password("secret123")
    db.session.add(u)
    db.session.commit()
    db.session.execute(db.text("UPDATE user SET email_verified = NULL WHERE email = 'old@test.com'"))  # old row
    db.session.commit()
    assert client.post("/api/auth/login", json={"login": "old@test.com", "password": "secret123"}).status_code == 403
    User.query.filter(User.email_verified.is_(None)).update({"email_verified": True})   # what start-up does
    db.session.commit()
    assert client.post("/api/auth/login", json={"login": "old@test.com", "password": "secret123"}).status_code == 200


def test_send_failure_is_reported_and_resend_possible(client, monkeypatch, clock):
    def boom(*a):
        raise OSError("smtp down")
    monkeypatch.setattr(auth, "_send_code", boom)
    r = register(client)
    assert r.status_code == 502 and "couldn't send" in r.get_json()["error"]
    assert PendingRegistration.query.count() == 1                                    # kept for "Resend code"
    sent = []
    monkeypatch.setattr(auth, "_send_code", lambda e, c, n: sent.append(c) or True)
    clock["shift"] = timedelta(seconds=61)
    assert client.post("/api/auth/resend-otp", json={"email": "rina@test.com"}).status_code == 200 and sent


def test_production_without_email_refuses_instead_of_pretending(client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    r = register(client)
    assert r.status_code == 503 and "Email is not configured" in r.get_json()["error"]


def test_branded_email_template():
    from app.mail import otp_email
    subject, text, html = otp_email("123456", "Rina Akter", 5)
    assert "123456" in subject and "123456" in text and "5 minutes" in text and "Hello Rina" in text
    assert "MediSafe" in html and "#4F46E5" in html and html.count(">1<") >= 1


def test_confirm_registration_command(client, outbox):
    register(client)
    out = client.application.test_cli_runner().invoke(args=["confirm-registration", "rina@test.com"])
    assert "registered and verified" in out.output and User.query.filter_by(username="rina_a").one().email_verified
