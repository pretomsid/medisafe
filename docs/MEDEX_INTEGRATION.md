# MedEx price integration

Status: **built, switched off.** MediSafe has no written authorization from MedEx, so the adapter has never
contacted medex.com.bd and has not been tested against the live site.

## Why it is off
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
needed. No CAPTCHA was seen. URL pattern: `/brands/{id}/{slug}`. The catalogue's `source_id` for HF rows is the
MedEx brand id, so a product maps to its page without searching.

## Architecture (`backend/app/sources/medex/`)
| File | Role |
|---|---|
| `__init__.py` | config and the authorization gate (`configured()`) |
| `client.py` | requests session, 15 s timeout, 3 retries with backoff (network errors, 5xx, 429), min. 2 s between requests |
| `parser.py` | BeautifulSoup: labelled blocks (`title="Generic Name"` ...), `/generics/` and `/companies/` links, Taka amounts. A page without the expected structure raises `MedexParseError`. |
| `normalizer.py` | comparison keys (reuses `app/normalize.py`) |
| `schemas.py` | `MedexBrand`, `PackPrice`, `PriceQuote` |
| `exceptions.py` | `MedexError(code)`: not_authorized, unreachable, http_error, parse_error, not_found, mismatch |
| `service.py` | `quote()`, `candidates()`, cache, `liquid_cost()` |

Only `app/prices.py` (the cost calculator) calls it. The prescription reader is unchanged.

### Matching
- A MedEx page is used for a product only if brand, strength and dosage form agree, plus generic and manufacturer
  when both state them. A mismatch is logged and the page is ignored.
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
retries, cache hit/expiry, candidates, and tablet/syrup/unpriced costing.

## To switch it on (after consent)
1. Get MedEx's written consent and agree a request rate with them.
2. Set `MEDEX_AUTHORIZED=1` and `MEDEX_CONSENT_REF` (server only).
3. Check the parser against one real page; adjust `parser.py` selectors if MedEx's markup differs from the fixtures.
