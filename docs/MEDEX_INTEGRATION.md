# MedEx price integration

Status: **on in production since 2026-12-06.** The project owner obtained MedEx's written consent;
`MEDEX_AUTHORIZED=1` and `MEDEX_CONSENT_REF` are set on Vercel. Verified live (Napa 500 mg tablet, Napa syrup).

Bulk refresh of the whole catalogue (~21,700 brands) is **paused**: after about 100 pages MedEx answers with a
"Security Check" CAPTCHA. It is not bypassed. MedEx has been asked (2026-12-06) to allow-list the MediSafe
User-Agent / IP or to provide a price export. Until then prices are fetched one product at a time, only when a user
asks for an estimate, and cached for 7 days. The catalogue sync (see "Hybrid catalogue sync") exists but its daily
schedule stays off (`MEDEX_SYNC_ENABLED` unset) until MedEx confirms an acceptable volume.

## Authorization gate
MedEx's Terms of Use (checked 2026-12-06) allow personal, non-commercial viewing only and forbid "extracting,
collecting, or harvesting data from our website without our express written consent", including "bots, crawlers,
or any other software" (sections 1, 2a, 2b). MedEx offers no public API. robots.txt does not block crawlers, but the
terms still apply. Academic use does not change this.

The adapter therefore refuses to send any request unless an operator sets **both**:

```
MEDEX_AUTHORIZED=1
MEDEX_CONSENT_REF=<where MedEx's written consent is kept>
```

Until then, cost estimates use the listed prices already in the catalogue (HF dataset
`Mahadih534/all-Bangladeshi-medicines`, CC-BY-2.0), labelled with that source.

## Feasibility (from a manual look at 1 brand page)
Brand pages are server-rendered HTML with brand, generic, strength, dosage form, manufacturer and pack prices
("Unit Price: ৳ x (n's pack: ৳ y)", "100 ml bottle: ৳ z"). Requests + BeautifulSoup is enough; Playwright is not
needed. No CAPTCHA on single page views; a CAPTCHA appears after ~100 automated requests (see Status). URL pattern: `/brands/{id}/{slug}`. The catalogue's `source_id` for HF rows is the
MedEx brand id, so a product maps to its page without searching.

## Architecture (`backend/app/sources/medex/`)
| File | Role |
|---|---|
| `__init__.py` | config and the authorization gate (`configured()`) |
| `client.py` | requests session, 15 s timeout, 3 retries with backoff (network errors, 5xx, 429), min. 2 s between requests. A CAPTCHA / security-check page raises `blocked` and pauses all requests for 30 min; it is never solved or worked around. |
| `parser.py` | BeautifulSoup: labelled blocks (`title="Generic Name"` ...), `/generics/` and `/companies/` links, Taka amounts. A page without the expected structure raises `MedexParseError`. |
| `normalizer.py` | comparison keys (reuses `app/normalize.py`) |
| `schemas.py` | `MedexBrand`, `PackPrice`, `PriceQuote` |
| `exceptions.py` | `MedexError(code)`: not_authorized, unreachable, http_error, parse_error, not_found, mismatch, blocked |
| `service.py` | `quote()`, `candidates()`, cache, `liquid_cost()` |
| `sync.py` | hybrid catalogue sync: verified updates, new medicines, run reports (see below) |

The cost calculator (`app/prices.py`) and the catalogue sync (`sync.py`, CLI, admin, cron) call it. The prescription reader is unchanged.

### Matching
- A MedEx page is used for a product only if brand, strength and dosage form agree, plus generic and manufacturer
  when both state them. A mismatch is logged and the page is ignored. Tolerated: bracketed notes in the brand or
  generic ("Acteria (For kids)"), spacing ("Beta carotene" = "Betacarotene"), blank strength on both sides (herbal
  syrups), and company renames that keep the first name word ("Hamdard Bangladesh" = "Hamdard Laboratories (WAQF)").
- A typed name is scored on brand + strength + form (+ generic, manufacturer). If the best products still differ in
  strength or form, the line returns `candidates` and no estimate; the patient picks one.

### Cache
MedEx prices are stored as `PriceRecord(price_kind="medex")`; `created` is the fetch time. A record younger than
`MEDEX_CACHE_DAYS` (default 7) is reused without a request. Lookups of one product share a lock. If a refresh
fails, an older MedEx price is returned marked `stale`; with none, the catalogue price is used.

