"""MedEx price adapter and the prescription cost calculator.

Uses hand-made HTML fixtures (tests/fixtures/medex, fictional products) and a replaced HTTP layer. Nothing here
contacts medex.com.bd: MedEx's terms forbid automated extraction without written consent, and none is held.
"""
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app import create_app
from app.config import TestConfig
from app.models import PriceRecord, Product, db
from app.sources import medex
from app.sources.medex import client as mclient
from app.sources.medex import service
from app.sources.medex.exceptions import MedexError, MedexParseError
from app.sources.medex.parser import parse_brand_page, parse_pack_label

FIX = Path(__file__).parent / "fixtures" / "medex"


def page(name):
    return (FIX / name).read_text(encoding="utf-8")


@pytest.fixture
def app(tmp_path, monkeypatch):
    for k in ("MEDEX_AUTHORIZED", "MEDEX_CONSENT_REF", "MEDEX_BASE_URL", "MEDEX_CACHE_DAYS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MEDEX_MIN_INTERVAL", "0")
    monkeypatch.setattr(mclient.time, "sleep", lambda s: None)
    monkeypatch.setattr(mclient, "_http", lambda url: pytest.fail(f"unexpected HTTP request: {url}"))

    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    a = create_app(C)
    with a.app_context():
        common = dict(generic="Paracetamol", maker="Test Labs Ltd.", type="allopathic", source="hf-abm",
                      price_source="Test list", price_updated="2026-11-01", is_demo=False)
        db.session.add_all([
            Product(brand="Testamol", strength="500 mg", form="Tablet", source_id="9001",
                    package="Unit Price: ৳ 1.20,(100's pack: ৳ 120.00),", price=1.2, **common),
            Product(brand="Testamol", strength="120 mg/5 ml", form="Syrup", source_id="9002",
                    package="60 ml bottle: ৳ 28.00,100 ml bottle: ৳ 42.00", price=28.0, **common),
            Product(brand="Cheapamol", strength="500 mg", form="Tablet", source_id="9003",
                    package="Unit Price: ৳ 0.80,", price=0.8, **{**common, "maker": "Other Pharma Ltd."}),
        ])
        db.session.commit()
        yield a


def authorize(monkeypatch):
    monkeypatch.setenv("MEDEX_AUTHORIZED", "1")
    monkeypatch.setenv("MEDEX_CONSENT_REF", "test consent")


def serve(monkeypatch, pages, calls):
    """pages: list of fixture names / ints (HTTP status) / Exception instances, served in order."""
    def _http(url):
        calls.append(url)
        nxt = pages.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        if isinstance(nxt, int):
            return nxt, ""
        return 200, page(nxt)
    monkeypatch.setattr(mclient, "_http", _http)


def product(brand="Testamol", form="Tablet"):
    return Product.query.filter_by(brand=brand, form=form).one()


# ---------- parser ----------
def test_parse_tablet_page():
    b = parse_brand_page(page("brand_tablet.html"), "u")
    assert (b.brand, b.generic, b.strength, b.dosage_form, b.manufacturer) == \
        ("Testamol", "Paracetamol", "500 mg", "Tablet", "Test Labs Ltd.")
    assert b.unit_price == 1.5
    assert [(p.label, p.size, p.unit, p.price) for p in b.packs] == [("100's pack", 100, "unit", 150.0)]


def test_parse_syrup_page_reads_every_bottle_size():
    b = parse_brand_page(page("brand_syrup.html"))
    assert b.unit_price is None
    assert [(p.size, p.unit, p.price) for p in b.packs] == [(60, "ml", 30.0), (100, "ml", 45.0)]


def test_changed_html_structure_is_an_error_not_partial_data():
    with pytest.raises(MedexParseError):
        parse_brand_page(page("changed_layout.html"))
    with pytest.raises(MedexParseError):
        parse_brand_page("")


@pytest.mark.parametrize("label,expected", [("20's pack", (20, "unit")), ("100 ml bottle", (100, "ml")),
                                            ("15 gm tube", (15, "gm")), ("200 metered doses", (200, "dose")),
                                            ("Box", (None, "pack"))])
def test_pack_labels(label, expected):
    assert parse_pack_label(label) == expected


# ---------- authorization gate ----------
def test_without_authorization_nothing_is_requested(app, monkeypatch):
    assert medex.configured() is False
    monkeypatch.setenv("MEDEX_AUTHORIZED", "1")                 # flag alone is not enough: consent must be recorded
    assert medex.configured() is False
    with pytest.raises(MedexError) as e:
        mclient.get("/brands/9001")
    assert e.value.code == "not_authorized"
    q, status = service.quote(product())
    assert status == "not_authorized" and q.source == "Test list" and q.listed_price == 1.2   # catalogue price
    assert PriceRecord.query.filter_by(price_kind="medex").count() == 0


