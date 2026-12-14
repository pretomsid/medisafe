"""Automated API tests: run with `python -m pytest -q` in backend/."""
import io
import re

import pytest

from app import create_app
from app.config import TestConfig

# Small fictional test catalogue in the import-pipeline schema (see app/seed.py). No real dataset is used.
PRODUCTS_CSV = """brand,generic,strength,form,manufacturer,price,package,price_source,price_updated,type
Alpha,Paracetamol,500 mg,Tablet,Maker A,,"Unit Price: ৳ 1.20,",Test list,2026-11-01,allopathic
Beta,Paracetamol,500 mg,Tablet,Maker B,,"Unit Price: ৳ 0.90,",Test list,2026-11-01,allopathic
Gamma,Paracetamol,500 mg,Syrup,Maker C,,100 ml bottle: ৳ 40.00,Test list,2026-11-01,allopathic
Delta,Probenecid,500 mg,Tablet,Maker D,,"Unit Price: ৳ 3.00,",Test list,2026-11-01,allopathic
Epsi,Acyclovir,400 mg,Tablet,Maker E,,"Unit Price: ৳ 9.00,",Test list,2026-11-01,allopathic
"""
GENERICS_CSV = """name,drug_class,indication,interactions,contraindications,source
Acyclovir,Antiviral,Herpes,"<div>Co-administration of probenecid with Acyclovir increases half-life.</div>","<p>Hypersensitivity. Use with caution in severe renal impairment.</p>",Test monographs
"""
INTERACTIONS_CSV = """ingredient_a,ingredient_b,severity,description,source
Paracetamol,Probenecid,high,Test verified record,Test source
"""


