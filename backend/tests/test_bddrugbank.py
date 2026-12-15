"""BDDrugBank (primary catalogue) import, HF supersede rules, label text, DGDA registry layer and the free-first
provider policy. Product rows are copied from BDDrugBank v1.0.0 medex_merged.csv (identifiers, names, strengths,
forms, makers, prices and classes verbatim; the long label texts are cut to their first words)."""
import csv
import io

import pytest

from test_api import signup

from app import bddrugbank_import as bd
from app import catalog_import as ci
from app import create_app
from app.config import TestConfig
from app.models import ClinicalInfo, DgdaRegistryEntry, ImportRun, PriceRecord, Product, ProductIngredient, db
from app.sources import dgda

COLS = ["url", "name", "image", "dosage_form", "generic_name", "strength", "manufacturer", "price", "indications",
        "composition", "pharmacology", "dosage", "interaction", "contraindications", "side_effects", "pregnancy_lactation",
        "precautions", "overdose", "therapeutic_class", "storage", "unit_price", "strip_price"]
ROWS = [
    dict(url="https://medex.com.bd/brands/10452/napa-500-mg-tablet", name="Napa", dosage_form="Tablet",
         generic_name="Paracetamol", strength="500 mg", manufacturer="Beximco Pharmaceuticals Ltd.",
         price="{'unit_price': '৳ 1.20', 'strip_price': '৳ 12.00'}", unit_price="1.2", strip_price="12.0",
         therapeutic_class="Non-Opioid Analgesics", indications="Napa is indicated for fever, common cold and influenza",
         interaction="Patients who have taken barbiturates, tricyclic antidepressants and alcohol may show diminished"),
    dict(url="https://medex.com.bd/brands/10457/napa-80-mg-pediatric-drop", name="Napa", dosage_form="Pediatric Drops",
         generic_name="Paracetamol", strength="80 mg/ml", manufacturer="Beximco Pharmaceuticals Ltd.",
         price="{'unit_price': '৳ 20.00'}", unit_price="20.0", strip_price="", therapeutic_class="Non-Opioid Analgesics",
         indications="Napa is indicated for fever, common cold and influenza"),
    dict(url="https://medex.com.bd/brands/10592/napa-extra-500-mg-tablet", name="Napa Extra", dosage_form="Tablet",
         generic_name="Paracetamol + Caffeine", strength="500 mg+65 mg", manufacturer="Beximco Pharmaceuticals Ltd.",
         price="{'unit_price': '৳ 2.50', 'strip_price': '৳ 30.00'}", unit_price="2.5", strip_price="30.0",
         therapeutic_class="Non-Opioid Analgesics", indications="Napa Extra is indicated in the following conditions- Headache"),
    dict(url="https://medex.com.bd/brands/36466/blast-125-mg-oral-solution", name="Blast", dosage_form="Oral Solution",
         generic_name="Bilastine", strength="12.5 mg/5 ml", manufacturer="General Pharmaceuticals Ltd.",
         price="{'unit_price': '৳ 140.00'}", unit_price="140.0", strip_price="", therapeutic_class="Non-sedating antihistamines",
         contraindications="Bilastine is contraindicated in patients with hypersensitivity to the active substance"),
]
# HF rows for the same MedEx ids (data/raw/hf/medicine.csv), plus one HF-only product
HF = ("brand id,brand name,type,slug,dosage form,generic,strength,manufacturer,package container,Package Size\n"
      "10592,Napa Extra,allopathic,napa-extratablet500-mg65-mg,Tablet,Paracetamol + Caffeine,500 mg+65 mg,"
      "Beximco Pharmaceuticals Ltd.,\"Unit Price: ৳ 2.49,(240's pack: ৳ 598.70),\",(240's pack: ৳ 598.70)\n"
      "10457,Napa,allopathic,napapediatric-drops80-mgml,Pediatric Drops,Paracetamol,80 mg/ml,Beximco Pharmaceuticals Ltd.,"
      "15 ml bottle: ৳ 20.00,\n"
      "6174,A-Clox,allopathic,a-cloxinjection500-mgvial,Injection,Cloxacillin Sodium,500 mg/vial,ACME Laboratories Ltd.,"
      "\"500 mg vial: ৳ 28.43,(5's pack: ৳ 142.15),\",(5's pack: ৳ 142.15)\n")


def table(rows):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=COLS)
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in COLS})
    return out.getvalue()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("ALLOW_PAID_PROVIDERS", raising=False)

    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    a = create_app(C)
    with a.app_context():
        yield a


