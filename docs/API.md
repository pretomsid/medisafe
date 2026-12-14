# MediSafe API reference

Generated from the Flask routes by `flask --app run export-api-docs`. Do not edit by hand.

- Base URL: same origin as the website (`/api/...`). Requests and responses are JSON unless noted.
- Sign-in uses an HttpOnly session cookie set by `POST /api/auth/login`.
- **Logged in** endpoints return `401` without a session; **Admin** endpoints return `403` for patients.
- Errors look like `{"error": "message"}`. Write, upload, sign-in and AI requests are rate limited per minute and return `429` with `Retry-After` when exceeded.
- Patients only ever see their own data: every query is filtered by the logged-in user.
- On Vercel, `GET /api/health` (api/index.py) also reports database and storage status.

105 endpoints.


## Accounts and sign-in

| Method | Path | Access | What it does |
|---|---|---|---|
| `POST` | `/api/auth/change-password` | Logged in | Change the password; needs the current password. |
| `POST` | `/api/auth/forgot` | Public | Email a one-time password-reset link. Always answers the same way, so it can't reveal which emails are registered. |
| `POST` | `/api/auth/login` | Public | Sign in with email and password; sets the session cookie. Repeated failures are locked for 15 minutes. |
| `POST` | `/api/auth/logout` | Public | Sign out (clears the session). |
| `POST` | `/api/auth/register` | Public | Create a patient account (name, email, password) and sign in. |
| `POST` | `/api/auth/resend-otp` | Public | Always answers the same way for unknown emails, so it can't be used to find out who is registering. |
| `POST` | `/api/auth/reset` | Public | Set a new password with a one-time reset token from the email link. |
| `POST` | `/api/auth/verify-email` | Public | Finish registration with the emailed code: creates the verified account and logs in. |

## Profile, medicines, records, catalogue