@pytest.fixture(autouse=True)
def reset_login_limits():
    """Failed-login counters live in memory; reset them between tests."""
    from app import auth
    auth._fails.clear()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests never call the live APIs; tests that need them mock the specific function. The server-side OCR model
    (OCRia-nano-1) is off here too; tests/test_ocria.py covers it."""
    from app.ai import live_api
    monkeypatch.setenv("OCRIA_ENABLED", "0")
    monkeypatch.delenv("LLAMA_CLOUD_API_KEY", raising=False)     # handwriting reader off; tests/test_llamaparse.py
    monkeypatch.delenv("PRESCRIPTION_VISION", raising=False)     # Gemini photo reader off; tests/test_vision_reader.py
    monkeypatch.setattr(live_api, "check_ddinter_live_interaction", lambda a, b: None)
    monkeypatch.setattr(live_api, "check_openfda_interaction", lambda a, b: None)
    monkeypatch.setattr(live_api, "get_live_drug_monograph", lambda g: {"generic": g, "source": "mock"})
    monkeypatch.setattr(live_api, "get_openfda_label", lambda g: {"generic": g, "found": False, "sections": [],
                                                                  "source": "mock"})


def _import(app, tmp_path, **files):
    args = ["import-catalog", "--source", "Test data"]
    for kind, text in files.items():
        f = tmp_path / f"{kind}.csv"
        f.write_text(text, encoding="utf-8")
        args += [f"--{kind}", str(f)]
    out = app.test_cli_runner().invoke(args=args)
    assert out.exit_code == 0, out.output
    return out.output


@pytest.fixture
def client(tmp_path):
    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    app = create_app(C)
    _import(app, tmp_path, products=PRODUCTS_CSV, generics=GENERICS_CSV)
    return app.test_client()


@pytest.fixture
def client_ddi(tmp_path):
    """Same catalogue plus one verified interaction record (Paracetamol + Probenecid, high)."""
    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    app = create_app(C)
    _import(app, tmp_path, products=PRODUCTS_CSV, generics=GENERICS_CSV, interactions=INTERACTIONS_CSV)
    c = app.test_client()
    register(c)
    return c


def pid(c, brand):
    return next(p["id"] for p in c.get(f"/api/catalog?q={brand}").get_json() if p["brand"] == brand)


def signup(c, email="a@test.com", name="Test", password="secret123"):
    """Create a verified account and log in: register, finish the registration the way an operator would
    (confirm-registration; the email code itself is covered in test_email_verification.py), then log in."""
    username = re.sub(r"[^a-z0-9_.]", "", email.split("@")[0].lower())[:24] + "_" + str(abs(hash(email)) % 9999)
    r = c.post("/api/auth/register", json={"name": name, "username": username, "email": email, "password": password})
    if r.status_code != 202:
        return r
    c.application.test_cli_runner().invoke(args=["confirm-registration", email])
    return c.post("/api/auth/login", json={"login": email, "password": password})


def register(c, email="a@test.com"):
    return signup(c, email)


def check(c, a, b):
    return c.post("/api/interactions/check", json={"items": [pid(c, a), pid(c, b)]}).get_json()


def test_must_login_first(client):
    assert client.get("/api/meds").status_code == 401


def test_register_login_and_wrong_password(client):
    assert register(client).status_code == 200            # registered, verified, logged in
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "a@test.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "a@test.com", "password": "secret123"}).status_code == 200


def test_medication_crud(client):
    register(client)
    m = client.post("/api/meds", json={"name": "Sample Brand A", "status": "Current"}).get_json()
    client.put(f"/api/meds/{m['id']}", json={"status": "Previous"})
    assert client.get("/api/meds").get_json()[0]["status"] == "Previous"
    assert client.delete(f"/api/meds/{m['id']}").status_code == 200


def test_user_cannot_see_others_data(client):
    register(client, "a@test.com")
    mid = client.post("/api/meds", json={"name": "X"}).get_json()["id"]
    client.post("/api/auth/logout")
    register(client, "b@test.com")
    assert client.get("/api/meds").get_json() == []
    assert client.delete(f"/api/meds/{mid}").status_code == 404


def test_upload_rejects_bad_file(client):
    register(client)
    bad = {"title": "x", "file": (io.BytesIO(b"x"), "virus.exe")}
    assert client.post("/api/records", data=bad, content_type="multipart/form-data").status_code == 400
    fake = {"title": "x", "file": (io.BytesIO(b"MZ\x90\x00 not a pdf"), "report.pdf")}  # নাম .pdf, ভেতরে অন্য কিছু
    assert client.post("/api/records", data=fake, content_type="multipart/form-data").status_code == 400
    ok = {"title": "Report", "cat": "Report", "file": (io.BytesIO(b"%PDF-1.7\n"), "r.pdf")}
    assert client.post("/api/records", data=ok, content_type="multipart/form-data").status_code == 201


def test_catalog_imported_through_pipeline(client):
    register(client)
    items = client.get("/api/catalog?q=para").get_json()
    assert {p["brand"] for p in items} == {"Alpha", "Beta", "Gamma"}
    assert next(p for p in items if p["brand"] == "Beta")["price"] == 0.9


def test_alternatives_use_database_matching(client):
    register(client)
    r = client.get(f"/api/alternatives/{pid(client, 'Alpha')}").get_json()
    # শুধু একই generic + strength + form; Syrup (Gamma) বাদ, নিজেও বাদ
    assert [a["brand"] for a in r["alternatives"]] == ["Beta"]
    assert round(r["alternatives"][0]["price_diff"], 2) == -0.3
    assert r["alternatives"][0]["unit"] == "unit" and r["alternatives"][0]["comparable"] is True


def test_interaction_documented_and_unknown(client):
    register(client)
    r = client.post("/api/interactions/check",
                    json={"items": [pid(client, "Epsi"), pid(client, "Delta")]}).get_json()
    assert r["pairs"][0]["category"] == "documented" and "probenecid" in r["pairs"][0]["verified"][0].lower()
    r = client.post("/api/interactions/check",
                    json={"items": [pid(client, "Alpha"), pid(client, "Delta")]}).get_json()
    assert r["pairs"][0]["category"] == "unknown"  # তথ্য নেই মানে "safe" নয়


# ---- Verified records, no trained model ----
def test_verified_record_is_graded(client_ddi):
    r = check(client_ddi, "Alpha", "Delta")
    assert r["connected"] is False                        # no interaction-risk model plugged in
    assert r["pairs"][0]["category"] == "high" and "Test source" in r["pairs"][0]["verified"][0]
    assert r["pairs"][0]["predicted"] is None and r["pairs"][0]["basis"] == "verified"


def test_no_model_is_connected(client):
    register(client)
    r = check(client, "Alpha", "Delta")
    assert r["connected"] is False and r["pairs"][0]["category"] == "unknown"
    info = client.get("/api/model-info").get_json()
    assert all(not m["connected"] for m in info["models"].values())
    assert info["database"]["products"] == 5


def test_future_model_hook_never_overrides_verified_severity(client_ddi, monkeypatch):
    """The integration hook for a future model: estimates only fill gaps and are labelled."""
    from app import interactions
    monkeypatch.setattr(interactions, "_predictor", lambda a, b: {"category": "low", "confidence": 0.99})
    r = check(client_ddi, "Alpha", "Delta")["pairs"][0]
    assert r["category"] == "high" and r["basis"] == "verified" and r["predicted"]
    r = check(client_ddi, "Alpha", "Epsi")["pairs"][0]
    assert r["category"] == "low" and r["basis"] == "predicted"


# ---- Safety screening, duplicate, auto-check, validation ----
def test_duplicate_ingredient_is_flagged(client):
    register(client)
    r = check(client, "Alpha", "Beta")  # দুটোই Paracetamol
    assert r["pairs"][0]["category"] == "duplicate"


def test_live_fda_never_downgrades_a_duplicate(client, monkeypatch):
    from app.ai import live_api
    monkeypatch.setattr(live_api, "check_openfda_interaction", lambda a, b: {"category": "low", "snippet": "x", "source": "FDA"})
    register(client)
    r = client.post("/api/interactions/report", json={"extra": [{"name": "Alpha", "source": "manual"}, {"name": "Beta", "source": "manual"}],
                                                      "live": True, "include_current": False}).get_json()
    assert r["pairs"][0]["category"] == "duplicate" and r["level"] == "high"


def test_allergy_and_condition_screening(client):
    register(client)
    client.put("/api/user", json={"allergies": ["Acyclovir"], "conditions": ["Kidney disease"]})
    r = client.post("/api/interactions/check", json={"items": [pid(client, "Epsi")]}).get_json()
    kinds = {w["kind"] for w in r["safety"]}
    assert kinds == {"allergy", "condition"} and r["pairs"] == []
    assert "renal" in next(w["text"] for w in r["safety"] if w["kind"] == "condition").lower()


def test_adding_medication_auto_checks_and_notifies(client):
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "status": "Current"})
    r = client.post("/api/meds", json={"name": "Beta", "ingredient": "Paracetamol", "status": "Current"}).get_json()
    assert r["warnings"] and "Alpha" in r["warnings"][0]["title"]
    titles = [n["title"] for n in client.get("/api/notifications").get_json()]
    assert any("Possible interaction" in t for t in titles)


def test_input_validation(client):
    assert client.post("/api/auth/register", json={"name": "A", "email": "x@test.com",
                                                   "password": "abcdefgh"}).status_code == 400  # সংখ্যা নেই
    register(client)
    assert client.put("/api/user", json={"height": "tall"}).status_code == 400
    assert client.put("/api/user", json={"dob": "2999-01-01"}).status_code == 400
    assert client.put("/api/user", json={"blood": "Z+"}).status_code == 400
    assert client.get("/api/catalog?limit=abc").status_code == 200
    assert client.post("/api/meds", json={"name": "X", "start": "yesterday"}).status_code == 400
    many = {"items": list(range(1, 13))}
    assert client.post("/api/interactions/check", json=many).status_code == 400


def test_login_lockout_after_repeated_failures(client):
    register(client)
    client.post("/api/auth/logout")
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "a@test.com", "password": "wrong"})
    r = client.post("/api/auth/login", json={"email": "a@test.com", "password": "secret123"})
    assert r.status_code == 429


# ---------- prescription reading ----------
PDF = b"%PDF-1.4\nfake"


def _upload_rx(client, **kw):
    return client.post("/api/records", data={"title": "Rx", "cat": "Prescription", "date": "2024-05-01",
                                             "file": (io.BytesIO(PDF), "rx.pdf")},
                       content_type="multipart/form-data")


def test_prescription_without_ocr_is_unavailable_but_saved(client):
    """OCRia off (or not installed): the upload still succeeds and says why nothing was read."""
    register(client)
    r = _upload_rx(client)
    assert r.status_code == 201
    ex = r.get_json()["extracted"]
    assert ex["status"] == "unavailable" and "not installed" in ex["message"] and ex["medicines"] == []
    rid = r.get_json()["id"]
    assert client.get(f"/api/records/{rid}/file").data == PDF  # stored in DB, not just /tmp


def test_prescription_extraction_and_import(client, monkeypatch):
    from app.ai import ocria
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "read_text", lambda data: (
        "Dr. A\nTab. Alpha 500 mg 1 tablet 1+0+1 5 days\nTab. Unknownol 250 mg 0+0+1 3 days", None))
    register(client)
    r = _upload_rx(client).get_json()
    meds = r["extracted"]["medicines"]
    assert meds[0]["match"]["generic"] == "Paracetamol" and meds[1]["match"] is None
    out = client.post(f"/api/records/{r['id']}/import-meds", json={"items": [
        {"name": "Alpha", "ingredient": "Paracetamol", "strength": "500 mg", "dose": "1 tablet", "freq": "1+0+1"},
        {"name": "Unknownol", "dose": "1", "freq": "daily"}]})
    assert out.status_code == 200 and len(out.get_json()["added"]) == 2
    again = client.post(f"/api/records/{r['id']}/import-meds", json={"items": [{"name": "Alpha"}]}).get_json()
    assert again["added"] == [] and again["skipped"] == ["Alpha"]  # no duplicates
    assert client.get("/api/records").get_json()[0]["extracted"]["imported"] is True
    assert len(client.get("/api/meds").get_json()) == 2


def test_import_requires_items_and_ownership(client):
    register(client)
    rid = _upload_rx(client).get_json()["id"]
    assert client.post(f"/api/records/{rid}/import-meds", json={"items": []}).status_code == 400
    assert client.post("/api/records/999/import-meds", json={"items": [{"name": "x"}]}).status_code == 404


def test_safety_report_combines_current_and_prescription_meds(client):
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "strength": "500 mg", "dose": "1",
                                   "freq": "daily"})
    r = client.post("/api/interactions/report", json={"extra": [{"name": "Beta"}, {"name": "Alpha"}, {"name": "Nope"}]})
    assert r.status_code == 200
    d = r.get_json()
    srcs = {m["name"]: m["source"] for m in d["medicines"]}
    assert srcs == {"Alpha": "current", "Beta": "prescription"}      # Alpha not double counted
    assert d["unmatched"] == ["Nope"]
    assert d["pairs"][0]["category"] == "duplicate" and d["level"] == "high"  # two paracetamol brands
    assert client.post("/api/interactions/report", json={"extra": "x"}).status_code == 400


def test_typed_list_for_an_unread_upload(client, monkeypatch):
    """When a photo could not be read, the patient types the medicines; every typed name is kept."""
    register(client)
    rid = _upload_rx(client).get_json()["id"]
    out = client.post(f"/api/records/{rid}/read-text", json={
        "text": "Alpha 500 mg  1+0+1  for 5 days\nBeta 1 capsule twice daily\nNewbrandol 10 mg", "manual": True})
    d = out.get_json()["extracted"]
    names = [m["name"] for m in d["medicines"]]
    assert names == ["Alpha", "Beta", "Newbrandol"] and d["engine"] == "manual" and d["status"] == "ok"
    assert d["medicines"][0]["strength"] == "500 mg" and d["medicines"][0]["frequency"] == "1+0+1"
    assert d["medicines"][0]["match"]["generic"] == "Paracetamol" and d["medicines"][2]["match"] is None
    assert client.post(f"/api/records/{rid}/read-text", json={"text": ""}).status_code == 400
    assert client.post(f"/api/records/{rid}/read-text", json={"text": " \n "}).status_code == 400


def test_store_only_mode_skips_reading(client):
    register(client)
    r = client.post("/api/records", data={"title": "Rx", "cat": "Prescription", "date": "2024-05-01",
                                          "mode": "Store only (manual)", "file": (io.BytesIO(PDF), "rx.pdf")},
                    content_type="multipart/form-data")
    assert r.status_code == 201 and r.get_json()["extracted"] is None


def test_gemini_key_is_for_the_assistant_only(client, monkeypatch):
    """GEMINI_API_KEY turns on the assistant, never the prescription reader (no image is sent to Gemini)."""
    import requests as rq
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(rq, "post", lambda *a, **kw: pytest.fail("no network call expected"))
    monkeypatch.setattr(rq, "get", lambda *a, **kw: pytest.fail("no network call expected"))
    register(client)
    assert _upload_rx(client).get_json()["extracted"]["engine"] == "ocria-nano-1"
    assert client.get("/api/assistant/status").get_json()["configured"] is True


def test_claude_is_not_used_anywhere(client, monkeypatch):
    """Claude is paid and was removed: an ANTHROPIC_API_KEY turns nothing on, and no code imports the SDK."""
    import pathlib
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    register(client)
    assert client.get("/api/assistant/status").get_json()["configured"] is False
    r = client.post("/api/assistant", json={"question": "What is Alpha for?"}).get_json()
    assert r["configured"] is False and r["explanation"] is None
    assert _upload_rx(client).get_json()["extracted"]["engine"] == "ocria-nano-1"
    app_dir = pathlib.Path(__file__).resolve().parents[1] / "app"
    users = [p.name for p in app_dir.rglob("*.py") if "anthropic" in p.read_text(encoding="utf-8").lower()]
    assert users == []


class _R:
    def __init__(self, code, body): self.status_code, self._b = code, body
    def json(self): return self._b


def _gemini_list(url, **kw):
    return _R(200, {"models": [
        {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.8-flash-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.8-flash-lite", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.9-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/text-embedding", "supportedGenerationMethods": ["embedContent"]}]})


@pytest.fixture
def fresh_gemini(monkeypatch):
    from app.ai import gemini
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(gemini, "_ok", {})
    monkeypatch.setattr(gemini, "_listed", {})
    monkeypatch.setattr(gemini, "_cool", {})
    return gemini


def test_gemini_model_discovery_and_fallback(fresh_gemini, monkeypatch):
    """Model names change; the newest regular flash model is tried first, then the next one on 404."""
    import requests as rq
    gemini, calls = fresh_gemini, []

    def fake_post(url, **kw):
        calls.append(url.split("/models/")[1].split(":")[0])
        assert kw["headers"]["x-goog-api-key"] == "k" and "key=" not in url      # key in a header, not the URL
        if "3.8-flash" in url:
            return _R(404, {"error": {"message": "gone"}})
        return _R(200, {"candidates": [{"content": {"parts": [{"text": " It treats pain. "}]}}]})

    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", fake_post)
    assert gemini.generate("sys", "q") == ("It treats pain.", "gemini:gemini-2.5-flash")
    assert calls == ["gemini-3.8-flash", "gemini-2.5-flash"]      # newest regular first; image/pro/embed skipped
    calls.clear()
    gemini.generate("sys", "q")
    assert calls == ["gemini-2.5-flash"]                           # remembers the model that worked


def test_gemini_retries_without_thinking_setting(fresh_gemini, monkeypatch):
    import requests as rq
    bodies = []

    def fake_post(url, **kw):
        bodies.append(kw["json"]["generationConfig"])
        if "thinkingConfig" in kw["json"]["generationConfig"]:
            return _R(400, {"error": {"message": "thinking not supported"}})
        return _R(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})

    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", fake_post)
    assert fresh_gemini.generate("sys", "q")[0] == "ok"
    assert "thinkingConfig" in bodies[0] and "thinkingConfig" not in bodies[1]


def test_gemini_quota_is_per_model(fresh_gemini, monkeypatch):
    """Free-tier quota is per model (seen live: 429 on one model, others answer), so 429 tries the next model."""
    import requests as rq
    calls = []
    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", lambda url, **kw: calls.append(url) or (
        _R(429, {"error": {"message": "quota"}}) if len(calls) == 1 else
        _R(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})))
    assert fresh_gemini.generate("sys", "q")[0] == "ok" and len(calls) == 2


@pytest.mark.parametrize("code", [401, 403])
def test_gemini_stops_on_bad_key_or_quota(fresh_gemini, monkeypatch, code):
    import requests as rq
    calls = []
    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", lambda url, **kw: calls.append(url) or _R(code, {"error": {"message": "x"}}))
    with pytest.raises(RuntimeError, match=f"HTTP {code}"):
        fresh_gemini.generate("sys", "q")
    assert len(calls) == 1                                          # other models would fail the same way


def test_gemini_network_errors_and_failed_discovery(fresh_gemini, monkeypatch):
    import requests as rq

    def boom(*a, **kw):
        raise rq.ConnectionError("offline")

    monkeypatch.setattr(rq, "get", boom)
    monkeypatch.setattr(rq, "post", boom)
    with pytest.raises(RuntimeError, match="ConnectionError"):
        fresh_gemini.generate("sys", "q")


def test_gemini_stops_within_its_time_budget(fresh_gemini, monkeypatch):
    """Real behaviour seen on 2026-11-29: the newest model timed out and the next was busy (503). Slow models are
    skipped, and the whole question stays within the budget instead of trying every model for 25 s each."""
    import requests as rq
    gemini, clock, calls = fresh_gemini, [0.0], []
    monkeypatch.setattr(gemini, "_now", lambda: clock[0])

    def slow_post(url, **kw):
        calls.append(kw["timeout"])
        clock[0] += kw["timeout"]                    # every model waits for its full timeout
        raise rq.ReadTimeout("slow")

    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", slow_post)
    with pytest.raises(RuntimeError, match="ReadTimeout"):
        gemini.generate("sys", "q", budget=45)
    assert clock[0] <= 45 and calls == [25, 20]      # second try only gets what is left


def test_gemini_skips_a_busy_model(fresh_gemini, monkeypatch):
    import requests as rq
    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", lambda url, **kw: _R(503, {"error": {"message": "high demand"}}) if "3.8" in url
                        else _R(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}))
    assert fresh_gemini.generate("sys", "q") == ("ok", "gemini:gemini-2.5-flash")


def test_a_slow_or_busy_model_is_tried_last_for_a_while(fresh_gemini, monkeypatch):
    """Seen live: gemini-3.8-flash timed out on every question. After one timeout it is skipped for 10 minutes,
    so the next question goes straight to a model that answers."""
    import requests as rq
    gemini, calls = fresh_gemini, []
    clock = [0.0]
    monkeypatch.setattr(gemini, "_now", lambda: clock[0])

    def post(url, **kw):
        model = url.split("/models/")[1].split(":")[0]
        calls.append(model)
        if model == "gemini-3.8-flash":
            raise rq.ReadTimeout("slow")
        return _R(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})

    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", post)
    gemini.generate("sys", "q")
    gemini._ok.clear()                                   # even without the "last worked" memory
    calls.clear()
    gemini.generate("sys", "q")
    assert calls == ["gemini-2.5-flash"]                 # 3.8 is resting
    clock[0] += gemini.COOL_SECONDS + 1
    gemini._ok.clear()
    calls.clear()
    gemini.generate("sys", "q")
    assert calls[0] == "gemini-3.8-flash"                # tried again after the rest


def test_assistant_failure_offers_retry(client, monkeypatch):
    from app import assistant
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(assistant, "_ask_llm", lambda s, p: (_ for _ in ()).throw(RuntimeError("HTTP 503")))
    register(client)
    r = client.post("/api/assistant", json={"question": "What is paracetamol?"}).get_json()
    assert r["explanation"] is None and r["retry"] is True
    assert "busy or slow" in r["message"] and r["records"] is not None
    assert "503" not in r["message"] and "RuntimeError" not in r["message"]    # error details stay in the server log


@pytest.mark.parametrize("raw,clean", [
    ("Your medicine is **Napa** (Paracetamol).", "Your medicine is Napa (Paracetamol)."),
    ("It helps with:\n* Headaches\n* The common cold\n- Fever", "It helps with:\n• Headaches\n• The common cold\n• Fever"),
    ("## What it is for\nPain.", "What it is for\nPain."),
    ("Take *only* as written.", "Take only as written."),
    ("Dose 1+0+1 and 2*3 tablets stay as written.", "Dose 1+0+1 and 2*3 tablets stay as written."),
    ("• Already plain\n\n\n\nEnd.", "• Already plain\n\nEnd."),
])
def test_assistant_answer_is_plain_text(raw, clean):
    from app.assistant import plain_text
    assert plain_text(raw) == clean


def test_assistant_answers_with_gemini_end_to_end(client, fresh_gemini, monkeypatch):
    """Through the real route: Gemini gets the rules and the patient's records, the reply is labelled AI."""
    import requests as rq
    sent = {}

    def fake_post(url, **kw):
        sent.update(kw["json"])
        return _R(200, {"candidates": [{"content": {"parts": [{"text": "Alpha is used for pain. Ask your pharmacist."}]}}]})

    monkeypatch.setattr(rq, "get", _gemini_list)
    monkeypatch.setattr(rq, "post", fake_post)
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "freq": "1+0+1"})
    r = client.post("/api/assistant", json={"question": "What is Alpha for?"}).get_json()
    assert r["configured"] is True and r["explanation"].startswith("Alpha is used")
    assert "AI-generated" in r["label"]
    assert "Never diagnose" in sent["systemInstruction"]["parts"][0]["text"]
    assert "Alpha" in sent["contents"][0]["parts"][0]["text"]