# ---------- authorized lookups (fixtures) ----------
def test_authorized_lookup_is_verified_stored_and_cached(app, monkeypatch):
    authorize(monkeypatch)
    calls = []
    serve(monkeypatch, ["brand_tablet.html"], calls)
    q, status = service.quote(product())
    assert status == "fresh" and q.listed_price == 1.5 and q.price_unit == "unit" and q.currency == "BDT"
    assert q.source.startswith("MedEx") and q.source_url.endswith("/brands/9001") and q.price_type == "listed"
    assert q.fetched_at and q.last_updated
    q2, status2 = service.quote(product())                      # cache hit: no second request
    assert status2 == "cached" and q2.listed_price == 1.5 and len(calls) == 1


def test_cache_expires(app, monkeypatch):
    authorize(monkeypatch)
    calls = []
    serve(monkeypatch, ["brand_tablet.html", "brand_tablet.html"], calls)
    service.quote(product())
    _, status = service.quote(product(), now=datetime.now() + timedelta(days=8))
    assert status == "fresh" and len(calls) == 2


def test_network_failure_falls_back_without_inventing(app, monkeypatch):
    authorize(monkeypatch)
    calls = []
    serve(monkeypatch, [TimeoutError("timed out")] * 4, calls)
    q, status = service.quote(product())
    assert status == "unreachable" and len(calls) == 4          # 1 try + 3 retries
    assert q.source == "Test list" and q.listed_price == 1.2    # the catalogue's own listed price, labelled as such


def test_network_failure_with_old_cache_reports_stale(app, monkeypatch):
    authorize(monkeypatch)
    calls = []
    serve(monkeypatch, ["brand_tablet.html"] + [ConnectionError("down")] * 4, calls)
    service.quote(product())
    q, status = service.medex_quote(product(), now=datetime.now() + timedelta(days=30))
    assert status == "stale" and q.data_status == "stale" and q.listed_price == 1.5


def test_server_error_is_retried(app, monkeypatch):
    authorize(monkeypatch)
    calls = []
    serve(monkeypatch, [503, "brand_tablet.html"], calls)
    assert service.quote(product())[1] == "fresh" and len(calls) == 2


def test_page_for_a_different_form_is_not_used(app, monkeypatch):
    authorize(monkeypatch)
    serve(monkeypatch, ["brand_syrup.html"], [])
    q, status = service.quote(product())                       # tablet product, syrup page
    assert status == "mismatch" and q.source == "Test list"
    assert PriceRecord.query.filter_by(price_kind="medex").count() == 0


def test_missing_strength_is_a_mismatch(app, monkeypatch):
    authorize(monkeypatch)
    serve(monkeypatch, ["brand_no_strength.html"], [])
    assert service.quote(product())[1] == "mismatch"


def test_missing_price_is_not_filled_in(app, monkeypatch):
    authorize(monkeypatch)
    serve(monkeypatch, ["brand_no_price.html"], [])
    q, status = service.medex_quote(product())
    assert q is None and status == "not_found"
    assert PriceRecord.query.filter_by(price_kind="medex").count() == 0


def test_not_found_page(app, monkeypatch):
    authorize(monkeypatch)
    serve(monkeypatch, [404], [])
    assert service.quote(product())[1] == "not_found"


# ---------- matching ----------
def test_candidates_need_more_than_the_brand_name(app):
    top, _ = service.candidates("Testamol")
    assert service.is_ambiguous(top) and len(top) == 2          # tablet and syrup: not picked
    top, _ = service.candidates("Testamol", strength="500 mg")
    assert [p.form for p in top] == ["Tablet"] and not service.is_ambiguous(top)
    top, _ = service.candidates("Testamol", form="Syp")
    assert [p.form for p in top] == ["Syrup"]
    assert service.candidates("Nosuchbrand") == ([], [])


# ---------- prescription cost estimate ----------
def login(app):
    c = app.test_client()
    c.post("/api/auth/register", json={"name": "T", "email": "m@test.com", "password": "secret123"})
    return c


