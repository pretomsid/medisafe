# SPEC.md — Priority 1: Bangladesh Medicine Knowledge Base & Clinical Data Integration

> **Status**: `FINALIZED` (approved by the project owner on 2026-11-29)
>
> ⚠️ **Planning Lock**: No code may be written until this spec is marked `FINALIZED`.

## Vision
Turn MediSafe from a 12-product demo catalogue into a structured, source-attributed, Bangladesh-focused medicine
knowledge base with ingredient-level interaction checking, where every fact shows its source and date and missing
data is shown as missing, never as safe.

## Goals
1. **Real catalogue** — import the Hugging Face `all-Bangladeshi-medicines` CSV (21,714 rows) reproducibly, with
   provenance, duplicate-safe re-imports and parsed prices marked with their (unknown) date.
2. **Normalization layer** — split combinations into ingredients, parse per-ingredient strength, handle salts and
   synonyms, and grade every ingredient match (exact / normalized / synonym / candidate / unmatched).
3. **Local DDInter 2.0** — store the downloadable DDInter 2.0 records (CC BY-NC-SA 4.0, non-commercial use) and use
   them for offline interaction lookups next to admin records and the live DDInter API.
4. **Source adapters** — Oushodh (built, disabled until `OUSHODH_API_KEY` is set) and DGDA registry verification
   (stores a registry reference and date only for real matches).
5. **Review tools** — import history and admin review queues for unmatched ingredients, duplicates, conflicting
   prices and unverified products.
6. **UI labels** — registry verification, price freshness, "no interaction data", "external source unavailable" and
   "potential match — review required", in English and Bangla.

## Non-Goals (Out of Scope)
- Priority 2: Qwen-MediCare-BD, any LLM inference, RAG, new ML / NER models, fine-tuning, GPU infrastructure.
- Importing into the production (Neon) database — a separate step that needs the owner's approval.
- Inventing clinical text, prices, interaction labels or registry status.

## Constraints
- Keep Flask, Next.js, the current architecture, existing features and all existing tests.
- No destructive change to existing data without explicit approval (DEMO removal, `--replace` imports, Neon).
- No API keys in code or the frontend; raw datasets are not committed (`data/raw/` is gitignored).
- DDInter 2.0 data: non-commercial use only, with attribution and licence shown.
- Imports must not touch users, prescriptions, medications or other patient tables.
- `backend/instance/medisafe.db` is tracked in git and holds real accounts: it must not be committed after imports.

## Success Criteria
- [ ] `docs/PRIORITY_1_DATA_AUDIT.md` reports measured numbers for the HF CSV and DDInter files.
- [ ] HF catalogue imported locally; a second import adds 0 rows; `import_run` records both.
- [ ] Every product has `product_ingredient` rows with a match status; unmatched/candidate ones appear in the admin review queue.
- [ ] Interaction checks run per ingredient for combinations and still work with the live APIs unavailable.
- [ ] Oushodh and DGDA adapters report their status honestly (not configured / unavailable) and are tested.
- [ ] All existing tests pass, plus new tests for parsing, import, normalization and interactions.
- [ ] `docs/PRIORITY_1_FINAL_REPORT.md` separates verified results from estimates and blockers.

## User Stories

### As a patient
- I want to find my Bangladeshi brand and see its ingredients, listed price with source and date, and whether it is
  registry-verified
- So that I know what I'm taking and how far to trust the information

### As an admin
- I want to import datasets, see import history and review uncertain ingredient matches and duplicates
- So that the knowledge base stays accurate and traceable