def test_manual_typed_prescription(client):
    register(client)
    r = client.post("/api/records/typed", json={"title": "My Rx", "text":
                    "1. Tab. Alpha 500 mg 1+0+1\nBeta\nZxqvol 10 mg SOS\nAcyclovir\n\n"})
    assert r.status_code == 201
    rec = r.get_json()
    meds = {m["name"]: m for m in rec["extracted"]["medicines"]}
    assert set(meds) == {"Alpha", "Beta", "Zxqvol", "Acyclovir"}       # unknown names are kept, not dropped
    assert meds["Alpha"]["strength"] == "500 mg" and meds["Alpha"]["frequency"] == "1+0+1"
    assert meds["Alpha"]["match"]["generic"] == "Paracetamol" and meds["Zxqvol"]["match"] is None
    assert meds["Acyclovir"]["match"]["generic"] == "Acyclovir"      # generic names work too
    assert rec["file"] == "" and client.get(f"/api/records/{rec['id']}/file").status_code == 404
    out = client.post(f"/api/records/{rec['id']}/import-meds", json={"items": [{"name": "Alpha", "ingredient": "Paracetamol"}]})
    assert out.status_code == 200 and len(out.get_json()["added"]) == 1
    assert client.post("/api/records/typed", json={"text": "  "}).status_code == 400
    assert client.post("/api/records/typed", json={"text": "x", "date": "2999-01-01"}).status_code in (400,)


def test_typed_text_on_existing_record_keeps_unknown_names(client):
    register(client)
    rid = _upload_rx(client).get_json()["id"]
    d = client.post(f"/api/records/{rid}/read-text", json={"text": "Alpha 500 mg\nZxqvol 10 mg", "manual": True}).get_json()
    assert [m["name"] for m in d["extracted"]["medicines"]] == ["Alpha", "Zxqvol"] and d["extracted"]["engine"] == "manual"


# ---------- Password reset, disabled accounts, admin guard ----------
def _reset_token(client, caplog, email="a@test.com"):
    import logging, re
    with caplog.at_level(logging.WARNING):
        r = client.post("/api/auth/forgot", json={"email": email})
    assert r.status_code == 200
    m = re.search(r"token=([\w-]+)", caplog.text)
    return m.group(1) if m else None


def test_forgot_password_does_not_reveal_accounts(client, caplog):
    register(client)
    known = client.post("/api/auth/forgot", json={"email": "a@test.com"}).get_json()["message"]
    unknown = client.post("/api/auth/forgot", json={"email": "nobody@test.com"}).get_json()["message"]
    assert known == unknown
    assert "token" not in str(client.post("/api/auth/forgot", json={"email": "a@test.com"}).get_json())


def test_reset_password_flow(client, caplog):
    register(client)
    client.post("/api/auth/logout")
    token = _reset_token(client, caplog)
    assert token
    assert client.post("/api/auth/reset", json={"token": token, "password": "short"}).status_code == 400
    assert client.post("/api/auth/reset", json={"token": token, "password": "newpass123"}).status_code == 200
    assert client.post("/api/auth/reset", json={"token": token, "password": "again1234"}).status_code == 400  # one use
    assert client.post("/api/auth/login", json={"email": "a@test.com", "password": "newpass123"}).status_code == 200
    assert client.post("/api/auth/reset", json={"token": "made-up", "password": "newpass123"}).status_code == 400


def test_disabled_user_cannot_log_in(client):
    from app.models import User, db
    register(client)
    with client.application.app_context():
        User.query.filter_by(email="a@test.com").first().disabled = True
        db.session.commit()
    assert client.get("/api/user").status_code == 401          # existing session is cut off
    assert client.post("/api/auth/login", json={"email": "a@test.com", "password": "secret123"}).status_code == 403


def test_user_has_patient_role_by_default(client):
    register(client)
    assert client.get("/api/user").get_json()["role"] == "patient"


