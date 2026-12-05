"""Server-side prescription OCR with LlamaIndex OCRia-nano-1 (app/ai/ocria.py).

Part 1 replaces the model with fakes and always runs. Part 2 runs the real model on a generated prescription
image and PDF. It is skipped when liteparse or the ocria-nano models are not installed
(`pip install liteparse` then `lit models pull ocria-nano`).
"""
import io
import re

import pytest

from app.ai import ocria, text_match
from test_api import client, no_network, register, reset_login_limits  # noqa: F401  (pytest fixtures)

RX_LINES = ["Dr. Rahman, MBBS", "Rx", "1. Tab. Alpha 500 mg   1+0+1   5 days   after meal",
            "2. Tab. Delta 500 mg   0+0+1   7 days"]
RX_TEXT = "\n".join(RX_LINES)
PDF = b"%PDF-1.4\nfake"


@pytest.fixture
def ocr_on(monkeypatch):
    """OCRia switched on (the other tests turn it off)."""
    monkeypatch.setenv("OCRIA_ENABLED", "1")


def _upload(c, data=PDF, name="rx.pdf"):
    return c.post("/api/records", data={"title": "Rx", "cat": "Prescription", "date": "2024-05-01",
                                        "file": (io.BytesIO(data), name)}, content_type="multipart/form-data")


# ---------- part 1: wiring (model replaced by fakes) ----------

def test_disabled_by_env(monkeypatch):
    monkeypatch.setenv("OCRIA_ENABLED", "0")
    assert ocria.available() is False
    text, err = ocria.read_text(b"x")
    assert text == "" and "not installed" in err


def test_upload_is_read_by_ocria(client, ocr_on, monkeypatch):
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "read_text", lambda data: (RX_TEXT, None))
    register(client)
    r = _upload(client)
    assert r.status_code == 201
    ex = r.get_json()["extracted"]
    assert ex["status"] == "ok" and ex["engine"] == "ocria-nano-1" and ex["imported"] is False
    meds = {m["name"]: m for m in ex["medicines"]}
    assert list(meds) == ["Alpha", "Delta"]
    assert meds["Alpha"]["strength"] == "500 mg" and meds["Alpha"]["frequency"] == "1+0+1"
    assert meds["Alpha"]["duration"] == "5 days"
    assert meds["Alpha"]["match"]["generic"] == "Paracetamol" and meds["Delta"]["match"]["generic"] == "Probenecid"


def test_no_medicines_found_asks_the_patient_to_type(client, ocr_on, monkeypatch):
    """Nothing recognised: status 'error' with the reason, so the review screen offers typing."""
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "read_text", lambda data: ("random words only here", None))
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["status"] == "error" and ex["engine"] == "ocria-nano-1"
    assert "No medicine lines were recognised" in ex["message"] and ex["medicines"] == []


def test_ocr_failure_never_breaks_the_upload(client, ocr_on, monkeypatch):
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "read_text", lambda data: ("", "OCRia-nano-1 could not read this file (ParseError)."))
    register(client)
    r = _upload(client)
    assert r.status_code == 201
    ex = r.get_json()["extracted"]
    assert ex["status"] == "error" and "could not read" in ex["message"]
    assert client.get(f"/api/records/{r.get_json()['id']}/file").data == PDF     # the file is still saved


def test_not_installed_is_reported_and_nothing_else_runs(client, ocr_on, monkeypatch):
    """OCRia is the only reader: when it is missing, no other service is called and the upload still works."""
    import requests as rq
    monkeypatch.setattr(ocria, "available", lambda: False)
    monkeypatch.setattr(ocria, "read_text", lambda data: pytest.fail("must not run when not installed"))
    monkeypatch.setattr(rq, "post", lambda *a, **kw: pytest.fail("no network call expected"))
    monkeypatch.setenv("GEMINI_API_KEY", "k")             # the assistant's key never reads prescriptions
    register(client)
    r = _upload(client)
    assert r.status_code == 201
    ex = r.get_json()["extracted"]
    assert ex["status"] == "unavailable" and ex["engine"] == "ocria-nano-1" and "not installed" in ex["message"]


