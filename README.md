<div align="center">

<img src="docs/images/landing.png" alt="MediSafe landing page" width="100%" />

# 💊 MediSafe

### Understand your medicines. Use them safely.

*An AI-assisted prescription and medicine platform for patients in **Bangladesh**, built as an academic capstone project (SE3331).*

<br />

[![Website](https://img.shields.io/badge/Website-medisafe--portal.vercel.app-4f5bd5?style=for-the-badge&logo=googlechrome&logoColor=white)](https://medisafe-portal.vercel.app)
[![Patient Login](https://img.shields.io/badge/Patient-Login-d4a843?style=for-the-badge&logo=googleclassroom&logoColor=white)](https://medisafe-portal.vercel.app/login)
[![Register](https://img.shields.io/badge/New_Account-Register-0f766e?style=for-the-badge&logo=bookstack&logoColor=white)](https://medisafe-portal.vercel.app/register)

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?style=flat-square&logo=flask&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/Flask--SQLAlchemy-3.1-D71F00?style=flat-square&logo=sqlalchemy&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white)
![Vercel](https://img.shields.io/badge/Deployed_on-Vercel-000000?style=flat-square&logo=vercel&logoColor=white)

<br />

[✨ Features](#-features) •
[🧱 Tech Stack](#-tech-stack) •
[🚀 Quick Start](#-quick-start) •
[⚙️ Configuration](#%EF%B8%8F-configuration) •
[☁️ Deploy](#%EF%B8%8F-deploy-to-vercel) •
[🛠️ Maintenance](#%EF%B8%8F-data--maintenance)

</div>

---

## 🌐 Live Links

| | Page | URL |
|:-:|---|---|
| 🏠 | **Home** | <https://medisafe-portal.vercel.app> |
| ✨ | **Features** | <https://medisafe-portal.vercel.app/features> |
| 🧭 | **How it works** | <https://medisafe-portal.vercel.app/how-it-works> |
| 🔐 | **Log in** | <https://medisafe-portal.vercel.app/login> |
| 📝 | **Register** | <https://medisafe-portal.vercel.app/register> |

> [!IMPORTANT]
> MediSafe is an information tool. It does not replace a doctor or pharmacist, and it never suggests starting,
> stopping or switching a medicine.

---

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### 📄 Prescriptions
- Upload a JPG, PNG or PDF, or type the medicines in
- Review what was read before confirming it
- Download a PDF prescription report

</td>
<td width="50%" valign="top">

### 🛡️ Safety Checks
- Every pair across several prescriptions, plus risks that only appear
  when three or more medicines are combined
- Duplicate ingredient, same drug class, liver-enzyme (CYP) and
  QT (heart rhythm) warnings
- Allergy and condition warnings, with a PDF safety report

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 💰 Medicines & Prices
- Search medicines and read their information
- Compare equivalent brands by unit price
- Estimate what a course will cost, with price history

</td>
<td width="50%" valign="top">

### ⏰ Daily Care
- Today's schedule, reminders and notifications
- Progress calendar of the doses taken
- Assistant with voice questions, and a Bangla (বাংলা) interface

</td>
</tr>
</table>

### 🔒 Safety rules built into the code

- **Nothing invented.** Schedules, durations and meal timing are taken only from explicit notation
  (`1+0+1`, `7 days`, `after meal`). Anything else stays blank and is shown as
  "Duration not specified in prescription."
- **Uncertain lines are never swapped.** Unmatched names, or brands with several forms (for example capsule
  and injection), are flagged. The original text is shown, and the patient must tick "I've checked it"
  before confirming.
- **No data is not safe.** Interaction results are graded high / moderate / low / duplicate / mentioned in
  monograph / no data. Model estimates are labelled "Model estimate (not verified)" and never override
  a verified grade.
- **Daily totals and food are sourced.** Each ingredient's daily total (from explicit schedules only) is
  compared with a published maximum, and food/drink records are listed, only when a limit or record with a
  source exists. Otherwise the report says "no data".
- **Group risks are rule-based and cited.** The "medicines that add up together" check (kidney injury,
  breathing, serotonin, bleeding, potassium, QT) comes from
  [`backend/app/data/combination_rules.json`](backend/app/data/combination_rules.json); each rule names its
  published source, and the QT list holds only medicines whose own FDA label warns about QT prolongation, with
  a link to that label. Only these groups are checked, so no finding never means a combination is safe.
- **Condition warnings quote the medicine.** A recorded condition is matched against what the medicine itself
  says about who should not take it: the imported monograph, otherwise the product's own label, quoted with its
  source. Advice filed under "precautions" rather than "who should not take it" is not flagged.
- **Nothing is auto-logged.** A reminder never marks a dose as taken.
- **Prices are labelled.** Every price shows its source and date, demo prices are badged DEMO, and none is
  shown as a live price.

---

## 🧱 Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | Next.js 16 (App Router, static export), React 19, TypeScript, Tailwind CSS 4, lucide-react, SWR |
| **Backend** | Flask 3 + Flask-SQLAlchemy, Python 3.10+ |
| **Database** | SQLite locally (pre-seeded file), PostgreSQL (Neon) on Vercel |
| **Live medical data** | DDInter, OpenFDA, RxNav, DailyMed |
| **AI** | OCRia-nano-1 (server-side OCR, no key); optional Gemini vision or LlamaParse for handwriting; free Gemini for the assistant |
| **PDF generation** | ReportLab |
| **Security** | scrypt password hashing, `HttpOnly` session cookies, per-minute rate limits |
| **Hosting** | Vercel (one project, `api/index.py`) |

**Why Flask instead of Next.js API routes + Prisma?** The project already had a tested Flask backend, the
real datasets and the Python ML models. The team kept that backend and rebuilt the frontend in Next.js.
Flask serves the exported frontend from the same origin, so login cookies work without CORS and
deployment stays a single Vercel project. AI details: [`docs/AI_INTEGRATION.md`](docs/AI_INTEGRATION.md).

---

## 📁 Project Layout

```text
medisafe/
├── web/                      Next.js frontend
│   ├── app/(public)/         Landing, features, how-it-works, about
│   ├── app/(auth)/           Login, register, forgot/reset password
│   ├── app/app/              Patient pages (dashboard, upload, review, prescriptions, …)
│   ├── components/           Design system, layout, medicine, prescription, schedule, marketing
│   └── lib/                  API client, types, hooks, i18n (English/বাংলা), OCR helper
├── backend/
│   ├── app/                  Flask: auth, routes, prescriptions, schedule, interactions, safety, seed
│   │   ├── rx_parse.py       Conservative prescription text parsing
│   │   └── ai/               Prescription readers, catalogue text matching, live APIs
│   ├── instance/medisafe.db  Pre-seeded SQLite database
│   ├── tests/                pytest suite
│   └── run.py                Development server
├── api/index.py              Vercel entry point (same Flask app)
├── scripts/                  Browser tests, e2e smoke test, data import helpers
└── docs/                     API reference, schema.sql, SQL queries, AI integration, architecture
```

---

## 🚀 Quick Start

### Prerequisites

- 🐍 **Python 3.10** or newer
- 🟢 **Node.js 20** or newer

### 1️⃣ Set up the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env, then set SECRET_KEY
```

### 2️⃣ Build the frontend

```bash
cd ../web
npm install
npm run build                    # builds the static site into web/out
```

### 3️⃣ Run

```bash
cd ../backend
python run.py                    # http://127.0.0.1:5000 (API and built site)
```

> [!TIP]
> For hot reload, keep `python run.py` running, then run `cd web && npm run dev` and open
> <http://localhost:3000>. Next.js proxies `/api/*` to Flask (`BACKEND_URL`, see `web/.env.example`).

### 👤 Demo account

The bundled database includes one demo patient with sample allergies and conditions:
`demo@medisafe.test` / `Medisafe123`. Change or delete it before any real use.

---

## ⚙️ Configuration

The app uses **SQLite** by default. Use **PostgreSQL** in production. See
[`backend/.env.example`](backend/.env.example) for the full list.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signs session cookies. **Required in production**; must be the same on every instance. |
| `DATABASE_URL` | PostgreSQL connection string in production (SQLite file by default) |
| `SESSION_COOKIE_SECURE=1` | HTTPS deployments |
| `GEMINI_API_KEY` | Medicine assistant (free Gemini tier) |
| `LLAMA_CLOUD_API_KEY` | Optional handwriting reading with LlamaParse (free tier) |
| `PRESCRIPTION_VISION=gemini` | Optional handwriting reading with Gemini vision (also needs `GEMINI_API_KEY`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`, `APP_URL` | Registration codes and password-reset emails. **Required in production.** Locally, codes and links go to the server log. |
| `RATELIMIT_ENABLED=0` | Turns off the per-minute request limits (on by default) |

> [!CAUTION]
> Never commit secrets or `.env` files. The free tiers of these AI services are not meant for real patient data.

---

## 🛠️ Data & Maintenance

<details>
<summary><b>Demo catalogue and dataset imports</b></summary>

<br />

The bundled databases contain user accounts plus a 12-item **demo catalogue** of fictional brands and prices,
badged *DEMO* everywhere. The old bundled datasets and trained models were removed.

- **Schema changes are applied automatically** when the app starts, so pulling new code and restarting is enough.
- **Load your own dataset** (CSV schemas in [`docs/AI_INTEGRATION.md`](docs/AI_INTEGRATION.md)):
  ```bash
  python -m flask --app run import-catalog --products products.csv --generics generics.csv \
      --interactions interactions.csv --limits limits.csv --food food.csv --source "Dataset v1"
  ```
- **Demo catalogue:** `python -m flask --app run demo-data load` or `demo-data remove`.
- **Remove old reference data from an existing database** (user accounts, prescriptions and medicines are kept):
  ```bash
  DATABASE_URL="postgresql://..." python -m flask --app run clear-legacy-data --yes
  DATABASE_URL="postgresql://..." python -m flask --app run demo-data load
  ```
- **MedEx price sync** is off unless written authorization is recorded. See
  [`docs/MEDEX_INTEGRATION.md`](docs/MEDEX_INTEGRATION.md).
- **Rebuild the QT medicine list** from current FDA labels (openFDA, no key, ~15 minutes; writes
  `app/data/qt_label_evidence.json` with a label link and the sentence found for each medicine). Add names to
  re-check only those:
  ```bash
  cd backend && python scripts/build_qt_list.py [name ...]
  ```

</details>

<details>
<summary><b>Bangladesh medicine knowledge base</b></summary>

<br />

Real catalogue and interaction data, imported from the command line (raw files are downloaded, not committed):

```bash
cd backend
python ../scripts/data/download_sources.py      # BDDrugBank (Zenodo, MD5-checked), HF dataset, DDInter 2.0 -> data/raw/
flask --app run import-bddrugbank               # primary catalogue: 24,725 products + label text (re-runnable)
flask --app run import-hf-catalog               # supplementary; duplicates of BDDrugBank are superseded, not deleted
flask --app run import-ddinter                  # 160,235 DDInter 2.0 pairs + ingredient mapping (re-runnable)
flask --app run coverage-report                 # docs/DATA_COVERAGE_REPORT.md
```

No paid API is needed (the Oushodh adapter is disabled unless `ALLOW_PAID_PROVIDERS=1`). BDDrugBank is
CC BY 4.0 but derived from medex.com.bd, so its label text is flagged for licence review and the import refuses a
production database without `--licence-reviewed`. Prices are taken in order: the DGDA approved price
(`flask --app run import-dgda-prices`), otherwise the BDDrugBank snapshot, otherwise the pack size of the same
product from the older dataset, which is what keeps syrups and drops priceable (`carry-hf-prices`, also run by
`import-bddrugbank`). See [`docs/DGDA_PRICES.md`](docs/DGDA_PRICES.md). Listed prices from the dataset have no
date and are labelled as possibly outdated. No product is shown as registry-verified unless the DGDA registry was
checked and the reference recorded. Uncertain ingredient matches are not used until they are checked.

Details: [`docs/FREE_FIRST_DATA_REPORT.md`](docs/FREE_FIRST_DATA_REPORT.md) and
[`docs/PRIORITY_1_FINAL_REPORT.md`](docs/PRIORITY_1_FINAL_REPORT.md).

</details>

<details>
<summary><b>Where the information comes from</b></summary>

<br />

| Information | Source |
|---|---|
| Brands, prices, manufacturers | Imported dataset; otherwise the DEMO catalogue |
| Uses, side effects, warnings | Imported monographs if present, otherwise the live U.S. FDA label (OpenFDA), labelled as such |
| Interactions | Duplicate-ingredient and same-class rules, verified records (imported), live DDInter and OpenFDA |
| Maximum daily doses, food and drink | Imported records with their source; food sentences from the FDA label are quoted on Medicine information |
| Allergy and condition warnings | Your profile, matched against ingredients, drug class and allergy groups; conditions against the monograph's contraindications, otherwise the product label's, quoted with its source |
| Medicines that add up together | `app/data/combination_rules.json`: BMJ 2013 (triple whammy), NEJM 2005 (serotonin), FDA safety communications (opioids, gabapentinoids), FDA/DailyMed labels (bleeding, potassium) |
| QT (heart rhythm) list | U.S. FDA labels via openFDA, public domain: listed only when the label's own warning sections mention QT prolongation; domperidone from the EMA 2014 review |

</details>

<details>
<summary><b>Security</b></summary>

<br />

- Passwords are hashed with scrypt. Login locks after 5 failures in 15 minutes. Password-reset tokens are
  one-time, hashed and valid for 30 minutes; the response never reveals whether an account exists.
- Session cookies are `HttpOnly` and `SameSite=Lax` (`Secure` when configured). There's no hardcoded secret.
- Every patient query is filtered by the logged-in user. There is no admin panel or admin API (removed
  2026-12-15).
- Uploads are limited to PDF/JPG/PNG up to 10 MB and verified by file signature. They're stored privately and
  served only to the owner with `no-store` caching.
- Per-minute rate limits on sign-in (20), AI reading (10), uploads (15), reports and price estimates (20) and
  other writes (120). Over the limit: HTTP 429 with `Retry-After`.

</details>

<details>
<summary><b>Documentation</b></summary>

<br />

| File | What it is |
|---|---|
| [`docs/API.md`](docs/API.md), [`docs/openapi.json`](docs/openapi.json) | Every API endpoint. Generated: `flask --app run export-api-docs` |
| [`docs/schema.sql`](docs/schema.sql) | All tables as plain SQL (PostgreSQL). Generated: `flask --app run export-schema` |
| [`docs/SQL_QUERIES.md`](docs/SQL_QUERIES.md) | The main queries the app runs |
| [`docs/AI_INTEGRATION.md`](docs/AI_INTEGRATION.md) | CSV schemas and how new datasets and models plug in |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Architecture and ER diagram |

A pytest test fails if `schema.sql` or `API.md` is out of date, so regenerate them after changing models or routes.

</details>

---

## ✅ Validation

```bash
cd backend && python -m pytest -q
cd ../web && npm run lint && npx tsc --noEmit && npm run build
cd .. && python scripts/e2e_smoke.py        # with the server running
```

<details>
<summary><b>Browser tests (headless Chrome)</b></summary>

<br />

They create accounts, upload files and change prices, so run them against a test server on a **copy** of the
database:

```bash
cp backend/instance/medisafe.db /tmp/test.db
DATABASE_URL=sqlite:////tmp/test.db PORT=5002 python backend/run.py > server.log 2>&1 &
cd scripts && npm install
export BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db
node ui_test.mjs ../server.log
node price_ui_test.mjs
node safety_ui_test.mjs
node features_ui_test.mjs         # run after price_ui_test: it changes a demo price
node a11y_test.mjs                # WCAG 2.1 AA check (axe-core)
node bangla_ui_test.mjs           # every page in Bangla; lists English left on screen
node knowledge_ui_test.mjs        # real catalogue + DDInter labels
```

**Live site check** (one throwaway account, deleted at the end):

```bash
BASE=https://medisafe-portal.vercel.app node scripts/live_test.mjs
```

Set `CHROME_PATH` if Chrome isn't in the default Windows location. Screenshots go to `test-output/`.

</details>

---

## ☁️ Deploy to Vercel

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new)

1. Import this repository into Vercel with the **repository root** as the project root.
2. `vercel.json` builds the frontend, and `api/index.py` serves the API and `web/out` from the same Flask app.
3. Add a Postgres database (Storage tab), which sets `DATABASE_URL`.
4. Set `SECRET_KEY`, `SESSION_COOKIE_SECURE=1` and the `SMTP_*` variables.
5. If the database still holds the old catalogue, run `clear-legacy-data --yes` and `demo-data load` against it.
6. Deploy, then open `/api/health`. It should report `"persistent_storage": true`.

> [!TIP]
> On the first preview deployment, open a page under `/app/` and check that the frontend loads, not the
> "frontend has not been built" message.

---

## 🚧 Known Limitations

- [ ] Handwritten prescriptions need one of the optional AI readers
- [ ] Daily-dose and food checks need imported limit and food records (none are bundled)
- [ ] Browser notifications appear only while MediSafe is open in a tab (no push server)
- [ ] Bangla text shows as "?" in PDF reports, and the reports stay in English
- [ ] The dedicated MediSafe AI models (interaction risk, name recognition) are not connected yet
- [ ] The QT list covers only medicines whose FDA label warns about QT prolongation, so some known ones
      (escitalopram, amitriptyline, metoclopramide) are missing; the complete list (CredibleMeds) needs a licence
- [ ] About 2,900 liquids and creams still have no usable pack size, so they show "Price unavailable"

---

## 📜 License and Acknowledgements

- **Code:** MIT, for academic and research use.
- **Data:** BDDrugBank CC BY 4.0 (MedEx-derived, under review); HF dataset CC BY 2.0; DDInter 2.0
  CC BY-NC-SA 4.0 (non-commercial).
- **Live services:** DDInter (Computational Biology & Drug Design Group, SCBDD); OpenFDA, DailyMed and RxNav are
  public U.S. government services.

---

<div align="center">

**MediSafe** · Understand your medicines. Use them safely.

<sub>Built with Flask and Next.js, deployed on Vercel</sub>

[⬆ Back to top](#-medisafe)

</div>
