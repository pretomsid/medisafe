"""Hybrid catalogue sync (sources/medex/sync.py): the original dataset is kept and only verified MedEx data is written.

Hand-made fixtures with fictional products and a replaced HTTP layer, like test_medex.py: nothing here contacts
medex.com.bd. Each test is one of the Feature 2 scenarios.
"""
import hashlib
from datetime import datetime
from pathlib import Path

import pytest

from test_api import _make_admin, signup
from test_medex import app, authorize, serve  # noqa: F401  (app is a pytest fixture)

from app.models import PriceRecord, Product, SyncRun, db
from app.sources.medex import client as mclient
from app.sources.medex import service, sync

NOW = datetime(2026, 12, 14, 10, 0, 0)


def tablet():
    return Product.query.filter_by(brand="Testamol", form="Tablet").one()


def snapshot(p):
    return (p.brand, p.generic, p.strength, p.form, p.maker, p.price, p.package, p.price_source, p.price_updated,
            p.data_status or "original")


def all_products():
    return {p.id: snapshot(p) for p in Product.query.order_by(Product.id)}


@pytest.fixture
def authorized(app, monkeypatch):  # noqa: F811
    authorize(monkeypatch)
    mclient._blocked["until"] = 0.0
    yield app
    mclient._blocked["until"] = 0.0


# 1. verified match: price updated, old price kept, tracking fields set
def test_verified_match_updates_price_and_keeps_history(authorized, monkeypatch):
    calls = []
    serve(monkeypatch, ["brand_tablet.html"], calls)
    rec = sync.run(limit=1, now=NOW)
    p = tablet()
    assert rec.status == "done" and calls[0].endswith("/brands/9001")
    assert (p.price, p.package) == (1.5, "Unit Price: ৳ 1.50,100's pack: ৳ 150.00")
    assert p.price_source.startswith("MedEx") and p.price_updated == "2026-12-14"
    assert p.data_status == "scraped_update" and p.last_price_update == "2026-12-14T10:00:00"
    assert p.last_scrape_attempt == "2026-12-14T10:00:00" and p.last_scrape_result == "updated"
    hist = PriceRecord.query.filter_by(product_id=p.id).order_by(PriceRecord.id).all()
    assert [h.price for h in hist] == [1.2, 1.5]                     # the original price is still in the history
    assert hist[0].source == "Test list" and hist[1].source.startswith("MedEx")
    c = rec.counts
    assert (c["attempted"], c["matched"], c["updated"], c["unmatched"], c["failed"]) == (1, 1, 1, 0, 0)
    q, status = service.quote(p, now=NOW)                            # the cost calculator uses it (cache)
    assert status == "cached" and q.listed_price == 1.5
    d = p.to_dict()
    assert d["data_status"] == "scraped_update" and d["last_scrape_result"] == "updated"


def test_same_price_is_confirmed_without_a_new_history_row(authorized, monkeypatch):
    serve(monkeypatch, ["brand_tablet.html"], [])
    sync.run(limit=1, now=NOW)
    n = PriceRecord.query.count()
    serve(monkeypatch, ["brand_tablet.html"], [])
    p = tablet()
    assert sync.sync_product(p, NOW) == ("unchanged", "")
    db.session.commit()
    assert PriceRecord.query.count() == n and tablet().price == 1.5


# 2. not found: left exactly as it is, never marked unavailable or removed
def test_not_found_leaves_the_record_unchanged(authorized, monkeypatch):
    db.session.add(Product(brand="Localamol", generic="Paracetamol", strength="500 mg", form="Tablet",
                           maker="Local Ltd.", source="admin", price=2.0, package="Unit Price: ৳ 2.00"))
    db.session.commit()
    before = all_products()
    calls = []
    serve(monkeypatch, [404, 404, 404], calls)
    rec = sync.run(limit=10, now=NOW)
    assert all_products() == before                                  # nothing deleted, blanked or zeroed
    assert len(calls) == 3                                           # Localamol has no MedEx page: no request
    assert rec.counts["unmatched"] == 4 and rec.counts["unmatched_by_reason"] == \
        {"no_page": 1, "not_found": 3, "mismatch": 0}
    assert rec.counts["failed"] == 0 and rec.counts["updated"] == 0
    assert tablet().last_scrape_result == "not_found" and tablet().price == 1.2
    local = Product.query.filter_by(brand="Localamol").one()
    assert local.last_scrape_attempt is None and local.last_scrape_result == "no_page"