## Cost rules
- Tablets/capsules: estimate = unit price x (units per day x days), or the quantity the patient typed.
- Syrups/suspensions: only when the dose is written in ml: ml per dose x doses per day x days, bought in whole
  bottles, cheapest combination of listed bottle sizes. No ml dose, no estimate.
- Creams, inhalers etc.: no estimate; the line says why.
- A pack price is never treated as a tablet price; missing prices are never filled in.
- Prices are **listed** (maximum retail) prices, `price_type: "listed"`, not what a pharmacy charges.
- Disclaimer shown with every estimate: "Estimated medicine cost based on available listed prices. Actual pharmacy
  prices may vary."

## Tests
`backend/tests/test_medex.py` uses hand-made HTML fixtures with fictional products (`tests/fixtures/medex/`) and a
replaced HTTP layer: authorization gate, parsing, changed HTML, missing price/strength, wrong form, network failure,
retries, CAPTCHA pause, cache hit/expiry, candidates, match tolerance, and tablet/syrup/unpriced costing.

## Hybrid catalogue sync (`sync.py`)
The existing dataset (BDDrugBank snapshot + HF catalogue) stays the base. MedEx only updates it, record by record,
when a page is verified to be the same medicine.

| Case | What happens |
|---|---|
| Verified match (brand + strength + dosage form, plus generic and manufacturer when both state them) | Price and pack text updated; the old price stays in `PriceRecord` history; blank fields (manufacturer, form, strength) filled. Same price: only confirmed, no new history row. |
| Not found (no MedEx id known, 404, or the page is another product) | Record left exactly as it is. Never deleted, never marked unavailable or discontinued. |
| New medicine (a MedEx brand id the catalogue lacks) | Added only with brand, generic, strength, dosage form, manufacturer and a readable price, and only if no product has the same MedEx id or the same brand + strength + form + manufacturer. Source `medex`. |
| Incomplete or suspicious data | Nothing written; counted as "held for review" with the reason: no readable price, a zero/negative amount, a price in another unit (per tablet vs per ml), or a change of more than 5x. |

Per-medicine tracking (`product` columns): current price and `price_source`; `price_updated` (date of the price);
`last_price_update` (when the sync last changed the price); `data_status` = `original` (Original dataset) |
`scraped_update` (original record, price updated from MedEx) | `scraped_new` (added from MedEx);
`last_scrape_attempt` and `last_scrape_result`. Every run is saved as a `sync_run` row with its counts and
per-medicine outcomes.

Failure handling: a CAPTCHA ends the run at once (and pauses all MedEx requests for 30 min); three network failures
in a row end it; any other error rolls back only that medicine. Each medicine is committed on its own, so a stopped
run keeps what it finished and the next run starts with the medicines not yet tried. Only database rows are written:
no dataset file (`data/raw`, the bundled id table, training or evaluation data) is ever modified.

How to run (all need `MEDEX_AUTHORIZED=1` and `MEDEX_CONSENT_REF`; without them nothing is requested):

```
flask --app run sync-medex --limit 20 --dry-run            # compare only, write nothing
flask --app run sync-medex --limit 20                      # apply
flask --app run sync-medex --limit 0 --new-ids 31015,31016 # add new medicines by MedEx brand id
```

Admin panel: Data sources & AI > MedEx catalogue sync (dry run or apply, up to 25 medicines; recent runs).

Schedule: `vercel.json` calls `/api/cron/medex-sync` daily at 03:30 Bangladesh time. It does nothing unless
`MEDEX_SYNC_ENABLED=1` is set, and it needs Vercel's `CRON_SECRET`. `MEDEX_SYNC_BATCH` (default 10, max 50)
medicines per run, at the client's 2 s spacing. Keep it off, or the batch small, until MedEx confirms the volume it
accepts (the allow-listing request of 2026-12-06): about 100 automated page views triggered their CAPTCHA.

Counts before any live run (local copy of the catalogue, no requests sent): 46,437 original records (24,725
BDDrugBank + 21,712 HF; in production the HF rows that duplicate a BDDrugBank row are superseded and not synced),
every one with a known MedEx brand id; 1 id in the CC-BY id table is not yet in the catalogue. Matched, updated,
unmatched, new and failed counts come from a live run and are shown per run in the admin panel and the CLI.

Tests: `backend/tests/test_medex_sync.py` (fixtures, no live requests): verified update with history, not found,
new medicine and duplicates, incomplete and suspicious data, wrong medicine, network failure and CAPTCHA, no consent,
dry run, dataset files unchanged, resume, unexpected error, admin, schedule and CLI.
