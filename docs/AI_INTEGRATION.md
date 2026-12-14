# Integrating MediSafe's new datasets and models

The previous datasets (MedEx/DGDA catalogue and monographs, DDInter 2.0 downloads) and trained models (Model 1
interaction risk, Model 2 alternatives) were **removed in November 2026**. Nothing in MediSafe uses a trained model
right now, and every AI-dependent feature says so instead of guessing.

This guide is for the team members who will add the new dataset and models. It explains where each one plugs in.

## Current state

> **Priority 1 (knowledge base) is in place locally** — see `docs/PRIORITY_1_FINAL_REPORT.md`. In short:
> `python scripts/data/download_sources.py`, then `flask --app run import-hf-catalog`, `flask --app run import-ddinter`
> (and `flask --app run sync-oushodh` once `OUSHODH_API_KEY` is set). Production (Neon) has not been imported yet.

| Area | What it uses now |
|---|---|
| Medicine catalogue (search, prices, brands) | **BDDrugBank v1.0.0** (24,725 products, MedEx snapshot of 27 Sep 2025, CC BY 4.0, label-text rights under review) as the primary catalogue, plus 1,762 products found only in the Hugging Face dataset; HF duplicates are superseded. Prices are dated and labelled "outdated". The 12 fictional DEMO products are still loaded until removed (`flask demo-data remove`). See `docs/FREE_FIRST_DATA_REPORT.md`. |
| Medicine information | Imported monographs (none: the datasets carry no clinical text), otherwise the **live OpenFDA label** (`live_api.get_openfda_label`) |
| Interaction checks | Duplicate-ingredient rule, allergy/condition screening, imported records, **160,235 local DDInter 2.0 records** (CC BY-NC-SA 4.0) for every ingredient pair, and the **live DDInter and OpenFDA** checks as a cross-check |
| Reading prescriptions | OCRia-nano-1 OCR on the server, then OCRia-1 via LlamaParse for handwriting when `LLAMA_CLOUD_API_KEY` is set (always marked uncertain), plus catalogue matching and line-based extraction (`text_match._line_candidate`); every guess is marked uncertain |
| AI models | None connected: `/api/model-info` reports `"connected": false` |

## 1. Load the new dataset

Prepare UTF-8 CSV files with a header row; extra columns are ignored. `*` marks required columns.

| File | Columns |
|---|---|
| `products.csv` | `brand*`, `generic*`, `strength`, `form`, `manufacturer`, `price`, `package`, `price_source`, `price_updated`, `type` |
| `generics.csv` | `name*`, `drug_class`, `therapeutic_class`, `indication`, `indication_text`, `pharmacology`, `side_effects`, `precautions`, `contraindications`, `interactions`, `pregnancy`, `storage`, `source` |
| `interactions.csv` | `ingredient_a*`, `ingredient_b*`, `severity*` (`high`/`moderate`/`low`), `description*`, `source*` |
| `limits.csv` | `ingredient*`, `max_daily_mg*`, `source*`, `note`: published maximum daily dose (one row per ingredient) |
| `food.csv` | `ingredient*`, `food*`, `severity*` (`high`/`moderate`/`low`), `advice*`, `source*`: food, drink and alcohol interactions |

Combination products list their generics joined with `+`, e.g. `Paracetamol + Caffeine`. `package` text such as
`Unit Price: ৳ 1.20` or `100 ml bottle: ৳ 40.00` is used for per-unit price comparison (`app/pricing.py`).

`drug_class` in `generics.csv` drives the **same drug class** check (two medicines of one class are flagged), and
`limits.csv` / `food.csv` drive the **total daily dose** and **food and drink** sections of the interaction checker
and safety report (`app/extra_checks.py`). They can also be edited under **Safety data → Doses & food**.

You can load the files two ways:

- **Command line:**
  ```bash
  cd backend
  python -m flask --app run import-catalog --products products.csv --generics generics.csv \
      --interactions interactions.csv --limits limits.csv --food food.csv --source "MediSafe dataset v1" [--replace]
  python -m flask --app run demo-data remove      # once the real catalogue is in
  ```