# 3. new medicine: duplicate check first, then added with its source
def test_new_medicine_is_added_after_a_duplicate_check(authorized, monkeypatch):
    calls = []
    serve(monkeypatch, ["brand_new.html", "brand_duplicate.html", "brand_new_incomplete.html"], calls)
    rec = sync.run(limit=0, new_ids=["5001", "9001", "5002", "5003"], now=NOW)
    assert len(calls) == 3                                           # 9001 is already in the catalogue: no request
    new = Product.query.filter_by(brand="Newamol").one()
    assert (new.source, new.source_id, new.strength, new.form, new.maker) == \
        ("medex", "5001", "650 mg", "Tablet", "Test Labs Ltd.")
    assert new.price == 2.0 and new.data_status == "scraped_new" and new.price_source.startswith("MedEx")
    assert new.source_url.endswith("/brands/5001") and new.type == "allopathic"     # type from the same generic
    assert PriceRecord.query.filter_by(product_id=new.id).count() == 1
    assert Product.query.filter_by(brand="Cheapamol").count() == 1  # same medicine under another id: not added
    assert Product.query.filter_by(brand="Halfamol").count() == 0   # no manufacturer: not added
    c = rec.counts
    assert (c["new_checked"], c["new_added"], c["new_duplicates"], c["new_rejected"]) == (4, 1, 2, 1)
    assert c["total_original"] == 3


# 4. incomplete or suspicious data: never overwrites
@pytest.mark.parametrize("fixture,outcome", [("brand_no_price.html", "incomplete"),
                                             ("brand_suspicious.html", "suspicious")])
def test_incomplete_or_suspicious_data_is_held_not_written(authorized, monkeypatch, fixture, outcome):
    before = snapshot(tablet())
    serve(monkeypatch, [fixture], [])
    rec = sync.run(limit=1, now=NOW)
    assert snapshot(tablet()) == before
    assert tablet().last_scrape_result == outcome and rec.counts["held_for_review"] == 1
    assert rec.counts["updated"] == 0 and PriceRecord.query.count() == 0
    assert rec.details[0]["outcome"] == outcome and rec.details[0]["note"]


def test_price_in_another_unit_is_suspicious(authorized, monkeypatch):
    p = tablet()
    p.package = "60 ml bottle: ৳ 28.00"               # the stored price is per ml, the page per tablet
    db.session.commit()
    serve(monkeypatch, ["brand_tablet.html"], [])
    assert sync.sync_product(p, NOW)[0] == "suspicious"


# 5. never the wrong medicine: a page that doesn't verify is not applied
def test_wrong_medicine_is_never_updated(authorized, monkeypatch):
    before = all_products()
    # the tablet's page turns out to be the syrup, the syrup's page lacks a strength, Cheapamol's is Testamol's
    serve(monkeypatch, ["brand_syrup.html", "brand_no_strength.html", "brand_tablet.html"], [])
    rec = sync.run(limit=3, now=NOW)
    assert all_products() == before
    assert rec.counts["unmatched_by_reason"]["mismatch"] == 3 and rec.counts["updated"] == 0
    assert {d["note"] for d in rec.details} == {"differs in strength, dosage_form",
                                                "differs in brand, manufacturer"}


# 6. scraping failures and blocking: existing data untouched, CAPTCHA never bypassed
def test_network_failures_keep_data_and_stop_after_three(authorized, monkeypatch):
    before = all_products()
    calls = []
    serve(monkeypatch, [OSError("down")] * 12, calls)
    rec = sync.run(limit=10, now=NOW)
    assert all_products() == before
    assert rec.status == "stopped_failures" and rec.counts["failed"] == 3
    assert len(calls) == 12                                          # 3 products x (1 + 3 client retries)


def test_captcha_stops_the_run_and_nothing_is_bypassed(authorized, monkeypatch):
    before = all_products()
    calls = []
    serve(monkeypatch, ["brand_tablet.html", "security_check.html"], calls)
    rec = sync.run(limit=3, new_ids=["5001"], now=NOW)
    assert rec.status == "stopped_blocked" and len(calls) == 2      # no further request after the CAPTCHA
    after = all_products()
    assert after[tablet().id][5] == 1.5                              # finished before the CAPTCHA: kept
    assert {k: v for k, v in after.items() if k != tablet().id} == \
        {k: v for k, v in before.items() if k != tablet().id}
    assert Product.query.filter_by(brand="Newamol").count() == 0
    assert sync.run(limit=3, now=NOW).status == "stopped_blocked" and len(calls) == 2   # paused: still no request


# 7. without MedEx's written consent nothing is requested
def test_without_consent_nothing_is_requested(app, monkeypatch):  # noqa: F811
    before = all_products()
    rec = sync.run(limit=10, new_ids=["5001"], now=NOW)              # _http fails the test if it is ever called
    assert rec.status == "not_authorized" and rec.counts["attempted"] == 0
    assert all_products() == before