def test_static_export_is_served(tmp_path):
    from app.config import TestConfig
    out = tmp_path / "out"
    (out / "_next" / "static").mkdir(parents=True)
    (out / "login").mkdir()
    (out / "index.html").write_text("home")
    (out / "login" / "index.html").write_text("login page")
    (out / "404.html").write_text("missing")
    (out / "_next" / "static" / "a.js").write_text("js")
    (out / "app" / "upload" / "__next.app" / "upload").mkdir(parents=True)
    (out / "app" / "upload" / "__next.app" / "upload" / "__PAGE__.txt").write_text("rsc")

    class C(TestConfig):
        FRONTEND_DIR = str(out)
    c = create_app(C).test_client()
    assert c.get("/").data == b"home"
    assert c.get("/login/").data == b"login page"
    assert c.get("/_next/static/a.js").data == b"js"
    assert c.get("/app/upload/__next.app.upload.__PAGE__.txt").data == b"rsc"
    r = c.get("/nope/")
    assert r.status_code == 404 and r.data == b"missing"
    assert c.get("/api/nope").get_json()["error"] == "Not found"
    assert c.get("/../app/config.py").status_code == 404


def test_rebuilt_page_of_the_same_size_is_not_served_from_the_old_cache(tmp_path):
    """Vercel gives every file the same time, so a rebuilt page with the same size must still get a new ETag;
    otherwise browsers keep the old page and load CSS from a build that no longer exists (unstyled page)."""
    import os
    from app.config import TestConfig
    out = tmp_path / "out"
    (out / "login").mkdir(parents=True)
    (out / "index.html").write_text("home")
    page = out / "login" / "index.html"
    page.write_text('<link href="/_next/static/aaaa.css">')
    os.utime(page, (1540000000, 1540000000))

    class C(TestConfig):
        FRONTEND_DIR = str(out)
    c = create_app(C).test_client()
    r1 = c.get("/login/")
    assert r1.headers["ETag"] and "Last-Modified" not in r1.headers and "no-cache" in r1.headers["Cache-Control"]
    assert c.get("/login/", headers={"If-None-Match": r1.headers["ETag"]}).status_code == 304
    page.write_text('<link href="/_next/static/bbbb.css">')            # new build: same size, same file time
    os.utime(page, (1540000000, 1540000000))
    r2 = c.get("/login/", headers={"If-None-Match": r1.headers["ETag"]})
    assert r2.status_code == 200 and b"bbbb.css" in r2.data and r2.headers["ETag"] != r1.headers["ETag"]


def test_catalog_detail_has_monograph_and_price_source(client):
    register(client)
    d = client.get(f"/api/catalog/{pid(client, 'Epsi')}?live=0").get_json()
    assert d["generics"][0]["name"] == "Acyclovir"
    assert "probenecid" in d["generics"][0]["interactions"].lower()
    assert d["generics"][0]["source"] == "Test monographs"          # the source given in the imported file
    assert d["price_source"] == "Test list" and d["price_updated"] == "2026-11-01" and d["is_demo"] is False
    assert "live_info" not in d
    assert d["unit"] and d["unit_price"] == 9.0


def test_catalog_filters_by_manufacturer(client):
    register(client)
    rows = client.get("/api/catalog?maker=Maker%20B").get_json()
    assert [r["brand"] for r in rows] == ["Beta"]


def test_delete_account_removes_everything(client):
    from app.models import Medication, User
    register(client)
    client.post("/api/meds", json={"name": "Alpha"})
    assert client.delete("/api/user", json={"password": "wrong"}).status_code == 400
    assert client.delete("/api/user", json={"password": "secret123"}).status_code == 200
    assert client.get("/api/user").status_code == 401
    with client.application.app_context():
        assert User.query.count() == 0 and Medication.query.count() == 0


# ---------- Structured prescriptions ----------
def test_rx_parsers_are_conservative():
    from app import rx_parse as p
    assert p.parse_pattern("1+0+1") == {"morning": 1, "noon": 0, "evening": 0, "night": 1}
    assert p.parse_pattern("1-1-1-1") == {"morning": 1, "noon": 1, "evening": 1, "night": 1}
    assert p.parse_pattern("½+0+½")["morning"] == 0.5
    assert p.parse_pattern("HS")["night"] == 1
    for vague in ("BD", "twice daily", "SOS", "", None, "after meals"):
        assert p.parse_pattern(vague) is None          # never invent times
    assert p.parse_duration("7 days") == 7 and p.parse_duration("for 2 weeks") == 14
    assert p.parse_duration("1 month") is None and p.parse_duration("continue") is None
    assert p.parse_meal("after meal") == "after" and p.parse_meal("a.c.") == "before" and p.parse_meal("") == ""


def _typed(client, text="Alpha 500 mg 1+0+1 7 days\nMysterium 10 mg"):
    return client.post("/api/records/typed", json={"text": text, "title": "Rx one"}).get_json()["id"]


def test_typed_prescription_draft_marks_unmatched_as_uncertain(client):
    register(client)
    rid = _typed(client)
    d = client.get(f"/api/records/{rid}/draft").get_json()
    alpha, unknown = d["items"]
    assert alpha["product_id"] and alpha["pattern"]["night"] == 1 and alpha["duration_days"] == 7
    assert alpha["uncertain"] is False
    assert unknown["name"] == "Mysterium" and unknown["uncertain"] is True and unknown["product_id"] is None
    assert unknown["duration_days"] is None                 # missing stays missing


def _confirm(client, rid, items=None, **extra):
    draft = client.get(f"/api/records/{rid}/draft").get_json()
    return client.post("/api/prescriptions", json={"record_id": rid, "title": "Rx", "rx_date": "2026-11-01",
                                                   "items": items or draft["items"], **extra})


def test_confirm_prescription_and_cost_estimate(client):
    register(client)
    rid = _typed(client)
    r = _confirm(client, rid, add_to_medicines=True)
    assert r.status_code == 201
    body = r.get_json()
    assert [m["name"] for m in body["added"]] == ["Alpha", "Mysterium"]
    alpha_med = body["added"][0]
    assert alpha_med["end"] == "2026-11-07" and {s["slot"] for s in alpha_med["slots"]} == {"morning", "night"}
    assert body["added"][1]["slots"] == [] and body["added"][1]["end"] == ""
    pid_ = body["prescription"]["id"]
    d = client.get(f"/api/prescriptions/{pid_}").get_json()
    a, m = d["items"]
    assert a["cost"]["quantity"] == 14 and a["cost"]["estimate"] == 16.8      # 1.20 x 14
    assert m["cost"]["estimate"] is None and m["cost"]["reason"]
    assert d["cost_total"] == 16.8
    assert _confirm(client, rid).status_code == 409                          # only once per record
    lst = client.get("/api/prescriptions").get_json()
    assert len(lst["prescriptions"]) == 1 and lst["pending"] == []


def test_missing_duration_is_not_estimated(client):
    register(client)
    rid = _typed(client, "Alpha 500 mg 1+0+1")
    pid_ = _confirm(client, rid).get_json()["prescription"]["id"]
    cost = client.get(f"/api/prescriptions/{pid_}").get_json()["items"][0]["cost"]
    assert cost["estimate"] is None and cost["reason"] == "Duration not specified in prescription"
    assert cost["per_day"] == 2


def test_prescription_validation_and_ownership(client):
    register(client)
    rid = _typed(client)
    assert _confirm(client, rid, items=[{"name": ""}]).status_code == 400
    assert _confirm(client, rid, items=[{"name": "X", "duration_days": 999}]).status_code == 400
    assert _confirm(client, rid, items=[{"name": "X", "pattern": {"morning": 50}}]).status_code == 400
    pid_ = _confirm(client, rid).get_json()["prescription"]["id"]
    client.post("/api/auth/logout")
    register(client, "b@test.com")
    assert client.get(f"/api/prescriptions/{pid_}").status_code == 404
    assert client.delete(f"/api/prescriptions/{pid_}").status_code == 404
    assert client.get(f"/api/records/{rid}/draft").status_code == 404
    assert client.post("/api/prescriptions", json={"record_id": rid, "items": [{"name": "X"}]}).status_code == 404


def test_update_and_delete_prescription_keeps_medicines(client):
    register(client)
    rid = _typed(client)
    body = _confirm(client, rid, add_to_medicines=True).get_json()
    pid_ = body["prescription"]["id"]
    items = body["prescription"]["items"]
    items[0]["duration_days"] = 10
    r = client.put(f"/api/prescriptions/{pid_}", json={"title": "Fixed", "rx_date": "2026-11-01", "items": items})
    assert r.status_code == 200 and r.get_json()["items"][0]["duration_days"] == 10
    report = client.get(f"/api/prescriptions/{pid_}/report").get_json()
    assert report["patient"]["name"] == "Test" and "interactions" in report
    assert client.delete(f"/api/prescriptions/{pid_}?file=1").status_code == 200
    assert len(client.get("/api/meds").get_json()) == 2
    assert client.get(f"/api/records/{rid}").status_code == 404


# ---------- Schedule, dose tracking, multi-prescription interactions ----------
def test_schedule_from_prescription_and_dose_logging(client):
    from datetime import date
    register(client)
    today = date.today().isoformat()
    rid = _typed(client, "Alpha 500 mg 1+0+1 7 days\nMysterium 10 mg")
    draft = client.get(f"/api/records/{rid}/draft").get_json()
    client.post("/api/prescriptions", json={"record_id": rid, "title": "Rx", "rx_date": today,
                                            "items": draft["items"], "add_to_medicines": True})
    s = client.get("/api/schedule").get_json()
    assert [(d["name"], d["slot"]) for d in s["doses"]] == [("Alpha", "morning"), ("Alpha", "night")]
    assert all(d["status"] is None for d in s["doses"])                   # nothing assumed taken
    assert [u["name"] for u in s["unscheduled"]] == ["Mysterium"]         # no schedule invented
    assert s["doses"][0]["course"]["total"] == 7
    mid = s["doses"][0]["medication_id"]
    assert client.post("/api/doses", json={"medication_id": mid, "slot": "morning", "status": "taken"}).status_code == 200
    assert client.post("/api/doses", json={"medication_id": mid, "slot": "night", "status": "snoozed", "minutes": 15}).get_json()["snooze_until"]
    s = client.get("/api/schedule").get_json()
    assert s["summary"] == {"total": 2, "taken": 1, "missed": 0, "pending": 1}
    assert client.post("/api/doses", json={"medication_id": mid, "slot": "morning", "status": "clear"}).status_code == 200
    assert client.post("/api/doses", json={"medication_id": mid, "slot": "lunch", "status": "taken"}).status_code == 400
    assert client.post("/api/doses", json={"medication_id": mid, "slot": "noon", "status": "taken", "date": "2999-01-01"}).status_code == 400
    h = client.get("/api/doses/history").get_json()
    assert h["summary"]["taken"] == 0 and len(h["logs"]) == 1


