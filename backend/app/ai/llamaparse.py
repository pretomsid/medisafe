"""Handwriting reader: LlamaIndex OCRia-1 through LlamaParse (LlamaCloud REST API v2, plain `requests`).

Used only when OCRia-nano-1 on the server found no medicines (usually handwriting or a poor photo). The file then
goes to LlamaIndex's cloud to be read, so it only runs when LLAMA_CLOUD_API_KEY is set.

    LLAMA_CLOUD_API_KEY   key from cloud.llamaindex.ai (API Key > Generate New Key). Free plan: 10,000 credits a
                          month, no card; the "agentic" tier costs 10 credits a page (about 1,000 pages a month).
    LLAMA_CLOUD_BASE_URL  https://api.cloud.llamaindex.ai (default) or https://api.cloud.eu.llamaindex.ai
    LLAMAPARSE_TIER       agentic (default; recommended for photos and scans) or cost_effective (3 credits a page).
                          Both run OCRia-1 with version "latest". No custom prompt is sent, because that would switch
                          LlamaParse to a general-purpose model.
    LLAMAPARSE_TIMEOUT    seconds to wait for the result (default 60)

LlamaIndex deletes uploaded source files after 48 hours and does not train on customer data by default
(see their data-retention page). HIPAA terms are Enterprise-only, so don't use it with real patient data on the free
plan. Results are always marked uncertain: handwriting is easy to misread, and the patient must check every line.
"""
import json
import os
import re
import time

import requests

ENGINE = "ocria-1"
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED"}
_now, _sleep = time.monotonic, time.sleep     # replaced in tests
MEDIA = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "pdf": "application/pdf"}


def configured():
    return bool(os.environ.get("LLAMA_CLOUD_API_KEY"))


def _base():
    return os.environ.get("LLAMA_CLOUD_BASE_URL", "https://api.cloud.llamaindex.ai").rstrip("/")


def _config(ext):
    cfg = {"tier": os.environ.get("LLAMAPARSE_TIER", "agentic"), "version": "latest"}
    if ext in ("jpg", "jpeg", "png"):          # phone photos: straighten and clean the page first
        cfg["input_options"] = {"image": {"camera_photo_correction": True}}
    return cfg


def _texts(node, key):
    """Every string stored under `key` anywhere in the result, in order (pages may be nested)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, str):
                yield v
            else:
                yield from _texts(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _texts(v, key)


TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}")


def to_plain(markdown):
    """Markdown from the parser -> plain lines for text_match: table rows become one line each, marks removed."""
    out = []
    for line in (markdown or "").splitlines():
        if TABLE_RULE.match(line):
            continue
        line = line.replace("|", "  ")
        line = re.sub(r"^\s*(?:#{1,6}\s+|[-*]\s+(?=\S))", "", line)    # headings, bullet marks
        line = re.sub(r"(\*\*|__|`)", "", line)
        out.append(re.sub(r"[ \t]+", " ", line).strip())
    return "\n".join(out).strip()


def read_text(data: bytes, ext: str):
    """File bytes -> (plain text, error message or None). Never raises."""
    key = os.environ.get("LLAMA_CLOUD_API_KEY")
    if not key:
        return "", "The handwriting reader (OCRia-1) is not configured."
    ext = (ext or "").lower()
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    deadline = _now() + float(os.environ.get("LLAMAPARSE_TIMEOUT", "60"))
    try:
        r = requests.post(f"{_base()}/api/v2/parse/upload", headers=headers, timeout=30,
                          files={"file": (f"prescription.{ext or 'jpg'}", data, MEDIA.get(ext, "image/jpeg"))},
                          data={"configuration": json.dumps(_config(ext))})
        if r.status_code not in (200, 201, 202):
            return "", _http_error(r)
        job_id = r.json().get("id")
        if not job_id:
            return "", "The handwriting reader returned no job."
        wait = 1.0
        while True:
            _sleep(wait)
            wait = min(wait * 1.5, 4.0)
            g = requests.get(f"{_base()}/api/v2/parse/{job_id}", headers=headers, timeout=20,
                             params=[("expand", "markdown"), ("expand", "text")])
            if g.status_code != 200:
                return "", _http_error(g)
            body = g.json()
            status = str((body.get("job") or {}).get("status") or body.get("status") or "").upper()
            if status in TERMINAL:
                break
            if _now() > deadline:
                return "", "The handwriting reader took too long. Type the medicines, or try again later."
        if status != "COMPLETED":
            return "", f"The handwriting reader could not read this file ({status.lower()})."
        md = "\n\n".join(t for t in _texts(body.get("markdown", body), "markdown") if t.strip())
        text = to_plain(md) or "\n".join(t for t in _texts(body.get("text", {}), "text") if t.strip()).strip()
        return text, None if text else "The handwriting reader found no text in this file."
    except Exception as e:      # network, bad JSON: report and let the patient type
        return "", f"The handwriting reader is unavailable right now ({type(e).__name__})."


def _http_error(r):
    if r.status_code in (401, 403):
        return "The handwriting reader's key was refused (check LLAMA_CLOUD_API_KEY)."
    if r.status_code == 402:
        return "The handwriting reader has no credits left this month."
    if r.status_code == 429:
        return "The handwriting reader is busy (rate limit). Try again in a minute."
    return f"The handwriting reader failed (HTTP {r.status_code})."
