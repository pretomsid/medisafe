"""DGDA approved-price crawl and import. Fixture pages are hand-made with fictional products; no network."""
import json
from pathlib import Path

import pytest

from app import create_app, pricing
from app.config import TestConfig
from app.models import PriceRecord, Product, db
from app.sources import dgda_prices as d

FIX = Path(__file__).parent / "fixtures" / "dgda"


def page(name):
    return (FIX / name).read_text(encoding="utf-8")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DGDA_MIN_INTERVAL", "0.5")
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    monkeypatch.setattr(d, "_http", lambda *a, **k: pytest.fail("unexpected HTTP request"))

    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    a = create_app(C)
    with a.app_context():
        common = dict(generic="Paracetamol", maker="Test Pharma Ltd.", type="allopathic", source="hf-abm",
                      price_source="Test list", price_updated="2026-11-01", is_demo=False)
        db.session.add_all([
            Product(brand="Testamol", strength="500 mg", form="Tablet", package="Unit Price: ৳ 1.20,", price=1.2,
                    **common),
            Product(brand="Testamol", strength="120 mg/5 ml", form="Syrup", package="60 ml bottle: ৳ 28.00",
                    price=28.0, **common),
        ])
        db.session.commit()
        yield a


def test_parse_company_list_and_price_pages():
    rows = d.parse_company_products(page("company.html"))
    assert [r["form"] for r in rows] == ["Tablet", "Syrup"]
    assert rows[0]["path"].startswith("?Medicine_Price_Detail/Test Pharma Ltd./Testamol/")
    t = d.parse_price_detail(page("detail_tablet.html"))
    assert (t["brand"], t["form"], t["strength"], t["company"]) == ("Testamol", "Tablet", "500 mg", "Test Pharma Ltd.")
    assert t["packs"] == [["10 x 10 in Blister Pack", 1.5], ["20 x 10 in Blister Pack", 1.5]]


@pytest.mark.parametrize("packs, text, per", [
    ([["10 x 10 in Blister Pack", 2.51]], "Unit Price: ৳ 2.51 (10 x 10: ৳ 251.00)", (2.51, "unit")),
    ([["50 in Blister Pack", 4.03]], "Unit Price: ৳ 4.03 (50's pack: ৳ 201.50)", (4.03, "unit")),
    ([["1 Vial", 95]], "Unit Price: ৳ 95.00", (95.0, "unit")),
    ([["50 ml in Bottle", 200.0]], "50 ml bottle: ৳ 200.00", (4.0, "ml")),      # liquid: price is per bottle
    ([["25 gm in Tube Pack", 75.0]], "25 gm tube: ৳ 75.00", (3.0, "gm")),
    ([], "", (None, None)),
])
def test_package_text_keeps_pack_and_unit_prices_apart(packs, text, per):
    assert d.package_text(packs) == text
    assert pricing.normalized_price(text) == per


@pytest.mark.parametrize("packs, form, text", [
    ([["120 Puffs in Refill Pack", 500.0]], "Aerosol Inhalation", "120 metered doses: ৳ 500.00"),
    ([["200 pack", 240.0]], "Inhaler", "200 metered doses: ৳ 240.00"),
    ([["1 x 4 Vial", 25.17]], "Injection", "Unit Price: ৳ 25.17"),
])
def test_inhalers_and_injections(packs, form, text):
    assert d.package_text(packs, form) == text


def test_strength_order_and_spacing_do_not_matter():
    assert d.strength_sig("65 mg + 500 mg") == d.strength_sig("500 mg+65 mg")
    assert d.strength_sig("50 mg/100 gm") == d.strength_sig("50mg/100g")
    assert d.strength_sig("500 mg") != d.strength_sig("250 mg")


def test_crawl_only_requests_catalogue_products_and_import_updates_prices(app, tmp_path, monkeypatch):
    calls = []
    other = page("company.html").replace("Testamol", "Unknownol")

    def http(method, url, data=None):
        calls.append(url)
        if "Company_Information" in url:
            return 200, "<table><tr><td>1</td><td>Test Pharma Ltd.</td></tr><tr><td>2</td><td>Other</td></tr></table>"
        if "Ajax_Company_Name_Search" in url:
            return 200, json.dumps([{"label": "Test Pharma Ltd.", "value": "T001"}] if "Test" in url else
                                   [{"label": "Other", "value": "O001"}])
        if "Company_Wise_Search" in url:
            return 200, page("company.html") if data["post_id"] == "T001" else other
        if "0000000001" in url:
            return 200, page("detail_tablet.html")
        if "0000000002" in url:
            return 200, page("detail_syrup.html")
        pytest.fail(f"unexpected request {url}")
    monkeypatch.setattr(d, "_http", http)
    out = str(tmp_path / "prices.jsonl")
    stats = d.crawl(out, echo=lambda *a: None)
    assert stats["pages"] == 2 and stats["skipped_not_in_catalogue"] == 2   # Unknownol pages never requested
    assert not any("Unknownol" in c for c in calls)

    n = len(calls)
    assert d.crawl(out, echo=lambda *a: None)["pages"] == 0                 # resumed: no price page twice
    assert not any("Medicine_Price_Detail" in c for c in calls[n:])

    counts = d.import_prices(out, today="2026-12-06")
    assert counts["updated"] == 2 and counts["no_match"] == 0
    tab = Product.query.filter_by(brand="Testamol", form="Tablet").one()
    syr = Product.query.filter_by(brand="Testamol", form="Syrup").one()
    assert pricing.normalized_price(tab.package) == (1.5, "unit")
    assert syr.package == "60 ml bottle: ৳ 40.00"
    assert tab.price_source == d.SOURCE_NAME and tab.price_updated == "2026-12-06"
    assert "Medicine_Price_Detail" in tab.source_url
    assert PriceRecord.query.filter_by(product_id=tab.id).count() >= 1
    assert d.import_prices(out)["unchanged"] == 2                           # second import changes nothing


def test_implausible_jump_is_held_back(app, tmp_path):
    out = tmp_path / "p.jsonl"
    rec = dict(d.parse_price_detail(page("detail_tablet.html")), kind="price", path="x", url="u")
    rec["packs"] = [["10 x 10 in Blister Pack", 150.0]]              # strip price written as unit price
    out.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    c = d.import_prices(str(out))
    assert c["suspicious"] == 1 and c["updated"] == 0
    assert Product.query.filter_by(brand="Testamol", form="Tablet").one().price_source == "Test list"


def test_import_dry_run_changes_nothing(app, tmp_path):
    out = tmp_path / "p.jsonl"
    rec = dict(d.parse_price_detail(page("detail_tablet.html")), kind="price", path="x", url="u")
    out.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    assert d.import_prices(str(out), dry_run=True)["updated"] == 1
    assert Product.query.filter_by(brand="Testamol", form="Tablet").one().price_source == "Test list"