def test_estimate_lines_statuses_and_disclaimer(app):
    c = login(app)
    twice = {"morning": 1, "noon": 0, "evening": 0, "night": 1}
    r = c.post("/api/prices/estimate", json={"items": [
        {"name": "Testamol", "strength": "500 mg", "pattern": twice, "duration_days": 5},          # tablet
        {"name": "Testamol", "form": "Syrup", "dose": "5 ml", "pattern": twice, "duration_days": 7},  # syrup
        {"name": "Testamol", "form": "Syrup", "pattern": twice, "duration_days": 7},                # no ml dose
        {"name": "Testamol", "pattern": twice, "duration_days": 5},                                 # ambiguous
        {"name": "Wrongname", "duration_days": 5},                                                  # unknown
    ]}).get_json()
    tab, syr, syr_nodose, amb, unknown = r["items"]
    assert tab["estimate"] == 12.0 and tab["quantity"] == 10 and tab["quantity_unit"] == "tablet/capsule"  # 1.20 x 10
    assert tab["data_status"] == "available" and tab["quote"]["currency"] == "BDT"
    assert tab["price_source_status"] == "not_authorized" and tab["quote"]["source"] == "Test list"
    assert tab["cheapest"]["product"]["brand"] == "Cheapamol"
    # 5 ml x 2 x 7 days = 70 ml: one 100 ml bottle (42) is cheaper than two 60 ml bottles (56)
    assert syr["estimate"] == 42.0 and syr["quantity"] == 1 and syr["quantity_unit"] == "100 ml bottle"
    assert syr_nodose["estimate"] is None and "per tablet" in syr_nodose["reason"]
    assert amb["estimate"] is None and amb["data_status"] == "ambiguous" and len(amb["candidates"]) == 2
    assert unknown["product"] is None and "catalogue" in unknown["reason"]
    assert r["total"] == 54.0 and r["priced"] == 2
    assert set(r["unpriced"]) == {"Testamol", "Wrongname"}
    assert r["disclaimer"] == ("Estimated medicine cost based on available listed prices. "
                               "Actual pharmacy prices may vary.")


def test_real_layout_details_two_form_labels_and_strip_count_packs():
    html = ('<h1 class="brand"> Testamol <small title="Dosage Form">Tablet</small><small title="Dosage Form">Tablet</small></h1>'
            '<div title="Generic Name"><a href="/generics/1/x">Paracetamol</a></div><div title="Strength">500 mg</div>'
            '<div class="package-container">Unit Price: ৳ 1.20 (51 x 10: ৳ 612.00) Strip Price: ৳ 12.00</div>')
    b = parse_brand_page(html)
    assert b.brand == "Testamol" and b.dosage_form == "Tablet" and b.unit_price == 1.2
    assert (b.packs[0].size, b.packs[0].unit, b.packs[0].price) == (510, "unit", 612.0)


def test_products_imported_without_brand_id_use_the_id_table():
    p = Product(brand="Napa", strength="500 mg", form="Tablet", maker="Beximco Pharmaceuticals Ltd.",
                source="medicine.csv (MedEx)", source_id=None)
    assert service.brand_path(p) == "/brands/10452"
    assert service.brand_path(Product(brand="Nosuchbrand", strength="1 mg", form="Tablet", source="x")) is None


def test_bottle_labels_with_flavour_notes():
    from app.sources.medex.parser import parse_prices
    up, packs = parse_prices("60 ml bottle (Mixed fruit flavour): ৳ 35.00 , 100 ml bottle (Banana flavour): ৳ 50.00")
    assert up is None and [(p.size, p.unit, p.price) for p in packs] == [(60, "ml", 35.0), (100, "ml", 50.0)]
    up, packs = parse_prices("Unit Price: ৳ 1.20 (51 x 10: ৳ 612.00) Strip Price: ৳ 12.00")
    assert up == 1.2 and packs[0].size == 510


def test_verify_tolerates_renames_and_notes_but_not_another_brand():
    from types import SimpleNamespace as NS
    from app.sources.medex.schemas import MedexBrand
    prod = NS(brand="Acteria", strength="", form="Syrup", generic="Herbal cough syrup [Adhatoda Vasica]",
              maker="Hamdard Bangladesh")
    page = MedexBrand(brand="Acteria (For kids)", generic="Herbal cough syrup [Vasakarista]", strength="",
                      dosage_form="Syrup", manufacturer="Hamdard Laboratories (WAQF) BD", unit_price=None, packs=[])
    assert service.verify(page, prod) == []
    page.brand = "Alkof"
    assert service.verify(page, prod) == ["brand"]
    page.brand, page.manufacturer = "Acteria", "Square Pharmaceuticals PLC."
    assert service.verify(page, prod) == ["manufacturer"]
    prod.generic, page.generic, page.manufacturer = "Betacarotene + Vitamin C", "Beta carotene + Vitamin C", "Hamdard"
    assert service.verify(page, prod) == []


def test_captcha_page_is_not_bypassed_and_pauses_lookups(app, monkeypatch):
    authorize(monkeypatch)
    monkeypatch.setitem(mclient._blocked, "until", 0.0)
    calls = []
    serve(monkeypatch, ["security_check.html"], calls)
    q, status = service.quote(product())
    assert status == "blocked" and q.source == "Test list"            # catalogue price, nothing invented
    assert PriceRecord.query.filter_by(price_kind="medex").count() == 0
    with pytest.raises(MedexError) as e:                                 # paused: no second request is sent
        mclient.get("/brands/1", sleep=lambda s: None)
    assert e.value.code == "blocked" and len(calls) == 1
    monkeypatch.setitem(mclient._blocked, "until", 0.0)
