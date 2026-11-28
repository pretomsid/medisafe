"""Normalization layer (app/normalize.py). Inputs are strings taken verbatim from the source files
(data/raw/hf/medicine.csv, data/raw/ddinter/*.csv); the expected outputs are string transformations, not clinical
judgements."""
from app import normalize as N

# A few real DDInter drug names (ddinter_downloads_code_*.csv)
DDI = N.build_index(["Acetaminophen", "Caffeine", "Metformin", "Cefradine", "Cloxacillin", "Amlodipine",
                     "Acetylsalicylic acid", "Cholecalciferol", "Pantoprazole", "Olmesartan", "Hepatitis A Vaccine"])


def test_split_generic_keeps_every_ingredient():
    assert N.split_generic("Dextromethorphan + Pseudoephedrine + Triprolidine") == ["Dextromethorphan", "Pseudoephedrine", "Triprolidine"]
    assert N.split_generic("Paracetamol+Caffeine") == ["Paracetamol", "Caffeine"]          # no spaces around +
    assert N.split_generic("") == []


def test_salt_is_separated_and_kept():
    assert N.salt_moiety("Metformin Hydrochloride") == ("metformin", "hydrochloride")
    assert N.salt_moiety("Pantoprazole Sodium Sesquihydrate") == ("pantoprazole", "sodium sesquihydrate")
    assert N.salt_moiety("Olmesartan Medoxomil") == ("olmesartan", "medoxomil")
    assert N.salt_moiety("Paracetamol") == ("paracetamol", "")
    assert N.salt_moiety("Sodium") == ("sodium", "")                                     # never strips to nothing


def test_notes_and_spelling():
    assert N.strip_notes("Colecalciferol [Vitamin D3]") == ("Colecalciferol", ["Vitamin D3"])
    assert N.strip_notes("Paracetamol (IV Infusion)") == ("Paracetamol", ["IV Infusion"])
    assert N.norm_name("  Sulphamethoxazole ") == "sulfamethoxazole"
    assert N.norm_name("Cefradine") == N.norm_name("Cephradine")


def test_match_grades():
    m = N.match_ingredient
    assert m("Metformin", DDI)["status"] == N.EXACT
    r = m("Metformin Hydrochloride", DDI)
    assert (r["status"], r["target"], r["salt"]) == (N.NORMALIZED, "Metformin", "hydrochloride")
    assert m("Cephradine", DDI)["target"] == "Cefradine"                                  # spelling on both sides
    assert (m("Paracetamol", DDI)["status"], m("Paracetamol", DDI)["target"]) == (N.SYNONYM, "Acetaminophen")
    assert m("Aspirin", DDI)["target"] == "Acetylsalicylic acid"
    assert m("Colecalciferol [Vitamin D3]", DDI)["target"] == "Cholecalciferol"
    assert m("Paracetamol (IV Infusion)", DDI)["target"] == "Acetaminophen"
    assert m("Domperidone Maleate", DDI)["status"] == N.UNMATCHED
    assert m("", DDI)["status"] == N.UNMATCHED


def test_look_alikes_are_never_accepted():
    """Different substances with similar names must only ever be review candidates."""
    flu = N.match_ingredient("Flucloxacillin Sodium", DDI)
    assert flu["status"] == N.CANDIDATE and flu["target"] == "Cloxacillin" and flu["status"] not in N.ACCEPTED
    hep = N.match_ingredient("Hepatitis B Vaccine [rDNA]", DDI)
    assert hep["status"] in (N.CANDIDATE, N.UNMATCHED) and hep["status"] not in N.ACCEPTED


def test_admin_synonyms_are_used():
    idx = N.build_index(["Somatotropin"])
    assert N.match_ingredient("Somatropin", idx)["status"] == N.CANDIDATE
    approved = N.match_ingredient("Somatropin", idx, synonyms={"somatropin": "somatotropin"})
    assert (approved["status"], approved["target"]) == (N.SYNONYM, "Somatotropin")


def test_parse_strength_never_guesses():
    p = N.parse_strength
    assert p("500 mg")["values"] == [(500.0, "mg")]
    r = p("(10 mg+30 mg+1.25 mg)/5 ml", 3)
    assert r["status"] == "parsed" and r["values"] == [(10.0, "mg"), (30.0, "mg"), (1.25, "mg")] and r["per"] == "5 ml"
    assert p("4 mg/5 ml")["values"] == [(4.0, "mg")] and p("4 mg/5 ml")["per"] == "5 ml"
    assert p("500 mg/vial")["per"] == "vial"
    assert p("500 mg+400 IU", 2)["values"] == [(500.0, "mg"), (400.0, "IU")]
    assert p("0.25% w/w")["values"] == [(0.25, "%")]
    assert p("(10 mg+30 mg)/5 ml", 3)["status"] == "unparsed"                            # count doesn't line up
    assert p("8000 Anti-Xa IU/0.8 ml")["status"] == "unparsed"
    assert p("")["status"] == "empty"


def test_dosage_form_families():
    assert N.norm_form("Tablet (Extended Release)") == {"family": "tablet", "modified_release": True,
                                                        "original": "Tablet (Extended Release)"}
    assert N.norm_form("IM/IV Injection")["family"] == "injection"
    assert N.norm_form("Powder for Suspension")["family"] == "powder for suspension"
    assert N.norm_form("Ophthalmic Solution")["family"] == "eye/ear drops"
    assert N.norm_form("Capsule (Delayed Release)")["modified_release"] is True
    assert N.norm_form("")["family"] == ""


def test_duplicate_key():
    a = N.duplicate_key("Isabgul Plus", "(3 gm+1 gm)/4 gm", "Powder", "Ibn Sina Pharmaceuticals Ltd.")
    b = N.duplicate_key("Isabgul Plus ", "(3 gm+1 gm)/4 gm", "powder", "Ibn Sina Pharmaceuticals Ltd.")
    assert a == b


def test_salt_words_are_removed_one_at_a_time():
    idx = N.build_index(["Zinc sulfate", "Zinc", "Clopidogrel", "Ethinylestradiol", "Scopolamine"])
    r = N.match_ingredient("Zinc Sulfate Monohydrate", idx)
    assert (r["status"], r["target"]) == (N.NORMALIZED, "Zinc sulfate")              # not just "zinc"
    assert N.match_ingredient("Clopidogrel Bisulphate", idx)["target"] == "Clopidogrel"
    assert N.match_ingredient("Ethinyl Estradiol", idx)["target"] == "Ethinylestradiol"
    # hyoscine butylbromide is a different substance from scopolamine (hyoscine): never matched
    assert N.match_ingredient("Hyoscine Butylbromide", idx)["status"] not in N.ACCEPTED


def test_one_line_is_one_medicine():
    """A brand that contains another brand's name must not produce two medicines from one line."""
    from app.ai import text_match
    brands = {"demo paramol": "DEMO Paramol", "paramol": "Paramol", "napa": "Napa", "napa extra": "Napa Extra",
              "amox": "Amox", "demo amoxa": "DEMO Amoxa"}
    meds = text_match.parse_manual("DEMO Paramol 500 mg 1+0+1 7 days\nNapa Extra 1+1+1\nDEMO Amoxa 500 mg 1+1+1", brands)
    assert [m["name"] for m in meds] == ["DEMO Paramol", "Napa Extra", "DEMO Amoxa"]
    ocr = text_match.find_medicines("Tab. Napa Extra 500 mg 1+0+1\nCap. Amox 500 mg 1+1+1", brands)
    assert [m["name"] for m in ocr] == ["Napa Extra", "Amox"]