## 2. Plug in models

All hooks live in `backend/app/`. Register a model at start-up, for example in `create_app()` after the database is
ready, and add it to `ai.MODELS` so `/api/model-info` shows it as connected.

| Model | Hook | Contract |
|---|---|---|
| Interaction risk | `interactions.set_predictor(fn)` | `fn(generic_a: str, generic_b: str) -> {"category": "low"\|"moderate"\|"high", "confidence": 0..1}` or `None`. Estimates below 0.6 confidence are ignored. An estimate **never overrides a verified grade** and is shown as "Model estimate (not verified)". |
| Medicine name recognition | `ai.text_match.set_recogniser(fn)` | `fn(ocr_text: str) -> [{"name", "strength", "dose", "frequency", "duration", "raw", "uncertain"}]`. Used instead of catalogue matching for OCRia-nano-1 text. Mark anything unsure as `uncertain: True`. |
| Equivalent-brand ranking | `ai.MODELS["alternatives"]` | Optional re-ranking of the database matches in `routes.alternatives`. Matching itself stays an exact rule (same generic, strength, form and type) for safety. |

Example:

```python
# backend/app/__init__.py, inside create_app() after _add_missing_columns()
from . import ai
from .ai import text_match
from my_models import risk_model, ner_model          # your package

interactions.set_predictor(risk_model.predict)
text_match.set_recogniser(ner_model.extract)
ai.MODELS.update(interaction_risk=risk_model.predict, medicine_recogniser=ner_model.extract)
```

## 3. Safety rules that must stay true

- Never present a model output as verified. The `basis` field tells the UI where a grade came from.
- No interaction data means **"no data"**, never "safe". The same holds for dose limits and food records.
- Daily totals are added up only from explicit schedules (`1+0+1`) and per-tablet strengths; syrups (`mg/5 ml`) and
  unclear schedules are left out rather than guessed.
- Never fill in a dose, frequency or duration that isn't on the prescription.
- Keep the patient review step: model output is a suggestion until the patient confirms it.

## 4. Live APIs (unchanged)

`backend/app/ai/live_api.py` connects DDInter (live checker), OpenFDA (labels and interactions), RxNav and DailyMed.
`backend/app/ai/ocria.py` runs LlamaIndex OCRia-nano-1 on the server's CPU (no key). The assistant (`app/assistant.py`)
uses free Google Gemini (`GEMINI_API_KEY`, `app/ai/gemini.py`) and never Claude. Check them with:

```bash
python -m flask --app run check-live-apis
```

## 5. Assistant retrieval (RAG)

The assistant answers questions about the website, the patient's medicines and general health. Before Gemini writes
anything, `app/assistant.py` gathers passages, and Gemini may answer only from them:

| Source | What it answers | How it is searched |
|---|---|---|
| Patient's records | "my medicines", latest prescription, allergies | database, per user |
| Monographs / OpenFDA label | medicines the question names (brand names map to their generic) | database, then live OpenFDA |
| MediSafe guide (`app/data/medisafe_guide.md`) | how to use the website | BM25 over its `## ` sections, offline; Bangla and Banglish keywords |
| MedlinePlus health topics (U.S. NLM) | general health questions | free web service, no key, cached 6 h; skipped for website questions and for questions about a named medicine or "my medicines" |

MedlinePlus is English only: a Bangla question is turned into English search words with a small dictionary of common
health words (`rag.BN_TERMS`), or by Gemini when the dictionary finds none. The passages are returned with the answer
(`records`, with a link for library passages) so patients see what the answer is based on; without a Gemini key they
are still returned. `HEALTH_LIBRARY=off` switches the live library off. When a website feature changes, update its
section in the guide.

An overdose question ("I took 20 Napa", "beshi kheye felechi") is recognised by `assistant.is_overdose`: the guide's
Emergencies section comes first and Gemini is told to start with "get help now / call 999" and to give only the
label's maximum dose. Website questions get no "ask your doctor" line, and questions about nothing in the passages get
none of the patient's records.
