"""Knowledge-base API: medicine provenance, ingredient mapping review, duplicates, prices, verification, sources.
Catalogue and DDInter rows are copied from the real source files."""
import pytest

from app import catalog_import as ci
from app import create_app
from app import ddinter_import as dd
from app.config import TestConfig
from app.models import Generic, IngredientSynonym, PriceRecord, Product, db


@pytest.fixture
def client(tmp_path):
    class C(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "up")
    return create_app(C).test_client()

HF = ("brand id,brand name,type,slug,dosage form,generic,strength,manufacturer,package container,Package Size\n"
      "10592,Napa Extra,allopathic,napa-extratablet500-mg65-mg,Tablet,Paracetamol + Caffeine,500 mg+65 mg,"
      "Beximco Pharmaceuticals Ltd.,\"Unit Price: ৳ 2.49,(240's pack: ৳ 598.70),\",(240's pack: ৳ 598.70)\n"
      "6174,A-Clox,allopathic,a-cloxinjection500-mgvial,Injection,Cloxacillin Sodium,500 mg/vial,ACME Laboratories Ltd.,"
      "\"500 mg vial: ৳ 28.43,(5's pack: ৳ 142.15),\",(5's pack: ৳ 142.15)\n"
      "31649,Isabgul Plus,herbal,isabgul-pluseffervescent-powder3-gm1-gm4-gm,Effervescent Powder,Ispaghula Husk + Sonapata,"
      "(3 gm+1 gm)/4 gm,Ibn Sina Pharmaceuticals Ltd.,\"4 gm sachet: ৳ 15.00,(20's pack: ৳ 300.00),\",(20's pack: ৳ 300.00)\n"
      "29376,Isabgul Plus,herbal,isabgul-pluseffervescent-powder3-gm1-gm4-gm,Effervescent Powder,Ispaghula Husk + Sonapata,"
      "(3 gm+1 gm)/4 gm,Ibn Sina Pharmaceuticals Ltd.,100 gm container: ৳ 330.00,\n")
DDI = ("DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n"
       "DDInter14,Acetaminophen,DDInter1951,Warfarin,Moderate\n"
       "DDInter263,Caffeine,DDInter14,Acetaminophen,Unknown\n"
       "DDInter500,Cloxacillin,DDInter1951,Warfarin,Minor\n")


def load(client):
    with client.application.app_context():
        ci.import_hf_catalog(HF)
        dd.import_ddinter({"a.csv": DDI})


def admin(client):
    client.post("/api/auth/register", json={"name": "A", "email": "admin@test.com", "password": "secret123"})
    client.application.test_cli_runner().invoke(args=["create-admin", "admin@test.com"])


def test_medicine_detail_has_ingredients_provenance_and_price_status(client):
    load(client)
    client.post("/api/auth/register", json={"name": "P", "email": "p@test.com", "password": "secret123"})
    napa = next(p for p in client.get("/api/catalog?q=napa extra").get_json() if p["brand"] == "Napa Extra")
    assert napa["price_status"] == "date_unknown" and napa["dgda_status"] == "unverified"
    d = client.get(f"/api/catalog/{napa['id']}?live=0").get_json()
    assert [(i["name"], i["strength_value"], i["interaction_data"]["status"], i["interaction_data"]["ddinter_name"])
            for i in d["ingredients"]] == [("Paracetamol", 500, "synonym", "Acetaminophen"), ("Caffeine", 65, "exact", "Caffeine")]
    assert d["provenance"]["license"] == "CC-BY-2.0" and d["provenance"]["record_id"] == "10592"
    assert d["verification"]["label"] == "Verification unavailable"
    assert d["generics"] == [] and d["missing_generics"] == ["Paracetamol", "Caffeine"]     # no monograph text invented
    gid = d["ingredients"][0]["generic_id"]
    brands = client.get(f"/api/generics/{gid}/brands").get_json()
    assert brands["generic"]["name"] == "Paracetamol" and [b["brand"] for b in brands["items"]] == ["Napa Extra"]
    assert client.get("/api/catalog?ingredient=sonapata").get_json()[0]["brand"] == "Isabgul Plus"
    assert client.get("/api/admin/review/ingredients").status_code == 403


