---
milestone: Priority 1 — Bangladesh Medicine Knowledge Base
version: 1.0.0
updated: 2026-11-29
---

# Roadmap

> **Current Phase:** complete (approval gates open)
> **Status:** verifying

## Must-Haves (from SPEC)

- [ ] Reproducible, duplicate-safe import of the HF catalogue with provenance
- [ ] Ingredient normalization with graded matches and an admin review queue
- [ ] Local DDInter 2.0 records used in ingredient-level interaction checks, with offline fallback
- [ ] Oushodh and DGDA adapters with honest status (no fake data)
- [ ] Verification and price-freshness labels in the UI (English and Bangla)
- [ ] All tests passing; final report

---

## Phases

| # | Phase | Deliverable | Status |
|---|---|---|---|
| 0 | Repository audit | `docs/PRIORITY_1_AUDIT.md`, this roadmap, `SPEC.md` | ✅ done |
| 1 | Data audit | `scripts/data/*`, `docs/PRIORITY_1_DATA_AUDIT.md` | ✅ done |
| 2 | Normalization | `backend/app/normalize.py` + tests | ✅ done |
| 3 | Catalogue import (local) | schema additions, `import-hf-catalog`, real catalogue in the dev database | ✅ done (21,712 products locally) |
| 4 | External sources | DDInter 2.0 local import, hybrid interaction lookup, Oushodh + DGDA adapters | ✅ done (160,235 DDInter pairs locally) |
| 5 | APIs and frontend | extended catalogue / interaction APIs, admin review, UI labels | ✅ done |
| 6 | Tests and report | full test run, `docs/PRIORITY_1_FINAL_REPORT.md` | ✅ done |

## Approval gates
- ~~Removing the DEMO products (after the real import) — confirm with the owner first.~~ Done 2026-11-29 with the
  owner's approval: real HF + DDInter import run locally first, then `flask demo-data remove` (12 removed).
- Any import into Neon (production) — separate approval and `DATABASE_URL` from the owner.
- Untracking `backend/instance/medisafe.db` from git — owner's decision.
