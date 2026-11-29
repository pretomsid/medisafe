# MediSafe Backend (Flask)

The REST API (`/api/*`) for MediSafe, which also serves the built Next.js frontend (`web/out`).
Full setup and deployment steps are in the [root README](../README.md).

## Running

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                               # set SECRET_KEY
python run.py                                        # http://127.0.0.1:5000
python -m pytest -q                                  # tests
```

The tests make no network calls; the live APIs are mocked.

## Data and AI

The previous datasets (MedEx/DGDA catalogue and monographs, DDInter 2.0 downloads) and the trained models
(Model 1 interaction risk, Model 2 alternatives) were **removed**. The bundled database has user data and a
12-item demo catalogue badged *DEMO*.

| Command | What it does |
|---|---|
| `python -m flask --app run import-catalog --products … --generics … --interactions … --source "…"` | Loads the new dataset (CSV schemas in `app/seed.py` and `docs/AI_INTEGRATION.md`) |
| `python -m flask --app run demo-data load` / `demo-data remove` | Loads or removes the fictional demo catalogue |
| `python -m flask --app run clear-legacy-data --yes` | Deletes all catalogue, monograph and interaction rows. User data is kept. |
| `python -m flask --app run create-admin you@example.com` | Gives an existing account the admin role |
| `python -m flask --app run check-live-apis` | Shows the status of the live DDInter / OpenFDA / RxNav / DailyMed integrations |

New models plug in through `interactions.set_predictor`, `ai.text_match.set_recogniser` and `ai.MODELS`
(see [`docs/AI_INTEGRATION.md`](../docs/AI_INTEGRATION.md)).

## Code map

| File | Purpose |
|---|---|
| `app/__init__.py` | App factory, blueprint registration, automatic new columns, frontend serving |
| `app/models.py` | SQLAlchemy models |
| `app/auth.py` | Register, login, logout, password change and reset, `login_required` / `admin_required` |
| `app/routes.py` | Profile and photo, records and uploads, medicines, catalogue, alternatives, medicine info, notifications |
| `app/prescriptions.py` | Review drafts, confirmed prescriptions, cost estimate, comparison, report, dashboard |
| `app/schedule.py` | Daily schedule, dose logs, reminders and reminder notifications |
| `app/interactions.py` | Interaction checks and safety report (duplicate rule, verified records, live APIs, model hook) |
| `app/safety.py` | Allergy and condition screening |
| `app/assistant.py` | Medicine assistant (Gemini, grounded in records and labels) |
| `app/ai/gemini.py` | Gemini REST client with automatic model choice |
| `app/admin.py` | Admin API, data import, demo data, audit log |
| `app/seed.py` | CSV import pipeline, legacy clean-up, demo catalogue |
| `app/pricing.py` | Package price parsing for per-unit comparison |
| `app/rx_parse.py` | Conservative parsing of `1+0+1`, durations and meal timing |
| `app/ai/live_api.py` | DDInter, OpenFDA, RxNav, DailyMed live integrations |
| `app/ai/ocria.py` | OCRia-nano-1 server-side OCR (no key) |
| `app/ai/text_match.py` | OCR text → candidate medicines (recogniser hook, catalogue matching, line extraction) |