def test_rereading_a_stored_prescription_uses_ocria(client, ocr_on, monkeypatch):
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "read_text", lambda data: ("", "x"))
    register(client)
    rid = _upload(client).get_json()["id"]
    monkeypatch.setattr(ocria, "read_text", lambda data: (RX_TEXT, None))
    ex = client.post(f"/api/records/{rid}/extract").get_json()["extracted"]
    assert ex["status"] == "ok" and ex["engine"] == "ocria-nano-1"


def test_parser_exception_is_reported_not_raised(ocr_on, monkeypatch):
    class Boom:
        def parse(self, data):
            raise RuntimeError("damaged file")
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "_parser", lambda: Boom())
    text, err = ocria.read_text(b"\x89PNG broken")
    assert text == "" and "RuntimeError" in err


BRANDS = {"alpha": "Alpha", "delta": "Delta"}


@pytest.mark.parametrize("line,freq,uncertain", [
    ("Tab. Alpha 500 mg 0+0+1 7 days", "0+0+1", False),     # as printed: unchanged, not uncertain
    ("Tab. Alpha 500 mg O+0+1 7 days", "0+0+1", True),      # OCR read 0 as O: corrected, patient must check
    ("Tab. Alpha 500 mg 1+O+o 7 days", "1+0+0", True),
    ("Tab. Alpha 500 mg 1-O-1 7 days", "1-0-1", True),
    ("Tab. Alpha 500 mg O+O+O 7 days", None, False),        # no real digit: not a schedule, nothing invented
    ("Tab. Alpha 500 mg 1+O-1 7 days", None, False),        # mixed separators: not the notation
    ("Tab. Alpha 500 mg COO+0+1", None, False),             # part of a word: left alone
])
def test_ocr_zero_read_as_letter_o(line, freq, uncertain):
    m = text_match.find_medicines(line, BRANDS)[0]
    assert (m["frequency"], m["uncertain"], m["raw"]) == (freq, uncertain, line)


def test_schedule_search_stays_fast_on_hostile_input():
    """CodeQL py/polynomial-redos: a long run of 0s and spaces must not make the O->0 schedule search slow."""
    import time
    for line in ("Alpha " + "0 " * 20000 + "x", "Tab. Alpha " + "0" * 30000 + " x", "Tab. Zolfin " + "0" * 30000):
        t = time.perf_counter()
        text_match.find_medicines(line, BRANDS)
        text_match.parse_manual(line, BRANDS)
        assert time.perf_counter() - t < 1.0, line[:20]
    m = text_match.find_medicines("Tab. Alpha 1500mg 1+0+1", BRANDS)[0]       # strengths still read as before
    assert m["strength"] == "1500 mg" and text_match.find_medicines("Alpha 2.5 ml", BRANDS)[0]["strength"] == "2.5 ml"
    assert text_match.STRENGTH.search("Tab. Napa500mg 1+0+1").groups() == ("500", "mg")        # glued to the name
    assert text_match.STRENGTH.search("(20mg)").groups() == ("20", "mg")


def test_typed_text_is_never_corrected():
    """The O->0 correction is for OCR output only; a typed list keeps what the patient wrote."""
    m = text_match.parse_manual("Alpha 500 mg O+0+1", BRANDS)[0]
    assert m["name"] == "Alpha" and m["frequency"] is None and m["uncertain"] is False


# A two-column printed prescription as OCRia-nano reads it: findings on the left, medicines on the right, each
# schedule (in Bangla digits) on the line under its medicine.
TWO_COLUMN = "\n".join([
    "Chief Complaint              Rx,",
    "•Hair fall                   1. Tab. Alpha 500 mg",
    "                                    ১+০+১টি----                   ---- খাওয়ার পরে।",
    "M/H: Regular                 2. Tab. Delta 20 mg",
    "Acne                                ০+০+১টি -------         ২ মাস",
    "Advices                      1. সময়মত ঔষধ সেবন করুন",
    "Follow-up after 7 days",
])


def test_two_column_page_keeps_columns_apart_and_joins_schedules():
    brands = {**BRANDS, "recular": "Recular"}             # a brand one letter from a left-column word
    meds = {m["name"]: m for m in text_match.find_medicines(TWO_COLUMN, brands)}
    assert set(meds) == {"Alpha", "Delta"}                 # "M/H: Regular" is not read as "Recular"
    assert meds["Alpha"]["frequency"] == "1+0+1" and meds["Alpha"]["strength"] == "500 mg"
    assert meds["Delta"]["frequency"] == "0+0+1" and meds["Delta"]["duration"] == "2 months"
    assert meds["Delta"]["duration"] != "7 days"           # follow-up advice is not a medicine's duration
    assert text_match.medicine_line_count(TWO_COLUMN) == 2


