"""Handwriting reader: LlamaIndex OCRia-1 through LlamaParse (app/ai/llamaparse.py).

The LlamaCloud API is replaced by a fake that follows the documented REST v2 flow (upload -> poll the job -> read
the markdown), so these tests never use the network or credits.
"""
import io
import json

import pytest

from app.ai import llamaparse, ocria
from test_api import client, no_network, register, reset_login_limits  # noqa: F401  (pytest fixtures)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
HANDWRITTEN_MD = """# Dr. Rahman

| Medicine | Dose | Duration |
|---|---|---|
| **Tab. Alpha 500 mg** | 1+0+1 | 5 days |
| Tab. Delta 500 mg | 0+0+1 | 7 days |
"""


class R:
    def __init__(self, code, body=None):
        self.status_code, self._b = code, body or {}

    def json(self):
        return self._b


class FakeCloud:
    """LlamaParse REST v2: POST /api/v2/parse/upload -> {id}; GET /api/v2/parse/<id> -> {job: {status}, markdown}."""

    def __init__(self, polls=1, final="COMPLETED", markdown=HANDWRITTEN_MD, upload_code=200, get_code=200):
        self.polls, self.final, self.markdown = polls, final, markdown
        self.upload_code, self.get_code = upload_code, get_code
        self.uploads, self.gets = [], []

    def post(self, url, **kw):
        self.uploads.append({"url": url, **kw})
        return R(self.upload_code, {"id": "job-1", "status": "PENDING"} if self.upload_code == 200 else {})

    def get(self, url, **kw):
        self.gets.append({"url": url, **kw})
        if self.get_code != 200:
            return R(self.get_code)
        if len(self.gets) <= self.polls:
            return R(200, {"job": {"id": "job-1", "status": "RUNNING"}})
        body = {"job": {"id": "job-1", "status": self.final}}
        if self.final == "COMPLETED":
            body["markdown"] = {"pages": [{"page_number": 1, "markdown": self.markdown}]}
        return R(200, body)


@pytest.fixture
def cloud(monkeypatch):
    """Key set, OCRia-nano finds nothing (as with handwriting), no real waiting."""
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "llx-test")
    monkeypatch.delenv("LLAMAPARSE_TIER", raising=False)
    monkeypatch.delenv("LLAMA_CLOUD_BASE_URL", raising=False)
    monkeypatch.setattr(ocria, "available", lambda: True)
    monkeypatch.setattr(ocria, "read_text", lambda data: ("Dr Rahman scribble", None))
    monkeypatch.setattr(llamaparse, "_sleep", lambda s: None)
    fake = FakeCloud()
    monkeypatch.setattr(llamaparse.requests, "post", fake.post)
    monkeypatch.setattr(llamaparse.requests, "get", fake.get)
    return fake


def _upload(c, data=PNG, name="rx.png"):
    return c.post("/api/records", data={"title": "Rx", "cat": "Prescription", "date": "2024-05-01",
                                        "file": (io.BytesIO(data), name)}, content_type="multipart/form-data")


# ---------- through the upload API ----------

def test_handwriting_falls_back_to_ocria_1_and_marks_every_line_uncertain(client, cloud):
    register(client)
    r = _upload(client)
    assert r.status_code == 201
    ex = r.get_json()["extracted"]
    assert ex["status"] == "ok" and ex["engine"] == "ocria-1"
    meds = {m["name"]: m for m in ex["medicines"]}
    assert list(meds) == ["Alpha", "Delta"]
    assert meds["Alpha"]["frequency"] == "1+0+1" and meds["Alpha"]["duration"] == "5 days"
    assert meds["Delta"]["frequency"] == "0+0+1" and meds["Delta"]["match"]["generic"] == "Probenecid"
    assert all(m["uncertain"] for m in meds.values())        # handwriting: the patient checks every line


