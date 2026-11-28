"""HF all-Bangladeshi-medicines import (app/catalog_import.py). The CSV rows below are copied verbatim from
data/raw/hf/medicine.csv (revision 9f2cde1); nothing in them is invented."""
import pytest

from app import catalog_import as ci
from app import create_app
from app.config import TestConfig
from app.models import Generic, ImportRun, PriceRecord, Prescription, Product, ProductIngredient, User, db

HEADER = "brand id,brand name,type,slug,dosage form,generic,strength,manufacturer,package container,Package Size\n"
REAL_ROWS = """4077,A-Cold,allopathic,a-coldsyrup4-mg5-ml,Syrup,Bromhexine Hydrochloride,4 mg/5 ml,ACME Laboratories Ltd.,100 ml bottle: ৳ 40.12,
4006,A-Cof,allopathic,a-cofsyrup10-mg30-mg125-mg5-ml,Syrup,Dextromethorphan + Pseudoephedrine + Triprolidine,(10 mg+30 mg+1.25 mg)/5 ml,ACME Laboratories Ltd.,100 ml bottle: ৳ 100.00,
6174,A-Clox,allopathic,a-cloxinjection500-mgvial,Injection,Cloxacillin Sodium,500 mg/vial,ACME Laboratories Ltd.,"500 mg vial: ৳ 28.43,(5's pack: ৳ 142.15),",(5's pack: ৳ 142.15)
31649,Isabgul Plus,herbal,isabgul-pluseffervescent-powder3-gm1-gm4-gm,Effervescent Powder,Ispaghula Husk + Sonapata,(3 gm+1 gm)/4 gm,Ibn Sina Pharmaceuticals Ltd.,"4 gm sachet: ৳ 15.00,(20's pack: ৳ 300.00),",(20's pack: ৳ 300.00)
29376,Isabgul Plus,herbal,isabgul-pluseffervescent-powder3-gm1-gm4-gm,Effervescent Powder,Ispaghula Husk + Sonapata,(3 gm+1 gm)/4 gm,Ibn Sina Pharmaceuticals Ltd.,100 gm container: ৳ 330.00,
10592,Napa Extra,allopathic,napa-extratablet500-mg65-mg,Tablet,Paracetamol + Caffeine,500 mg+65 mg,Beximco Pharmaceuticals Ltd.,"Unit Price: ৳ 2.49,(240's pack: ৳ 598.70),",(240's pack: ৳ 598.70)
"""
CSV = HEADER + REAL_ROWS


@pytest.fixture
def app(tmp_path):
    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    a = create_app(C)
    with a.app_context():
        yield a


def test_import_products_ingredients_and_prices(app):
    run = ci.import_hf_catalog(CSV, file="medicine.csv", sha256="x" * 64, revision="9f2cde1")
    assert run.status == "ok" and run.counts["products_new"] == 6 and run.counts["rows_skipped"] == 0
    assert Product.query.filter_by(source=ci.HF_SOURCE).count() == 6
    napa = Product.query.filter_by(source_id="10592").one()
    assert (napa.brand, napa.generic, napa.type, napa.is_demo) == ("Napa Extra", "Paracetamol + Caffeine", "allopathic", False)
    assert napa.slug == "napa-extratablet500-mg65-mg" and napa.raw["brand id"] == "10592" and napa.dgda_status == "unverified"
    assert napa.price_updated is None and "date unknown" in napa.price_source          # never a dated / current price
    ings = ProductIngredient.query.filter_by(product_id=napa.id).order_by(ProductIngredient.position).all()
    assert [(i.source_name, i.strength_value, i.strength_unit) for i in ings] == [("Paracetamol", 500, "mg"), ("Caffeine", 65, "mg")]
    cof = Product.query.filter_by(source_id="4006").one()
    cof_ings = ProductIngredient.query.filter_by(product_id=cof.id).order_by(ProductIngredient.position).all()
    assert [i.source_name for i in cof_ings] == ["Dextromethorphan", "Pseudoephedrine", "Triprolidine"]
    assert [i.per for i in cof_ings] == ["5 ml"] * 3 and cof_ings[2].strength_value == 1.25
    clox = ProductIngredient.query.filter_by(product_id=Product.query.filter_by(source_id="6174").one().id).one()
    assert clox.salt == "sodium" and clox.per == "vial"
    g = Generic.query.filter_by(name_key="paracetamol").one()
    assert g.source == ci.HF_SOURCE_NAME and not g.side_effects and not g.indication          # name only, no clinical text
    pr = PriceRecord.query.filter_by(product_id=napa.id).one()
    assert (pr.unit_price, pr.unit, pr.currency, pr.price_kind, pr.price_date) == (2.49, "unit", "BDT", "listed_dataset", None)
    assert run.counts["combination_products"] == 4 and run.counts["suspected_duplicate_groups"] == 1