| Method | Path | Access | What it does |
|---|---|---|---|
| `GET` | `/api/activity` | Logged in | Recent activity in the user's account. |
| `GET` | `/api/alternatives/{pid}` | Logged in | Products with exactly the same generic, strength, dosage form and type, compared by price per unit. Plain database matching; an equivalent-brand ranking model can be plugged in later (ai.MODELS). |
| `GET` | `/api/catalog` | Logged in | Search the medicine catalogue (?q=, ?form=, ?limit=). |
| `GET` | `/api/catalog/{pid}` | Logged in | One product with the full monograph of each of its generics. ?live=0 skips the slow live lookup. |
| `GET` | `/api/catalog/{pid}/live` | Logged in | Live monograph for the product's first generic. |
| `GET` | `/api/catalog/forms` | Logged in | Dosage forms in the catalogue, most common first. |
| `GET` | `/api/catalog/makers` | Logged in | Manufacturers of the products shown (not superseded), alphabetical, with how many products each has. |
| `GET` | `/api/medicine-info` | Logged in | Information for a generic name: imported monograph first (if any), plus the live OpenFDA label. A brand name (e.g. "Napa") is resolved to its generic through the catalogue and returned in `brand`. |
| `GET` | `/api/meds` | Logged in | The user's medicines (current and previous). |
| `POST` | `/api/meds` | Logged in | Add a medicine to My medicines; returns allergy/condition/duplicate warnings. |
| `DELETE` | `/api/meds/{mid}` | Logged in | Delete a medicine from the list. |
| `PUT` | `/api/meds/{mid}` | Logged in | Edit a medicine, or mark it Previous. |
| `GET` | `/api/model-info` | Logged in | Which AI models are connected (none until the team's new models are plugged in). |
| `GET` | `/api/notifications` | Logged in | The user's notifications. |
| `DELETE` | `/api/notifications/{nid}` | Logged in | Delete one notification. |
| `PUT` | `/api/notifications/{nid}/read` | Logged in | Mark one notification as read. |
| `POST` | `/api/notifications/read-all` | Logged in | Mark every notification as read. |
| `GET` | `/api/records` | Logged in | The user's uploaded records (prescriptions, reports). |
| `POST` | `/api/records` | Logged in | Upload a prescription or record (JPG, PNG or PDF up to 10 MB, checked by content). |
| `DELETE` | `/api/records/{rid}` | Logged in | Delete an uploaded record and its file. |
| `POST` | `/api/records/{rid}/extract` | Logged in | Read (or re-read) a stored prescription. |
| `GET` | `/api/records/{rid}/file` | Logged in | Download the uploaded file (owner only; ?inline=1 to view). |
| `POST` | `/api/records/{rid}/import-meds` | Logged in | Add the medicines the user confirmed from a prescription to their medication list (with safety screening). |
| `POST` | `/api/records/{rid}/read-text` | Logged in | The patient types the medicines of an uploaded prescription that could not be read (one per line). Every typed name is kept and matched to the catalogue; nothing is corrected or guessed. |
| `GET` | `/api/records/readers` | Logged in | Which prescription readers this server has, so the upload page can say where a photo goes. |
| `POST` | `/api/records/typed` | Logged in | Manual entry: the user types the medicines (one per line); no file needed. Creates a prescription record that goes through the same review + safety check as an uploaded one. |
| `DELETE` | `/api/user` | Logged in | Permanently delete the account and every record that belongs to it. Needs the current password. |
| `GET` | `/api/user` | Logged in | The logged-in user's profile. |
| `PUT` | `/api/user` | Logged in | Update profile fields (name, phone, date of birth, allergies, conditions, emergency contact ...). |
| `DELETE` | `/api/user/photo` | Logged in | Remove the profile photo. |
| `GET` | `/api/user/photo` | Logged in | The user's profile photo (owner only). |
| `POST` | `/api/user/photo` | Logged in | Upload a profile photo (JPG/PNG/WebP, checked by content). |

## Prescriptions

| Method | Path | Access | What it does |
|---|---|---|---|
| `GET` | `/api/dashboard` | Logged in | Dashboard summary: counts, today's doses, recent prescriptions and notifications. |
| `GET` | `/api/prescriptions` | Logged in | Confirmed prescriptions, plus uploads still waiting for review. |
| `POST` | `/api/prescriptions` | Logged in | Save a reviewed prescription; optionally add its medicines to My medicines. |
| `DELETE` | `/api/prescriptions/{pid}` | Logged in | Deletes the confirmed prescription. ?file=1 also deletes the uploaded file. Medicines stay in My medicines. |
| `GET` | `/api/prescriptions/{pid}` | Logged in | One prescription with every item, dates and cost estimate. |
| `PUT` | `/api/prescriptions/{pid}` | Logged in | Edit a saved prescription and its items. |
| `GET` | `/api/prescriptions/{pid}/report` | Logged in | Everything the printable report needs, in one response. |
| `GET` | `/api/prescriptions/{pid}/report.pdf` | Logged in | The prescription report as a downloadable PDF (made on the server, owner only, never cached). |
| `GET` | `/api/records/{rid}` | Logged in | One uploaded record with its reading status. |
| `GET` | `/api/records/{rid}/draft` | Logged in | Editable draft of the medicines read from a record, for the review screen. |

## Interactions and safety report

| Method | Path | Access | What it does |
|---|---|---|---|
| `POST` | `/api/interactions/check` | Logged in | Check a list of medicines pair by pair for duplicates and interactions. |
| `POST` | `/api/interactions/report` | Logged in | Safety report on current medicines plus chosen prescriptions: duplicates, drug class, interactions, allergies, conditions, total daily dose and food records. |
| `POST` | `/api/interactions/report.pdf` | Logged in | The same safety report as a downloadable PDF (made on the server, owner only, never cached). |

## Schedule, doses and reminders

| Method | Path | Access | What it does |
|---|---|---|---|
| `POST` | `/api/doses` | Logged in | Record a dose as taken, missed or snoozed (or clear it). |
| `GET` | `/api/doses/history` | Logged in | Dose history and adherence over recent days. |
| `PUT` | `/api/meds/{mid}/reminders` | Logged in | Turn reminders for one medicine on or off. |
| `PUT` | `/api/meds/{mid}/schedule` | Logged in | Set the medicine's reminder slots and times. |
| `GET` | `/api/reminders` | Logged in | Every current medicine with its reminder times and on/off state. |
| `GET` | `/api/schedule` | Logged in | Today's (or ?date=) dose schedule with what was recorded. |

## Prices

| Method | Path | Access | What it does |
|---|---|---|---|
| `POST` | `/api/prices/estimate` | Logged in | Price a whole prescription: quantity from the schedule x duration (tablets/capsules) or bottles needed from an explicit ml dose (syrups), listed unit prices, the cheapest equivalent per line. Each line carries `quote` (listed_price, currency BDT, price_unit, source, source_url, fetched_at, last_updated, data_status), `data_status` (available / stale / unavailable / ambiguous) and `candidates` when several products fit a name. Response has `unpriced` and the `disclaimer`. Nothing is saved. See docs/MEDEX_INTEGRATION.md. |
| `GET` | `/api/prices/history/{pid}` | Logged in | Every listed price of one product, newest first, each with its source and date. |

## AI assistant

| Method | Path | Access | What it does |
|---|---|---|---|
| `POST` | `/api/assistant` | Logged in | Ask the assistant a medicine question; answers from recorded data plus a labelled AI explanation. |
| `GET` | `/api/assistant/status` | Logged in | Whether an AI key is configured for the assistant. |

## Admin

| Method | Path | Access | What it does |
|---|---|---|---|
| `GET` | `/api/admin/{kind}` | Admin | List maximum daily doses (kind=limits) or food and drink interactions (kind=food). |
| `POST` | `/api/admin/{kind}` | Admin | Add a maximum daily dose or a food/drink record (always with a source). |
| `DELETE` | `/api/admin/{kind}/{rid}` | Admin | Delete a maximum daily dose or food/drink record. |
| `PUT` | `/api/admin/{kind}/{rid}` | Admin | Edit a maximum daily dose or food/drink record. |
| `GET` | `/api/admin/audit` | Admin | Audit log of every admin change (?entity=). |
| `DELETE` | `/api/admin/content/{key}` | Admin | Back to the built-in text. |
| `PUT` | `/api/admin/content/{key}` | Admin | Save edited site text: the FAQ (key=faq) or the About page purpose text (key=about). |
| `GET` | `/api/admin/data-status` | Admin | Catalogue counts, connected models and the CSV import schemas. |
| `POST` | `/api/admin/demo-data` | Admin | Load or remove the labelled DEMO catalogue. |
| `GET` | `/api/admin/generics` | Admin | List generic monographs (?q=). |
| `PUT` | `/api/admin/generics/{gid}` | Admin | Edit monograph sections of a generic. |
| `POST` | `/api/admin/import` | Admin | CSV upload for products / generics / interactions (schemas in seed.py). Validates before saving. |
| `GET` | `/api/admin/interactions` | Admin | List verified interaction records (?q=, ?severity=). |
| `POST` | `/api/admin/interactions` | Admin | Add a verified interaction record (two ingredients, severity, text, source). |
| `DELETE` | `/api/admin/interactions/{iid}` | Admin | Delete an interaction record. |
| `PUT` | `/api/admin/interactions/{iid}` | Admin | Edit an interaction record. |
| `GET` | `/api/admin/manufacturers` | Admin | Manufacturers with product and generic counts. |
| `PUT` | `/api/admin/manufacturers` | Admin | Rename a manufacturer on every product. |
| `GET` | `/api/admin/medex-sync` | Admin | Hybrid catalogue: MedEx access and schedule settings, records per data status and the latest sync runs. |
| `POST` | `/api/admin/medex-sync` | Admin | Run a small MedEx sync now: up to 25 existing medicines, optional new MedEx brand ids, optional dry run. Needs MedEx's written consent (MEDEX_AUTHORIZED, MEDEX_CONSENT_REF); stops at a CAPTCHA. |
| `GET` | `/api/admin/medex-sync/{rid}` | Admin | One sync run with what happened to each medicine it looked at. |
| `GET` | `/api/admin/products` | Admin | List catalogue products (?q=, ?maker=). |
| `POST` | `/api/admin/products` | Admin | Add a product; its price goes into the price history. |
| `DELETE` | `/api/admin/products/{pid}` | Admin | Delete a product (prescription items keep their text and lose the link). |
| `PUT` | `/api/admin/products/{pid}` | Admin | Edit a product; a price change adds a price-history row. |
| `GET` | `/api/admin/reports` | Admin | Patients' reported issues (?status=open, resolved or rejected). |
| `PUT` | `/api/admin/reports/{rid}` | Admin | Resolve or reject a reported issue with a note. |
| `GET` | `/api/admin/stats` | Admin | Platform statistics: users, prescriptions, catalogue size, top searches, reading results, 14-day series. |
| `GET` | `/api/admin/users` | Admin | List accounts (name, email, role and counts only; no health data). ?q=, ?role= |
| `PUT` | `/api/admin/users/{uid}` | Admin | Change an account's role or disable/enable it (not your own). |

## Medicine knowledge base and data review

| Method | Path | Access | What it does |
|---|---|---|---|
| `GET` | `/api/admin/import-runs` | Admin | Import history: source, file, checksum, counts and errors of every dataset import (?kind=). |
| `PUT` | `/api/admin/products/{pid}/verification` | Admin | Set a product's registry status; 'verified_registry' needs the registry reference that was checked. |
| `GET` | `/api/admin/review/duplicates` | Admin | Suspected duplicate products: same brand, strength, form and manufacturer. |
| `GET` | `/api/admin/review/ingredients` | Admin | Ingredient-to-DDInter mappings to review (?status=candidate, unmatched or reviewed), most-used first. |
| `PUT` | `/api/admin/review/ingredients/{gid}` | Admin | Accept (with a DDInter drug name), reject or clear an ingredient mapping; audit-logged. |
| `GET` | `/api/admin/review/prices` | Admin | Products whose latest prices from different sources disagree. |
| `GET` | `/api/admin/review/verification` | Admin | Products by DGDA registry status (?status=unverified, possible_match, verified_registry, not_matched or listed_oushodh). |
| `GET` | `/api/admin/sources` | Admin | Status of every data source: HF catalogue, DDInter 2.0 local records, Oushodh, DGDA registry. |
| `GET` | `/api/generics/{gid}/brands` | Logged in | Catalogue products that contain this ingredient. |

## Reported issues and site text

| Method | Path | Access | What it does |
|---|---|---|---|
| `GET` | `/api/content/{key}` | Public | Public: the edited text, or null so the website shows its built-in text. |
| `GET` | `/api/cron/medex-sync` | Public | Scheduled MedEx sync (Vercel cron). Needs the CRON_SECRET bearer token, MEDEX_SYNC_ENABLED=1 and MedEx's written consent; otherwise nothing is requested. |
| `POST` | `/api/data-reports` | Logged in | Report that some medicine information looks wrong (at most 10 an hour). |
