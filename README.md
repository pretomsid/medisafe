# MediSafe

**Understand your medicines. Use them safely.**

MediSafe is an AI-assisted prescription and medicine platform for patients in Bangladesh. You upload a
prescription (or type it in), review what was read, and then:

- explore each medicine
- follow a daily schedule
- compare equivalent brands by unit price
- estimate what a course will cost
- check interactions across several prescriptions

MediSafe is an information tool. It does not replace a doctor or pharmacist, and it never suggests
starting, stopping or switching a medicine.

> Academic capstone project (SE3331). See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the ER diagram,
> pipelines and API map.

---

## What's in the app

| Area | Pages |
|---|---|
| Public | Landing, Features, How it works, About, Log in, Register, Forgot / reset password |
| Patient | Dashboard, Upload prescription, Review, My prescriptions, Prescription detail, Prescription report (PDF download), Compare prescriptions, My medicines, Medicine search, Medicine information, Medicine detail (with price history), Alternative medicine, Price checker, Interaction checker, Safety report (PDF download), Today's schedule, Reminders, Notifications, Medical history, Assistant, Profile (photo, health history), Settings |
| Admin | Overview & statistics, Users, Medicines & prices, Manufacturers, Generics, Interaction records, Daily dose limits & food, Data import, Reported issues, Data sources & AI, Site text (FAQ / About), Audit log |

### Safety rules built into the code

- **Nothing invented.** Schedules, durations and meal timing are taken only from explicit notation
  (`1+0+1`, `7 days`, `after meal`). Anything else stays blank and is shown as
  "Duration not specified in prescription."
- **Uncertain lines are never swapped.** Unmatched names, or brands with several forms (for example capsule
  and injection), are flagged. The original text is shown, and the patient must tick "I've checked it"
  before confirming.
- **No data is not safe.** Interaction results are graded high / moderate / low / duplicate / mentioned in
  monograph / no data. Model 1 estimates are labelled "Model estimate (not verified)" and never override
  a verified grade.
- **Same class, daily totals and food are sourced.** Two medicines of the same drug class are flagged. Each
  ingredient's daily total (from explicit schedules only) is compared with a published maximum, and food/drink
  records are listed, but only when a limit or record with a source exists. Otherwise the report says "no data".
- **Nothing is auto-logged.** A reminder never marks a dose as taken.
- **Prices are labelled.** Every price shows its source and date; demo prices are badged DEMO, and none is shown as
  live prices. Each one shows its source and date.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router, static export), React 19, TypeScript, Tailwind CSS 4, lucide-react, SWR |
| Backend | Flask 3 + Flask-SQLAlchemy, Python 3.10+ |
| Database | SQLite locally (pre-seeded file), PostgreSQL (Neon) on Vercel |
| AI / data | Live APIs: DDInter, OpenFDA, RxNav, DailyMed; OCRia-nano-1 (LlamaIndex, server-side prescription OCR, no key) and optional OCRia-1 via LlamaParse for handwriting (`LLAMA_CLOUD_API_KEY`, free tier); free Gemini (assistant). **No trained models or bundled datasets**: see [`docs/AI_INTEGRATION.md`](docs/AI_INTEGRATION.md) |

**Why Flask instead of Next.js API routes + Prisma?** The project already had a tested Flask backend, the
real datasets and the Python ML models. The team kept that backend and rebuilt the frontend in Next.js.
Flask serves the exported frontend from the same origin, so login cookies work without CORS and
deployment stays a single Vercel project.

---

## Folder structure

```
medisafe/
├── web/                      Next.js frontend
│   ├── app/(public)/         landing, features, how-it-works, about
│   ├── app/(auth)/           login, register, forgot/reset password
│   ├── app/app/              patient pages (dashboard, upload, review, prescriptions, …)
│   ├── app/admin/            admin pages
│   ├── components/ui/        design system: Button, Card, fields, Alert, Badge, Modal, Toast, Tabs, …
│   ├── components/…          layout, medicine, prescription, schedule, admin, marketing
│   └── lib/                  api client, types, hooks, i18n (English/বাংলা labels), OCR helper
├── backend/
│   ├── app/                  Flask: auth, routes, prescriptions, schedule, interactions, admin, safety, seed
│   │   ├── rx_parse.py       conservative prescription text parsing
│   │   └── ai/               prescription reader, catalogue text matching, Model 1/2 adapters, live APIs
│   ├── instance/medisafe.db  pre-seeded SQLite database
│   ├── tests/test_api.py     pytest suite
│   └── run.py                development server
├── api/index.py              Vercel entry point (same Flask app)
├── scripts/                  browser tests, e2e smoke test, Postgres migration helper
└── docs/                     API reference, schema.sql, SQL queries, AI integration, architecture
```

