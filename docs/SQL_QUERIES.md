# MediSafe: main database queries in plain SQL

MediSafe uses SQLAlchemy (the ORM) in `backend/app/`. This document shows what the most important queries do,
written as the plain SQL they correspond to, with the file each one lives in. The full table definitions are in
[schema.sql](schema.sql), generated from the models.

- `:name` marks a value bound as a parameter. The ORM always binds values, so user input is never pasted into SQL
  (no SQL injection).
- PostgreSQL syntax (Neon in production). Locally the same queries run on SQLite; `ILIKE` becomes a
  case-insensitive `LIKE` there.
- `"user"` is quoted because `user` is a reserved word in PostgreSQL.

## Tables at a glance

| Group | Tables |
|---|---|
| Accounts | `user`, `password_reset_token`, `activity`, `notification` |
| Patient data | `record` (uploads), `prescription`, `prescription_item`, `medication`, `dose_log` |
| Catalogue | `product`, `generic`, `price_record` |
| Safety data | `known_interaction`, `ingredient_limit`, `food_interaction` |
| Admin and site | `audit_log`, `data_report`, `search_log`, `site_content`, `rate_counter` |

Every patient table has a `user_id` foreign key. Every patient query below filters on the logged-in user's id,
so one patient can never read another patient's rows.

---

## 1. Accounts

**Sign in** (`auth.py`, `POST /api/auth/login`). The password is checked in Python against the stored hash; the
hash never leaves the server.

```sql
SELECT * FROM "user" WHERE email = :email LIMIT 1;
```

**Register** (`auth.py`). Email is unique, so a second account with the same email fails.

```sql
INSERT INTO "user" (name, email, password_hash, role, created, disabled)
VALUES (:name, :email, :password_hash, 'patient', now(), false);
```

**Delete my account** (`routes.py`, `DELETE /api/user`). Children first, so foreign keys never block it.

```sql
DELETE FROM prescription_item WHERE prescription_id IN (SELECT id FROM prescription WHERE user_id = :uid);
DELETE FROM dose_log      WHERE user_id = :uid;
DELETE FROM medication    WHERE user_id = :uid;
DELETE FROM prescription  WHERE user_id = :uid;
DELETE FROM record        WHERE user_id = :uid;
DELETE FROM notification  WHERE user_id = :uid;
DELETE FROM activity      WHERE user_id = :uid;
-- ... every other table with a user_id column ...
DELETE FROM "user" WHERE id = :uid;
```

## 2. Prescriptions

**My prescriptions, newest first** (`prescriptions.py`, `GET /api/prescriptions`)

```sql
SELECT * FROM prescription
WHERE user_id = :uid
ORDER BY rx_date DESC, created DESC;
```

**One prescription with its medicines** (`GET /api/prescriptions/<id>`). If the id belongs to someone else the
first query returns nothing and the API answers 404.

```sql
SELECT * FROM prescription WHERE id = :id AND user_id = :uid;
SELECT * FROM prescription_item WHERE prescription_id = :id ORDER BY position;
```

**Uploads still waiting for review**: prescription uploads that no confirmed prescription points to.

```sql
SELECT r.* FROM record r
WHERE r.user_id = :uid AND r.category = 'Prescription'
  AND NOT EXISTS (SELECT 1 FROM prescription p WHERE p.record_id = r.id)
ORDER BY r.id DESC;
```

## 3. Medicine catalogue

**Search** (`routes.py`, `GET /api/catalog?q=napa`). Names that *start with* the search come first.

```sql
SELECT * FROM product
WHERE brand ILIKE '%' || :q || '%' OR generic ILIKE '%' || :q || '%' OR maker ILIKE '%' || :q || '%'
ORDER BY CASE WHEN brand ILIKE :q || '%' THEN 0
              WHEN generic ILIKE :q || '%' THEN 1
              ELSE 2 END,
         brand
LIMIT :limit;

-- searches of 3+ characters are counted anonymously (no user id) for the admin report
INSERT INTO search_log (term, created) VALUES (lower(:q), now());
```

**Equivalent brands** (`routes.py`, `GET /api/alternatives/<id>`): same generic, strength, dosage form and type.
The per-unit price is read from the pack text in Python (`pricing.py`) and the list is sorted by it.

```sql
SELECT alt.* FROM product alt
JOIN product p ON p.id = :id
WHERE lower(alt.generic) = lower(p.generic)
  AND lower(trim(alt.strength)) = lower(trim(p.strength))
  AND lower(trim(alt.form))     = lower(trim(p.form))
  AND lower(trim(alt.type))     = lower(trim(p.type))
  AND alt.id <> p.id;
```

**Price history of one product** (`prices.py`, `GET /api/prices/history/<id>`)

```sql
SELECT price_date, price, unit_price, unit, package, source
FROM price_record
WHERE product_id = :id
ORDER BY id DESC
LIMIT 50;
```

**Monograph for an ingredient** (`routes.py`, medicine pages)

```sql
SELECT * FROM generic WHERE name_key = lower(:ingredient) LIMIT 1;
```

## 4. Safety checks

