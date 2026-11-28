# Priority 1 — Final report: Bangladesh Medicine Knowledge Base & Clinical Data Integration

Branch `redesign/nextjs-frontend`, 2026-11-29. Every number below was measured on the local development database or
the downloaded files unless marked otherwise. Companion documents: `docs/PRIORITY_1_AUDIT.md` (M0),
`docs/PRIORITY_1_DATA_AUDIT.md` (M1), `.gsd/SPEC.md`, `.gsd/ROADMAP.md`.

## 1. Original architecture

Next.js 16 static export served by a Flask 3 + SQLAlchemy backend (SQLite locally, PostgreSQL on Neon in
production, Vercel deployment). The catalogue was a 12-product fictional DEMO set; there were no monographs and no
stored interaction records. Interaction checks used a duplicate-ingredient rule, admin records and live DDInter /
OpenFDA lookups. Ingredients existed only inside the product's `generic` text.

## 2. Changes made (summary)

- Reproducible download + audit of the source datasets (raw files kept out of git, SHA-256 manifest).
- A normalization layer (combination splitting, salt/moiety, spelling, verified synonyms, graded matching).
- A duplicate-safe importer for the HF catalogue with per-ingredient rows, provenance and import history.
- Local DDInter 2.0 records with ingredient mapping, used for every ingredient pair of every medicine.
- Interaction engine: combinations fully expanded, duplicates by moiety/synonym, admin records before DDInter,
  conflicting sources shown side by side, DDInter "Unknown" kept as *recorded, not graded*, live-source failures and
  uncertain ingredient matches reported.
- Oushodh adapter (disabled without a key) and DGDA registry status + verification rules.
- Patient UI labels (registry status, price freshness, ingredient match, source/licence) and an admin data-review
  page (sources, import history, ingredient matches, duplicates, prices, verification), all in English and Bangla.
- Bug fixed on the way: the prescription reader produced two medicines from one line when one brand name contains
  another (e.g. *DEMO Paramol* / *Paramol*, *Napa Extra* / *Napa*).

## 3. New modules

| Module | Purpose |
|---|---|
| `backend/app/normalize.py` | Name, salt, strength and dosage-form normalization; graded ingredient matching; duplicate key |
| `backend/app/catalog_import.py` | `flask import-hf-catalog` (duplicate-safe, transactional, `--dry-run`) |
| `backend/app/ddinter_import.py` | `flask import-ddinter`, `flask map-ingredients` |
| `backend/app/sources/oushodh.py` | Oushodh API client and `flask sync-oushodh` |
| `backend/app/sources/dgda.py` | DGDA registry availability check and verification rules |
| `backend/app/knowledge.py` | Provenance/verification for medicine pages; admin review and source-status endpoints |
| `scripts/data/download_sources.py`, `audit_catalog.py`, `audit_ddinter.py` | Download with manifest; data-quality audits |
| `web/components/medicine/provenance.tsx` | Verification, price-freshness, ingredient and source labels |
| `web/app/admin/data-review/page.tsx` | Admin data sources & review |
| Tests | `test_normalize.py`, `test_catalog_import.py`, `test_ddinter_and_interactions.py`, `test_sources.py`, `test_knowledge_api.py`, `scripts/knowledge_ui_test.mjs` |

## 4. Updated modules

`models.py` (new tables `product_ingredient`, `ingredient_synonym`, `import_run`; provenance and registry columns on
`product`; mapping columns on `generic`; external id / licence / mechanism / management columns on
`known_interaction`; currency and kind on `price_record`), `__init__.py` (indexes on existing tables, new CLI and
blueprint), `interactions.py`, `ai/live_api.py` (failure tracking), `ai/text_match.py` (one medicine per line),
`routes.py` (ingredient search, medicine extras, name-only generics not shown as monographs), `pricing.py`,
`api_doc.py`, frontend types, interaction checker, medicine page, search rows, admin menu, Bangla dictionary.

## 5. Dataset statistics (measured)

| | Value |
|---|---|
| HF CSV rows | 21,714 (revision `9f2cde1`, SHA-256 `fa0767285719…`) |
| Distinct manufacturers / dosage forms / ingredient names | 232 / 112 / 1,685 |
| Allopathic / herbal | 21,363 / 351 |
| Combination products | 3,770 |
| DDInter 2.0 files / rows / unique pairs / drugs | 8 / 222,383 / 160,235 / 1,939 |
| DDInter levels (unique pairs) | Major 26,914 · Moderate 96,675 · Minor 6,833 · Unknown 29,813 |

## 6. Dataset quality findings