---

## Setup

Prerequisites: **Python 3.10+** and **Node.js 20+**.

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate           # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # macOS/Linux: cp .env.example .env, then set SECRET_KEY

# 2. Frontend (builds the static site into web/out)
cd ../web
npm install
npm run build

# 3. Run (serves the API and the built site)
cd ../backend
python run.py                    # http://127.0.0.1:5000
```

**Frontend development with hot reload:** keep `python run.py` running, then run `cd web && npm run dev`
and open http://localhost:3000. Next.js proxies `/api/*` to Flask (`BACKEND_URL`, see `web/.env.example`).

### Demo account

The bundled database includes one demo patient with sample allergies and conditions:
`demo@medisafe.test` / `Medisafe123`. Change or delete it before any real use.

### Make yourself an admin

Register in the app, then run:

```bash
cd backend
python -m flask --app run create-admin you@example.com
```

---

## Database and data

> **The old datasets and trained models were removed.** The MedEx/DGDA catalogue, monographs, DDInter downloads
> and Model 1/Model 2 are no longer part of MediSafe. The bundled databases contain user accounts plus a
> 12-item **demo catalogue** of fictional brands and prices, badged *DEMO* everywhere. The new dataset and models
> plug in as described in [`docs/AI_INTEGRATION.md`](docs/AI_INTEGRATION.md).

- **Schema changes are applied automatically** when the app starts. New tables are created and new columns are
  added (`backend/app/__init__.py`), so pulling new code and restarting is enough.
- **Load a dataset** (CSV schemas in `docs/AI_INTEGRATION.md`; also available in the admin panel at *Catalogue → Data import*):
  ```bash
  python -m flask --app run import-catalog --products products.csv --generics generics.csv --interactions interactions.csv \n      --limits limits.csv --food food.csv --source "Dataset v1"
  ```
- **Demo catalogue:** `python -m flask --app run demo-data load` or `demo-data remove`.
- **Remove old reference data from an existing database** (e.g. the hosted Neon database still holds the old
  catalogue). User accounts, prescriptions and medicines are kept:
  ```bash
  DATABASE_URL="postgresql://..." python -m flask --app run clear-legacy-data --yes
  DATABASE_URL="postgresql://..." python -m flask --app run demo-data load
  ```

| Information | Where it comes from now |
|---|---|
| Brands, prices, manufacturers | Imported dataset or admin entries; until then the DEMO catalogue |
| Uses, side effects, warnings | Imported monographs if present, otherwise the live U.S. FDA label (OpenFDA), labelled as such |
| Interactions | Duplicate-ingredient and same-class rules, verified records (imported or admin-entered), live DDInter and OpenFDA |
| Maximum daily doses, food and drink | Imported or admin-entered records with their source; food sentences from the FDA label are quoted on Medicine information |
| Allergy and condition warnings | Your profile, matched against ingredients and monograph text |

## Environment variables

See [`backend/.env.example`](backend/.env.example) for the full list. The main ones:

| Variable | Needed for |
|---|---|
| `SECRET_KEY` | Signing session cookies. **Required in production**; must be the same on every instance. |
| `DATABASE_URL` | Postgres in production (SQLite file by default) |
| `SESSION_COOKIE_SECURE=1` | HTTPS deployments |
| `GEMINI_API_KEY` | Medicine assistant (free Gemini tier) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `APP_URL` | Emailing password-reset links. Without them, links go to the server log. |
| `RATELIMIT_ENABLED=0` | Turns off the per-minute request limits (on by default) |

---

## Testing

```bash
cd backend && python -m pytest -q            # 121 API tests
cd web && npm run lint && npx tsc --noEmit && npm run build
python scripts/e2e_smoke.py                  # with the server running: 29 end-to-end API checks
```

**Browser tests** (headless Chrome, clicking through every page like a user). They create accounts, upload files
and change prices, so run them against a test server on a **copy** of the database:

```bash
cp backend/instance/medisafe.db /tmp/test.db
DATABASE_URL=sqlite:////tmp/test.db PORT=5002 python backend/run.py > server.log 2>&1 &
cd scripts && npm install
BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node ui_test.mjs ../server.log   # 65 steps
BASE=http://127.0.0.1:5002 node price_ui_test.mjs                                              # 14 steps
BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node safety_ui_test.mjs           # 15 steps
BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node features_ui_test.mjs         # 12 steps (run after price_ui_test: it changes a demo price)
BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node a11y_test.mjs                # WCAG 2.1 AA check of 28 pages (axe-core)
BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node bangla_ui_test.mjs           # every page in Bangla; lists English left on screen
BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node knowledge_ui_test.mjs        # real catalogue + DDInter labels, admin data review
```

**Live site check** (safe for production: one throwaway account, deleted at the end; no admin or catalogue needed):

```bash
BASE=https://medisafe-portal.vercel.app node scripts/live_test.mjs
```

Set `CHROME_PATH` if Chrome isn't in the default Windows location. Screenshots go to `test-output/`.

The pytest suite covers auth, password reset, ownership (another user's data returns 404), admin access
(patients get 403), upload validation, prescription parsing and confirmation, cost estimates with missing
data, prescription comparison, schedules and dose logs, interaction grading (including "model never
overrides verified"), allergy/condition screening, admin catalogue/price/interaction edits with audit
logging, account deletion, static file serving, PDF reports (owner only, not cached), price history,
rate limiting, site text editing, and that `docs/schema.sql` and `docs/API.md` match the code.

---

## What works now, and what needs external setup

| Feature | Status |
|---|---|
| Accounts, roles, profile, account deletion | Works |
| Upload with server-side OCR (OCRia-nano-1, JPG/PNG/PDF), typed entry, review/confirm | Works with no keys (needs `liteparse` and `lit models pull ocria-nano`). Handwriting needs the AI reader. |
| Medicine information | Works (live OpenFDA label; imported monographs when loaded) |
| Alternative medicine, price estimates | Work with the DEMO catalogue now; real prices once the new dataset is imported |
| Interaction checker and safety report | Works: duplicate and same-class rules, allergies/conditions, verified records, live DDInter/OpenFDA (needs internet). Daily-dose and food checks work once limits/food records are imported or entered (none are bundled). |
| Schedule, dose tracking, reminders | Works. Reminders appear in the bell; browser notifications only while MediSafe is open in a tab (no push server). |
| PDF reports | Downloaded as real PDFs made on the server (prescription report and safety report). Printing still works too. The built-in PDF fonts are Latin-only, so Bangla text in a PDF shows as "?" (the on-screen report shows it correctly). |
| Price history | Every listed price is kept with its source and date (imports, demo data and admin edits) and shown on the medicine page |
| Site text | Admins edit the FAQ and the About text under *Quality → Site text*; the built-in text is used until then |
| Password reset email | Needs SMTP settings; otherwise the link is written to the server log |
| Bangla | The whole site (public pages, patient app, admin panel, messages and errors) switches to বাংলা with the button in the top bar or in Settings; the choice is saved in the browser. About 1,500 hand-written translations live in `web/lib/bn.ts`. Medicine names, monographs, label text, AI answers and user-entered text stay as written, and PDF reports stay in English. |
| Medicine assistant | Needs `GEMINI_API_KEY` (free); without one it shows only facts from your records and labels |
| AI models (interaction risk, name recognition) | Not connected: awaiting the new MediSafe models |

---

## Bangladesh medicine knowledge base (Priority 1)

Real catalogue and interaction data, imported from the command line (raw files are downloaded, not committed):

```bash
cd backend
python ../scripts/data/download_sources.py      # BDDrugBank (Zenodo, MD5-checked), HF dataset, DDInter 2.0 -> data/raw/
flask --app run import-bddrugbank               # primary catalogue: 24,725 products + label text (re-runnable)
flask --app run import-hf-catalog               # supplementary; duplicates of BDDrugBank are superseded, not deleted
flask --app run import-ddinter                  # 160,235 DDInter 2.0 pairs + ingredient mapping (re-runnable)
flask --app run coverage-report                 # docs/DATA_COVERAGE_REPORT.md
```

Free-first policy: no paid API is needed (the Oushodh adapter is disabled unless `ALLOW_PAID_PROVIDERS=1`).
BDDrugBank is CC BY 4.0 but derived from medex.com.bd, so its label text is flagged for licence review and the import
refuses a production database without `--licence-reviewed`. Details: [`docs/FREE_FIRST_DATA_REPORT.md`](docs/FREE_FIRST_DATA_REPORT.md).

Data licences: BDDrugBank CC BY 4.0 (MedEx-derived, under review); HF dataset CC-BY-2.0; DDInter 2.0 CC BY-NC-SA 4.0 (non-commercial). Listed prices from the dataset
have no date and are labelled as possibly outdated. No product is shown as registry-verified unless an admin checked
the DGDA registry and recorded the reference. Admins review uncertain ingredient matches, duplicates, prices and
verification under *Catalogue → Data sources & review*. Full results: [`docs/PRIORITY_1_FINAL_REPORT.md`](docs/PRIORITY_1_FINAL_REPORT.md).

## Deploying to Vercel

One Vercel project at the repo root. `vercel.json` builds the frontend (`cd web && npm ci && npm run build`),
and `api/index.py` serves the API and `web/out` from the same Flask app.

1. Add a Postgres database (Storage tab); this sets `DATABASE_URL`.
2. Set `SECRET_KEY` (and `SESSION_COOKIE_SECURE=1`).
3. If the database still holds the old catalogue, run `clear-legacy-data --yes` and `demo-data load` against it, as above.
4. Deploy, then open `/api/health`. It should report `"persistent_storage": true`.

Check the first preview deployment: open a page under `/app/` and make sure the frontend loads, not the
"frontend has not been built" message.

---

## Security

- Passwords hashed with scrypt. Login lockout after 5 failures in 15 minutes. One-time, hashed, 30-minute
  password-reset tokens; the reset response never reveals whether an account exists.
- Session cookies are `HttpOnly` and `SameSite=Lax` (`Secure` when configured). There's no hardcoded
  secret: production uses `SECRET_KEY`.
- Every patient query is filtered by the logged-in user. Admin endpoints require the admin role, and every
  admin change is written to an audit log. Admins see account details, not health records.
- Uploads are limited to PDF/JPG/PNG up to 10 MB and verified by file signature. They're stored privately
  and served only to the owner with `no-store` caching.
- Per-minute rate limits on sign-in (20), AI reading (10), uploads (15), reports and price estimates (20) and
  other writes (120), per user or per IP before login. Counters are kept in the database so they hold on Vercel.
  Over the limit: HTTP 429 with `Retry-After`.

## Documentation

| File | What it is |
|---|---|
| [`docs/API.md`](docs/API.md), [`docs/openapi.json`](docs/openapi.json) | Every API endpoint, who may call it and what it does. Generated: `flask --app run export-api-docs` |
| [`docs/schema.sql`](docs/schema.sql) | All 20 tables as plain SQL (PostgreSQL). Generated: `flask --app run export-schema` |
| [`docs/SQL_QUERIES.md`](docs/SQL_QUERIES.md) | The main queries the app runs, written as plain SQL |
| [`docs/AI_INTEGRATION.md`](docs/AI_INTEGRATION.md) | CSV schemas and how the new dataset and models plug in |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Architecture and ER diagram |

A pytest test fails if `schema.sql` or `API.md` is out of date with the code, so regenerate them after changing
models or routes.

## License and acknowledgements

- Code: MIT, for academic and research use.
- Live services: DDInter (Computational Biology & Drug Design Group, SCBDD); OpenFDA, DailyMed and RxNav are public U.S. government services.
