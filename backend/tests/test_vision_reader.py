"""Handwriting reader: Gemini vision reads the prescription photo (app/ai/vision_reader.py).

Gemini's REST API is replaced by a fake (model list + generateContent), so no network or quota is used. The
catalogue is the small fictional one from test_api (Alpha, Beta, Gamma, Delta, Epsi).
"""
import io
import json

import pytest

from app.ai import gemini, text_match, vision_reader
from test_api import client, no_network, register, reset_login_limits  # noqa: F401  (pytest fixtures)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


class R:
    def __init__(self, code, body=None):
        self.status_code, self._b = code, body or {}

    def json(self):
        return self._b


def reply(obj):
    return R(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(obj) if not isinstance(obj, str) else obj}]}}]})


READING = {"is_prescription": True, "doctor_name": "Dr. Rahman", "patient_name": None,
           "prescription_date": "2026-11-30", "diagnosis": "Fever",
           "medicines": [
               {"name": "Tab. Alpha 500mg", "form": "Tab.", "strength": None, "dose": "1 tab", "frequency": "1+0+1",
                "duration": "5 days", "instructions": "after meal", "raw_text": "Tab. Alpha 500mg 1+0+1 খাবার পরে 5 দিন",
                "uncertain": False},
               {"name": "Delte", "form": "Tab.", "strength": "500 mg", "dose": None, "frequency": "0+0+1",
                "duration": "7 days", "instructions": None, "raw_text": "Tab. Delte 500 mg 0+0+1", "uncertain": False},
               {"name": "Qwertyx", "form": "Cap.", "strength": "20 mg", "dose": None, "frequency": "1+0+0",
                "duration": None, "instructions": None, "raw_text": "Cap. Qwertyx 20 1+0+0", "uncertain": True}]}


@pytest.fixture
def fake_gemini(monkeypatch):
    """PRESCRIPTION_VISION=gemini with a key; OCRia-nano off (as on the live site); posts are recorded."""
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("PRESCRIPTION_VISION", "gemini")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    for name in ("_ok", "_listed", "_cool"):
        monkeypatch.setattr(gemini, name, {})
    sent = {"posts": [], "reply": reply(READING)}
    monkeypatch.setattr(gemini.requests, "get", lambda url, **kw: R(200, {"models": [
        {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}]}))

    def post(url, **kw):
        sent["posts"].append({"url": url, **kw})
        r = sent["reply"]
        return r(url, kw) if callable(r) else r
    monkeypatch.setattr(gemini.requests, "post", post)
    return sent


def upload(client, data=PNG, name="rx.png"):
    return client.post("/api/records", data={"title": "Rx", "cat": "Prescription", "file": (io.BytesIO(data), name)},
                       content_type="multipart/form-data").get_json()["extracted"]


