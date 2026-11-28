"""DDInter 2.0 local import and the ingredient-level interaction engine.

The DDInter rows are copied verbatim from data/raw/ddinter/*.csv and the products from data/raw/hf/medicine.csv,
so every expected severity below is the one the source file records; none is invented."""
import pytest

from app import catalog_import as ci
from app import create_app, ddinter_import as dd
from app import interactions
from app.ai import live_api
from app.config import TestConfig
from app.models import Generic, ImportRun, IngredientSynonym, KnownInteraction, Product, db

DDI = """DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level
DDInter1951,Warfarin,DDInter20,Acetylsalicylic acid,Major
DDInter14,Acetaminophen,DDInter1951,Warfarin,Moderate
DDInter263,Caffeine,DDInter14,Acetaminophen,Unknown
DDInter1340,Omeprazole,DDInter413,Clopidogrel,Major
DDInter1340,Omeprazole,DDInter79,Amlodipine,Unknown
DDInter1340,Omeprazole,DDInter20,Acetylsalicylic acid,Minor
DDInter79,Amlodipine,DDInter1675,Simvastatin,Major
"""
# the same pair appears again in a second file (the downloads repeat pairs across ATC groups)
DDI_B = """DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level
DDInter14,Acetaminophen,DDInter1951,Warfarin,Moderate
"""
# products copied from medicine.csv (brand id, brand, type, slug, form, generic, strength, maker, package, size)
HF = ci.HF_COLUMNS and ("brand id,brand name,type,slug,dosage form,generic,strength,manufacturer,package container,Package Size\n"
"""10592,Napa Extra,allopathic,napa-extratablet500-mg65-mg,Tablet,Paracetamol + Caffeine,500 mg+65 mg,Beximco Pharmaceuticals Ltd.,"Unit Price: ৳ 2.49,(240's pack: ৳ 598.70),",(240's pack: ৳ 598.70)
""")


def products_csv(extra):
    return HF + extra


@pytest.fixture
def app(tmp_path):
    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    a = create_app(C)
    with a.app_context():
        yield a


def mk(brand, generic):
    p = Product(brand=brand, generic=generic, strength="", form="Tablet", source="test")
    db.session.add(p)
    db.session.flush()
    return p


def generic_row(name):
    g = Generic(name=name, name_key=ci.name_key(name), source="test")
    db.session.add(g)
    return g


def test_ddinter_import_is_duplicate_safe(app):
    run = dd.import_ddinter({"ddinter_downloads_code_A.csv": DDI, "ddinter_downloads_code_B.csv": DDI_B})
    assert run.status == "ok" and run.counts["unique_pairs"] == 7 and run.counts["records_new"] == 7
    assert run.counts["levels_Unknown"] == 2 and run.counts["levels_Major"] == 3
    r = KnownInteraction.query.filter_by(external_id="DDInter20|DDInter1951").one()       # sorted by name
    assert (r.generic_a, r.generic_b, r.severity, r.level_raw) == ("acetylsalicylic acid", "warfarin", "high", "Major")
    assert r.license == "CC BY-NC-SA 4.0" and r.source == "DDInter 2.0" and r.mechanism is None   # no text invented
    unk = KnownInteraction.query.filter_by(external_id="DDInter14|DDInter263").one()
    assert unk.severity == "unknown" and unk.level_raw == "Unknown"
    again = dd.import_ddinter({"a.csv": DDI})
    assert again.counts["records_new"] == 0 and again.counts["records_unchanged"] == 7
    assert KnownInteraction.query.count() == 7 and ImportRun.query.count() == 2


def test_ddinter_rejects_wrong_files_and_conflicts(app):
    with pytest.raises(dd.DDInterImportError):
        dd.import_ddinter({"x.csv": "a,b\n1,2\n"})
    assert KnownInteraction.query.count() == 0
    conflicting = DDI + "DDInter20,Acetylsalicylic acid,DDInter1951,Warfarin,Minor\n"
    run = dd.import_ddinter({"a.csv": conflicting})
    assert any("conflicting levels" in e for e in run.errors)
    assert KnownInteraction.query.filter_by(external_id="DDInter20|DDInter1951").one().level_raw == "Major"


def test_ingredient_mapping_grades(app):
    for n in ("Paracetamol", "Caffeine", "Warfarin Sodium", "Aspirin", "Flucloxacillin Sodium", "Domperidone Maleate"):
        generic_row(n)
    db.session.commit()
    run = dd.import_ddinter({"a.csv": DDI + "DDInter500,Cloxacillin,DDInter1951,Warfarin,Minor\n"})
    st = {g.name: (g.match_status, g.ddinter_name) for g in Generic.query}
    assert st["Paracetamol"] == ("synonym", "Acetaminophen")
    assert st["Caffeine"] == ("exact", "Caffeine")
    assert st["Warfarin Sodium"] == ("normalized", "Warfarin")
    assert st["Aspirin"] == ("synonym", "Acetylsalicylic acid")
    assert st["Flucloxacillin Sodium"] == ("candidate", "Cloxacillin")                     # look-alike: review only
    assert st["Domperidone Maleate"][0] == "unmatched"
    assert run.counts["ingredients_candidate"] == 1
    # an admin rejects the look-alike: it is not proposed again
    db.session.add(IngredientSynonym(name_key="flucloxacillin sodium", target="Cloxacillin", status="rejected"))
    db.session.commit()
    dd.map_ingredients(dd.ddinter_drugs_from_db())
    assert Generic.query.filter_by(name="Flucloxacillin Sodium").one().match_status == "unmatched"


