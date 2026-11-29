"""MediSafe's only prescription reader: LlamaIndex OCRia-nano-1 OCR on the server (run through LiteParse).

OCRia-nano-1 is a small (8.1M-parameter) OCR model that runs on the CPU through ONNX Runtime: no GPU, no API key
and nothing leaves the server. It reads JPG, PNG and PDF. Its world-script recogniser includes Bangla
characters. It is weak on handwriting and poor scans. It only gives text; medicines
are then found by catalogue matching (text_match.find_medicines).

Setup (once per machine):
    pip install liteparse
    lit models pull ocria-nano        # ~48 MB of models + ONNX Runtime; shows the model licence
Licence: LiteParse is Apache-2.0. The OCRia-nano-1 weights use LlamaIndex's own model licence (modified Open RAIL-M):
free for research and personal use, and for commercial use only by small organisations. Read the model licence
before any commercial deployment.

Turn it off with OCRIA_ENABLED=0. LITEPARSE_MODEL_DIR moves the model folder (for example to /tmp on a serverless host).
"""
import atexit
import os
import threading

ENGINE = "ocria-nano-1"
TIMEOUT = float(os.environ.get("OCRIA_TIMEOUT", "40"))   # seconds per document, well inside the serverless limit
MAX_PAGES = 3                                             # a prescription is one or two pages

_lock = threading.Lock()
_state = {"parser": None, "checked": None}


def available():
    """True when liteparse is installed and the OCRia-nano models are pulled. Cached after the first check."""
    if os.environ.get("OCRIA_ENABLED", "1").strip().lower() in ("0", "false", "no", "off"):
        return False
    if _state["checked"] is None:
        try:
            from liteparse import models
            _state["checked"] = any(m.name == "ocria-nano" and m.complete for m in models.list())
        except Exception:
            _state["checked"] = False
    return _state["checked"]


def close():
    """Stop the LiteParse worker process (called at exit; safe to call more than once)."""
    parser, _state["parser"] = _state["parser"], None
    if parser is not None:
        try:
            parser.close()
        except Exception:
            pass


def _parser():
    if _state["parser"] is None:
        from liteparse import LiteParse
        # one worker process: LiteParse only enforces parse_timeout with a pool, and it keeps the model warm
        _state["parser"] = LiteParse(ocr_backend="ocria-nano", output_format="text", quiet=True,
                                     max_pages=MAX_PAGES, pool_size=1, parse_timeout=TIMEOUT)
        atexit.register(close)   # stop the worker before Python shuts down (else it can crash at exit)
    return _state["parser"]


def read_text(data: bytes):
    """File bytes (JPG/PNG/PDF) -> (text, error message or None). Never raises."""
    if not available():
        return "", "OCRia-nano-1 is not installed on the server."
    try:
        with _lock:              # PDFium is not thread-safe; LiteParse serializes parses anyway
            res = _parser().parse(data)
        return (res.text or "").strip(), None
    except Exception as e:       # timeout, damaged file, missing runtime: report and let the next reader try
        return "", f"OCRia-nano-1 could not read this file ({type(e).__name__})."