def test_needs_both_the_key_and_the_switch(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("PRESCRIPTION_VISION", raising=False)
    assert not vision_reader.enabled()                  # the assistant's key alone sends no images
    monkeypatch.setenv("PRESCRIPTION_VISION", "gemini")
    assert vision_reader.enabled()
    monkeypatch.delenv("GEMINI_API_KEY")
    assert not vision_reader.enabled()


def test_photo_is_read_and_names_checked_against_the_catalogue(client, fake_gemini):
    register(client)
    ex = upload(client)
    assert ex["status"] == "ok" and ex["engine"] == "gemini-vision" and ex["model"] == "gemini:gemini-3.8-flash"
    assert ex["doctor"] == "Dr. Rahman" and ex["date"] == "2026-11-30" and ex["diagnosis"] == "Fever"
    alpha, delta, unknown = ex["medicines"]
    # written exactly as a catalogue brand: kept, strength split from the name, matched to the product
    assert alpha["name"] == "Alpha" and alpha["strength"] == "500 mg" and alpha["uncertain"] is False
    assert alpha["frequency"] == "1+0+1" and alpha["instructions"] == "after meal" and alpha["match"]["brand"] == "Alpha"
    assert "খাবার পরে" in alpha["raw"]
    # misread name: never replaced automatically; the closest brand is offered and the line marked for checking
    assert delta["name"] == "Delte" and delta["suggestion"] == "Delta" and delta["uncertain"] is True
    assert delta["match"] is None and delta["suggestion_match"]["brand"] == "Delta"
    rid = client.get("/api/records").get_json()[0]["id"]
    item = client.get(f"/api/records/{rid}/draft").get_json()["items"][1]
    assert item["name"] == "Delte" and item["product_id"] is None and item["uncertain"] is True
    assert item["suggestion"]["name"] == "Delta" and item["suggestion"]["product_id"] == delta["suggestion_match"]["id"]
    # not in the catalogue: kept as read, never dropped, marked uncertain
    assert unknown["name"] == "Qwertyx" and unknown["uncertain"] is True and unknown["match"] is None


def test_the_image_itself_is_sent_and_json_is_requested(client, fake_gemini):
    register(client)
    upload(client)
    body = fake_gemini["posts"][0]["json"]
    parts = body["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "image/png" and parts[0]["inline_data"]["data"]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["generationConfig"]["temperature"] == 0
    assert "Bangladesh" in body["systemInstruction"]["parts"][0]["text"]


def test_not_a_prescription(client, fake_gemini):
    fake_gemini["reply"] = reply({"is_prescription": False, "medicines": []})
    register(client)
    ex = upload(client)
    assert ex["status"] == "error" and "does not look like a prescription" in ex["message"] and ex["medicines"] == []


def test_gemini_failure_is_reported_not_hidden(client, fake_gemini):
    fake_gemini["reply"] = R(429, {"error": {"message": "quota"}})
    register(client)
    ex = upload(client)
    assert ex["status"] == "error" and ex["medicines"] == []
    assert "Gemini" in ex["message"] and "not installed" not in ex["message"]


def test_fenced_or_broken_json(client, fake_gemini):
    fake_gemini["reply"] = reply("```json\n" + json.dumps(READING) + "\n```")
    register(client)
    assert len(upload(client)["medicines"]) == 3
    fake_gemini["reply"] = reply("sorry, I can't")
    ex = upload(client)
    assert ex["status"] == "error" and "unreadable" in ex["message"]


def test_handwriting_falls_back_to_llamaparse_when_gemini_fails(client, fake_gemini, monkeypatch):
    from app.ai import llamaparse
    fake_gemini["reply"] = R(503)
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "llx-test")
    monkeypatch.setattr(llamaparse, "read_text", lambda data, ext: ("Tab. Beta 500 mg 1+0+1 5 days", None))
    register(client)
    ex = upload(client)
    assert ex["engine"] == "ocria-1" and [m["name"] for m in ex["medicines"]] == ["Beta"]


def test_ground_rules():
    brands = {b.lower(): b for b in ("Napa", "Napa Extra", "Seclo", "Maxpro", "Ace", "Alatrol")}
    got = {m["name"]: m for m in text_match.ground([
        {"name": "Tab. Napa 500mg", "uncertain": False}, {"name": "Sec1o 20", "uncertain": False},
        {"name": "Napa Extr", "uncertain": False}, {"name": "Napa Plus", "uncertain": False},
        {"name": "Maxpru", "strength": "20 mg", "uncertain": False}, {"name": "Ace", "uncertain": False}], brands)}
    assert got["Napa"]["strength"] == "500 mg" and got["Napa"]["uncertain"] is False and "suggestion" not in got["Napa"]
    assert got["Sec1o"]["suggestion"] == "Seclo" and got["Sec1o"]["uncertain"]          # 1 read for l
    assert got["Napa Extr"]["suggestion"] == "Napa Extra" and got["Napa Extr"]["uncertain"]
    assert got["Napa Plus"]["suggestion"] == "Napa" and got["Napa Plus"]["uncertain"]
    assert got["Maxpru"]["suggestion"] == "Maxpro" and got["Maxpru"]["uncertain"]
    assert got["Ace"]["uncertain"] is False and "suggestion" not in got["Ace"]            # short exact brand


def test_strength_picks_between_close_brands():
    brands = {"amdocal": "Amdocal", "amdopal": "Amdopal"}
    pick = text_match.ground([{"name": "Amdoxal", "strength": "10 mg", "uncertain": False}], brands,
                             has_strength=lambda b, s: b == "Amdopal" and s == "10 mg")
    assert pick[0]["name"] == "Amdoxal" and pick[0]["suggestion"] == "Amdopal"


def test_reader_status_for_the_upload_page(client, monkeypatch):
    register(client)
    assert client.get("/api/records/readers").get_json() == {"printed": False, "handwriting": None}
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "x")
    assert client.get("/api/records/readers").get_json()["handwriting"] == "ocria-1"
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("PRESCRIPTION_VISION", "gemini")
    assert client.get("/api/records/readers").get_json()["handwriting"] == "gemini"


