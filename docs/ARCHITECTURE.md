# MediSafe architecture

This document describes how the rebuilt MediSafe fits together: the Next.js frontend, the Flask API, the
database and the medicine-data pipeline. The previous datasets and models were removed; see
[AI_INTEGRATION.md](AI_INTEGRATION.md) for how the new ones plug in. For setup steps, see the [README](../README.md).

## 1. System overview

```mermaid
flowchart LR
    subgraph Browser
        UI["Next.js static export (web/out)<br/>React 19 · TypeScript · Tailwind 4"]
    end
    subgraph Server["Flask app (backend/app)"]
        API["/api/* blueprints<br/>auth · routes · prescriptions · schedule · interactions · admin"]
        Static["Static file server for web/out"]
        Rules["Safety engine<br/>duplicates · allergies · conditions"]
        Hooks["AI integration hooks<br/>(no model connected yet)"]
        OCR["OCRia-nano-1 OCR<br/>(LiteParse, CPU, no key)"]
    end
    DB[("SQLite (local) / Postgres (Vercel)")]
    AI["Google Gemini<br/>(assistant only, optional)"]
    Live["DDInter · OpenFDA · RxNav · DailyMed<br/>(live lookups)"]

    UI -- "same-origin JSON + session cookie" --> API
    API -- "photo / PDF" --> OCR
    Static --> UI
    API --> DB
    API --> Rules
    API -.-> Hooks
    API -. "assistant, if GEMINI_API_KEY is set" .-> AI
    API -. "only when the patient asks" .-> Live
```

**Why one origin?** Flask serves the exported frontend, so the `HttpOnly` session cookie works without CORS,
and the whole app deploys as one Vercel project. In development, `next dev` proxies `/api/*` to Flask
(`web/next.config.ts`).

## 2. Database (ER diagram)

```mermaid
erDiagram
    USER ||--o{ RECORD : uploads
    USER ||--o{ PRESCRIPTION : confirms
    USER ||--o{ MEDICATION : takes
    USER ||--o{ DOSE_LOG : records
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ ACTIVITY : "history of"
    USER ||--o{ DATA_REPORT : "reports issues"
    USER ||--o{ PASSWORD_RESET_TOKEN : "resets with"
    USER ||--o{ AUDIT_LOG : "admin changes"
    RECORD |o--o| PRESCRIPTION : "confirmed as"
    PRESCRIPTION ||--|{ PRESCRIPTION_ITEM : contains
    PRESCRIPTION_ITEM }o--o| PRODUCT : "matched to"
    PRESCRIPTION_ITEM |o--o{ MEDICATION : "added as"
    MEDICATION ||--o{ DOSE_LOG : "doses of"
    PRODUCT }o--o{ GENERIC : "contains (generic text, split on +)"
    GENERIC }o--o{ KNOWN_INTERACTION : "pairs (by name key)"
    PRODUCT ||--o{ DATA_REPORT : "about"

    USER {
        int id PK
        string email UK
        string password_hash
        string role
        bool disabled
        json allergies
        json conditions
    }
    RECORD {
        int id PK
        int user_id FK
        string category
        blob file_data
        json extracted "reader suggestions"
    }
    PRESCRIPTION {
        int id PK
        int user_id FK
        int record_id FK
        string title
        string doctor
        string rx_date
    }
    PRESCRIPTION_ITEM {
        int id PK
        int prescription_id FK
        int product_id FK
        string raw_text
        string name
        float morning
        float noon
        float evening
        float night
        int duration_days "null = not specified"
        bool uncertain
    }
    MEDICATION {
        int id PK
        int user_id FK
        int prescription_item_id FK
        string name
        string start
        string end
        json slots
        bool reminders
    }
    DOSE_LOG {
        int id PK
        int medication_id FK
        string date
        string slot
        string status
    }
    PRODUCT {
        int id PK
        string brand
        string generic
        string strength
        string form
        string maker
        float price
        string price_source
        string price_updated
    }
    GENERIC {
        int id PK
        string name_key
        string drug_class
        text side_effects
        text precautions
        text interaction_text
    }
    KNOWN_INTERACTION {
        int id PK
        string generic_a
        string generic_b
        string severity
        string source
    }
    AUDIT_LOG {
        int id PK
        int admin_id FK
        string action
        string entity
        json detail
    }
    DATA_REPORT {
        int id PK
        int user_id FK
        int product_id FK
        string message
        string status
    }
```

Simplifications made on purpose for a small team:

