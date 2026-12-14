"""Google Gemini over plain REST (no SDK), used by the medicine assistant and, only when PRESCRIPTION_VISION=gemini
is also set, by the prescription photo reader (ai/vision_reader.py).

GEMINI_API_KEY : free tier available (aistudio.google.com/apikey, no card needed).
GEMINI_MODEL   : optional fixed model name; otherwise the newest regular "flash" model is found automatically,
                 because Gemini model names change often.
The free tier may use submitted content to improve Google's products: do not send real patient data on it.
"""
import os
import re
import time

import requests

_now = time.monotonic     # replaced in tests

API = "https://generativelanguage.googleapis.com/v1beta/models"

_ok = {}      # model that last worked in this process
_listed = {}  # cached model discovery
_cool = {}    # model -> time until which it is tried last (it timed out or was busy recently)
COOL_SECONDS = 600


def configured():
    return bool(os.environ.get("GEMINI_API_KEY"))


def models(key):
    """Order: GEMINI_MODEL (if set), the one that last worked, then the newest non-preview 'flash' models."""
    out = [m for m in (os.environ.get("GEMINI_MODEL"), _ok.get("model")) if m]
    if "names" not in _listed:
        names = []
        try:
            r = requests.get(f"{API}?pageSize=200", headers={"x-goog-api-key": key}, timeout=10)
            cands = []
            for m in r.json().get("models", []) if r.status_code == 200 else []:
                n = m.get("name", "").replace("models/", "")
                if ("generateContent" not in m.get("supportedGenerationMethods", []) or "flash" not in n
                        or re.search(r"image|tts|live|audio|embed|thinking|exp|robotics|computer|learnlm|latest|omni", n)):
                    continue
                v = re.search(r"(\d+(?:\.\d+)?)", n)
                # newest first, but "lite" (weaker) and "preview" models only after the regular ones
                cands.append((0 if "lite" in n else 1, 0 if "preview" in n else 1, float(v.group(1)) if v else 0.0, n))
            names = [c[-1] for c in sorted(cands, reverse=True)][:8]
        except Exception:
            names = []
        if names:
            _listed["names"] = names
        else:   # discovery failed: likely names for this call only
            return list(dict.fromkeys(out + ["gemini-flash-latest", "gemini-2.5-flash"]))
    order = list(dict.fromkeys(out + _listed["names"]))[:9]
    now = _now()
    return [m for m in order if _cool.get(m, 0) <= now] + [m for m in order if _cool.get(m, 0) > now]


def _rest(model):
    """A model that timed out, was busy (503) or failed (5xx/404) is tried last for the next 10 minutes."""
    _cool[model] = _now() + COOL_SECONDS
    if _ok.get("model") == model:
        _ok.pop("model")


def generate(system, prompt, temperature=0.2, timeout=25, tries=4, budget=None, parts=None, json_mode=False):
    """-> (text, "gemini:<model>"). Tries the newest models in turn (a busy or slow model is skipped), all within
    `budget` seconds (GEMINI_BUDGET, default 45) so one question never hangs. Raises RuntimeError if none answers.
    parts: extra content parts sent before the prompt (e.g. an image as inline_data). json_mode: ask for JSON only."""
    budget = float(budget or os.environ.get("GEMINI_BUDGET", "45"))
    deadline = _now() + budget
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set.")
    plain = {"temperature": temperature, **({"responseMimeType": "application/json"} if json_mode else {})}
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"parts": [*(parts or []), {"text": prompt}]}],
            "generationConfig": {**plain, "thinkingConfig": {"thinkingBudget": 0}}}
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
    last = ""
    slow = 0     # attempts that cost time; an instant "out of quota" (429) or "no such model" (404) is not counted,
    #              because the free quota is per model and the next model usually still has some
    for model in models(key):
        if slow >= tries:
            break
        left = deadline - _now()
        if left < 5:
            last = last or "timeout"
            break
        try:
            r = requests.post(f"{API}/{model}:generateContent", headers=headers, json=body, timeout=min(timeout, left))
            if r.status_code == 400 and deadline - _now() > 5:   # some models reject thinkingConfig: ask again without it
                r = requests.post(f"{API}/{model}:generateContent", headers=headers,
                                  timeout=min(timeout, deadline - _now()),
                                  json={**body, "generationConfig": plain})
        except Exception as e:         # timeout / network: try the next model
            last = type(e).__name__
            slow += 1
            _rest(model)
            continue
        if r.status_code == 200:
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception:
                last = "unreadable reply"
                slow += 1
                continue
            if text:
                _ok["model"] = model
                return text, f"gemini:{model}"
            last = "empty reply"
            slow += 1
            continue
        last = f"HTTP {r.status_code}"
        if r.status_code in (401, 403):        # bad key: other models won't help
            break
        if r.status_code in (404, 429) or r.status_code >= 500:   # gone, out of quota (free quota is per model), busy
            _rest(model)
        if r.status_code not in (404, 429):
            slow += 1
    raise RuntimeError(f"The AI service didn't answer ({last}).")