def test_ocr_text_skips_the_doctor_and_clinic_lines():
    """Seen live with OCRia-1 on a handwritten eye prescription: the doctor's name ("Joshna" ~ Joshina) and the clinic
    ("Deep Eye Care Foundation" ~ Care) were taken as medicines, and "Pafadin DS" (Patadin DS) was missed."""
    brands = {b.lower(): b for b in ("Patadin", "Patadin DS", "Lacrigel", "Fixal", "Joshina", "Care")}
    text = ("Rx\nAllergic Conjunctivitis\nBE\nPafadin DS E/D\nদুই চোখে ২বার ১ফোঁটা ১মাস\nLacrigel E/D\n"
            "Tab Firal (20mg)\n0+0+1 - ১০দিন\nDr. Sharmin Jahan Joshna\nMBBS, DO (In Course)\n"
            "BMDC Reg. No-A-89995\nDeep Eye Care Foundation")
    got = {m["name"]: m for m in text_match.find_medicines(text, brands)}
    assert "Joshina" not in got and "Care" not in got
    assert got["Patadin DS"]["uncertain"] is True and got["Lacrigel"]["uncertain"] is False
    assert set(got) == {"Patadin DS", "Lacrigel", "Firal"}
    # typed by the patient: every line is kept as written, nothing is skipped
    assert [m["name"] for m in text_match.parse_manual("Care\nPatadin DS", brands)] == ["Care", "Patadin DS"]


@pytest.mark.parametrize("text,want", [
    ("Pafadin DS E/D  দুই চোখে ২বার  Lacrigel E/D  ৪বার  Dr. Sharmin Jahan Joshna MBBS", ["Patadin DS", "Lacrigel"]),
    ("Lacrigel E/D দুই চোখে ৪বার Deep Eye Care Foundation", ["Lacrigel"]),
    ("Tab Fixal 120 mg 0+0+1 Dr. Joshna", ["Fixal"]),
    ("Deep Eye Care Foundation", []),
])
def test_lines_run_together_by_the_reader(text, want):
    """A reader sometimes joins several lines of the paper into one; medicines are kept, names and places are not."""
    brands = {b.lower(): b for b in ("Patadin", "Patadin DS", "Lacrigel", "Fixal", "Joshina", "Care")}
    assert [m["name"] for m in text_match.find_medicines(text, brands)] == want


def test_real_ocria1_reading_of_a_handwritten_eye_prescription():
    """OCRia-1's actual text for a handwritten eye prescription (names of people anonymised). "Patadin DS" came out
    as "Panadim 20 mg" (too far to recognise safely); "Lactrigel 5%" is Lacrigel; the doctor and clinic are skipped."""
    brands = {b.lower(): b for b in ("Patadin DS", "Lacrigel", "Fixal", "Joshina", "Care", "Panadol")}
    text = ("Rx\n\nAllergie Conjunctivitis\n\nPanadim 20 mg\nসহুঁধে ২৫% ২টি/মাস - ৩২৫০\n\nLactrigel 5%\n"
            "সহুঁধে ৪৫% ২টি/মাস - ৩২৫০\n\nTab Firal (20mg)\n০+০+৩ - ৩০টি/মাস\n\n[signature]\n\nDr. A B Joshna\n"
            "MBBS, DO (In Course)\nBMDC Reg. No- A-00000\nDeep Eye Care Foundation\n\n[signature]\n\nDoctor's Signature")
    got = [m["name"] for m in text_match.find_medicines(text, brands)]
    assert got == ["Lacrigel", "Firal"]