def test_request_follows_the_documented_api(client, cloud):
    register(client)
    _upload(client)
    up = cloud.uploads[0]
    assert up["url"] == "https://api.cloud.llamaindex.ai/api/v2/parse/upload"
    assert up["headers"]["Authorization"] == "Bearer llx-test"
    name, data, mime = up["files"]["file"]
    assert data == PNG and mime == "image/png"
    cfg = json.loads(up["data"]["configuration"])
    assert cfg["tier"] == "agentic" and cfg["version"] == "latest"           # runs OCRia-1
    assert cfg["input_options"]["image"]["camera_photo_correction"] is True
    assert "agentic_options" not in cfg                                    # a custom prompt would switch models
    assert cloud.gets[0]["url"] == "https://api.cloud.llamaindex.ai/api/v2/parse/job-1"
    assert ("expand", "markdown") in cloud.gets[0]["params"]
    assert len(cloud.gets) == 2                                            # polled until COMPLETED


def test_printed_prescription_never_reaches_the_cloud(client, cloud, monkeypatch):
    monkeypatch.setattr(ocria, "read_text", lambda data: ("Tab. Alpha 500 mg 1+0+1 5 days", None))
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["engine"] == "ocria-nano-1" and ex["medicines"][0]["uncertain"] is False
    assert cloud.uploads == []                                             # nano found it: nothing sent out


def test_without_key_nothing_is_sent_and_the_reason_is_shown(client, cloud, monkeypatch):
    monkeypatch.delenv("LLAMA_CLOUD_API_KEY")
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["status"] == "error" and ex["engine"] == "ocria-nano-1"
    assert "handwriting reader (OCRia-1), which is not turned on" in ex["message"]
    assert cloud.uploads == []


def test_pdf_is_sent_as_pdf_without_photo_correction(client, cloud):
    register(client)
    _upload(client, b"%PDF-1.4\nscan", "rx.pdf")
    name, data, mime = cloud.uploads[0]["files"]["file"]
    assert mime == "application/pdf" and name.endswith(".pdf")
    assert "input_options" not in json.loads(cloud.uploads[0]["data"]["configuration"])


def test_rereading_a_stored_prescription_uses_the_same_readers(client, cloud, monkeypatch):
    monkeypatch.delenv("LLAMA_CLOUD_API_KEY")
    register(client)
    rid = _upload(client).get_json()["id"]
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "llx-test")
    ex = client.post(f"/api/records/{rid}/extract").get_json()["extracted"]
    assert ex["status"] == "ok" and ex["engine"] == "ocria-1"


def test_region_and_tier_can_be_changed(client, cloud, monkeypatch):
    monkeypatch.setenv("LLAMA_CLOUD_BASE_URL", "https://api.cloud.eu.llamaindex.ai/")
    monkeypatch.setenv("LLAMAPARSE_TIER", "cost_effective")
    register(client)
    _upload(client)
    assert cloud.uploads[0]["url"] == "https://api.cloud.eu.llamaindex.ai/api/v2/parse/upload"
    assert json.loads(cloud.uploads[0]["data"]["configuration"])["tier"] == "cost_effective"


# ---------- partial nano readings (handwriting that nano half-reads) ----------
# What OCRia-nano-1 really produced for a handwriting-style prescription (live run, 2026-11-29):
NANO_PARTIAL = "Dr. Rahim Uddin\n\n1) Alpha 500 mg 1+0H1 X 7 days\n 2) De1ta 500 mg 140+0 X 14 days"


def test_partial_nano_reading_goes_to_ocria_1(client, cloud, monkeypatch):
    monkeypatch.setattr(ocria, "read_text", lambda data: (NANO_PARTIAL, None))
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert len(cloud.uploads) == 1                       # nano found Alpha only, with no readable schedule
    assert ex["engine"] == "ocria-1" and [m["name"] for m in ex["medicines"]] == ["Alpha", "Delta"]
    assert all(m["uncertain"] for m in ex["medicines"])


def test_partial_nano_reading_is_kept_when_ocria_1_finds_less(client, cloud, monkeypatch):
    monkeypatch.setattr(ocria, "read_text", lambda data: (NANO_PARTIAL, None))
    cloud.markdown = "Patient advised rest."
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["engine"] == "ocria-nano-1" and [m["name"] for m in ex["medicines"]] == ["Alpha"]
    assert ex["medicines"][0]["uncertain"] is True       # partial reading: the patient must check it


def test_partial_nano_reading_without_key_is_still_shown(client, cloud, monkeypatch):
    monkeypatch.setattr(ocria, "read_text", lambda data: (NANO_PARTIAL, None))
    monkeypatch.delenv("LLAMA_CLOUD_API_KEY")
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["status"] == "ok" and ex["engine"] == "ocria-nano-1" and ex["medicines"][0]["name"] == "Alpha"
    assert cloud.uploads == []