def test_set_schedule_validation_and_ownership(client):
    register(client)
    mid = client.post("/api/meds", json={"name": "Alpha"}).get_json()["id"]
    ok = client.put(f"/api/meds/{mid}/schedule", json={"slots": [{"slot": "night", "time": "21:30", "qty": 1}], "reminders": True})
    assert ok.status_code == 200 and ok.get_json()["reminders"] is True
    assert client.put(f"/api/meds/{mid}/schedule", json={"slots": [{"slot": "night", "time": "25:00", "qty": 1}]}).status_code == 400
    assert client.put(f"/api/meds/{mid}/schedule", json={"slots": [{"slot": "night", "time": "21:00", "qty": 0}]}).status_code == 400
    client.post("/api/auth/logout")
    register(client, "b@test.com")
    assert client.put(f"/api/meds/{mid}/schedule", json={"slots": []}).status_code == 404
    assert client.post("/api/doses", json={"medication_id": mid, "slot": "night", "status": "taken"}).status_code == 404


def test_reminder_from_a_typed_medicine_name(client):
    from datetime import date, timedelta
    assert client.post("/api/reminders", json={"name": "Napa"}).status_code == 401
    register(client)
    slots = [{"slot": "night", "time": "21:00", "qty": 1}, {"slot": "morning", "time": "08:00", "qty": 2}]
    r = client.post("/api/reminders", json={"name": "  Typedol ", "strength": "500 mg", "slots": slots})
    assert r.status_code == 201
    m = r.get_json()
    assert (m["name"], m["strength"], m["status"], m["reminders"]) == ("Typedol", "500 mg", "Current", True)
    assert [s["slot"] for s in m["slots"]] == ["morning", "night"] and m["warnings"] == []
    assert not m["start"] and not m["end"]                                   # no days: until turned off
    rem = {x["name"]: x for x in client.get("/api/reminders").get_json()}
    assert rem["Typedol"]["has_times"] and rem["Typedol"]["reminders"]
    doses = [(d["name"], d["slot"], d["time"]) for d in client.get("/api/schedule").get_json()["doses"]]
    assert ("Typedol", "morning", "08:00") in doses and ("Typedol", "night", "21:00") in doses
    today = date.today()
    d = client.post("/api/reminders", json={"name": "Shortcourse", "slots": slots[:1], "days": 5,
                                             "today": today.isoformat()}).get_json()
    assert (d["start"], d["end"]) == (today.isoformat(), (today + timedelta(days=4)).isoformat())
    far = client.post("/api/reminders", json={"name": "Faraway", "slots": slots[:1], "days": 1,
                                               "today": "2001-01-01"}).get_json()
    assert far["start"] == today.isoformat()                                 # implausible client date ignored
    for bad in ({"slots": slots}, {"name": " ", "slots": slots}, {"name": "x" * 121, "slots": slots},
                {"name": "A", "slots": []}, {"name": "A"},
                {"name": "A", "slots": [{"slot": "night", "time": "25:00", "qty": 1}]},
                {"name": "A", "slots": [{"slot": "night", "time": "21:00", "qty": 11}]},
                {"name": "A", "slots": slots, "days": 0}, {"name": "A", "slots": slots, "days": 400},
                {"name": "A", "slots": slots, "days": "5"}):
        assert client.post("/api/reminders", json=bad).status_code == 400, bad
    client.post("/api/auth/logout")
    register(client, "b@test.com")
    assert client.get("/api/reminders").get_json() == []


def test_several_typed_reminders_at_once(client):
    from datetime import date, timedelta
    register(client)
    night = [{"slot": "night", "time": "21:00", "qty": 1}]
    both = [{"slot": "morning", "time": "08:00", "qty": 1}, {"slot": "evening", "time": "18:30", "qty": 0.5}]
    r = client.post("/api/reminders", json={"days": 3, "today": date.today().isoformat(), "items": [
        {"name": "Firstol", "slots": night}, {"name": "Secondol", "strength": "20 mg", "slots": both},
        {"name": "Thirdol", "slots": night, "days": 10}]})
    assert r.status_code == 201
    body = r.get_json()
    assert [m["name"] for m in body["items"]] == ["Firstol", "Secondol", "Thirdol"] and body["warnings"] == []
    end3, end10 = ((date.today() + timedelta(days=n - 1)).isoformat() for n in (3, 10))
    assert [m["end"] for m in body["items"]] == [end3, end3, end10]          # shared days, own days wins
    assert all(m["reminders"] for m in body["items"])
    doses = {(d["name"], d["time"]) for d in client.get("/api/schedule").get_json()["doses"]}
    assert {("Firstol", "21:00"), ("Secondol", "08:00"), ("Secondol", "18:30"), ("Thirdol", "21:00")} <= doses
    # one bad medicine: nothing is saved, and the error says which one
    bad = client.post("/api/reminders", json={"items": [{"name": "Okol", "slots": night}, {"name": "", "slots": night}]})
    assert bad.status_code == 400 and bad.get_json()["error"] == "Medicine 2: Type the medicine name"
    assert "Okol" not in {m["name"] for m in client.get("/api/reminders").get_json()}
    assert client.post("/api/reminders", json={"items": []}).status_code == 400
    assert client.post("/api/reminders", json={"items": [{"name": "A", "slots": night}] * 21}).status_code == 400
    assert client.post("/api/reminders", json={"items": ["x"]}).status_code == 400
    # two medicines with the same ingredient in one go: warned once, not twice
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "status": "Current"})
    w = client.post("/api/reminders", json={"items": [{"name": "Alpha", "slots": night}]}).get_json()["warnings"]
    assert len(w) == 1


def test_dose_calendar_shows_what_was_taken_each_day(client):
    from datetime import date, timedelta
    assert client.get("/api/doses/calendar").status_code == 401
    register(client)
    night = [{"slot": "night", "time": "21:00", "qty": 1}]
    both = [{"slot": "morning", "time": "08:00", "qty": 1}, {"slot": "night", "time": "21:00", "qty": 1}]
    a, b = client.post("/api/reminders", json={"items": [{"name": "Calone", "strength": "500 mg", "slots": both},
                                                          {"name": "Caltwo", "slots": night}]}).get_json()["items"]
    today = date.today()
    day = [(today - timedelta(days=n)).isoformat() for n in range(4)]

    def dose(m, slot, status, d):
        r = client.post("/api/doses", json={"medication_id": m["id"], "slot": slot, "status": status, "date": d})
        assert r.status_code == 200, r.get_json()

    dose(a, "morning", "taken", day[0]); dose(a, "night", "snoozed", day[0])            # snoozed is not counted
    dose(a, "morning", "taken", day[1]); dose(a, "night", "taken", day[1]); dose(b, "night", "taken", day[1])
    dose(a, "morning", "taken", day[2]); dose(b, "night", "missed", day[2])
    dose(b, "night", "taken", day[3])

    def month_of(d):
        return client.get(f"/api/doses/calendar?month={d[:7]}&today={today.isoformat()}").get_json()

    got = {d: month_of(d)["days"].get(d) for d in day}
    assert got[day[0]]["taken"] == 1 and got[day[0]]["missed"] == 0
    assert [(i["name"], i["slot"], i["status"]) for i in got[day[0]]["items"]] == [("Calone", "morning", "taken")]
    assert got[day[0]]["items"][0]["strength"] == "500 mg"
    assert [(i["name"], i["slot"]) for i in got[day[1]]["items"]] == [("Calone", "morning"), ("Calone", "night"), ("Caltwo", "night")]
    assert (got[day[2]]["taken"], got[day[2]]["missed"]) == (1, 1)
    this = month_of(day[0])
    assert this["month"] == today.strftime("%Y-%m")
    assert this["streak"] == 2                                        # today and yesterday; the day before had a miss
    if all(d[:7] == day[0][:7] for d in day):
        assert this["summary"] == {"taken": 6, "missed": 1, "days_recorded": 4, "days_all_taken": 3, "adherence": 86}
    # nothing recorded today yet: the streak still counts from yesterday
    dose(a, "morning", "clear", day[0])
    assert month_of(day[0])["streak"] == 1
    # bad or out-of-range months
    for q in ("month=2026-13", "month=abc", "month=2026-1", f"month={today.year + 1}-01", f"month={today.year - 3}-01"):
        assert client.get(f"/api/doses/calendar?{q}").status_code == 400, q
    # removing a medicine removes its recorded doses too (the confirm dialog says so)
    client.delete(f"/api/meds/{b['id']}")
    names = {i["name"] for i in month_of(day[3])["days"].get(day[3], {"items": []})["items"]}
    assert "Caltwo" not in names
    # another patient sees nothing
    client.post("/api/auth/logout")
    register(client, "b@test.com")
    assert month_of(day[0])["days"] == {} and month_of(day[0])["streak"] == 0


def test_typed_reminder_is_screened_like_any_medicine(client):
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "status": "Current"})
    r = client.post("/api/reminders", json={"name": "Alpha", "slots": [{"slot": "night", "time": "21:00", "qty": 1}]})
    assert r.status_code == 201
    w = r.get_json()["warnings"]
    assert w and "Paracetamol" in w[0]["text"] and "Alpha" in w[0]["title"]