- HF: no source column, no update date, no monographs, prices only inside free text (14,806 rows hold several
  prices), 849 empty strengths, 263 strengths that don't line up with the ingredient count, 2 rows without a
  generic, 111 repeated slugs, 65 brand+strength+form+maker duplicate groups.
- DDInter downloads: five columns only — **no mechanism, management or references**; no conflicting levels between
  files; drug–food / drug–disease files are not offered.
- Full details: `docs/PRIORITY_1_DATA_AUDIT.md`.

## 7. Imported medicine counts (local database)

| | Value |
|---|---|
| Products imported (HF) | **21,712** (2 rows skipped: no generic — Affrox, Pregcare) |
| Ingredient rows | 26,433 (24,510 with a per-ingredient strength) |
| Ingredients (generic rows, name only) | 1,685 |
| Price records | 21,670 (`listed_dataset`, date unknown) |
| Re-import | second run: 0 new, 0 updated, 21,712 unchanged |
| DEMO products | 12 still present (removal waits for the owner's confirmation) |
| Patient data | unchanged (5 accounts; imports never touch patient tables) |

## 8. Duplicate counts

65 groups (66 extra rows) share brand, strength, form and manufacturer; 6 rows differ only in `brand id`. They are
imported as separate records and listed under *Admin → Data sources & review → Duplicates*; nothing was merged
automatically.

## 9. Ingredient matching (to DDInter 2.0 names)

| Grade | Ingredient names |
|---|---|
| exact | 516 |
| normalized (spelling, notes, salt separated) | 393 |
| verified synonym | 22 |
| candidate (needs admin review, not used) | 18 |
| unmatched | 736 |

**Products:** every ingredient matched for 16,425 (75.6%), some for 840, none for 4,447 of 21,712. The catalogue
refers to 749 distinct DDInter drugs.

Unmatched names are mostly substances DDInter doesn't list (e.g. cephradine is matched via *Cefradine*, but
domperidone, etoricoxib, aceclofenac, gliclazide, ambroxol are absent) and group names (*Vitamin B complex*,
*Multivitamin & Multimineral*). Their interactions are shown as **no data**, never as safe.

## 10. Verified medicine counts

**0 products are registry-verified.** All 21,712 are `unverified`, because the DGDA registry could not be reached
(§13) and no Oushodh key is configured. Admins can verify individual products with a registry reference.

## 11. DDInter records imported

160,235 unique pairs stored locally (`source = "DDInter 2.0"`, licence CC BY-NC-SA 4.0, external id
`DDInterA|DDInterB`, level as written). Re-import: 0 new, 160,235 unchanged. Spot checks against the files:
Warfarin + Acetylsalicylic acid = Major, Omeprazole + Clopidogrel = Major, Amlodipine + Simvastatin = Major.

## 12. Oushodh integration status

**Built and tested, not connected.** The adapter follows Oushodh's published OpenAPI 1.0.1 schema (cursor paging,
`updated_since`, 429 + `Retry-After`, errors), syncs into products and price history, and sets
`listed_oushodh` from `dgda_listed`. Without `OUSHODH_API_KEY` it reports *not configured* and makes no calls.
Tests replace only the HTTP layer with payloads shaped by the documented schema. **Not tested against the real API**
(needs a paid plan, from $5/month).

## 13. DGDA verification status

**Blocked.** `fhir.dghs.gov.bd` and `tr.ocl.dghs.gov.bd` returned HTTP 502 on every check (2026-11-29). The
registry's contents, size, access method and licence could not be verified, so no query format was guessed. The
adapter reports availability; `verified_registry` can only be set with a registry reference (admin workflow, audit
logged). Oushodh's flag is shown separately as *Listed as DGDA-registered (Oushodh)*.

## 14. New backend endpoints (98 in total, see `docs/API.md`)

| Endpoint | Access |
|---|---|
| `GET /api/catalog?ingredient=` (new filter) | Logged in |
| `GET /api/catalog/<id>` now adds `ingredients`, `provenance`, `verification`; every product has `price_status`, `dgda_status` | Logged in |
| `GET /api/generics/<id>/brands` | Logged in |
| `GET /api/admin/import-runs` | Admin |
| `GET /api/admin/review/ingredients`, `PUT /api/admin/review/ingredients/<id>` | Admin |
| `GET /api/admin/review/duplicates`, `/review/prices`, `/review/verification` | Admin |
| `PUT /api/admin/products/<id>/verification` | Admin |
| `GET /api/admin/sources` | Admin |
| Interaction results add `records`, `conflict`, `mapping_uncertain`, `sources_unavailable` and the `ungraded` category | Logged in |

