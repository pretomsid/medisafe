# Priority 1 — Milestone 1: Data audit

Measured on 2026-11-29 from the downloaded files. Reproduce:

```bash
python scripts/data/download_sources.py        # files + data/raw/MANIFEST.json (sizes, SHA-256, retrieval time)
python scripts/data/audit_catalog.py           # Hugging Face catalogue
python scripts/data/audit_ddinter.py           # DDInter 2.0 + overlap with the catalogue
```

Raw files live in `data/raw/` and are not committed (size and licences). Numbers marked *estimate* are planning
figures, not final results.

## Summary

| Source | Status | Records | Licence | Usable for |
|---|---|---|---|---|
| Hugging Face `all-Bangladeshi-medicines` | ✅ downloaded (revision `9f2cde1`, 3,843,823 bytes, SHA-256 `fa076728…`) | 21,714 products | CC-BY-2.0 | Catalogue: brands, generics, strengths, forms, manufacturers, listed prices (date unknown) |
| DDInter 2.0 downloads | ✅ 8 files, 13.1 MB | 222,383 rows → 160,235 unique drug pairs | CC BY-NC-SA 4.0 (non-commercial) | Local interaction severity (Major / Moderate / Minor / Unknown) |
| Oushodh API | ⚠️ documented, needs a paid key | 59,326 medicines (per their site) | Terms: store and sync allowed, no resale; keep IDs | DGDA-listed flag, current MRPs, monographs (when a key is added) |
| DGDA / OCL registry | ❌ HTTP 502 on all endpoints (checked twice on 2026-11-29) | — | unknown | Not available; verification workflow will wait for it |

## 1. Hugging Face catalogue (`data/raw/hf/medicine.csv`)

### Schema

| Column | Type | Missing | Notes |
|---|---|---|---|
| `brand id` | integer | 0 | unique for all 21,714 rows → stable source record id |
| `brand name` | text | 0 | 13,931 distinct names (one brand often has several strengths/forms) |
| `type` | text | 0 | `allopathic` 21,363 · `herbal` 351 → the two can be told apart |
| `slug` | text | 0 | **not unique**: 111 slugs repeat (123 extra rows) |
| `dosage form` | text | 0 | 112 distinct values (e.g. Tablet 9,329, Capsule 1,998, Powder for Suspension 1,004, Syrup 1,002, IM/IV Injection 610, "Tablet (Enteric Coated)" 307) |
| `generic` | text | 2 | "A + B + C" for combinations; 1,662 distinct strings |
| `strength` | text | 849 | free text, e.g. `500 mg`, `4 mg/5 ml`, `(10 mg+30 mg+1.25 mg)/5 ml`, `5%`, `4 billion/sachet` |
| `manufacturer` | text | 0 | 232 distinct; no spelling-variant groups found with a simple normalisation |
| `package container` | text | 42 | free text with all prices, e.g. `Unit Price: ৳ 5.98,(100's pack: ৳ 598.00),` |
| `Package Size` | text | 7,779 | repeats the pack part of `package container`, e.g. `(5's pack: ৳ 142.15)` |

### Provenance

The file has **no source column, no update date and no description**; the dataset card is empty apart from the
licence. `brand id` and `slug` are the only identifiers. The dataset is therefore recorded as "Hugging Face
all-Bangladeshi-medicines (CC-BY-2.0)", **not** as an official or DGDA registry, and its prices as **date unknown**.

### Duplicates

| Key | Repeated keys | Extra rows |
|---|---|---|
| `brand id` | 0 | 0 |
| identical rows | 0 | 0 |
| `slug` | 111 | 123 |
| brand + strength + form + manufacturer | 65 | 66 |
| every column except `brand id` | 6 | 6 |

Examples: `Isabgul Plus` (ids 31649 and 29376, same maker and strength); `Albutein 5%` from two different
manufacturers sharing a slug. Rows are imported by `brand id` (no data lost); suspected duplicates go to the admin
review queue instead of being merged automatically.

### Ingredients and combinations

- 17,944 single-ingredient products, **3,770 combination products**.
- **1,685 distinct ingredient names** after splitting on `+`; 367 contain a salt or hydrate word (`metformin
  hydrochloride`, `amoxicillin trihydrate`, `pantoprazole sodium sesquihydrate`).