- **Brands and manufacturers** are columns on `PRODUCT` (one row per brand + strength + form), as in the
  source dataset. Manufacturers are managed as a grouped view, including a rename tool.
- **Ingredients** are the `GENERIC` monographs; a combination product lists them joined with `+`.
- **Allergies and conditions** are JSON lists on `USER`. They are only ever read for that user.
- **Schema changes** are applied at start-up: `db.create_all()` creates new tables and
  `_add_missing_columns()` adds new columns (`backend/app/__init__.py`). There is no separate migration tool.

## 3. Prescription pipeline

1. **Upload** (`POST /api/records`): the file type is checked by its first bytes, it's stored in the
   database.
2. **OCR**: OCRia-nano-1 reads the file on the server (`ai/ocria.py`). If it finds nothing or only part of it (a line missed or a
   schedule unreadable) and `LLAMA_CLOUD_API_KEY` is set, OCRia-1 reads it through LlamaParse (`ai/llamaparse.py`, for handwriting; every line marked uncertain). If nothing
   is found, the patient types the medicines (`POST /api/records/<id>/read-text`).
3. **Match**: lines that look like prescription lines are extracted without any catalogue (`text_match._line_candidate`,
   always uncertain), and names are matched to whatever catalogue is loaded (`routes._catalog_match`). The written strength and oral
   forms are preferred, and ambiguous brands are flagged.
4. **Draft** (`GET /api/records/<id>/draft`): `rx_parse.draft_item` converts only explicit notation
   (`1+0+1`, `HS`, `7 days`, `after meal`). Anything else stays `null`.
5. **Review**: unmatched or uncertain lines are amber, show the original text, and must be ticked
   "I've checked it" (or removed) before confirming.
6. **Confirm** (`POST /api/prescriptions`) saves the items. Optionally it creates `MEDICATION` rows with
   schedule slots taken from the confirmed pattern.

## 4. Interaction checks

For every pair (`interactions.check_pair`), evidence is collected in order of trust:

| Basis | Source | Grade |
|---|---|---|
| `rule` | Same active ingredient in both | Duplicate |
| `verified` | `KNOWN_INTERACTION` (imported or admin-entered records), live DDInter/OpenFDA for explicit checks | High / moderate / low |
| `documented` | The other medicine or its class is named in a monograph's interaction section | Mentioned, not graded |
| `predicted` | Only if a future interaction-risk model is registered (`set_predictor`); none is now | Labelled "Model estimate (not verified)" |
| `none` | Nothing found | "No data", **never "safe"** |

Allergy and condition screening (`safety.py`) is keyword- and class-based and runs on the same list.

## 5. API map

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/register · login · logout · change-password · forgot · reset` |
| Profile | `GET/PUT/DELETE /api/user` |
| Records | `POST /api/records`, `GET /api/records/<id>`, `GET .../draft`, `POST .../read-text`, `POST .../extract`, `GET .../file[?inline=1]`, `DELETE`, `POST /api/records/typed` |
| Prescriptions | `GET/POST /api/prescriptions`, `GET/PUT/DELETE /api/prescriptions/<id>`, `GET .../report`, `GET /api/prescriptions/compare?a=&b=` |
| Medicines | `GET /api/catalog?q=&form=&maker=`, `GET /api/catalog/<id>[?live=0]`, `GET /api/catalog/forms`, `GET /api/alternatives/<id>` |
| My medicines | `GET/POST /api/meds`, `PUT/DELETE /api/meds/<id>`, `PUT /api/meds/<id>/schedule` |
| Schedule | `GET /api/schedule?date=`, `POST /api/doses`, `GET /api/doses/history` |
| Safety | `POST /api/interactions/check`, `POST /api/interactions/report` (`prescription_ids`, `include_current`, `extra`, `live`) |
| Dashboard | `GET /api/dashboard`, `GET /api/notifications`, `PUT /api/notifications/<id>/read`, `DELETE /api/notifications/<id>`, `GET /api/activity?limit=` |
| Reminders | `GET /api/reminders`, `PUT /api/meds/<id>/reminders` |
| Medicine info | `GET /api/medicine-info?name=` (imported monograph + live OpenFDA label) |
| Assistant | `GET /api/assistant/status`, `POST /api/assistant` |
| Profile photo | `POST/GET/DELETE /api/user/photo` |
| Issues | `POST /api/data-reports` |
| Admin | `/api/admin/stats · users · products · manufacturers · generics · interactions · reports · audit · data-status · import · demo-data` |

All patient endpoints filter by the session user, so another user's id returns 404. Admin endpoints
return 403 to patients.
