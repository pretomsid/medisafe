"""Knowledge-base API: medicine provenance, ingredient mapping and price status on the medicine page.
Catalogue and DDInter rows are copied from the real source files."""
import pytest

from test_api import signup

from app import catalog_import as ci
from app import create_app
from app import ddinter_import as dd
from app.config import TestConfig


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


def test_medicine_detail_has_ingredients_provenance_and_price_status(client):
    load(client)
    signup(client, "p@test.com", "P")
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
    assert client.get("/api/admin/review/ingredients").status_code == 404        # admin panel removed