def test_import_keeps_strengths_forms_and_combinations_apart(app):
    run = bd.import_bddrugbank(table(ROWS))
    assert run.status == "ok" and run.counts["products_new"] == 4 and run.counts["rows_rejected"] == 0
    napas = Product.query.filter_by(source="bddrugbank", brand="Napa").order_by(Product.source_id).all()
    assert [(p.strength, p.form) for p in napas] == [("500 mg", "Tablet"), ("80 mg/ml", "Pediatric Drops")]   # not merged
    extra = Product.query.filter_by(source_id="10592", source="bddrugbank").one()
    ings = ProductIngredient.query.filter_by(product_id=extra.id).order_by(ProductIngredient.position).all()
    assert [(i.source_name, i.strength_value) for i in ings] == [("Paracetamol", 500), ("Caffeine", 65)]
    assert extra.source_url.endswith("/brands/10592/napa-extra-500-mg-tablet") and extra.raw["unit_price"] == "2.5"
    assert extra.therapeutic_class == "Non-Opioid Analgesics" and extra.price_updated == "2025-09-27"


def test_prices_per_unit_only_where_the_source_means_it(app):
    bd.import_bddrugbank(table(ROWS))
    tab = Product.query.filter_by(source_id="10452", source="bddrugbank").one()
    assert tab.package == "Unit Price: ৳ 1.20,(strip: ৳ 12.00)"
    pr = PriceRecord.query.filter_by(product_id=tab.id).one()
    assert (pr.unit_price, pr.unit, pr.price_date, pr.currency) == (1.2, "unit", "2025-09-27", "BDT")
    blast = Product.query.filter_by(source_id="36466").one()
    assert blast.price == 140 and "pack size not given" in blast.package
    assert PriceRecord.query.filter_by(product_id=blast.id).one().unit_price is None   # no invented per-ml price


def test_label_text_stored_with_licence_flag(app):
    bd.import_bddrugbank(table(ROWS))
    blast = Product.query.filter_by(source_id="36466").one()
    info = ClinicalInfo.query.filter_by(product_id=blast.id).one()
    assert info.contraindications.startswith("Bilastine is contraindicated") and info.indications is None   # unknown stays empty
    assert info.license_status == "review_required" and "medex" in info.license.lower()
    assert "indications" not in blast.raw                         # label text kept once, in clinical_info


def test_reimport_and_rejected_rows(app):
    ci_rows = ROWS + [dict(url="https://example.org/x", name="Bad", dosage_form="Tablet", generic_name="X",
                           strength="1 mg", manufacturer="M", price="{}", unit_price="", strip_price="", therapeutic_class=""),
                      dict(ROWS[0])]                                   # repeated MedEx id
    run = bd.import_bddrugbank(table(ci_rows))
    assert run.counts["products_new"] == 4 and run.counts["rows_rejected"] == 2
    assert run.counts["rejected_no_MedEx_brand_URL"] == 1 and run.counts["rejected_duplicate_MedEx_brand_id"] == 1
    again = bd.import_bddrugbank(table(ROWS))
    assert again.counts["products_new"] == 0 and again.counts["products_unchanged"] == 4
    assert Product.query.count() == 4 and ClinicalInfo.query.count() == 4 and PriceRecord.query.count() == 4
    with pytest.raises(bd.BDDrugBankImportError):
        bd.import_bddrugbank("name,generic\nA,B\n")
    assert ImportRun.query.filter_by(status="failed").count() == 1


def test_hf_rows_are_superseded_not_deleted(app, client=None):
    ci.import_hf_catalog(HF)
    run = bd.import_bddrugbank(table(ROWS))
    assert run.counts["hf_same_medex_id"] == 2 and run.counts["hf_only_kept_active"] == 1
    hf_extra = Product.query.filter_by(source="hf-abm", source_id="10592").one()
    bd_extra = Product.query.filter_by(source="bddrugbank", source_id="10592").one()
    assert hf_extra.superseded_by == bd_extra.id and hf_extra.supersede_reason == "same MedEx brand id"
    assert Product.query.count() == 7                                          # nothing deleted
    active = {(p.source, p.brand) for p in Product.active()}
    assert ("hf-abm", "A-Clox") in active and ("hf-abm", "Napa Extra") not in active
    c = app.test_client()
    signup(c, "p@test.com", "P")
    found = c.get("/api/catalog?q=napa extra").get_json()
    assert [p["data_source"] for p in found] == ["bddrugbank"]                   # one Napa Extra, from the primary source
    d = c.get(f"/api/catalog/{bd_extra.id}?live=0").get_json()
    assert d["generics"][0]["name"] == "Napa Extra (product label)" and "under review" in d["generics"][0]["source"]
    assert d["verification"]["label"] == "Verification unavailable"
    assert d["provenance"]["name"].startswith("BDDrugBank v1.0.0")