def test_report_across_prescriptions_keeps_origin(client):
    register(client)
    a = _confirm(client, _typed(client, "Alpha 500 mg 1+0+1"), title="Rx A").get_json()["prescription"]["id"]
    b = _confirm(client, _typed(client, "Beta 500 mg 1+0+1"), title="Rx B").get_json()["prescription"]["id"]
    d = client.post("/api/interactions/report", json={"prescription_ids": [a, b], "include_current": False,
                                                      "extra": [{"name": "Epsi", "source": "manual"}]}).get_json()
    origins = {m["name"]: m["origin"] for m in d["medicines"]}
    assert origins["Alpha"].startswith("Rx") and origins["Epsi"] == "Added manually"
    dup = next(p for p in d["pairs"] if {p["a"], p["b"]} == {"Alpha", "Beta"})
    assert dup["category"] == "duplicate" and dup["a_origin"] != dup["b_origin"]
    client.post("/api/auth/logout")
    register(client, "b@test.com")
    assert client.post("/api/interactions/report", json={"prescription_ids": [a]}).status_code == 404


def test_dashboard_summary(client):
    from datetime import date
    register(client)
    rid = _typed(client, "Alpha 500 mg 1+0+1 7 days")
    draft = client.get(f"/api/records/{rid}/draft").get_json()
    client.post("/api/prescriptions", json={"record_id": rid, "title": "Rx", "rx_date": date.today().isoformat(),
                                            "items": draft["items"], "add_to_medicines": True})
    d = client.get("/api/dashboard").get_json()
    assert d["prescriptions"] == 1 and d["active_medicines"] == 1 and d["pending_review"] == 0
    assert d["today"]["summary"]["total"] == 2 and d["next_dose"]["name"] == "Alpha"
    assert d["expense"]["total"] == 16.8


# ---------- Admin ----------
def test_brand_match_prefers_written_strength_and_oral_form(client):
    from app.models import Product, db
    with client.application.app_context():
        db.session.add_all([Product(source_id="s1", brand="Seclo", generic="Omeprazole", strength="40 mg/vial", form="IV Injection"),
                            Product(source_id="s2", brand="Seclo", generic="Omeprazole", strength="40 mg", form="Capsule (Delayed Release)"),
                            Product(source_id="s3", brand="Seclo", generic="Omeprazole", strength="20 mg", form="Capsule (Delayed Release)")])
        db.session.commit()
    register(client)
    first = client.get(f"/api/records/{_typed(client, 'Seclo 20 mg 1+0+0')}/draft").get_json()["items"][0]
    second =client.get(f"/api/records/{_typed(client, 'Seclo')}/draft").get_json()["items"][0]
    assert first["form"].startswith("Capsule") and first["strength"] == "20 mg" and first["uncertain"] is False
    assert second["form"].startswith("Capsule") and second["uncertain"] is True     # 20 mg or 40 mg? ask the patient


def test_same_medicine_in_two_lists_is_reported_once_with_both_origins(client):
    register(client)
    a = _confirm(client, _typed(client, "Alpha 500 mg 1+0+1"), title="Rx A", add_to_medicines=True).get_json()["prescription"]["id"]
    b = _confirm(client, _typed(client, "Alpha 500 mg 1+1+1"), title="Rx B").get_json()["prescription"]["id"]
    d = client.post("/api/interactions/report", json={"prescription_ids": [a, b]}).get_json()
    # Rx A's Alpha is the one already in My medicines -> not a repeat by itself; Rx B lists it again -> repeat
    assert [r["name"] for r in d["repeats"]] == ["Alpha"] and len(d["repeats"][0]["origins"]) == 2
    assert d["level"] in ("moderate", "high")
    only_a = client.post("/api/interactions/report", json={"prescription_ids": [a]}).get_json()
    assert only_a["repeats"] == []


def test_checker_understands_typed_generic_names(client):
    register(client)
    d = client.post("/api/interactions/report", json={"include_current": False,
                                                      "extra": [{"name": "Acyclovir", "source": "manual"},
                                                                {"name": "Delta", "source": "manual"}]}).get_json()
    assert d["unmatched"] == [] and d["pairs"][0]["category"] != "unknown"


# ---------- Data pipeline, legacy clean-up, demo catalogue ----------
def test_import_validates_schema(client, tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("name,price\nX,1\n", encoding="utf-8")
    out = client.application.test_cli_runner().invoke(args=["import-catalog", "--products", str(bad)])
    assert out.exit_code != 0 and "missing column" in out.output
    rows = tmp_path / "ix.csv"
    rows.write_text("ingredient_a,ingredient_b,severity,description,source\nA,B,safe,x,y\nA,A,low,x,y\n", encoding="utf-8")
    out = client.application.test_cli_runner().invoke(args=["import-catalog", "--interactions", str(rows)])
    assert "imported 0 rows, skipped 2" in out.output


def test_clear_legacy_data_keeps_user_data(client):
    from app.models import Generic, KnownInteraction, Medication, Prescription, Product
    register(client)
    rid = _typed(client, "Alpha 500 mg 1+0+1 7 days")
    _confirm(client, rid, add_to_medicines=True)
    out = client.application.test_cli_runner().invoke(args=["clear-legacy-data", "--yes"])
    assert "Removed 5 products" in out.output
    with client.application.app_context():
        assert Product.query.count() == Generic.query.count() == KnownInteraction.query.count() == 0
        assert Prescription.query.count() == 1 and Medication.query.count() == 1
        assert Prescription.query.first().items[0].product_id is None
    assert client.get("/api/prescriptions").status_code == 200


def test_demo_catalogue_is_labelled_and_removable(client):
    client.application.test_cli_runner().invoke(args=["clear-legacy-data", "--yes"])
    out = client.application.test_cli_runner().invoke(args=["demo-data", "load"])
    assert "Loaded 12 demo products" in out.output
    register(client)
    items = client.get("/api/catalog?q=DEMO").get_json()
    assert len(items) >= 10 and all(p["is_demo"] and p["price_source"].startswith("DEMO DATA") for p in items)
    paramol = next(p for p in items if p["brand"] == "DEMO Paramol")
    alt = client.get(f"/api/alternatives/{paramol['id']}").get_json()
    assert {a["brand"] for a in alt["alternatives"]} == {"DEMO Feverin", "DEMO Pyrex"}   # tablets only, not the syrup
    assert all(a["is_demo"] for a in alt["alternatives"])
    client.application.test_cli_runner().invoke(args=["demo-data", "remove"])
    assert client.get("/api/catalog?q=DEMO").get_json() == []


# ---------- Reading prescriptions without a catalogue ----------
def test_ocr_text_without_catalogue_finds_uncertain_lines(client, monkeypatch):
    from app.ai import ocria
    client.application.test_cli_runner().invoke(args=["clear-legacy-data", "--yes"])
    register(client)
    text = "Dr. Someone MBBS\nDate 01/11/2026\nTab. Napa 500 mg 1+0+1 7 days\nTablets are kept dry\nCap Fexo 120mg 0+0+1"
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "read_text", lambda data: (text, None))      # OCRia's output for this photo
    files = {"file": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 64), "rx.png"), "title": "Rx", "cat": "Prescription"}
    r = client.post("/api/records", data=files, content_type="multipart/form-data").get_json()
    rid = r["id"]
    meds = r["extracted"]["medicines"]
    assert [m["name"] for m in meds] == ["Napa", "Fexo"] and all(m["uncertain"] for m in meds)
    draft = client.get(f"/api/records/{rid}/draft").get_json()
    assert draft["items"][0]["pattern"]["night"] == 1 and draft["items"][0]["duration_days"] == 7


# ---------- Medicine information, assistant, reminders, notifications, profile ----------
def test_medicine_info_uses_live_label(client, monkeypatch):
    from app.ai import live_api
    monkeypatch.setattr(live_api, "get_openfda_label", lambda g: {
        "generic": g, "found": True, "source": "OpenFDA drug label (U.S. FDA), live",
        "sections": [{"key": "indications", "title": "Uses", "text": "Used for pain."}], "brand_names": []})
    register(client)
    d = client.get("/api/medicine-info?name=Paracetamol").get_json()
    assert d["label"]["found"] and d["label"]["sections"][0]["text"] == "Used for pain."
    assert [p["brand"] for p in d["products"]] and d["monograph"] is None
    assert client.get("/api/medicine-info?name=ab").status_code == 400


def test_catalog_manufacturer_list_and_exact_filter(client):
    register(client)
    makers = client.get("/api/catalog/makers").get_json()
    assert {"name": "Maker A", "products": 1} in makers and [m["name"] for m in makers] == sorted((m["name"] for m in makers), key=str.lower)
    rows = client.get("/api/catalog?maker=Maker%20A&maker_exact=1").get_json()
    assert [r["brand"] for r in rows] == ["Alpha"]
    assert client.get("/api/catalog?maker=Maker&maker_exact=1").get_json() == []  # exact: no partial match
    assert len(client.get("/api/catalog?maker=Maker").get_json()) >= 5          # typed text still matches partially


def test_medicine_info_accepts_brand_name(client, monkeypatch):
    from app.ai import live_api
    asked = []
    monkeypatch.setattr(live_api, "get_openfda_label", lambda g: asked.append(g) or {"generic": g, "found": False, "sections": []})
    register(client)
    for text in ("beta", "Beta 500 mg"):  # a brand, with or without its strength
        d = client.get("/api/medicine-info", query_string={"name": text}).get_json()
        assert d["name"] == "Paracetamol" and d["brand"]["brand"] == "Beta" and d["brand"]["generics"] == ["Paracetamol"]
        assert d["products"][0]["brand"] == "Beta"  # the brand typed comes first
    assert asked[-1] == "Paracetamol"  # the label is looked up for the generic, not the brand
    d = client.get("/api/medicine-info?name=Paracetamol").get_json()
    assert d["brand"] is None and d["name"] == "Paracetamol"
    d = client.get("/api/medicine-info?name=Notabrandxyz").get_json()
    assert d["brand"] is None and d["products"] == []