def _setup(app):
    for n in ("Paracetamol", "Caffeine", "Warfarin Sodium", "Aspirin", "Flucloxacillin Sodium", "Omeprazole", "Clopidogrel"):
        generic_row(n)
    db.session.commit()
    dd.import_ddinter({"a.csv": DDI + "DDInter500,Cloxacillin,DDInter1951,Warfarin,Minor\n"})
    db.session.commit()


def test_combination_is_checked_for_every_ingredient(app):
    _setup(app)
    napa_extra = mk("Napa Extra", "Paracetamol + Caffeine")
    warfarin = mk("Warin", "Warfarin Sodium")
    r = interactions.check_pair(napa_extra, warfarin, live=False)
    # Paracetamol (= Acetaminophen) + Warfarin is Moderate in DDInter; Caffeine + Warfarin has no row
    assert r["category"] == "moderate" and r["basis"] == "verified"
    assert any(x["pair"] == "Paracetamol + Warfarin Sodium" and x["source"] == "DDInter 2.0" for x in r["records"])
    assert all(x["license"] == "CC BY-NC-SA 4.0" for x in r["records"])


def test_combination_plus_combination_and_ungraded(app):
    _setup(app)
    a = mk("Napa Extra", "Paracetamol + Caffeine")
    b = mk("Test combo", "Caffeine + Omeprazole")     # shares caffeine
    r = interactions.check_pair(a, b, live=False)
    assert r["category"] == "duplicate"                # caffeine in both
    assert any("Caffeine" in v for v in r["verified"])
    # the other pairs are still checked: Paracetamol + Caffeine is recorded with level Unknown
    assert any(x["pair"] == "Paracetamol + Caffeine" and x["severity"] == "ungraded" for x in r["records"])
    c = mk("Para", "Paracetamol")
    d = mk("Caf", "Caffeine")
    u = interactions.check_pair(c, d, live=False)
    assert u["category"] == "ungraded"                 # recorded but not graded: never "no data", never safe


def test_duplicate_across_brands_and_salts(app):
    _setup(app)
    r = interactions.check_pair(mk("Napa", "Paracetamol"), mk("Ace", "Paracetamol (IV Infusion)"), live=False)
    assert r["category"] == "duplicate"


def test_unknown_and_uncertain_ingredients(app):
    _setup(app)
    r = interactions.check_pair(mk("Flubex", "Flucloxacillin Sodium"), mk("Warin", "Warfarin Sodium"), live=False)
    # the look-alike Cloxacillin + Warfarin record must NOT be used for flucloxacillin
    assert r["category"] == "unknown" and "Flucloxacillin Sodium" in r["mapping_uncertain"]
    r2 = interactions.check_pair(mk("X", "Domperidone Maleate"), mk("Y", "Omeprazole"), live=False)
    assert r2["category"] == "unknown" and r2["records"] == []          # no record: unknown, never "safe"


def test_admin_record_and_ddinter_conflict_are_both_shown(app):
    _setup(app)
    db.session.add(KnownInteraction(generic_a="clopidogrel", generic_b="omeprazole", severity="moderate",
                                    text="Admin test record", source="Admin test source"))
    db.session.commit()
    r = interactions.check_pair(mk("Clop", "Clopidogrel"), mk("Ome", "Omeprazole"), live=False)
    assert r["conflict"] is True and r["category"] == "high"
    assert [x["source"] for x in r["records"]] == ["Admin test source", "DDInter 2.0"]   # admin first, both kept


def test_local_fallback_when_live_ddinter_fails(app, monkeypatch):
    _setup(app)
    def down(a, b):
        live_api._failed("ddinter")
        return None
    monkeypatch.setattr(live_api, "check_ddinter_live_interaction", down)
    r = interactions.check_pair(mk("Warin", "Warfarin Sodium"), mk("Ecosprin", "Aspirin"), live=True)
    assert r["category"] == "high" and "DDInter live" in r["sources_unavailable"]
    assert r["records"][0]["source"] == "DDInter 2.0"
    r2 = interactions.check_pair(mk("X", "Domperidone Maleate"), mk("Y", "Cephradine"), live=True)
    assert r2["category"] == "unknown" and "DDInter live" in r2["sources_unavailable"]
    live_api._FAILURES.clear()


def test_cli(app, tmp_path):
    d = tmp_path / "ddi"
    d.mkdir()
    (d / "ddinter_downloads_code_A.csv").write_text(DDI, encoding="utf-8")
    out = app.test_cli_runner().invoke(args=["import-ddinter", str(d)])
    assert out.exit_code == 0 and "records_new: 7" in out.output
    out = app.test_cli_runner().invoke(args=["map-ingredients"])
    assert out.exit_code == 0 and "exact:" in out.output