def test_dosing_line_under_a_handwritten_medicine_is_joined():
    meds = text_match.find_medicines("Tab. Alpha (500mg)\n1 tab 1+0+1 - 20 days\nTab. Delta (20mg)\n0+0+1 - 10 days", BRANDS)
    assert [(m["name"], m["frequency"], m["duration"]) for m in meds] == [
        ("Alpha", "1+0+1", "20 days"), ("Delta", "0+0+1", "10 days")]


@pytest.mark.parametrize("written", ["½+0+½", "1/2 +0+1/2", "১/২ + ০ + ১/২টি", "0.5+0+0.5", "1 / 2+0+1 / 2"])
def test_half_tablet_schedule_is_read_as_half(written):
    m = text_match.find_medicines(f"3. Tab. Alpha XR 500 mg\n{written} ---- খাওয়ার পরে", BRANDS)[0]
    assert m["frequency"].replace(" ", "") == "0.5+0+0.5" and m["uncertain"] is False
    from app.rx_parse import parse_pattern
    assert parse_pattern(m["frequency"]) == {"morning": 0.5, "noon": 0.0, "evening": 0.0, "night": 0.5}


def test_typed_half_tablet_schedule():
    assert text_match.parse_manual("Alpha 500 mg ½+0+½", BRANDS)[0]["frequency"] == "0.5+0+0.5"


def test_implausible_schedule_is_marked_uncertain():
    m = text_match.find_medicines("Tab. Alpha 5 mg\n0 + 0+ 5", BRANDS)[0]
    assert m["frequency"] == "0 + 0+ 5" and m["uncertain"] is True


# ---------- part 2: the real OCRia-nano-1 model ----------

def _model_installed():
    try:
        from liteparse import models
        return any(m.name == "ocria-nano" and m.complete for m in models.list())
    except Exception:
        return False


real = pytest.mark.skipif(not _model_installed(), reason="liteparse / ocria-nano models not installed")


def _png():
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1240, 640), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 34)
    except OSError:
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 34)
        except OSError:
            font = ImageFont.load_default(size=34)
    for i, line in enumerate(RX_LINES):
        d.text((60, 60 + i * 120), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _scanned_pdf():
    """A PDF holding only an image of the prescription (no text layer), like a phone scan."""
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(620, 320))
    c.drawImage(ImageReader(io.BytesIO(_png())), 0, 0, width=620, height=320)
    c.save()
    return buf.getvalue()


@pytest.fixture
def real_ocr(monkeypatch):
    monkeypatch.setattr(ocria, "_state", {"parser": None, "checked": None})   # fresh check against the real install


@real
def test_real_model_reads_printed_text(ocr_on, real_ocr):
    assert ocria.available() is True
    text, err = ocria.read_text(_png())
    assert err is None
    for word in ("Dr. Rahman", "Alpha", "Delta", "500 mg", "1+0+1", "5 days", "7 days"):
        assert word in text, (word, text)
    assert re.search(r"[0O]\+0\+1", text), text      # the model may read this 0 as the letter O (see below)


@real
@pytest.mark.parametrize("make,name", [(_png, "rx.png"), (_scanned_pdf, "rx.pdf")])
def test_real_model_end_to_end_upload(client, ocr_on, real_ocr, make, name):
    register(client)
    r = _upload(client, make(), name)
    assert r.status_code == 201
    ex = r.get_json()["extracted"]
    assert ex["status"] == "ok" and ex["engine"] == "ocria-nano-1", ex
    meds = {m["name"]: m for m in ex["medicines"]}
    assert set(meds) == {"Alpha", "Delta"}
    assert meds["Alpha"]["frequency"] == "1+0+1" and meds["Alpha"]["match"]["generic"] == "Paracetamol"
    assert meds["Delta"]["frequency"] == "0+0+1" and meds["Delta"]["match"]["generic"] == "Probenecid"
    assert meds["Alpha"]["uncertain"] is False      # read exactly as printed
    # Delta is uncertain only if the model read "O+0+1" and the schedule was corrected; the raw line shows which
    assert meds["Delta"]["uncertain"] is ("O+0+1" in meds["Delta"]["raw"])