- Some names carry extra text: `calcium carbonate [elemental source]`, `colecalciferol [vitamin d3]`,
  `vitamin b1, b6 & b12`, `vitamin b complex` (a group, not one substance).
- 3 generic strings use `+` without spaces.
- 2 products have no generic at all (`Affrox`, `Pregcare`).

### Strengths

- 849 empty; 5,566 per volume or per container (`4 mg/5 ml`, `500 mg/vial`).
- 63 have no recognisable numeric strength (e.g. `8000 Anti-Xa IU/0.8 ml`, `12 lac units/vial`).
- 263 have a different number of strength values than ingredients (e.g. `500 mg+400 IU` is fine, but
  vitamin B-complex products list fewer values). For these, per-ingredient strength is left **unparsed**, never
  guessed.

### Prices (embedded in `package container`)

- Currency: Taka (৳, BDT). **No price date in the file.**
- 78 rows have no price; 0 rows have a zero price.
- 14,806 rows contain **several prices** (unit price plus pack price, or several pack sizes).
- What the existing parser (`backend/app/pricing.py`) can read as a comparable per-unit price:

| Normalised unit | Rows |
|---|---|
| per unit (tablet/capsule, "Unit Price") | 13,501 |
| per ml | 5,484 |
| per gm | 1,409 |
| per mg (vials priced by drug content) | 815 |
| per dose (inhalers, sprays) | 163 |
| per tablet (packs like "3 tablet combipack") | 78 |
| per IU | 65 |
| price present, unit not parsed (e.g. `4 billion sachet`, `Each soft gel capsule`) | 121 |
| no price | 78 |

Prices will be stored as "listed in the dataset, date unknown" and shown with an **"price may be outdated"** label.
They are never presented as current MRP or as official.

## 2. DDInter 2.0 (`data/raw/ddinter/*.csv`)

### Schema (all 8 files identical)

`DDInterID_A, Drug_A, DDInterID_B, Drug_B, Level` — no missing values.

**There are no mechanism, management or reference columns in the downloads.** Those exist only on DDInter's web
pages (the existing live lookup in `live_api.py` reads management and references there). Local records will
therefore store severity + source + licence, and show mechanism/management only when the live lookup provides it.

### Counts

| File (ATC group) | Rows |
|---|---|
| A — alimentary tract and metabolism | 56,367 |
| B — blood | 15,140 |
| D — dermatologicals | 25,681 |
| H — systemic hormones | 11,727 |
| L — antineoplastic and immunomodulating | 65,389 |
| P — antiparasitic | 5,492 |
| R — respiratory | 30,563 |
| V — various | 12,024 |
| **Total** | **222,383** |

