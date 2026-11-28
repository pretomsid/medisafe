# Priority 1 — Milestone 0: Repository audit

Audited 2026-11-29 on branch `redesign/nextjs-frontend` at commit `39dd0df`. Everything here was checked against the
code, not only the documentation. Nothing was changed in M0 apart from this document and `.gsd/SPEC.md` /
`.gsd/ROADMAP.md`.

## 1. Stack (as implemented)

| Layer | Implementation |
|---|---|
| Frontend | Next.js 16 static export (`web/`), React 19, TypeScript, Tailwind 4, SWR. Served by Flask from `web/out`. |
| Backend | Flask 3 + Flask-SQLAlchemy (`backend/app/`), one app factory, 10 blueprints, 89 `/api` endpoints (`docs/API.md`). |
| Database | SQLite locally (`backend/instance/medisafe.db`), PostgreSQL on Neon in production (`DATABASE_URL`). Tables are created by `db.create_all()`; new columns are added on start-up by `_add_missing_columns()` (`backend/app/__init__.py`). There is no migration tool. |
| Deployment | Vercel: `api/index.py` (Flask), Python packages from `pyproject.toml`, frontend built by `vercel.json`. |
| Live services | DDInter (live web lookups), OpenFDA labels, RxNav, DailyMed (`backend/app/ai/live_api.py`). Optional Gemini / Claude prescription reader and assistant. |

## 2. Database schema today (20 tables, `docs/schema.sql`)

Catalogue and clinical data:

| Table | Purpose | Relevant columns |
|---|---|---|
| `product` | Medicine catalogue (brand level) | brand, generic (text, "A + B"), strength, form, maker, type, price, package (free text), source, source_id, price_source, price_updated, is_demo |
| `generic` | Ingredient monograph | name, name_key (lower case), drug_class, therapeutic_class, indication(_text), pharmacology, side_effects, precautions, contraindication_text, interaction_text, pregnancy, storage, source |
| `price_record` | Price history | product_id, price, package, unit_price, unit, source, price_date, created |
| `known_interaction` | Verified interaction records | generic_a, generic_b (sorted, lower case), severity, text, source |
| `ingredient_limit` | Published max daily dose | ingredient, max_daily_mg, source, note |
| `food_interaction` | Food/drink records | ingredient, food, severity, advice, source |

Patient and platform tables (must never be touched by imports): `user`, `record`, `prescription`,
`prescription_item` (has `product_id` → product, SET NULL), `medication`, `dose_log`, `notification`, `activity`,
`password_reset_token`, `data_report` (`product_id` → product), `audit_log`, `search_log`, `site_content`,
`rate_counter`.

**Gaps for Priority 1:** no ingredient-level table (ingredients exist only inside `product.generic` text), no
per-ingredient strength, no synonym table, no import history, no registry-verification fields, no record-level
provenance (`source` is a short label), interaction records have no mechanism / management / external id.

## 3. Current data

- Catalogue: the 12-product DEMO set (`seed.DEMO_PRODUCTS`, `is_demo=True`), 0 monographs, 0 interaction records,
  0 dose limits, 0 food records (local database; Neon is also empty: live `/api/catalog?q=DEMO` returned nothing on
  2026-11-29).
- The previous datasets and models were removed earlier at the user's request (`docs/AI_INTEGRATION.md`).

## 4. Medicine, interaction and import code paths

| Area | Where | Notes |
|---|---|---|
| Catalogue search | `GET /api/catalog` (`routes.py`) | ILIKE on brand, generic, maker; prefix matches first; logs search terms anonymously |
| Medicine detail | `GET /api/catalog/<id>` | product + monographs of each generic in `product.generic` |
| Equivalent brands | `GET /api/alternatives/<id>` | same generic text, strength, form, type; per-unit price via `pricing.normalized_price` |
| Medicine information | `GET /api/medicine-info` | local monograph + live OpenFDA label + food records |
| Prescription matching | `routes._catalog_match`, `ai/text_match.py` | brand name → product; ambiguous matches flagged for review |
| Price estimate | `POST /api/prices/estimate` (`prices.py`) | quantity only from explicit schedule × duration |
| Price history | `GET /api/prices/history/<id>` | `price_record` rows |
| Interaction check | `interactions.check_pair`, `POST /api/interactions/check`, `/report`, `/report.pdf` | see §5 |
| Import | `seed.py`: `SCHEMAS`, `IMPORTERS`, CLI `import-catalog`; admin `POST /api/admin/import` (CSV upload ≤ 20 MB per file, 10 MB request limit in config) | generic MediSafe CSV schemas, not the HF schema |
| Demo data | `seed.load_demo_data` / `remove_demo_data`, CLI `demo-data`, admin `POST /api/admin/demo-data` | |
| Admin catalogue | `admin.py` products, generics, manufacturers, interactions, limits, food, reports, audit | every change audit-logged |