def test_production_needs_licence_review(app, monkeypatch, tmp_path):
    f = tmp_path / "medex_merged.csv"
    f.write_text(table(ROWS), encoding="utf-8")
    monkeypatch.setattr(db.engine.dialect, "name", "postgresql")
    out = app.test_cli_runner().invoke(args=["import-bddrugbank", str(f)])
    assert out.exit_code != 0 and "--licence-reviewed" in out.output and Product.query.count() == 0


def test_dgda_valueset_import_and_matching_never_verifies(app):
    bd.import_bddrugbank(table(ROWS))
    doc = {"resourceType": "ValueSet", "url": "https://fhir.dghs.gov.bd/core/ValueSet/dgda-registered-drugs",
           "version": "test", "expansion": {"contains": [
               {"system": "test-system", "code": "T-1", "display": "Napa Extra 500 mg+65 mg Tablet"},
               {"system": "test-system", "code": "T-2", "display": "Blast 12.5 mg/5 ml Oral Solution"}]}}
    run = dgda.import_valueset(doc)
    assert run.counts == {"concepts": 2, "entries_new": 2, "entries_updated": 0} and DgdaRegistryEntry.query.count() == 2
    with pytest.raises(ValueError):
        dgda.parse_valueset({"resourceType": "Bundle"})
    m = dgda.match_products()
    extra = Product.query.filter_by(source_id="10592", source="bddrugbank").one()
    napa = Product.query.filter_by(source_id="10452", source="bddrugbank").one()
    assert (extra.dgda_status, extra.dgda_ref) == ("possible_match", "T-1")        # a candidate, not "verified"
    assert napa.dgda_status == "unverified"                                     # no match is not "unregistered"
    assert m.counts["possible_match"] == 2 and m.counts["no_candidate"] == 2 and Product.query.filter_by(dgda_status="verified_registry").count() == 0
    assert dgda.validate_verification("possible_match", "T-1") is not None      # automation-only status
    assert dgda.validate_verification("verified_registry", "T-1") is None


def test_label_interaction_text_is_quoted_not_graded(app):
    from types import SimpleNamespace
    from app import interactions
    bd.import_bddrugbank(table(ROWS))
    napa = Product.query.filter_by(source_id="10452", source="bddrugbank").one()
    other = SimpleNamespace(brand="Test barbiturate", generic="Barbiturates")
    r = interactions.check_pair(napa, other, live=False)
    # Napa's label interaction text (verbatim, above) names barbiturates: "mentioned", never a severity
    assert r["category"] == "documented" and any("Napa product label names Barbiturates" in v for v in r["verified"])


def test_older_pack_price_is_used_when_bddrugbank_gives_no_pack_size(app):
    """Napa drops: BDDrugBank says only "Pack price ৳ 20"; the superseded HF row of the same MedEx id says
    "15 ml bottle: ৳ 20.00", so a per-ml price can be worked out. Tablets keep the BDDrugBank unit price."""
    ci.import_hf_catalog(HF)
    run = bd.import_bddrugbank(table(ROWS))
    assert run.counts["prices_carried_from_hf"] == 1
    drops = Product.query.filter_by(source="bddrugbank", source_id="10457").one()
    assert drops.package == "15 ml bottle: ৳ 20.00" and drops.price == 20
    extra = Product.query.filter_by(source="bddrugbank", source_id="10592").one()
    assert extra.package == "Unit Price: ৳ 2.50,(strip: ৳ 30.00)"               # usable already: unchanged
    blast = Product.query.filter_by(source_id="36466").one()
    assert "pack size not given" in blast.package                               # no older price: never invented


def test_strip_size_from_bddrugbank_strip_price():
    from app import pricing
    assert pricing.pack_size("Unit Price: ৳ 48.00,(strip: ৳ 480.00)") == (10, "strip")
    assert pricing.pack_size("Unit Price: ৳ 2.50,(strip: ৳ 30.00)") == (12, "strip")
    assert pricing.pack_size("Unit Price: ৳ 0.62,(strip: ৳ 27.90)") == (45, "strip")
    assert pricing.pack_size("Unit Price: ৳ 3.00,(strip: ৳ 10.00)") == (None, None)     # not a whole count
