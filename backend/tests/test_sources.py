"""Oushodh and DGDA adapters. The Oushodh payloads follow the documented schema (OpenAPI 1.0.1, components.schemas
Medicine / Page / Meta / Error); the HTTP layer is replaced in tests only, the real API is never imitated in the app."""
import json

import pytest

from app import create_app
from app.config import TestConfig
from app.models import ImportRun, PriceRecord, Product, ProductIngredient
from app.sources import dgda, oushodh


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("OUSHODH_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_PAID_PROVIDERS", raising=False)

    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    a = create_app(C)
    with a.app_context():
        yield a


def med(i, **kw):
    """A Medicine object with the fields the schema defines (values are test values)."""
    base = {"id": f"T{i}", "uuid": f"00000000-0000-0000-0000-00000000000{i}", "brand": f"Test Brand {i}",
            "category": None, "product_name": f"Test Brand {i} 500 mg Tablet", "product_image": None, "images": [],
            "unit": "tablet", "size": "10's strip", "price": 2.0, "price_per": "Tablet", "price_source": "test",
            "unit_prices": [], "prices": {"currency": "BDT", "unit": None, "sizes": [], "strip": None, "packs": []},
            "description_en": None, "description_bn": None, "dosage_form": "Tablet", "strength": "500 mg",
            "generic_name": "Paracetamol", "manufacturer": "Test Maker", "source_url": None,
            "last_updated": "2026-11-20T10:00:00Z", "dgda_listed": True, "medicine_type": "allopathic"}
    return {**base, **kw}


def fake_http(pages, calls):
    def _http(url, key):
        calls.append(url)
        assert key == "oush_test"
        if url.endswith("/v1/meta"):
            return 200, {}, json.dumps({"client": "x", "id_profile": "default", "medicines": 2, "last_import": "2026-11-28T00:00:00Z"}).encode()
        page = pages.pop(0)
        if page == 429:
            return 429, {"Retry-After": "1"}, json.dumps({"error": {"code": "rate_limited", "message": "slow down"}}).encode()
        return 200, {}, json.dumps(page).encode()
    return _http


def test_oushodh_not_configured_calls_nothing(app, monkeypatch):
    monkeypatch.setattr(oushodh, "_http", lambda *a: pytest.fail("must not call the API without a key"))
    assert oushodh.status()["configured"] is False
    with pytest.raises(oushodh.OushodhError) as e:
        oushodh.get("/v1/meta")
    assert e.value.code == "not_configured"
    out = app.test_cli_runner().invoke(args=["sync-oushodh"])
    assert out.exit_code != 0 and "disabled" in out.output
    monkeypatch.setenv("OUSHODH_API_KEY", "oush_test")                   # a key alone is not enough (free-first policy)
    assert oushodh.configured() is False


def test_oushodh_sync_pages_retries_and_upserts(app, monkeypatch):
    monkeypatch.setenv("OUSHODH_API_KEY", "oush_test")
    monkeypatch.setenv("ALLOW_PAID_PROVIDERS", "1")
    calls = []
    pages = [429, {"items": [med(1)], "next": "c2", "total": 2},
             {"items": [med(2, generic_name="Paracetamol + Caffeine", strength="500 mg+65 mg", dgda_listed=False)],
              "next": None, "total": 2}]
    monkeypatch.setattr(oushodh, "_http", fake_http(pages, calls))
    run = oushodh.sync(sleep=lambda s: None)
    assert run.status == "ok" and run.counts["products_new"] == 2 and run.counts["price_records"] == 2
    assert "cursor=c2" in calls[2] and "limit=500" in calls[0]
    p1 = Product.query.filter_by(source="oushodh", source_id="T1").one()
    assert p1.dgda_status == "listed_oushodh" and p1.oushodh_id.endswith("1") and p1.price_updated == "2026-11-20"
    p2 = Product.query.filter_by(source_id="T2").one()
    assert p2.dgda_status == "unverified"                                            # dgda_listed false
    assert [i.source_name for i in ProductIngredient.query.filter_by(product_id=p2.id).order_by(ProductIngredient.position)] == ["Paracetamol", "Caffeine"]
    assert PriceRecord.query.filter_by(product_id=p1.id).one().price_kind == "oushodh"
    # same data again: nothing changes
    monkeypatch.setattr(oushodh, "_http", fake_http([{"items": [med(1)], "next": None, "total": 1}], []))
    again = oushodh.sync(sleep=lambda s: None)
    assert again.counts["products_unchanged"] == 1 and Product.query.filter_by(source="oushodh").count() == 2
    assert oushodh.status()["configured"] is True


def test_oushodh_errors_are_reported(app, monkeypatch):
    monkeypatch.setenv("OUSHODH_API_KEY", "oush_test")
    monkeypatch.setenv("ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setattr(oushodh, "_http", lambda url, key: (401, {}, b'{"error": {"code": "unauthorized", "message": "bad key"}}'))
    st = oushodh.status()
    assert st["ok"] is False and "bad key" in st["message"]
    with pytest.raises(oushodh.OushodhError):
        oushodh.sync(sleep=lambda s: None)
    assert ImportRun.query.filter_by(kind="oushodh").one().status == "failed"


def test_dgda_status_and_verification_rules():
    st = dgda.status(force=True, probe=lambda url: 502)
    assert st["available"] is False and "not answering" in st["message"]
    assert dgda.status(force=True, probe=lambda url: 200)["available"] is True
    assert dgda.validate_verification("verified_registry", "") is not None              # needs a reference
    assert dgda.validate_verification("verified_registry", "DAR 123-456-789") is None
    assert dgda.validate_verification("listed_oushodh", "x") is not None                # only the provider sets it
    assert dgda.validate_verification("not_matched", "") is None
    assert dgda.validate_verification("bogus", "") is not None