def test_assistant_without_key_shows_records_only(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "freq": "1+0+1"})
    assert client.get("/api/assistant/status").get_json()["configured"] is False
    r = client.post("/api/assistant", json={"question": "What is Alpha for?"}).get_json()
    assert r["configured"] is False and r["explanation"] is None
    assert any(f["title"] == "Alpha" for f in r["records"])
    assert client.post("/api/assistant", json={"question": "x"}).status_code == 400


def test_assistant_with_key_separates_records_and_ai(client, monkeypatch):
    from app import assistant
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(assistant, "_ask_llm", lambda system, prompt: ("It treats pain. Ask your pharmacist.", "test"))
    register(client)
    r = client.post("/api/assistant", json={"question": "What is paracetamol?", "lang": "bn"}).get_json()
    assert r["explanation"].startswith("It treats") and "AI-generated" in r["label"] and r["lang"] == "bn"


def test_reminders_create_notifications_without_marking_taken(client):
    register(client)
    mid = client.post("/api/meds", json={"name": "Alpha"}).get_json()["id"]
    assert client.put(f"/api/meds/{mid}/reminders", json={"on": True}).status_code == 400   # no times yet
    client.put(f"/api/meds/{mid}/schedule", json={"slots": [{"slot": "morning", "time": "00:00", "qty": 1}],
                                                   "reminders": True})
    s = client.get("/api/schedule").get_json()
    assert s["doses"][0]["status"] is None
    client.get("/api/schedule")                                                             # no duplicates
    reminders = [n for n in client.get("/api/notifications").get_json() if n["type"] == "Reminder"]
    assert len(reminders) == 1 and "Alpha" in reminders[0]["title"]
    nid = reminders[0]["id"]
    assert client.put(f"/api/notifications/{nid}/read").get_json()["read"] is True
    assert client.get("/api/reminders").get_json()[0]["reminders"] is True
    assert client.put(f"/api/meds/{mid}/reminders", json={"on": False}).get_json()["reminders"] is False
    assert client.delete(f"/api/notifications/{nid}").status_code == 200


def test_profile_extra_fields_and_photo(client):
    register(client)
    u = client.put("/api/user", json={"chronicConditions": ["Diabetes"],
                                      "medicalHistory": "Appendix removed 2019"}).get_json()
    assert u["chronicConditions"] == ["Diabetes"] and u["medicalHistory"].startswith("Appendix")
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    bad = client.post("/api/user/photo", data={"photo": (io.BytesIO(b"nope"), "p.png")}, content_type="multipart/form-data")
    assert bad.status_code == 400
    ok = client.post("/api/user/photo", data={"photo": (io.BytesIO(png), "p.png")}, content_type="multipart/form-data")
    assert ok.get_json()["hasPhoto"]
    assert client.get("/api/user/photo").data == png
    client.post("/api/auth/logout")
    register(client, "b@test.com")
    assert client.get("/api/user/photo").status_code == 404                                 # only your own photo


def test_checker_resolves_generic_names_from_catalogue_without_monographs(client):
    register(client)
    d = client.post("/api/interactions/report", json={"include_current": False, "extra": [
        {"name": "Paracetamol", "source": "manual"}, {"name": "Alpha", "source": "manual"}]}).get_json()
    assert d["unmatched"] == [] and d["pairs"][0]["category"] == "duplicate"


# ---------- Whole-prescription price calculator ----------
def test_prescription_price_estimate(client):
    register(client)
    r = client.post("/api/prices/estimate", json={"items": [
        {"name": "Alpha", "strength": "500 mg", "pattern": {"morning": 1, "noon": 0, "evening": 0, "night": 1}, "duration_days": 7},
        {"name": "Epsi", "pattern": {"morning": 1, "noon": 0, "evening": 0, "night": 0}},          # no duration
        {"name": "Epsi", "quantity": 10},                                                           # quantity typed
        {"name": "Gamma"},                                                                          # syrup
        {"name": "Mysterium", "duration_days": 5},                                                  # not in catalogue
    ]}).get_json()
    a, no_dur, typed, syrup, unknown = r["items"]
    assert a["quantity"] == 14 and a["quantity_source"] == "prescription" and a["estimate"] == 16.8   # 1.20 x 14
    assert a["cheapest"]["product"]["brand"] == "Beta" and a["cheapest"]["saving"] == 4.2               # 0.90 x 14 = 12.60
    assert no_dur["estimate"] is None and "Duration not specified" in no_dur["reason"]                # never guessed
    assert typed["quantity_source"] == "entered" and typed["estimate"] == 90.0
    assert syrup["estimate"] is None and "per tablet" in syrup["reason"]
    assert unknown["product"] is None and "catalogue" in unknown["reason"]
    assert r["total"] == 106.8 and r["priced"] == 2 and r["count"] == 5
    assert r["cheapest_total"] == 102.6 and r["saving"] == 4.2


def test_prescription_price_typed_packs_for_syrup(client):
    """For a bottle/tube/inhaler a typed quantity is the number of packs, priced at the listed pack price."""
    register(client)
    r = client.post("/api/prices/estimate", json={"items": [{"name": "Gamma", "quantity": 2}]}).get_json()
    syrup = r["items"][0]
    assert syrup["quantity"] == 2 and syrup["quantity_unit"] == "pack" and syrup["quantity_source"] == "entered"
    assert syrup["estimate"] == 80.0 and r["total"] == 80.0                                     # 2 x 40.00


def test_prescription_price_after_editing_lines(client):
    """Edited, removed and manually added lines: the total follows exactly the lines sent."""
    register(client)
    once = {"morning": 1, "noon": 0, "evening": 0, "night": 0}
    est = lambda items: client.post("/api/prices/estimate", json={"items": items}).get_json()
    first = est([{"name": "Alpha", "pattern": once, "duration_days": 10}, {"name": "Mysterium"}])
    assert first["total"] == 12.0 and first["priced"] == 1 and first["unpriced"] == ["Mysterium"]   # 1.20 x 10
    # schedule changed to twice a day, unknown line removed, Beta added from the catalogue with a typed quantity
    beta = client.get("/api/catalog?q=Beta&limit=1").get_json()[0]
    twice = {**once, "night": 1}
    second = est([{"name": "Alpha", "pattern": twice, "duration_days": 10},
                  {"name": beta["brand"], "product_id": beta["id"], "quantity": 5}])
    assert [x["estimate"] for x in second["items"]] == [24.0, 4.5] and second["total"] == 28.5
    # a typed quantity wins over the schedule; without schedule or quantity the line is unpriced, never 0
    third = est([{"name": "Alpha", "pattern": twice, "duration_days": 10, "quantity": 3}, {"name": "Alpha"}])
    assert third["items"][0]["estimate"] == 3.6 and third["items"][1]["estimate"] is None and third["total"] == 3.6


def test_prescription_comparison_removed(client):
    register(client)
    assert client.get("/api/prescriptions/compare?a=1&b=2").status_code == 404


def test_prescription_price_estimate_validation(client):
    register(client)
    assert client.post("/api/prices/estimate", json={"items": []}).status_code == 400
    assert client.post("/api/prices/estimate", json={"items": [{"name": "Alpha", "quantity": -3}]}).status_code == 400
    assert client.post("/api/prices/estimate", json={"items": [{"name": "Alpha", "duration_days": 999}]}).status_code == 400
    client.post("/api/auth/logout")
    assert client.post("/api/prices/estimate", json={"items": [{"name": "Alpha"}]}).status_code == 401


# ---------- Same drug class, total daily dose, food/drink ----------
# Fictional test values only (not medical data): they exercise the rules, not real limits.
SAME_CLASS_CSV = """name,drug_class,source
Probenecid,Test class X,Test monographs
Acyclovir,Test class X,Test monographs
"""
LIMITS_CSV = """ingredient,max_daily_mg,source,note
Paracetamol,1000,Test limits,Test note
"""
FOOD_CSV = """ingredient,food,severity,advice,source
Acyclovir,Test drink,moderate,Test advice,Test food source
"""


def test_same_drug_class_is_flagged_only_when_both_have_a_class(client, tmp_path):
    register(client)
    r = check(client, "Delta", "Epsi")["pairs"][0]
    assert r["category"] == "documented" and "same_class" not in r   # Probenecid has no class yet: no claim
    _import(client.application, tmp_path, generics=SAME_CLASS_CSV)
    d = check(client, "Delta", "Epsi")
    r = d["pairs"][0]
    assert r["category"] == "class_duplicate" and r["basis"] == "rule" and r["same_class"] == "Test class X"
    rep = client.post("/api/interactions/report", json={"extra": [{"name": "Delta"}, {"name": "Epsi"}]}).get_json()
    assert rep["counts"]["class_duplicate"] == 1 and rep["level"] == "moderate"


def test_verified_grade_is_kept_when_classes_match(client_ddi, tmp_path):
    _import(client_ddi.application, tmp_path, generics="name,drug_class,source\nParacetamol,Test class X,T\n"
                                                      "Probenecid,Test class X,T\n")
    r = check(client_ddi, "Alpha", "Delta")["pairs"][0]
    assert r["category"] == "high" and r["basis"] == "verified" and r["same_class"] == "Test class X"