def test_reimport_is_duplicate_safe_and_updates_changes(app):
    ci.import_hf_catalog(CSV)
    again = ci.import_hf_catalog(CSV)
    assert again.counts["products_new"] == 0 and again.counts["products_updated"] == 0 and again.counts["products_unchanged"] == 6
    assert Product.query.count() == 6 and ProductIngredient.query.count() == 11 and PriceRecord.query.count() == 6
    changed = CSV.replace("Unit Price: ৳ 2.49,(240's pack: ৳ 598.70),", "Unit Price: ৳ 2.60,(240's pack: ৳ 624.00),")
    third = ci.import_hf_catalog(changed)
    assert third.counts["products_updated"] == 1 and third.counts["products_new"] == 0
    napa = Product.query.filter_by(source_id="10592").one()
    assert [p.unit_price for p in PriceRecord.query.filter_by(product_id=napa.id).order_by(PriceRecord.id)] == [2.49, 2.6]
    assert ProductIngredient.query.filter_by(product_id=napa.id).count() == 2            # not doubled
    smaller = ci.import_hf_catalog(HEADER + REAL_ROWS.splitlines()[0] + "\n")
    assert smaller.counts["products_missing_from_file"] == 5 and Product.query.count() == 6   # never deleted
    assert ImportRun.query.count() == 4


def test_bad_rows_are_skipped_and_listed(app):
    bad = CSV + "abc,Nameless,allopathic,x,Tablet,Paracetamol,500 mg,X Ltd.,,\n99999,,allopathic,y,Tablet,Paracetamol,500 mg,X Ltd.,,\n" \
                "99998,NoGeneric,allopathic,z,Tablet,,500 mg,X Ltd.,,\n"
    run = ci.import_hf_catalog(bad)
    assert run.counts["products_new"] == 6 and run.counts["rows_skipped"] == 3 and len(run.errors) == 3
    assert any("not a number" in e for e in run.errors) and any("no generic" in e for e in run.errors)


def test_wrong_file_changes_nothing_and_is_recorded(app):
    with pytest.raises(ci.CatalogImportError):
        ci.import_hf_catalog("brand,generic\nNapa,Paracetamol\n")
    assert Product.query.count() == 0
    run = ImportRun.query.one()
    assert run.status == "failed" and "missing column" in run.errors[0]


def test_failure_rolls_back_everything(app, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(ci.normalize, "parse_strength", boom)                # fails after products were added
    with pytest.raises(ci.CatalogImportError):
        ci.import_hf_catalog(CSV)
    assert Product.query.count() == 0 and Generic.query.count() == 0 and ImportRun.query.one().status == "failed"


def test_dry_run_changes_nothing(app):
    run = ci.import_hf_catalog(CSV, dry_run=True)
    assert run.status == "dry-run" and run.counts["products_new"] == 6 and Product.query.count() == 0


def test_patient_data_is_untouched(app):
    u = User(name="P", email="p@test.com")
    u.set_password("secret123")
    db.session.add(u)
    db.session.flush()
    db.session.add(Prescription(user_id=u.id, title="Mine"))
    db.session.commit()
    ci.import_hf_catalog(CSV)
    ci.import_hf_catalog(CSV)
    assert User.query.count() == 1 and Prescription.query.one().title == "Mine"


def test_cli(app, tmp_path):
    f = tmp_path / "medicine.csv"
    f.write_text(CSV, encoding="utf-8")
    out = app.test_cli_runner().invoke(args=["import-hf-catalog", str(f)])
    assert out.exit_code == 0 and "products_new: 6" in out.output
    out = app.test_cli_runner().invoke(args=["import-hf-catalog", str(f)])
    assert "products_new: 0" in out.output and "products_unchanged: 6" in out.output
