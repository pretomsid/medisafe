"""AI integration points.

The previous datasets and trained models were removed (November 2026). New datasets and models will be
plugged in here later; until then nothing in MediSafe uses a trained model, and every AI-dependent
feature says so instead of guessing.

Integration hooks (see docs/AI_INTEGRATION.md):
  * Interaction risk model   -> interactions.set_predictor(fn(generic_a, generic_b) -> {"category", "confidence"})
  * Medicine name recogniser -> text_match.set_recogniser(fn(text) -> [medicine dict, ...])
  * Equivalent-brand ranker  -> MODELS["alternatives"] (optional re-ranking of database matches)

Live external APIs that stay connected: live_api.py (DDInter, OpenFDA, RxNav, DailyMed) and
ocria.py (OCRia-nano-1 prescription OCR) and gemini.py (assistant).
"""

# Registry of plugged-in models. Empty means "not connected"; /api/model-info reports this honestly.
MODELS = {"interaction_risk": None, "medicine_recogniser": None, "alternatives": None}


def status():
    return {name: {"connected": fn is not None,
                   "note": "Connected" if fn else "Not connected: awaiting the new MediSafe dataset and model"}
            for name, fn in MODELS.items()}
