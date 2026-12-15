"""Price calculator: a known listed price with no quantity is "quantity needed", not "price unavailable".
Interaction checker: hand-typed copies of listed medicines are not repeats; unmatched medicines can be checked
once their active ingredient is given; the report counts every medicine sent."""
from app import pricing
from app.interactions import brand_lookup
from tests.test_api import client, no_network, register, reset_login_limits  # noqa: F401  (fixtures)


def test_pack_size_from_listed_package():
    assert pricing.pack_size("Unit Price: ৳ 48.00,(10's pack: ৳ 480.00),") == (10, "pack")
    assert pricing.pack_size("Unit Price: ৳ 1.90 (10 x 10: ৳ 190.00)") == (10, "strip")
    assert pricing.pack_size("Unit Price: ৳ 200.00") == (None, None)
    assert pricing.pack_size("100 ml bottle: ৳ 40.00") == (None, None)


def test_price_known_but_quantity_missing_is_reported_as_needs_quantity(client):
    register(client)
    r = client.post("/api/prices/estimate", json={"items": [{"name": "Alpha"}, {"name": "Mysterium"}]}).get_json()
    alpha, unknown = r["items"]
    assert alpha["unit_price"] == 1.2 and alpha["estimate"] is None      # price known, quantity never guessed
    assert r["needs_quantity"] == ["Alpha"] and r["no_price"] == ["Mysterium"]
    assert r["total"] is None and r["unpriced"] == ["Alpha", "Mysterium"]


def test_manual_copy_of_current_medicine_is_not_a_repeat(client):
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "status": "Current"})
    d = client.post("/api/interactions/report", json={"extra": [{"name": "Alpha", "source": "manual"},
                                                                {"name": "Delta", "source": "manual"}]}).get_json()
    assert d["repeats"] == []
    assert d["total"] == 2 and [m["name"] for m in d["medicines"]] == ["Alpha", "Delta"] and len(d["pairs"]) == 1


def test_unmatched_medicine_is_checked_once_its_ingredient_is_given(client):
    register(client)
    client.post("/api/meds", json={"name": "Flunifen", "status": "Current"})       # not in the catalogue
    first = client.post("/api/interactions/report", json={"extra": [{"name": "Delta", "source": "manual"}]}).get_json()
    assert first["unmatched"] == ["Flunifen"] and first["total"] == 2 and len(first["medicines"]) == 1
    second = client.post("/api/interactions/report", json={"extra": [
        {"name": "Delta", "source": "manual"},
        {"name": "Flunifen", "ingredient": "Paracetamol", "source": "manual"}]}).get_json()
    assert second["unmatched"] == [] and second["repeats"] == [] and len(second["pairs"]) == 1


def test_brand_lookup_cleans_written_names(client):
    with client.application.app_context():
        assert brand_lookup("Tab. Alpha 500 mg").brand == "Alpha"
        assert brand_lookup("Alpha 500").brand == "Alpha"
        assert brand_lookup("Epsi tablet").brand == "Epsi"
        assert brand_lookup("Mysterium") is None