# 8. dry run: compares, writes nothing but the run report
def test_dry_run_writes_nothing(authorized, monkeypatch):
    before = all_products()
    serve(monkeypatch, ["brand_tablet.html", "brand_syrup.html", 404, "brand_new.html"], [])
    rec = sync.run(limit=3, new_ids=["5001"], dry_run=True, now=NOW)
    assert all_products() == before and PriceRecord.query.count() == 0
    assert tablet().last_scrape_attempt is None
    c = rec.counts
    assert (c["updated"], c["unmatched"], c["new_added"]) == (2, 1, 1) and rec.dry_run


def test_no_dataset_file_is_modified(authorized, monkeypatch):
    files = [Path(sync.__file__).with_name("brand_ids.json.gz")]
    raw = Path(__file__).resolve().parents[2] / "data" / "raw"
    files += sorted(f for f in raw.rglob("*") if f.is_file())[:50] if raw.exists() else []
    digest = {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    serve(monkeypatch, ["brand_tablet.html", "brand_syrup.html", 404, "brand_new.html"], [])
    sync.run(limit=3, new_ids=["5001"], now=NOW)
    assert {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in files} == digest


def test_next_run_continues_with_products_not_yet_tried(authorized, monkeypatch):
    calls = []
    serve(monkeypatch, ["brand_tablet.html"], calls)
    sync.run(limit=1, now=NOW)
    serve(monkeypatch, ["brand_syrup.html"], calls)
    sync.run(limit=1, now=NOW)
    assert [c.rsplit("/", 1)[1] for c in calls] == ["9001", "9002"]


def test_unexpected_error_leaves_the_product_as_it_was(authorized, monkeypatch):
    before = snapshot(tablet())
    serve(monkeypatch, ["brand_tablet.html", 404, 404], [])

    def boom(*a, **k):
        raise RuntimeError("bug")
    monkeypatch.setattr(sync.pricing, "record_price", boom)
    rec = sync.run(limit=3, now=NOW)
    assert snapshot(tablet()) == before and tablet().last_scrape_result == "error"
    assert rec.status == "done" and rec.counts["failed"] == 1 and rec.counts["unmatched"] == 2


# ---------- admin, schedule, CLI ----------
def test_admin_can_see_and_run_the_sync(authorized, monkeypatch):
    c = authorized.test_client()
    signup(c, "patient@test.com")
    assert c.get("/api/admin/medex-sync").status_code == 403
    c.post("/api/auth/logout")
    _make_admin(c)
    serve(monkeypatch, ["brand_tablet.html"], [])
    r = c.post("/api/admin/medex-sync", json={"limit": 1})
    assert r.status_code == 200 and r.json["counts"]["updated"] == 1 and r.json["details"][0]["outcome"] == "updated"
    assert c.post("/api/admin/medex-sync", json={"new_ids": "12a"}).status_code == 400
    s = c.get("/api/admin/medex-sync").json
    assert s["records"] == {"original": 2, "scraped_update": 1} and s["runs"][0]["trigger"] == "admin"
    assert s["schedule"] == {"enabled": False, "authorized": True, "batch": 10}
    assert c.get(f"/api/admin/medex-sync/{r.json['id']}").json["details"][0]["brand"] == "Testamol"
    assert c.get("/api/admin/audit?entity=catalogue").json["items"][0]["action"] == "sync"


def test_scheduled_run_needs_the_secret_and_the_switch(authorized, monkeypatch):
    c = authorized.test_client()
    assert c.get("/api/cron/medex-sync").status_code == 401                         # no CRON_SECRET set
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    assert c.get("/api/cron/medex-sync", headers={"Authorization": "Bearer wrong"}).status_code == 401
    ok = {"Authorization": "Bearer s3cret"}
    assert c.get("/api/cron/medex-sync", headers=ok).json["ran"] is False            # switch off: no request
    monkeypatch.setenv("MEDEX_SYNC_ENABLED", "1")
    monkeypatch.setenv("MEDEX_SYNC_BATCH", "1")
    serve(monkeypatch, ["brand_tablet.html"], [])
    r = c.get("/api/cron/medex-sync", headers=ok).json
    assert r["ran"] and r["trigger"] == "schedule" and r["counts"]["updated"] == 1
    assert SyncRun.query.count() == 1


def test_cli_prints_the_counts(authorized, monkeypatch):
    serve(monkeypatch, ["brand_tablet.html", 404], [])
    out = authorized.test_cli_runner().invoke(args=["sync-medex", "--limit", "1", "--new-ids", "5009"]).output
    assert "Total original records:   3" in out and "Updated:                  1" in out
    assert "New medicines added:      0" in out
