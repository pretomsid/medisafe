# MediSafe data coverage report

Generated 2026-11-29T05:24:43 by `flask --app run coverage-report` from the database and the import history. Every number is a count of stored records; nothing is estimated.

## Sources and licences

| Source | Role | Where from | Licence / status |
|---|---|---|---|
| BDDrugBank v1.0.0 | Primary catalogue | Zenodo doi:10.5281/zenodo.20749707 (2025-09-27 MedEx snapshot) | CC BY 4.0 (deposit). Derived from medex.com.bd; rights to redistribute the underlying label text are not confirmed: flagged for human review, not imported into production. |
| Hugging Face all-Bangladeshi-medicines | Supplementary catalogue | huggingface.co/datasets/Mahadih534/all-Bangladeshi-medicines (rev 9f2cde1) | CC-BY-2.0 (dataset card). No provenance or date stated. |
| DDInter 2.0 | Local drug–drug interactions | ddinter2.scbdd.com/download/ (8 ATC-group CSV files) | CC BY-NC-SA 4.0: non-commercial use, attribution, ShareAlike. |
| DGDA registered drugs (DGHS FHIR / OCL) | Registration verification | fhir.dghs.gov.bd / tr.ocl.dghs.gov.bd | Not determined: registry unreachable (HTTP 502). |
| Oushodh API | Optional paid provider (disabled) | api.oushodh.dev | Paid terms; not used (free-first policy). |

## Imports (latest successful run per source)

| | BDDrugBank | Hugging Face | DDInter 2.0 |
|---|---|---|---|
| Raw records read | 24,725 | 21,714 | 160,235 unique pairs |
| Rejected (with reasons in the import history) | 0 | 2 | 0 |
| Records stored | 24,725 products | 21,712 products | 160,235 interaction records |
| Of which shown (not superseded) | 24,725 | 1,762 | — |
| Duplicate groups inside the file (same brand, strength, form, maker) | 13 | 65 | — |

**Supplementary HF rows that duplicate a BDDrugBank product** (kept for provenance, superseded, not shown):

- same MedEx brand id: 19,875
- same brand, strength, dosage form and manufacturer: 75
- of which the same MedEx id with a differing brand, strength, form or manufacturer (listed for review): 5,112

## Catalogue shown to patients (DEMO products excluded)

| | Count |
|---|---|
| Products | 26,487 |
| Unique brand names | 16,987 |
| Unique generic / combination strings | 1,845 |
| Ingredients (all sources) | 2,003 |
| Manufacturers | 429 |
| Dosage forms | 131 |
| Therapeutic classes | 495 |

## Clinical label information (BDDrugBank, per product, licence review required)

Products with any label text: 24,708

| Field | Products with it |
|---|---|
| Indications | 24,707 |
| Dosage | 24,412 |
| Contraindications | 23,614 |
| Adverse effects | 24,172 |
| Warnings and precautions | 23,791 |
| Interactions (label text) | 22,713 |
| Pharmacology | 23,721 |
| Pregnancy and lactation | 23,911 |
| Overdose | 15,366 |
| Storage | 24,349 |
| Composition | 2,425 |

## Registration verification (DGDA)

Registry entries stored: 0 (the registry could not be downloaded: HTTP 502).

| Status | Products |
|---|---|
| unverified | 26,499 |

Verified registered: only set by an admin with a registry code. "Verification unavailable" is not "unregistered".

## Drug–drug interactions

DDInter 2.0 records: 160,235

- Major: 26,914
- Minor: 6,833
- Moderate: 96,675
- Unknown: 29,813

Ingredient names matched to DDInter:

- candidate: 19
- exact: 597
- normalized: 443
- synonym: 22
- unmatched: 922

Products whose every ingredient is matched: 19,166 of 26,487; some: 1,374; none: 5,947. A product with no matched ingredient shows "no interaction data", never "safe".

## Prices

- listed_dataset: 46,365 price records
