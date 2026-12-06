# DGDA approved medicine prices

Source of listed prices since 2026-12-06: the price search of the **Directorate General of Drug Administration**
(DGDA), linked from dgdagov.info ("Search Price"): `http://180.211.137.202:9310/Allopathic/`. Government data; no
robots.txt or terms restrict access, and the site itself offers CSV export of its tables. Replaces MedEx, whose
CAPTCHA stopped bulk refreshes (see MEDEX_INTEGRATION.md).

Code: `backend/app/sources/dgda_prices.py` (not `sources/dgda.py`, which is the registry/verification module).
Tests: `backend/tests/test_dgda_prices.py` (hand-made fixtures, no network).

## Run
```
cd backend
flask --app run crawl-dgda-prices            # -> data/raw/dgda/prices.jsonl, resumable, 1 request / 2 s
flask --app run import-dgda-prices --dry-run # counts only
flask --app run import-dgda-prices           # updates product.package / price / price_source / price_updated
```
For the production database set `DATABASE_URL` to the Neon URL before `import-dgda-prices`. The crawl file can be
reused; the crawl does not need to be repeated per database.

## How it works
1. `?Company_Information` lists ~335 licensed companies; the autocomplete gives each company's code (cached in
   the crawl file after the first run).
2. `?Company_Wise_Search` (POST code) lists the company's products with a price-page link.
3. A price page is requested only when brand + dosage form exist in our catalogue.
4. Import matches brand + form + strength. Strengths are compared unit-free: `1 gm/100 gm` = `1%` = `10 mg/ml`,
   `65 mg + 500 mg` = `500 mg+65 mg`, `100 mcg/Spray` = `100 mcg/puff`. A blank catalogue strength matches when it
   is the only product with that brand + form. Several matches are narrowed by manufacturer.

## Price rules
- Tablets/capsules: DGDA "Unit Price" is per unit -> `Unit Price: ৳ x (10 x 10: ৳ y)`.
- Liquids, creams: DGDA "Unit Price" is the price of the whole pack -> `50 ml bottle: ৳ x` (per ml for estimates).
- Inhalers: `120 metered doses: ৳ x`. Injections: price per vial/ampoule.
- A new price more than 3x or under 1/3 of the current one is **held back** (counted as `suspicious`, logged):
  DGDA sometimes writes a strip or box price in the unit-price column (e.g. ৳ 51.00 for a ৳ 0.51 tablet).
- The previous price stays in the price history (`price_record`).

## Full run (2026-12-06)
340 company codes, 7.5 h, 0 errors. 10,518 price pages: 8,804 matched, **8,507 products updated** (of 21,724),
297 held back as suspicious, 1,399 with no catalogue match. Known gap: catalogue forms like
`Capsule (Delayed Release)` do not match DGDA's plain `Capsule`, so e.g. Seclo/Maxpro capsules keep the old price.

## Trial (ACI, first company)
415 price pages: 358 matched (86%), 342 updated, 16 held back as suspicious, 54 no catalogue product with that
strength. Median DGDA / previous price ratio 1.0.
