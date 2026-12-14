"""Liver-enzyme (CYP) interaction rules from the U.S. FDA table (app/enzyme_rules.py)."""
import json

import pytest

from app import create_app, enzyme_rules
from app.config import TestConfig
from test_api import PRODUCTS_CSV, _import, check, no_network, register, reset_login_limits  # noqa: F401  (fixtures)

# fictional brands for the real ingredients the FDA rule is about (test data only)
CYP_PRODUCTS = PRODUCTS_CSV + """Statix,Simvastatin,20 mg,Tablet,Maker S,,"Unit Price: ৳ 5.00,",Test list,2026-11-01,allopathic
Clarix,Clarithromycin,500 mg,Tablet,Maker T,,"Unit Price: ৳ 20.00,",Test list,2026-11-01,allopathic
Tizan,Tizanidine,2 mg,Tablet,Maker U,,"Unit Price: ৳ 4.00,",Test list,2026-11-01,allopathic
Ciprox,Ciprofloxacin,500 mg,Tablet,Maker V,,"Unit Price: ৳ 12.00,",Test list,2026-11-01,allopathic
"""


@pytest.fixture
def client(tmp_path):
    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    app = create_app(C)
    _import(app, tmp_path, products=CYP_PRODUCTS)
    return app.test_client()


def top(a, b):
    hits = enzyme_rules.check([a], [b])
    return hits[0] if hits else None


def test_strong_inhibitor_and_sensitive_medicine_is_high():
    h = top("Simvastatin", "Clarithromycin")
    assert h["level"] == "high" and h["kind"] == "inhibitor" and h["enzyme"] == "CYP3A"
    assert h["modulator"] == "Clarithromycin" and h["affected"] == "Simvastatin"
    assert "5 times or more" in h["why"] and h["risk"] == "Higher level of a medicine in the blood"


def test_strong_inducer_lowers_the_level():
    h = top("Rifampicin", "Midazolam")                   # rifampicin = rifampin (verified synonym)
    assert h["level"] == "high" and h["kind"] == "inducer" and "may not work as well" in h["why"]
    assert h["risk"] == "A medicine may work less well"


def test_moderate_cases_are_medium():
    assert top("Simvastatin", "Diltiazem")["level"] == "medium"       # moderate inhibitor + sensitive
    assert top("Atorvastatin", "Clarithromycin")["level"] == "medium"  # strong inhibitor + moderately sensitive
    assert top("Atorvastatin", "Erythromycin") is None                 # moderate + moderate: not graded


def test_fda_footnotes():
    # footnote 20: ciprofloxacin acts as a strong CYP1A2 inhibitor with sensitive substrates such as tizanidine
    h = top("Tizanidine", "Ciprofloxacin")
    assert h["level"] == "high" and "footnote 20" in h["evidence"]
    # footnote 6: ritonavir boosting of these HIV medicines is intended, not an interaction to warn about
    assert top("Ritonavir", "Darunavir") is None


def test_no_result_is_not_a_claim_of_safety():
    assert top("Paracetamol", "Omeprazole") is None
    assert top("Omeprazole", "Omeprazole") is None                      # same ingredient: the duplicate rule
    assert enzyme_rules.check(["Paracetamol", "Caffeine"], ["Fluvoxamine"]) == []   # caffeine is not used


def test_both_directions_and_salts():
    h = enzyme_rules.check(["Clarithromycin"], ["Simvastatin Calcium"])
    assert h and h[0]["affected"] == "Simvastatin"


def test_table_is_sourced():
    t = enzyme_rules.table()
    assert t["url"].startswith("https://www.fda.gov/") and t["content_current_as_of"] and t["licence"]
    for e in t["enzymes"].values():
        assert set(e) == {"sensitive", "moderate_sensitive", "strong_inhibitor", "moderate_inhibitor",
                          "strong_inducer", "moderate_inducer"}
    json.dumps(t)


def test_rule_grades_a_pair_with_no_record(client):
    register(client)
    p = check(client, "Statix", "Clarix")["pairs"][0]
    a = p["assessment"]
    assert p["category"] == "high" and p["category_recorded"] in ("unknown", "documented")
    assert a["risk"] == "high" and a["reason_kind"] == "enzyme" and "U.S. FDA" in a["reason"]
    assert a["why"] and "Simvastatin" in a["why"][0] and a["enzyme_evidence"]
    assert "Higher level of a medicine in the blood" in a["risks"]
    assert any("fda.gov" in (r.get("link") or "") for r in p["references"])
    assert "%" not in str(a)


def test_report_counts_follow_the_rule(client):
    register(client)
    d = client.post("/api/interactions/report", json={"include_current": False, "extra": [
        {"name": "Tizan", "source": "manual"}, {"name": "Ciprox", "source": "manual"}]}).get_json()
    assert d["pairs"] and d["counts"]["high"] == 1, d.get("unmatched")