**Verified interaction for a pair** (`interactions.py`, `check_pair`). Pairs are stored with the alphabetically
smaller name in `generic_a`, so A+B and B+A are the same row.

```sql
SELECT severity, text, source FROM known_interaction
WHERE generic_a = :first_alphabetically AND generic_b = :second_alphabetically;
```

**Same drug class** (`interactions.py`, `same_class`)

```sql
SELECT a.drug_class
FROM generic a JOIN generic b ON lower(a.drug_class) = lower(b.drug_class)
WHERE a.name_key = :ingredient_a AND b.name_key = :ingredient_b AND a.drug_class <> '';
```

**Published maximum daily dose** (`extra_checks.py`). The total itself (strength × doses per day, added up per
ingredient) is worked out in Python, because strengths are text such as `500 mg`.

```sql
SELECT max_daily_mg, source, note FROM ingredient_limit WHERE ingredient = :ingredient;
```

**Food and drink records** (`extra_checks.py`)

```sql
SELECT food, severity, advice, source FROM food_interaction
WHERE ingredient = :ingredient
ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'moderate' THEN 1 ELSE 2 END;
```

**My current medicines** (input to the safety report)

```sql
SELECT * FROM medication WHERE user_id = :uid AND status = 'Current';
```

## 5. Schedule and adherence

**Today's doses with what was recorded** (`schedule.py`, `GET /api/schedule`)

```sql
SELECT m.id, m.name, m.slots, d.slot, d.status, d.snooze_until
FROM medication m
LEFT JOIN dose_log d ON d.medication_id = m.id AND d.date = :today
WHERE m.user_id = :uid AND m.status = 'Current';
```

**Record a dose**: one row per medicine, day and slot (unique constraint `uq_dose_once`), updated if it exists.

```sql
INSERT INTO dose_log (user_id, medication_id, date, slot, status, at)
VALUES (:uid, :med_id, :date, :slot, :status, now())
ON CONFLICT (medication_id, date, slot) DO UPDATE SET status = EXCLUDED.status, at = now();
```

## 6. Admin

**Statistics** (`admin.py`, `GET /api/admin/stats`)

```sql
-- most searched terms in the last 30 days
SELECT term, count(*) AS n FROM search_log
WHERE created >= now() - interval '30 days'
GROUP BY term ORDER BY n DESC LIMIT 10;

-- catalogue size
SELECT count(*) FROM product;
SELECT count(DISTINCT maker) FROM product;

-- sign-ups per day for the last 14 days
SELECT date(created) AS day, count(*) FROM "user"
WHERE created >= current_date - 13
GROUP BY day ORDER BY day;
```

**Manufacturers** (`GET /api/admin/manufacturers`)

```sql
SELECT maker, count(id) AS products, count(DISTINCT generic) AS generics
FROM product
GROUP BY maker
ORDER BY products DESC
LIMIT 200;
```

**Change a price** (`PUT /api/admin/products/<id>`): the product row is updated, the new price is appended to the
history and the change is written to the audit log, all in one transaction.

```sql
BEGIN;
UPDATE product SET package = :package, price = :price, price_source = :source, price_updated = current_date
WHERE id = :id;
INSERT INTO price_record (product_id, price, package, unit_price, unit, source, price_date, created)
VALUES (:id, :price, :package, :unit_price, :unit, :source, current_date, now());
INSERT INTO audit_log (admin_id, action, entity, entity_id, detail, created)
VALUES (:admin_id, 'update', 'product', :id, :changes_json, now());
COMMIT;
```

**Users list** (`GET /api/admin/users`): no health data, just the count of prescriptions.

```sql
SELECT u.id, u.name, u.email, u.role, u.disabled, u.created,
       (SELECT count(*) FROM prescription p WHERE p.user_id = u.id) AS prescriptions
FROM "user" u
WHERE u.name ILIKE '%' || :q || '%' OR u.email ILIKE '%' || :q || '%'
ORDER BY u.id DESC
LIMIT 25 OFFSET :offset;
```

**Audit log, newest first** (`GET /api/admin/audit`)

```sql
SELECT a.*, u.email AS admin_email
FROM audit_log a LEFT JOIN "user" u ON u.id = a.admin_id
ORDER BY a.id DESC
LIMIT 25 OFFSET :offset;
```

**Site text** (`GET /api/content/faq`, `PUT /api/admin/content/faq`)

```sql
SELECT value, updated FROM site_content WHERE key = 'faq';

INSERT INTO site_content (key, value, updated, updated_by) VALUES ('faq', :json, now(), :admin_id)
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated = now(), updated_by = EXCLUDED.updated_by;
```

## 7. Rate limiting

One counter row per bucket, user (or IP) and minute (`ratelimit.py`). A request over the limit gets HTTP 429.

```sql
-- old windows are cleared when a new one starts
DELETE FROM rate_counter WHERE "window" < :current_window - 1;

INSERT INTO rate_counter (key, "window", count) VALUES (:bucket_and_user, :current_window, 1)
ON CONFLICT (key, "window") DO UPDATE SET count = rate_counter.count + 1
RETURNING count;
```