def test_total_daily_dose_uses_only_sourced_limits(client, tmp_path):
    register(client)
    a = _confirm(client, _typed(client, "Alpha 500 mg 1+1+1")).get_json()["prescription"]["id"]
    d = client.post("/api/interactions/report", json={"prescription_ids": [a], "include_current": False}).get_json()
    assert d["dose_checks"] == [] and d["dose_no_limit"] == ["Paracetamol"] and d["level"] == "none"
    _import(client.application, tmp_path, limits=LIMITS_CSV)
    d = client.post("/api/interactions/report", json={"prescription_ids": [a], "include_current": False}).get_json()
    c = d["dose_checks"][0]
    assert c["ingredient"] == "Paracetamol" and c["total_mg"] == 1500 and c["limit_mg"] == 1000 and c["over"]
    assert c["source"] == "Test limits" and d["level"] == "high"
    b = _confirm(client, _typed(client, "Beta 500 mg 1+0+0")).get_json()["prescription"]["id"]
    d = client.post("/api/interactions/report", json={"prescription_ids": [b], "include_current": False}).get_json()
    assert d["dose_checks"][0]["over"] is False and d["dose_checks"][0]["total_mg"] == 500


def test_dose_helpers_never_guess():
    from app import extra_checks
    assert extra_checks.strength_mg("500 mg", 1) == [500]
    assert extra_checks.strength_mg("1 g", 1) == [1000]
    assert extra_checks.strength_mg("120 mg/5 ml", 1) is None           # per volume: can't total without volume
    assert extra_checks.strength_mg("500 mg", 2) is None                # doesn't match the ingredient list
    assert extra_checks.units_per_day(freq="twice daily") is None       # not explicit notation
    assert extra_checks.units_per_day(freq="1+0+1") == 2


def test_food_interactions_in_report_and_medicine_info(client, tmp_path):
    register(client)
    d = client.post("/api/interactions/report", json={"extra": [{"name": "Epsi"}]}).get_json()
    assert d["food"] == []
    _import(client.application, tmp_path, food=FOOD_CSV)
    d = client.post("/api/interactions/report", json={"extra": [{"name": "Epsi"}]}).get_json()
    f = d["food"][0]
    assert f["medicine"] == "Epsi" and f["food"] == "Test drink" and f["source"] == "Test food source"
    assert d["level"] == "moderate"
    info = client.get("/api/medicine-info?name=Acyclovir").get_json()
    assert info["food"][0]["advice"] == "Test advice" and info["label_food"] == []


def test_label_food_mentions_quote_label_text():
    from app import extra_checks
    label = {"found": True, "sections": [{"text": "Take this tablet with food to reduce stomach upset. Store dry."}]}
    assert extra_checks.label_food_mentions(label) == ["Take this tablet with food to reduce stomach upset."]
    assert extra_checks.label_food_mentions({"found": False}) == []


def test_pdf_reports_are_owner_only_and_not_cached(client, tmp_path):
    register(client)
    _import(client.application, tmp_path, limits=LIMITS_CSV, food=FOOD_CSV)
    a = _confirm(client, _typed(client, "Alpha 500 mg 1+1+1 5 days\nEpsi 400 mg 1+0+1")).get_json()["prescription"]["id"]
    r = client.get(f"/api/prescriptions/{a}/report.pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data.startswith(b"%PDF")
    assert r.headers["Cache-Control"] == "no-store" and "attachment" in r.headers["Content-Disposition"]
    s = client.post("/api/interactions/report.pdf", json={"prescription_ids": [a], "include_current": False})
    assert s.status_code == 200 and s.data.startswith(b"%PDF") and s.headers["Cache-Control"] == "no-store"
    assert client.post("/api/interactions/report.pdf", json={"prescription_ids": [99999]}).status_code == 404
    client.post("/api/auth/logout")
    register(client, "other@test.com")
    assert client.get(f"/api/prescriptions/{a}/report.pdf").status_code == 404     # someone else's prescription
    client.post("/api/auth/logout")
    assert client.get(f"/api/prescriptions/{a}/report.pdf").status_code == 401


def test_pdf_text_is_safe_for_builtin_fonts():
    from app import pdf
    assert pdf.clean("৳ 5 <b>") == "Tk  5 &lt;b&gt;"
    assert set(pdf.clean("প্যারা")) == {"?"}


def test_site_text_is_public_and_admin_api_is_gone(client):
    r = client.get("/api/content/faq").get_json()
    assert r == {"key": "faq", "value": None, "updated": ""}
    register(client)
    for path in ("/api/admin/stats", "/api/admin/products", "/api/admin/medex-sync", "/api/admin/review/ingredients"):
        assert client.get(path).status_code == 404
    assert client.post("/api/data-reports", json={"message": "x"}).status_code in (404, 405)   # route gone


def test_price_history_keeps_every_price_with_source(client):
    register(client, "p@test.com")
    alpha = pid(client, "Alpha")
    h = client.get(f"/api/prices/history/{alpha}").get_json()
    assert len(h["items"]) == 1 and h["items"][0]["unit_price"] == 1.2 and h["items"][0]["source"] == "Test list"
    assert h["items"][0]["date"] == "2026-11-01"
    from app import pricing
    from app.models import PriceRecord, Product, db
    with client.application.app_context():                     # a price change (e.g. the MedEx sync) adds a row
        p = db.session.get(Product, alpha)
        p.package, p.price, p.price_source, p.price_updated = "Unit Price: ৳ 1.50,", 1.5, "Test list 2", "2026-12-01"
        assert pricing.record_price(p) is not None
        assert pricing.record_price(p) is None                  # nothing changed: no new row
        db.session.commit()
    items = client.get(f"/api/prices/history/{alpha}").get_json()["items"]
    assert [i["unit_price"] for i in items] == [1.5, 1.2] and items[0]["source"] == "Test list 2"
    with client.application.app_context():
        pricing.delete_history([alpha])
        db.session.commit()
        assert PriceRecord.query.filter_by(product_id=alpha).count() == 0
    assert client.get("/api/prices/history/99999").status_code == 404


def test_rate_limit_on_writes(client, monkeypatch):
    from app import ratelimit
    monkeypatch.setattr(ratelimit.time, "time", lambda: 1_000_040.0)           # stay inside one window
    client.application.config["RATELIMIT_ENABLED"] = True
    assert ratelimit.rule_for("/api/catalog", "GET") is None                       # reads are never limited
    assert ratelimit.rule_for("/api/auth/login", "POST") == ("auth", 20)
    assert ratelimit.rule_for("/api/records/5/extract", "POST")[0] == "ai"
    assert ratelimit.rule_for("/api/meds", "POST") == ("write", ratelimit.WRITE_LIMIT)
    codes = [client.post("/api/auth/login", json={"email": f"x{i}@test.com", "password": "x"}).status_code
             for i in range(21)]
    assert codes[:20] == [401] * 20 and codes[20] == 429
    r = client.post("/api/auth/login", json={"email": "y@test.com", "password": "x"})
    assert r.status_code == 429 and r.headers["Retry-After"] == "40"
    assert client.get("/api/health").status_code != 429
    client.application.config["RATELIMIT_ENABLED"] = False


def test_generated_docs_match_the_code(client):
    """docs/schema.sql and docs/API.md are generated; regenerate them after changing models or routes:
    flask --app run export-schema && flask --app run export-api-docs"""
    import os
    from app import api_doc, schema_doc
    docs = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")
    with client.application.app_context():
        with open(os.path.join(docs, "schema.sql"), encoding="utf-8") as f:
            assert f.read() == schema_doc.schema_sql("postgresql"), "run: flask --app run export-schema"
        rows = api_doc.routes()
        with open(os.path.join(docs, "API.md"), encoding="utf-8") as f:
            assert f.read() == api_doc.markdown(rows), "run: flask --app run export-api-docs"
    assert all(r["summary"] for r in rows), [r["path"] for r in rows if not r["summary"]]


def test_a_date_never_blocks_an_upload(client):
    """Any date, including one after today (time zones, a mistyped year), or an unreadable one: the file is saved."""
    from datetime import date, timedelta
    register(client)
    for day, kept in ((date.today() + timedelta(days=1)).isoformat(), True), ("2031-01-01", True), ("31/12/2026", False):
        r = client.post("/api/records", data={"title": "Rx", "cat": "Report", "date": day,
                                              "file": (io.BytesIO(PDF), "rx.pdf")}, content_type="multipart/form-data")
        assert r.status_code == 201, (day, r.get_json())
        assert (r.get_json().get("date") == day) is kept


def test_check_many_medicines_together(client):
    """The Check interaction page sends any number of medicines; up to 20 are checked (190 pairs), the rest flagged."""
    register(client)
    extra = [{"name": f"Med{i}", "ingredient": f"Ingredient{i}", "source": "manual"} for i in range(21)]
    r = client.post("/api/interactions/report", json={"extra": extra[:12], "include_current": False}).get_json()
    assert len(r["medicines"]) == 12 and len(r["pairs"]) == 66 and r["truncated"] is False
    r = client.post("/api/interactions/report", json={"extra": extra, "include_current": False}).get_json()
    assert len(r["medicines"]) == 20 and len(r["pairs"]) == 190 and r["truncated"] is True


def test_gemini_out_of_quota_models_do_not_use_up_the_tries(fresh_gemini, monkeypatch):
    """Seen live: the first four models all answered 429 at once and the fifth still had quota. An instant 429/404
    must not count as one of the `tries`, or the question fails while a model with quota is left."""
    import requests as rq
    names = [f"gemini-3.{i}-flash" for i in range(6)]
    monkeypatch.setattr(rq, "get", lambda url, **kw: _R(200, {"models": [
        {"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]} for n in names]}))
    calls = []
    monkeypatch.setattr(rq, "post", lambda url, **kw: calls.append(url) or (
        _R(429, {"error": {"message": "quota"}}) if len(calls) <= 4 else
        _R(200, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})))
    text, engine = fresh_gemini.generate("sys", "q", tries=4)
    assert text == "ok" and len(calls) == 5


def test_gemini_slow_failures_still_stop_after_tries(fresh_gemini, monkeypatch):
    import requests as rq
    monkeypatch.setattr(rq, "get", _gemini_list)
    calls = []
    monkeypatch.setattr(rq, "post", lambda url, **kw: calls.append(url) or _R(503, {"error": {"message": "busy"}}))
    with pytest.raises(RuntimeError):
        fresh_gemini.generate("sys", "q", tries=2)
    assert len(calls) == 2
