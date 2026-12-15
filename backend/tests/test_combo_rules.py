"""Combined-effect checks (several medicines that add up) from app/data/combination_rules.json."""
import json
from pathlib import Path

from app import combo_rules
from tests.test_api import client, no_network, register, reset_login_limits  # noqa: F401  (fixtures)


def ids(items):
    return [f["id"] for f in combo_rules.check(items)]


def test_triple_whammy_needs_all_three():
    three = [("Angilock", ["Losartan Potassium"], "Tablet"), ("Lasix", ["Furosemide"], "Tablet"),
             ("Naprosyn", ["Naproxen"], "Tablet")]
    found = combo_rules.check(three)
    assert found[0]["id"] == "triple_whammy" and found[0]["severity"] == "high"
    assert found[0]["medicines"] == ["Angilock", "Lasix", "Naprosyn"]
    assert "triple_whammy" not in ids(three[:2])           # two of the three: the pair check covers it


def test_combination_tablet_alone_does_not_fire():
    one = [("Losartan + HCT", ["Losartan Potassium", "Hydrochlorothiazide"], "Tablet")]
    assert ids(one) == []
    # the combination tablet + an NSAID: two medicines cover all three groups
    assert "triple_whammy" in ids(one + [("Napa Extra? no: Ibuprofen", ["Ibuprofen"], "Tablet")])


def test_serotonin_two_medicines():
    assert "serotonin" in ids([("Tramadol", ["Tramadol Hydrochloride"], "Capsule"), ("Zoloft", ["Sertraline"], "Tablet")])
    assert "serotonin" not in ids([("Zoloft", ["Sertraline"], "Tablet")])


def test_opioid_with_sedatives():
    found = combo_rules.check([("Morphine", ["Morphine Sulphate"], "Tablet"), ("Sedil", ["Diazepam"], "Tablet"),
                               ("Lyrica", ["Pregabalin"], "Capsule")])
    cns = next(f for f in found if f["id"] == "cns_depression")
    assert len(cns["members"]) == 3
    # no opioid: benzodiazepine + pregabalin isn't this rule
    assert "cns_depression" not in ids([("Sedil", ["Diazepam"], "Tablet"), ("Lyrica", ["Pregabalin"], "Capsule")])


def test_skin_gel_is_left_out():
    items = [("Angilock", ["Losartan Potassium"], "Tablet"), ("Lasix", ["Furosemide"], "Tablet"),
             ("Voltalin gel", ["Diclofenac Diethylamine"], "Gel")]
    assert "triple_whammy" not in ids(items)
    items[2] = ("Voltalin", ["Diclofenac Sodium"], "Tablet")
    assert "triple_whammy" in ids(items)


def test_potassium_clavulanate_is_not_a_supplement():
    items = [("Angilock", ["Losartan Potassium"], "Tablet"), ("Moxaclav", ["Amoxicillin", "Potassium Clavulanate"], "Tablet")]
    assert "hyperkalaemia" not in ids(items)
    assert "hyperkalaemia" in ids([items[0], ("K-Lyte", ["Potassium Chloride"], "Tablet")])


def test_every_rule_has_a_source():
    assert json.loads(Path(combo_rules.PATH).read_text(encoding="utf-8"))["rules"]
    for r in combo_rules.rules():
        assert r["source"] and r["url"].startswith("https://") and r["severity"] in ("high", "moderate")
        assert set(r.get("required", [])) <= set(r["groups"])


def test_report_shows_the_combined_effect(client):
    register(client)
    body = {"extra": [{"name": "Xbp", "ingredient": "Lisinopril", "source": "manual"},
                      {"name": "Xwater", "ingredient": "Furosemide", "source": "manual"},
                      {"name": "Xpain", "ingredient": "Ibuprofen", "source": "manual"}]}
    d = client.post("/api/interactions/report", json=body).get_json()
    assert len(d["pairs"]) == 3                                   # 3 medicines = 3 pairs
    assert [c["id"] for c in d["combinations"]] == ["triple_whammy"]
    assert d["counts"]["combination"] == 1 and d["level"] == "high"
    pdf = client.post("/api/interactions/report.pdf", json=body)
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"


def test_qt_two_medicines_with_label_links():
    found = combo_rules.check([("Zimax", ["Azithromycin Dihydrate"], "Tablet"), ("Emistat", ["Ondansetron"], "Tablet"),
                               ("Napa", ["Paracetamol"], "Tablet")])
    qt = next(f for f in found if f["id"] == "qt_prolongation")
    assert qt["medicines"] == ["Emistat", "Zimax"]
    ev = qt["members"][0]["evidence"]
    assert {e["ingredient"] for e in ev} == {"azithromycin", "ondansetron"}
    assert all(e["url"].startswith("https://dailymed.nlm.nih.gov/") for e in ev)
    assert "qt_prolongation" not in ids([("Zimax", ["Azithromycin"], "Tablet")])


def test_qt_list_is_from_labels_and_leaves_out_reviewed_exclusions():
    data = json.loads(Path(combo_rules.PATH.replace("combination_rules", "qt_label_evidence")).read_text(encoding="utf-8"))
    meds = data["medicines"]
    assert "domperidone" in meds and "ema.europa.eu" in meds["domperidone"]["url"]
    for g in ("itraconazole", "albuterol", "lithium"):
        assert g not in meds and g in data["not_listed"]
    assert all(v["url"] and v["sentence"] for v in meds.values())


def test_condition_warning_uses_the_product_label_when_no_monograph(client):
    """The allergy/condition screen must also read the medicine's own label: the catalogue has label
    contraindications for ~23,600 products, while no imported monograph fills Generic.contraindication_text."""
    from app.models import ClinicalInfo, Product, db
    register(client)
    with client.application.app_context():
        p = Product(source_id="cond1", brand="Labelonly", generic="Testomab", strength="10 mg", form="Tablet")
        db.session.add(p)
        db.session.flush()
        db.session.add(ClinicalInfo(product_id=p.id, source="BDDrugBank v1.0.0 (MedEx snapshot)",
                                    contraindications="Testomab is contraindicated in patients with severe renal "
                                                      "impairment. Use with caution in liver disease."))
        db.session.commit()
    client.put("/api/user", json={"conditions": ["Kidney disease"]})
    client.post("/api/meds", json={"name": "Labelonly", "status": "Current"})
    d = client.post("/api/interactions/report", json={}).get_json()
    hits = [w for w in d["safety"] if w["kind"] == "condition"]
    assert hits and hits[0]["brand"] == "Labelonly"
    assert "renal" in hits[0]["text"].lower()
    assert "rights under review" in hits[0]["source"]
