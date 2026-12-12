"""Plain-language risk assessment of checked pairs (app/risk.py)."""
import pytest

from app import risk
from test_api import check, client, client_ddi, no_network, register, reset_login_limits  # noqa: F401  (fixtures)


@pytest.fixture
def app_ctx(client):
    with client.application.app_context():
        yield


def test_duplicate_ingredient_is_high(client):
    register(client)
    a = check(client, "Alpha", "Beta")["pairs"][0]["assessment"]        # both Paracetamol
    assert a["risk"] == "high" and a["reason_kind"] == "duplicate" and "Paracetamol" in a["reason"]
    assert a["risks"][0] == "Too much of the same medicine (overdose)" and "doctor or pharmacist" in a["next_step"]


def test_recorded_serious_interaction_is_high(client_ddi):
    a = check(client_ddi, "Alpha", "Delta")["pairs"][0]["assessment"]   # Paracetamol + Probenecid, high record
    assert a["risk"] == "high" and a["reason_kind"] == "interaction" and a["level"] == 3


def test_label_mention_without_grade_is_medium(client):
    register(client)
    a = check(client, "Delta", "Epsi")["pairs"][0]["assessment"]       # Acyclovir's monograph names probenecid
    assert a["risk"] == "medium" and a["reason_kind"] == "label"


def test_categories_map_to_risk_levels(app_ctx):
    pair = lambda cat, **kw: {"category": cat, "verified": [], "records": [], "mapping_uncertain": [], **kw}
    item = type("I", (), {"generic": "", "id": None})()
    assert risk.assess(pair("moderate"), item, item, [], [])["risk"] == "medium"
    assert risk.assess(pair("ungraded"), item, item, [], [])["risk"] == "medium"
    assert risk.assess(pair("low"), item, item, [], [])["risk"] == "low"
    assert risk.assess(pair("documented"), item, item, [], [])["risk"] == "medium"
    unk = risk.assess(pair("unknown", mapping_uncertain=["Zolfin"]), item, item, [], [])
    assert unk["risk"] == "unknown" and "Zolfin" in unk["reason"] and unk["level"] == 0
    none = risk.assess(pair("unknown"), item, item, [], [])
    assert none["risk"] == "low" and "not a guarantee of safety" in none["reason"]


def test_risk_terms_only_when_the_source_says_so():
    assert risk.risks_in(["Warfarin + Aspirin: may increase the risk of bleeding."]) == ["Bleeding"]
    assert risk.risks_in(["Recorded in DDInter 2.0 with level: Moderate."]) == []
    assert "Heart rhythm problems" in risk.risks_in(["Both prolong the QT interval."])
    assert "Higher level of a medicine in the blood" in risk.risks_in(["Omeprazole may increase the plasma concentration of X."])


def test_no_percentage_anywhere(client):
    register(client)
    a = check(client, "Alpha", "Beta")["pairs"][0]["assessment"]
    assert "%" not in str(a) and "probability" not in str(a).lower().replace("not a probability", "")
    assert set(a) >= {"risk", "level", "reason", "risks", "next_step", "basis"}


def test_class_keywords():
    assert risk._class_keys("Proton Pump Inhibitor") == ["proton pump inhibitor"]          # never bare "inhibitor"
    assert "nsaid" in risk._class_keys("Non-steroidal Anti-inflammatory Drugs (NSAIDs)")
    assert "analgesic" in risk._class_keys("Non-Opioid Analgesics")