## 5. Interaction engine today (`backend/app/interactions.py`)

Order of evidence in `check_pair(a, b)`:

1. **Duplicate ingredient** (rule): any shared ingredient string → category `duplicate`, and the function
   **returns immediately**.
2. **Verified local records**: `KnownInteraction` for **every** ingredient pair (combinations are expanded).
3. **Live DDInter** (when `live=True`): tries ingredient pairs and **stops at the first pair with a result**.
4. **Same drug class** (`Generic.drug_class`), **documented** (monograph mentions), **predicted** (no model
   registered).
5. Nothing found → `unknown`, shown as "No data", never "safe".

**Gaps found:**

- Ingredients are compared as raw lower-case strings (`"cloxacillin sodium"`). There is no salt / moiety handling and
  no synonym mapping, so `paracetamol` will not meet DDInter's `acetaminophen`, and a salt form won't meet the base
  name.
- Step 1 returning early means a combination that shares one ingredient never reports interactions between its
  *other* ingredients.
- Step 3 reports only the first live hit, so a combination with two interacting ingredient pairs shows one.
- When the live call fails, the result is the same as "no record"; the user isn't told the source was unavailable.
- Conflicting sources are reduced to the highest severity; the individual source lines are listed in `verified`,
  but there is no explicit conflict flag.

## 6. Safety rules already enforced (to keep)

No invented doses or durations; "no data" never shown as safe; model estimates never override verified records
(`test_future_model_hook_never_overrides_verified_severity`); uncertain prescription lines are flagged, never swapped; prices are labelled
as listed, not live; brand switching is information only; every monograph section shows its source; admin changes
are audit-logged; patients get 403 on admin APIs; per-minute rate limits.

## 7. Test coverage

- `backend/tests/test_api.py`: 77 pytest tests (auth, ownership, uploads, parsing, interactions incl. combinations
  and duplicates, safety screening, prices, PDFs, admin CRUD + audit, rate limits, generated-docs sync).
- Browser suites in `scripts/`: `ui_test` (65), `price_ui_test` (14), `safety_ui_test` (15), `features_ui_test` (12),
  `a11y_test` (29), `bangla_ui_test` (47), `live_test` (30, production-safe), plus `e2e_smoke.py` (29 API checks).
- No tests yet for a real-size catalogue, ingredient normalization, or offline interaction fallback.

## 8. Blockers and risks

| # | Item | Impact | Handling |
|---|---|---|---|
| B1 | **Oushodh** needs a paid key ($5/month+) | No live DGDA-listed flag or current prices | Adapter built and tested against the documented schema; disabled until `OUSHODH_API_KEY` is set (user decision) |
| B2 | **DGDA/OCL registry** returned HTTP 502 on 2026-11-29 | Cannot mark products "verified by official registry" | Retry in M1; verification workflow stores ref + date only from a real registry match; manual admin verification with a reference |
| B3 | **DDInter 2.0 licence** CC BY-NC-SA 4.0 | Non-commercial only, ShareAlike | User confirmed MediSafe is non-commercial; attribution + licence shown with every record |
| B4 | **DDInter download** covers 8 ATC groups (A, B, D, H, L, P, R, V) only; no drug–food / drug–disease files offered | Coverage gaps (e.g. no cardiovascular "C", anti-infective "J", nervous system "N" files listed) | Measure overlap in M1; keep live DDInter as a cross-check; never infer full coverage |
| B5 | **HF dataset** has no provenance, update date, monographs or separate price column | Prices are of unknown date; no clinical text | Prices stored as "date unknown", marked stale; no monograph text invented |
| B6 | **`backend/instance/medisafe.db` is tracked in git** and holds real accounts | Importing 21k products would put a large DB with personal data into commits | Do not commit the database after imports; recommend untracking it (needs the user's decision) |
| B7 | **Vercel limits** (request size, function time) | A 21k-row import through the admin upload may time out | Imports run from the CLI (`flask import-hf-catalog`) against the target database |
| B8 | **Neon production data** | Must not be overwritten | Local only in Priority 1; Neon import is a separate, approved step |

## 9. What will change (summary of the approved plan)

New: `backend/app/normalize.py`, `backend/app/sources/{oushodh,dgda}.py`, tables `product_ingredient`,
`ingredient_synonym`, `import_run`; new columns on `product`, `known_interaction`, `price_record`; importers for the
HF catalogue and DDInter 2.0; admin import history and review queues; verification / freshness labels in the UI;
data scripts in `scripts/data/`. Existing endpoints are extended, not replaced. See `.gsd/SPEC.md` and
`.gsd/ROADMAP.md`.