- **160,235 unique drug pairs**; 62,148 rows repeat a pair across files (a pair appears in both drugs' groups).
- **No pair has conflicting levels** across files; no self-pairs.
- 1,939 unique DDInter drug ids; every id has one name and every name one id.
- Levels per unique pair: Moderate 96,675 · **Unknown 29,813** · Major 26,914 · Minor 6,833.
  "Unknown" stays unknown (an interaction is recorded but not graded); it is never shown as minor or safe.

### Coverage limits

- The published DDInter 2.0 figure is 302,516 DDI records; the downloads give 160,235 unique pairs. Only 8 ATC
  groups are offered as files (no C, G, J, M, N or S file), but a pair is filed under each drug's groups, so
  pairs of drugs from those groups do appear: spot checks found Amlodipine + Simvastatin (Major),
  Ciprofloxacin + Warfarin (Major), Omeprazole + Clopidogrel (Major) and Warfarin + Acetylsalicylic acid (Major).
  Amlodipine + Ciprofloxacin has no row. **Which records are missing from the download cannot be determined from
  the files**, so a missing local record is always reported as "no record", and the live DDInter lookup stays as
  a cross-check.
- DDInter names some drugs differently from Bangladeshi labels: aspirin is `Acetylsalicylic acid`, paracetamol is
  `Acetaminophen` (85 rows in file A alone) — handled by the synonym table.
- No drug–food, drug–disease or therapeutic-duplication files are offered on the download page.

### Overlap with the catalogue (*estimate*, lower-case and salt-word stripping only)

| | Count |
|---|---|
| Catalogue ingredient names | 1,685 |
| Exact name in DDInter | 516 |
| Match after dropping a salt word (`metformin hydrochloride` → `metformin`) | 208 |
| Not matched yet | 961 |
| Products whose every ingredient matched | 11,768 of 21,714 |

Most frequent unmatched names show what the normalisation layer (M2) must handle:

- **Synonyms:** `paracetamol` (353 products; DDInter uses *acetaminophen*), `colecalciferol [vitamin d3]`.
- **Salts and esters the simple rule misses:** `cefuroxime axetil`, `ketorolac tromethamine`, `olmesartan medoxomil`,
  `cefpodoxime proxetil`, `pantoprazole sodium sesquihydrate`, `levofloxacin hemihydrate`,
  `tiemonium methylsulphate`.
- **Groups / non-specific names:** `vitamin b complex`, `vitamin b1, b6 & b12`, `vitamin c`, `zinc`.
- **Not in DDInter at all** (likely): `cephradine`, `domperidone`, `etoricoxib`, `aceclofenac`, `doxophylline`.
  These will stay "no interaction data" — not safe.

Salt/ester mapping changes the active moiety only when the rest of the name is a known DDInter drug, and every
non-exact mapping is graded (normalized / synonym / candidate) so admins can review it.

## 3. Oushodh API (from its OpenAPI 1.0.1 spec, saved to `data/raw/oushodh/openapi-1.0.1.json`)

- Base `https://api.oushodh.dev`, bearer key starting `oush_`, read-only JSON. `/v1` only gains fields.
- `GET /v1/meta`, `GET /v1/medicines` (`limit` 1–500, default 100; `cursor`; `updated_since`; `q`),
  `GET /v1/medicines/search` (`q`, `limit`), `GET /v1/medicines/{ref}`, `GET /v1/images/{file}`.
- `Medicine`: id, uuid, brand, product_name, generic_name, strength, dosage_form, manufacturer, medicine_type, unit,
  size, price, price_per, price_source, `prices` (all MRPs: currency `BDT`, unit, sizes, strip, packs), unit_prices,
  source_url, **last_updated**, **dgda_listed**. `MedicineDetail` adds a `monograph` (indications, composition,
  pharmacology, dosage, interactions, contraindications, side effects, pregnancy/lactation, precautions, overdose,
  storage, source) or `null`.
- Errors: `{"error": {"code", "message"}}`; 429 `rate_limited` / `quota_exceeded` with `Retry-After`.
- Plans: Developer $5/month (60 req/min, 50k/month). **No key available → adapter built and disabled** (owner's
  decision).

## 4. DGDA registry

All four URLs (`fhir.dghs.gov.bd` ValueSet page and JSON, `tr.ocl.dghs.gov.bd` collection, `api.tr.ocl.dghs.gov.bd`)
returned **HTTP 502 Bad Gateway** on 2026-11-29 (two attempts, hours apart). Nothing about its contents, size,
licence or access method could be verified. Consequences:

- No product is marked "verified by official registry" in Priority 1 unless the registry becomes reachable.
- The adapter (`backend/app/sources/dgda.py`) will check availability and report "unavailable" honestly.
- Oushodh's `dgda_listed` (once a key is added) is shown as **"Listed as DGDA-registered by Oushodh"**, a separate,
  weaker label.

## 5. Decisions taken from this audit

1. Import key: `brand id` (unique). Slug and brand/strength/form/maker duplicates go to review, not merged.
2. Ingredients are stored per product (`product_ingredient`), keeping the original text and the normalised name.
3. Per-ingredient strength only when the counts line up; otherwise kept as the original strength text.
4. Prices stored with source and **unknown date**, labelled possibly outdated; several prices per row kept in the
   price record's pack text.
5. DDInter severity mapping: Major → high, Moderate → moderate, Minor → low, Unknown → "recorded, severity not
   graded" (a new state shown to patients as *interaction recorded, severity unknown*, never safe).
6. Herbal products (`type = herbal`, 351) are kept and labelled; DDInter has little data for them.