CLI: `import-hf-catalog`, `import-ddinter`, `map-ingredients`, `sync-oushodh`.

## 15. Frontend changes

- Medicine page: registry badge, "Price date unknown, may be outdated", ingredient list with per-ingredient strength
  and interaction-data status (available / potential match — review required / no data), source with licence.
- Search rows: undated or outdated price note.
- Interaction checker: records per ingredient pair with source and licence, conflict warning, "Potential match —
  review required", "External source unavailable", new *Interaction recorded, severity not graded* category.
- Admin: *Catalogue → Data sources & review* (Sources, Import history, Ingredient matches with accept/reject,
  Duplicates, Prices, Verification).
- All new text translated in `web/lib/bn.ts` (1,598 entries).

## 16. Testing results (run on 2026-11-29, local; browser tests on a copy of the database with the real data)

| Suite | Result |
|---|---|
| pytest | **113 passed** (was 77; 36 new) |
| ESLint, TypeScript, production build | clean |
| `ui_test` | 65/65 |
| `price_ui_test` | 14/14 |
| `safety_ui_test` | 15/15 |
| `features_ui_test` | 12/12 |
| `knowledge_ui_test` (new) | 16/16 |
| `a11y_test` (WCAG 2.1 AA, now 29 pages) | 30/30 |
| `bangla_ui_test` | 48/48 |
| `e2e_smoke.py` | 29/29 |

Two existing browser checks assumed a demo-only catalogue (a cheaper brand named *DEMO Feverin*; an empty generics
list); they now check the behaviour without naming catalogue contents. No check was removed.

**Not tested:** PostgreSQL (no local Postgres here — the code uses only portable SQLAlchemy constructs and the same
column-adding start-up step that already runs on Neon), the real Oushodh API, the DGDA registry, the production
deployment of these changes.

## 17. Known limitations

- Listed prices come from a dataset of unknown date; they are always labelled and never shown as current MRP.
- No clinical monograph text was imported (none of the sources provides it under a usable licence); medicine pages
  keep using the live OpenFDA label, labelled as U.S. text.
- DDInter downloads have no mechanism/management text and cover only part of the published 302,516 records; a
  missing record means "no data".
- 736 ingredient names (4,447 products) have no DDInter match; 18 candidates await admin review.
- `vitamin B complex`-type group names cannot be checked ingredient by ingredient.
- Interaction checks still run per pair in Python (about 1–10 ms per pair locally); fine for the 10-medicine limit.

## 18. Remaining blockers

1. DGDA registry unreachable (HTTP 502).
2. Oushodh needs a paid key.
3. Production (Neon) import needs the owner's approval and `DATABASE_URL`.
4. Removing the 12 DEMO products needs the owner's confirmation.
5. `backend/instance/medisafe.db` is tracked in git and holds real accounts; after the import it grew from 0.2 MB to 73 MB.
   It has **not** been committed. Untracking it is the owner's decision.
6. DDInter 2.0 licence is non-commercial (CC BY-NC-SA 4.0): fine for this academic project, a blocker for any
   commercial use.

## 19. How to run the updated application

```bash
cd backend && pip install -r requirements.txt
python ../scripts/data/download_sources.py           # data/raw/ (not in git) + MANIFEST.json
python ../scripts/data/audit_catalog.py               # optional: data-quality report
flask --app run import-hf-catalog --dry-run           # check first
flask --app run import-hf-catalog                     # 21,712 products; safe to re-run
flask --app run import-ddinter                        # 160,235 pairs + ingredient mapping; safe to re-run
flask --app run map-ingredients                       # after admin-reviewed synonyms
flask --app run sync-oushodh                          # only with OUSHODH_API_KEY set
python run.py                                         # http://127.0.0.1:5000
```

For production, run the same import commands with `DATABASE_URL` pointing at Neon (after approval).

## 20. Recommended next steps for Priority 2

- Use `ingredient_synonym` decisions and the candidate queue as labelled data for a medicine-name / ingredient
  matcher; keep the graded-match contract (model output = candidate, never accepted automatically).
- Plug an interaction-risk model in through `interactions.set_predictor`; it already can never override a verified
  record, and its results stay labelled as estimates.
- Any RAG / LLM work should retrieve from the source-attributed tables built here (`product`, `product_ingredient`,
  `known_interaction`, `price_record`) and cite the source and licence of each record.
- Re-check the DGDA registry and, if it becomes available, add a registry importer that sets `verified_registry`
  only on exact matches.
