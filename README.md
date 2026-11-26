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
| Patient | Dashboard, Upload prescription, Review, My prescriptions, Prescription detail, Printable report (PDF), Compare prescriptions, My medicines, Medicine search, Medicine detail, Brand comparison, Price checker, Interaction checker, Schedule & reminders, Medical history, Profile, Settings |
| Admin | Overview & statistics, Users, Medicines & prices, Manufacturers, Generics, Interaction records, Reported issues, Data sources, Audit log |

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
- **Nothing is auto-logged.** A reminder never marks a dose as taken.
- **Prices are labelled.** Prices are a snapshot of listed prices from the MedEx dataset, never shown as
  live prices. Each one shows its source and date.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router, static export), React 19, TypeScript, Tailwind CSS 4, lucide-react, SWR, Tesseract.js |
| Backend | Flask 3 + Flask-SQLAlchemy, Python 3.10+ |
| Database | SQLite locally (pre-seeded file), PostgreSQL (Neon) on Vercel |
| AI / data | DDInter 2.0, MedEx (DGDA) catalogue and monographs, Model 1 (interaction risk), Model 2 (equivalent brands), optional Gemini/Claude prescription reader |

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
├── model1/, model2/          datasets, training scripts and exported models
├── scripts/                  e2e smoke test, Postgres migration helper
└── docs/                     architecture, backend plan, video script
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

- **Schema changes are applied automatically** when the app starts. New tables are created and new
  columns are added (`backend/app/__init__.py`), so pulling new code and restarting is enough.
- **Re-import the datasets** from CSV (replaces products and generics; user data is kept):
  ```bash
  python -m flask --app run import-data
  ```
- **Refresh only the monograph sections** (uses, side effects, precautions, storage) without changing
  product ids:
  ```bash
  python -m flask --app run import-monographs
  ```
- **Copy to Postgres** (Vercel/Neon):
  ```bash
  DATABASE_URL="postgresql://..." python scripts/migrate_to_hosted_db.py
  ```
  Then start the app once with that `DATABASE_URL` to add new columns, and run `import-monographs`
  against it.

| Data | Source | Notes |
|---|---|---|
| 21,712 brands, prices | MedEx / DGDA `model2/medicine.csv` | Listed-price snapshot, collection date not recorded (imported 2026-11-20). Admin edits record their own source and date. |
| 1,711 monographs | MedEx `model2/generic.csv` | English only; shown verbatim with source labels |
| ~50,000 interaction pairs | DDInter 2.0 (CC BY-NC-SA 4.0) | Downloaded 2026-11-19 |
| Live lookups | DDInter, OpenFDA, RxNav | Only when the patient asks; never required |

---

## Environment variables

See [`backend/.env.example`](backend/.env.example) for the full list. The main ones:

| Variable | Needed for |
|---|---|
| `SECRET_KEY` | Signing session cookies. **Required in production**; must be the same on every instance. |
| `DATABASE_URL` | Postgres in production (SQLite file by default) |
| `SESSION_COOKIE_SECURE=1` | HTTPS deployments |
| `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | Optional server-side prescription reader (better for handwriting and PDFs) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `APP_URL` | Emailing password-reset links. Without them, links go to the server log. |

---

## Testing

```bash
cd backend && python -m pytest -q            # 51 API tests
cd web && npm run lint && npx tsc --noEmit && npm run build
python scripts/e2e_smoke.py                  # with the server running: 28 end-to-end checks
```

The pytest suite covers auth, password reset, ownership (another user's data returns 404), admin access
(patients get 403), upload validation, prescription parsing and confirmation, cost estimates with missing
data, prescription comparison, schedules and dose logs, interaction grading (including "model never
overrides verified"), allergy/condition screening, admin catalogue/price/interaction edits with audit
logging, account deletion and static file serving.

---

## What works now, and what needs external setup

| Feature | Status |
|---|---|
| Accounts, roles, profile, account deletion | Works |
| Upload with in-browser OCR, typed entry, review/confirm | Works with no keys. Handwriting needs the AI reader. |
| AI prescription reader (handwriting, PDFs) | Needs `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` |
| Medicine information, brand comparison, price estimates | Works (dataset snapshot) |
| Interaction checker across prescriptions | Works (local verified data). Live DDInter/OpenFDA is optional and needs internet. |
| Schedule, dose tracking, browser reminders | Works. Reminders appear only while MediSafe is open in a tab (no push server). |
| PDF report | Works through the browser's "Save as PDF" |
| Password reset email | Needs SMTP settings; otherwise the link is written to the server log |
| Bangla | Safety labels, schedule times and disclaimers switch to বাংলা in Settings. Monographs are English-only in the source data and are not machine-translated. |
| AI medicine assistant (chat) | Not built yet |

---

## Deploying to Vercel

One Vercel project at the repo root. `vercel.json` builds the frontend (`cd web && npm ci && npm run build`),
and `api/index.py` serves the API and `web/out` from the same Flask app.

1. Add a Postgres database (Storage tab); this sets `DATABASE_URL`.
2. Set `SECRET_KEY` (and `SESSION_COOKIE_SECURE=1`).
3. Load the data once: run `scripts/migrate_to_hosted_db.py`, then `import-monographs`, as above.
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

## License and acknowledgements

- Code: MIT, for academic and research use.
- DDInter 2.0: Tian Y. et al., *Nucleic Acids Research* 2025 (CC BY-NC-SA 4.0).
- MedEx / DGDA catalogue data; OpenFDA, DailyMed and RxNav are public U.S. government services.
