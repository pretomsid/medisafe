"""Medicine information assistant.

Uses the already-integrated LLM APIs (GEMINI_API_KEY or ANTHROPIC_API_KEY, the same configuration as the
prescription reader). Answers are grounded in the patient's own confirmed records and in published label text
(imported monographs or the live OpenFDA label). The response keeps the two apart:
  records     : facts copied from MediSafe's database / labels, shown verbatim
  explanation : the AI's plain-language explanation, labelled as AI-generated
Disabled (HTTP 503 with a clear message) when no key is configured. No trained MediSafe model is involved.
"""
import json
import os
import re

from flask import Blueprint, g, jsonify, request

from .ai import live_api, prescription_extract
from .auth import error, login_required
from .models import Generic, Medication, Prescription, db, log

bp = Blueprint("assistant", __name__, url_prefix="/api/assistant")

RULES = """You are MediSafe's medicine information assistant for patients in Bangladesh.
Strict rules:
- Explain only using the RECORDS and LABEL TEXT provided. If they don't contain the answer, say you don't have
  verified information and suggest asking a pharmacist. Never invent facts, doses, durations or interactions.
- Never diagnose. Never recommend starting, stopping, switching or changing the dose of any medicine.
- If the question mentions severe or emergency symptoms (chest pain, trouble breathing, fainting, severe allergic
  reaction, bleeding, suicidal thoughts), tell them to seek urgent medical care / call 999 first.
- Use simple words, short paragraphs, at most about 180 words.
- End with one line reminding them to confirm with their doctor or pharmacist."""


def configured():
    return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"))


def _records(user, question):
    """Facts from the patient's own data and published labels that the answer may use."""
    meds = Medication.query.filter_by(user_id=user.id, status="Current").all()
    facts = []
    for m in meds:
        parts = [p for p in (m.strength, m.dose and f"dose {m.dose}", m.freq and f"schedule {m.freq}",
                             m.end and f"until {m.end}") if p]
        facts.append({"kind": "Your medicine", "title": m.name,
                      "text": f"{m.ingredient or 'ingredient not recorded'}; " + ("; ".join(parts) or "no dosing recorded"),
                      "source": "Your medicine list"})
    rx = Prescription.query.filter_by(user_id=user.id).order_by(Prescription.created.desc()).first()
    if rx:
        for it in rx.items:
            facts.append({"kind": "Latest prescription", "title": it.name,
                          "text": f"{it.generic or 'ingredient unknown'}; {it.strength or ''}; written '{it.frequency or 'no schedule'}'"
                                  f"; {str(it.duration_days) + ' days' if it.duration_days else 'duration not specified'}"
                                  f"; {it.instructions or ''}".strip("; "),
                          "source": f"Prescription: {rx.title}"})
    # label text for ingredients that the question names (or the patient's medicines if it names none)
    q = question.casefold()
    names = {(m.ingredient or "").split("+")[0].strip() for m in meds if m.ingredient}
    mentioned = [n for n in names if n and n.casefold() in q]
    extra = re.findall(r"[A-Za-z][A-Za-z\-]{3,}", question)
    for w in extra:
        gm = Generic.query.filter(Generic.name_key.like(w.casefold() + "%")).first()
        if gm:
            mentioned.append(gm.name)
    for name in list(dict.fromkeys(mentioned or list(names)))[:3]:
        gm = Generic.query.filter_by(name_key=name.casefold()).first()
        if gm and (gm.indication_text or gm.side_effects):
            facts.append({"kind": "Monograph", "title": gm.name,
                          "text": f"Uses: {gm.indication_text[:500]} Side effects: {gm.side_effects[:500]}".strip(),
                          "source": gm.source or "Imported monograph"})
            continue
        label = live_api.get_openfda_label(name)
        if label.get("found"):
            text = " ".join(f"{s['title']}: {s['text'][:400]}" for s in label["sections"]
                            if s["key"] in ("indications", "side_effects", "warnings", "warnings_otc", "interactions"))
            facts.append({"kind": "Drug label", "title": name, "text": text[:1500], "source": label["source"]})
    if user.allergies or user.conditions:
        facts.append({"kind": "Your profile", "title": "Allergies and conditions",
                      "text": f"Allergies: {', '.join(user.allergies or []) or 'none recorded'}; conditions: "
                              f"{', '.join((user.conditions or []) + (user.chronic_conditions or [])) or 'none recorded'}",
                      "source": "Your profile"})
    return facts


def _ask_llm(system, prompt):
    if os.environ.get("GEMINI_API_KEY"):
        import requests
        key = os.environ["GEMINI_API_KEY"]
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2, "thinkingConfig": {"thinkingBudget": 0}}}
        last = ""
        for model in prescription_extract._gemini_models(requests, key)[:4]:
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json=body, timeout=25)
            except Exception as e:
                last = type(e).__name__
                continue
            if r.status_code == 400:   # some models reject thinkingConfig
                body2 = {**body, "generationConfig": {"temperature": 0.2}}
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json=body2, timeout=25)
            if r.status_code == 200:
                try:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip(), f"gemini:{model}"
                except Exception:
                    last = "unreadable reply"
                    continue
            last = f"HTTP {r.status_code}"
            if r.status_code in (401, 403, 429):
                break
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError(f"The AI service didn't answer ({last}).")
    import anthropic
    client = anthropic.Anthropic(timeout=40.0, max_retries=1)
    resp = client.messages.create(model=prescription_extract.MODEL, max_tokens=900, system=system,
                                  messages=[{"role": "user", "content": prompt}])
    text = next((b.text for b in resp.content if b.type == "text"), "").strip()
    if not text:
        raise RuntimeError("The AI service returned no answer.")
    return text, f"claude:{prescription_extract.MODEL}"


@bp.get("/status")
@login_required
def status():
    return jsonify(configured=configured(),
                   message=None if configured() else
                   "The assistant needs an AI key on the server (GEMINI_API_KEY or ANTHROPIC_API_KEY). "
                   "All other MediSafe features work without it.")


@bp.post("")
@login_required
def ask():
    d = request.get_json(silent=True) or {}
    question = str(d.get("question") or "").strip()
    lang = "bn" if d.get("lang") == "bn" else "en"
    if not 3 <= len(question) <= 600:
        return error("Ask a question of 3 to 600 characters")
    records = _records(g.user, question)
    if not configured():
        return jsonify(configured=False, records=records, explanation=None,
                       message="The AI explanation isn't available because no AI key is configured. "
                               "The facts below come from your records and published labels."), 200
    prompt = ("RECORDS AND LABEL TEXT (the only facts you may use):\n" + json.dumps(records, ensure_ascii=False)[:9000]
              + f"\n\nPATIENT QUESTION: {question}\n\n"
              + ("Answer in simple Bangla (বাংলা). Keep medicine names in English." if lang == "bn" else "Answer in English."))
    try:
        text, engine = _ask_llm(RULES, prompt)
    except Exception as e:
        return jsonify(configured=True, records=records, explanation=None,
                       message=f"The AI explanation couldn't be generated right now. {str(e)[:120]}"), 200
    log(g.user.id, "Asked the medicine assistant")
    db.session.commit()
    return jsonify(configured=True, records=records, explanation=text, engine=engine, lang=lang,
                   label="AI-generated explanation. It may be wrong; it is not medical advice.")
