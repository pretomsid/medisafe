"""Handwriting reader: Google Gemini vision reads the prescription photo or PDF directly.

A text-only OCR (OCRia) reads handwriting letter by letter and the medicine names come out garbled. A vision model
reads the whole page the way a pharmacist does (layout, "Tab./Cap.", "1+0+1", Bangla instructions), so it is used
when OCRia-nano-1 could not read every medicine line.

Turned on only when BOTH are set on the server (the key alone is for the assistant and sends no images):
    GEMINI_API_KEY        free key from aistudio.google.com/apikey
    PRESCRIPTION_VISION   gemini
Privacy: on Gemini's free tier Google may use submitted content to improve its products. The upload page tells the
patient that a photo may be sent to Google Gemini when this reader is on.

Never trusted blindly: every medicine name is checked against the catalogue (text_match.ground), a name that isn't
in the catalogue or was corrected is marked uncertain, and the patient reviews every line before anything is saved.
"""
import base64
import json
import os
import re

from . import gemini

ENGINE = "gemini-vision"
MEDIA = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "pdf": "application/pdf"}
MAX_BYTES = 15 * 1024 * 1024        # inline request limit is 20 MB after base64

SYSTEM = """You read photos and PDFs of medical prescriptions from Bangladesh: printed or handwritten, in English,
Bangla or both. You copy what is written. You never guess, complete or invent a medicine, strength, dose, schedule,
duration or date.

How these prescriptions are written:
- Medicines are usually listed after "Rx" or "℞", one per line, often numbered and starting with a form:
  Tab. / Cap. / Syp. / Susp. / Inj. / Drop / Oint. / Cream / Inh. / Sach. / Supp.
- Brand names are Bangladeshi brands (e.g. Napa, Napa Extra, Seclo, Sergel, Maxpro, Fexo, Losectil, Ace, Monas,
  Alatrol, Bizoran). Copy the brand exactly as written; do not replace it with a generic name.
- The schedule is written as morning+noon+night, e.g. "1+0+1", "1-0-1", "0+0+1", "½+0+½", or in Bangla digits
  "১+০+১". Write it with ASCII digits and "+", e.g. "1+0+1" (½ as 0.5). Also "BD", "TDS", "OD", "HS", "SOS".
- Meal timing is often Bangla: "খাবার পরে" = "after meal", "খাবার আগে" = "before meal", "ভরা পেটে" = "after meal",
  "খালি পেটে" = "empty stomach", "রাতে" = "at night", "সকালে" = "in the morning".
- Duration: "7 days", "৭ দিন" = "7 days", "1 month", "চলবে" = "continue".
- Eye and ear drops: "E/D" = eye drop, "Ear/D" = ear drop, "E/O" = eye ointment, "BE" = both eyes, "RE"/"LE" = right/
  left eye. Bangla: "ফোঁটা" = drop(s), "দুই চোখে" = both eyes, "২বার" = 2 times daily, "৪বার" = 4 times daily,
  "ঘন্টা পর পর" = every ... hours. For drops write e.g. frequency "2 times daily", dose "1 drop", instructions "both eyes".
- A diagnosis is often written above the medicines (e.g. "Allergic conjunctivitis (BE)"); put it in "diagnosis".
- Lines under "Adv", "Advice", "উপদেশ" and test lists ("CBC", "X-ray") are not medicines.

Rules:
- One entry per medicine line. Keep the order of the paper.
- "strength" only if written next to the medicine (e.g. "500 mg", "20mg", "120 mg/5 ml"); otherwise null.
- "dose" is the amount per intake if written (e.g. "1 tab", "2 tsf", "5 ml"); otherwise null.
- "raw_text" is the whole line copied as written (Bangla kept as Bangla).
- Set "uncertain" to true when any letter of the name, or the strength or schedule, is hard to read. When in doubt,
  true. Never drop an unclear line: give your best reading of it and mark it uncertain.
- If the document is not a prescription (a lab report, a bill), set is_prescription to false and medicines to [].
- Dates as YYYY-MM-DD, or null."""

PROMPT = """Read this prescription. Return ONLY a JSON object:
{"is_prescription": bool, "doctor_name": string|null, "patient_name": string|null, "prescription_date": string|null,
 "diagnosis": string|null,
 "medicines": [{"name": string, "form": string|null, "strength": string|null, "dose": string|null,
                "frequency": string|null, "duration": string|null, "instructions": string|null,
                "raw_text": string|null, "uncertain": bool}]}"""


def enabled():
    return os.environ.get("PRESCRIPTION_VISION", "").strip().lower() == "gemini" and gemini.configured()


def _json(text):
    """The reply as a dict (a ```json fence around it is tolerated). None if it isn't JSON."""
    t = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text or "")
    try:
        out = json.loads(t)
    except ValueError:
        return None
    return out if isinstance(out, dict) else None


def _s(v, n=200):
    v = v if isinstance(v, str) else None
    return v.strip()[:n] or None if v else None


def read(data: bytes, ext: str):
    """File bytes -> (result dict or None, model name or error message). Never raises.
    result: {"is_prescription", "doctor", "patient", "date", "diagnosis", "medicines": [...]}"""
    ext = (ext or "").lower()
    if len(data) > MAX_BYTES:
        return None, "The file is too large for the handwriting reader (15 MB)."
    part = {"inline_data": {"mime_type": MEDIA.get(ext, "image/jpeg"), "data": base64.standard_b64encode(data).decode()}}
    try:
        # several models in turn: on the free tier the newest are often busy (503) or have no quota (429)
        text, model = gemini.generate(SYSTEM, PROMPT, temperature=0, timeout=22, tries=8,
                                      budget=float(os.environ.get("PRESCRIPTION_VISION_BUDGET", "80")),
                                      parts=[part], json_mode=True)
    except RuntimeError as e:
        return None, f"The handwriting reader (Gemini) didn't answer: {e}"
    out = _json(text)
    if out is None:
        return None, "The handwriting reader (Gemini) gave an unreadable answer."
    meds = []
    for m in out.get("medicines") or []:
        if not isinstance(m, dict) or not _s(m.get("name"), 120):
            continue
        meds.append({"name": _s(m.get("name"), 120), "form": _s(m.get("form"), 40), "strength": _s(m.get("strength"), 60),
                     "dose": _s(m.get("dose"), 60), "frequency": _s(m.get("frequency"), 60),
                     "duration": _s(m.get("duration"), 60), "instructions": _s(m.get("instructions"), 120),
                     "raw": _s(m.get("raw_text")), "uncertain": bool(m.get("uncertain", True))})
    date = _s(out.get("prescription_date"), 10)
    return {"is_prescription": bool(out.get("is_prescription", True)), "doctor": _s(out.get("doctor_name"), 120),
            "patient": _s(out.get("patient_name"), 120),
            "date": date if date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) else None,
            "diagnosis": _s(out.get("diagnosis")), "medicines": meds[:30]}, model