def test_ingredient_review_accept_and_reject(client):
    load(client)
    admin(client)
    with client.application.app_context():
        db.session.add(Generic(name="Flucloxacillin Sodium", name_key="flucloxacillin sodium"))
        db.session.commit()
        dd.map_ingredients(dd.ddinter_drugs_from_db())
        db.session.commit()
    r = client.get("/api/admin/review/ingredients?status=candidate").get_json()
    row = next(x for x in r["items"] if x["name"] == "Flucloxacillin Sodium")
    assert row["target"] == "Cloxacillin" and r["counts"]["candidate"] >= 1
    bad = client.put(f"/api/admin/review/ingredients/{row['id']}", json={"action": "accept", "target": "Not a drug"})
    assert bad.status_code == 400
    rej = client.put(f"/api/admin/review/ingredients/{row['id']}", json={"action": "reject"})
    assert rej.get_json()["status"] == "unmatched"
    with client.application.app_context():
        assert IngredientSynonym.query.filter_by(status="rejected").one().target == "Cloxacillin"
        dd.map_ingredients(dd.ddinter_drugs_from_db())      # a later re-map keeps the admin decision
        assert Generic.query.filter_by(name="Flucloxacillin Sodium").one().match_status == "unmatched"
    unm = client.get("/api/admin/review/ingredients?status=unmatched").get_json()["items"]
    isp = next(x for x in unm if x["name"] == "Ispaghula Husk")
    ok = client.put(f"/api/admin/review/ingredients/{isp['id']}", json={"action": "accept", "target": "Warfarin"})
    assert ok.status_code == 200 and ok.get_json()["status"] == "synonym"                # admin's decision, recorded
    assert client.get("/api/admin/review/ingredients?status=reviewed").get_json()["total"] == 2
    entities = [a["entity"] for a in client.get("/api/admin/audit").get_json()["items"]]
    assert "ingredient mapping" in entities


def test_duplicates_prices_verification_sources(client):
    load(client)
    admin(client)
    dup = client.get("/api/admin/review/duplicates").get_json()
    assert dup["total"] == 1 and len(dup["items"][0]["products"]) == 2                  # the two Isabgul Plus rows
    with client.application.app_context():
        napa = Product.query.filter_by(source_id="10592").one()
        db.session.add(PriceRecord(product_id=napa.id, price=2.6, unit_price=2.6, unit="unit", source="Admin check",
                                   price_kind="admin"))
        db.session.commit()
        pid = napa.id
    pr = client.get("/api/admin/review/prices").get_json()
    assert pr["total"] == 1 and sorted(p["unit_price"] for p in pr["items"][0]["prices"]) == [2.49, 2.6]
    assert client.put(f"/api/admin/products/{pid}/verification", json={"status": "verified_registry"}).status_code == 400
    assert client.put(f"/api/admin/products/{pid}/verification", json={"status": "listed_oushodh", "ref": "x"}).status_code == 400
    ok = client.put(f"/api/admin/products/{pid}/verification", json={"status": "verified_registry", "ref": "DAR 000-000-00"})
    assert ok.status_code == 200 and ok.get_json()["dgda_status"] == "verified_registry"
    v = client.get("/api/admin/review/verification?status=verified_registry").get_json()
    assert v["total"] == 1 and v["counts"]["unverified"] == 3
    assert client.put(f"/api/admin/products/{pid}/verification", json={"status": "possible_match", "ref": "x"}).status_code == 400
    s = client.get("/api/admin/sources").get_json()
    assert s["hf"]["products"] == 4 and s["ddinter"]["records"] == 3 and s["oushodh"]["configured"] is False
    runs = client.get("/api/admin/import-runs").get_json()
    assert {r["kind"] for r in runs["items"]} == {"hf_catalog", "ddinter"}