@pytest.mark.parametrize("text,complete", [
    ("Rx\n1. Tab. Alpha 500 mg 1+0+1 5 days\n2. Tab. Delta 500 mg 0+0+1 7 days", True),
    ("Rx\n1. Tab. Alpha 500 mg 1+0+1 5 days\n2. Tab. Zolfin 500 mg 0+0+1 7 days", True),  # unknown name: line candidate
    ("Rx\n1. Tab. Alpha 500 mg 1+0+1 5 days\n2. Tab. De1ta 500 mg 0+0+1 7 days", False),  # name garbled ("De1ta")
    ("1) Alpha 500 mg 1+0H1 X 7 days", False),                                       # schedule garbled
    ("1) Alpha 500 mg 1+0+1\n2) zzq 4", False),                                      # line 2 gave nothing
    ("Dr. Rahman MBBS\nAlpha 500 mg 1+0+1 5 days\nPhone 01711-000000", True),        # header lines don't count
    ("random words", False),
])
def test_reading_is_complete(text, complete):
    from app.ai import text_match
    meds = text_match.find_medicines(text, {"alpha": "Alpha", "delta": "Delta"})
    assert text_match.reading_is_complete(text, meds) is complete, (meds, text_match.medicine_line_count(text))


# ---------- failures: always a clear message, never a crash ----------

@pytest.mark.parametrize("where,code,words", [
    ("upload", 401, "key was refused"), ("upload", 402, "no credits left"), ("upload", 429, "busy"),
    ("upload", 500, "HTTP 500"), ("get", 403, "key was refused"),
])
def test_http_errors(client, cloud, where, code, words):
    setattr(cloud, f"{where}_code", code)
    register(client)
    r = _upload(client)
    assert r.status_code == 201                                            # the file is still saved
    ex = r.get_json()["extracted"]
    assert ex["status"] == "error" and ex["engine"] == "ocria-1" and words in ex["message"]


@pytest.mark.parametrize("final", ["FAILED", "CANCELLED"])
def test_failed_job(client, cloud, final):
    cloud.final = final
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["status"] == "error" and final.lower() in ex["message"]


def test_slow_job_times_out(client, cloud, monkeypatch):
    cloud.polls = 10 ** 6                                                  # never finishes
    clock = iter(range(0, 10 ** 6, 7))
    monkeypatch.setattr(llamaparse, "_now", lambda: next(clock))
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["status"] == "error" and "took too long" in ex["message"]


def test_network_error(client, cloud, monkeypatch):
    def boom(*a, **kw):
        raise llamaparse.requests.ConnectionError("offline")
    monkeypatch.setattr(llamaparse.requests, "post", boom)
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["status"] == "error" and "ConnectionError" in ex["message"]


def test_no_medicines_in_the_result(client, cloud):
    cloud.markdown = "Patient advised rest and fluids."
    register(client)
    ex = _upload(client).get_json()["extracted"]
    assert ex["status"] == "error" and "No medicine lines were recognised" in ex["message"]


# ---------- markdown -> plain lines ----------

def test_markdown_tables_and_marks_become_plain_lines():
    plain = llamaparse.to_plain(HANDWRITTEN_MD)
    assert plain.splitlines() == ["Dr. Rahman", "", "Medicine Dose Duration",
                                  "Tab. Alpha 500 mg 1+0+1 5 days", "Tab. Delta 500 mg 0+0+1 7 days"]


def test_plain_text_result_is_used_when_there_is_no_markdown(monkeypatch):
    monkeypatch.setenv("LLAMA_CLOUD_API_KEY", "k")
    monkeypatch.setattr(llamaparse, "_sleep", lambda s: None)
    monkeypatch.setattr(llamaparse.requests, "post", lambda url, **kw: R(200, {"id": "j"}))
    monkeypatch.setattr(llamaparse.requests, "get", lambda url, **kw: R(200, {
        "job": {"status": "COMPLETED"}, "text": {"pages": [{"text": "Tab. Alpha 500 mg 1+0+1"}]}}))
    assert llamaparse.read_text(PNG, "png") == ("Tab. Alpha 500 mg 1+0+1", None)
