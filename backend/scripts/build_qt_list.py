"""Build the QT-prolongation group for app/data/combination_rules.json from U.S. FDA drug labels (openFDA).

A medicine is listed only when its own FDA-approved label warns about QT prolongation in a warning section
(boxed warning, "Warnings and Precautions" or "Warnings"), not just in the interactions section. Each listed
medicine keeps the label's DailyMed link and the sentence found, so the list can be checked by a person.
FDA labels are U.S. government work (public domain); openFDA terms: https://open.fda.gov/license/

    python scripts/build_qt_list.py            # writes app/data/qt_label_evidence.json (network: api.fda.gov)
    python scripts/build_qt_list.py NAME ...   # re-check only these names and merge them into the file
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "app", "data", "qt_label_evidence.json")
SECTIONS = ("boxed_warning", "warnings_and_cautions", "warnings", "precautions")
# label text found, but not a warning that the medicine itself prolongs QT (reviewed by hand; reason kept)
EXCLUDE = {
    "itraconazole": "boxed warning is about raising the levels of other medicines (the CYP enzyme check covers it)",
    "lithium": "QT change described only as a sign of lithium toxicity",
    "tizanidine": "QT finding only from animal (dog) toxicity studies",
    "albuterol": "class statement on ECG changes with beta-agonists, mostly at high doses; not a QT warning",
    "levalbuterol": "class statement on ECG changes with beta-agonists, mostly at high doses; not a QT warning",
    "salmeterol": "class statement on ECG changes with beta-agonists, mostly at high doses; not a QT warning",
    "formoterol": "class statement on ECG changes with beta-agonists, mostly at high doses; not a QT warning",
    "terbutaline": "class statement on ECG changes with beta-agonists, mostly at high doses; not a QT warning",
}
QT = re.compile(r"[^.]*\b(QT(?:c)?\s*(?:interval\s*)?prolong\w*|prolong\w*\s+(?:of\s+)?(?:the\s+)?QT(?:c)?\b|"
                r"torsade[s]?\s+de\s+pointes)[^.]*\.", re.I)

# Medicines used in Bangladesh that are commonly described as QT-prolonging. The FDA label decides: anything whose
# label does not warn about it is dropped (and reported), never added by hand.
CANDIDATES = [
    "azithromycin", "clarithromycin", "erythromycin", "levofloxacin", "moxifloxacin", "ciprofloxacin", "ofloxacin",
    "gemifloxacin", "fluconazole", "voriconazole", "posaconazole", "itraconazole", "ketoconazole",
    "hydroxychloroquine", "chloroquine", "quinine", "mefloquine", "artemether", "primaquine", "bedaquiline",
    "pentamidine", "ondansetron", "granisetron", "dolasetron", "palonosetron", "metoclopramide", "haloperidol",
    "chlorpromazine", "thioridazine", "pimozide", "quetiapine", "olanzapine", "risperidone", "paliperidone",
    "ziprasidone", "aripiprazole", "iloperidone", "asenapine", "clozapine", "citalopram", "escitalopram",
    "fluoxetine", "sertraline", "venlafaxine", "amitriptyline", "imipramine", "clomipramine", "nortriptyline",
    "doxepin", "trazodone", "mirtazapine", "lithium", "methadone", "buprenorphine", "loperamide", "amiodarone",
    "dronedarone", "sotalol", "dofetilide", "ibutilide", "quinidine", "procainamide", "disopyramide", "flecainide",
    "propafenone", "ranolazine", "ivabradine", "donepezil", "galantamine", "tizanidine", "solifenacin",
    "tolterodine", "mirabegron", "vandetanib", "nilotinib", "lapatinib", "sunitinib", "crizotinib", "ribociclib",
    "osimertinib", "arsenic trioxide", "tamoxifen", "toremifene", "oxaliplatin", "famotidine", "hydroxyzine",
    "promethazine", "droperidol", "propofol", "sevoflurane", "fingolimod", "siponimod", "pasireotide",
    "octreotide", "efavirenz", "rilpivirine", "lopinavir", "saquinavir", "atazanavir", "fostemsavir", "tacrolimus",
    "domperidone", "anagrelide", "cilostazol", "salmeterol", "formoterol", "terbutaline", "albuterol", "levalbuterol",
    "papaverine", "probucol", "ketorolac", "glasdegib", "macimorelin", "lefamulin", "telavancin", "levomethadyl",
]


# Medicines with no U.S. label (not sold in the U.S.) but a published regulator warning; free to cite with acknowledgement
OTHER_REGULATOR = {
    "domperidone": {"section": "EMA referral (Article 31), 2014",
                    "sentence": "The European Medicines Agency restricted domperidone because of a small increased risk of "
                                "serious heart side effects (QT prolongation, arrhythmia, sudden cardiac death).",
                    "label": "Domperidone-containing medicines (EMA)",
                    "url": "https://www.ema.europa.eu/en/medicines/human/referrals/domperidone-containing-medicines"},
}


def label_hits(generic):
    if generic in OTHER_REGULATOR:
        return OTHER_REGULATOR[generic], None
    q = urllib.parse.quote(f'openfda.generic_name:"{generic}"')
    url = f"https://api.fda.gov/drug/label.json?search={q}&limit=20"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            results = json.load(r).get("results", [])
    except Exception as e:                       # 404 = no label for this name
        return None, str(e)
    for res in results:
        names = [n.casefold() for n in res.get("openfda", {}).get("generic_name", [])]
        if not any(generic in n and "+" not in n and " and " not in n for n in names):
            continue                             # skip combination products: the warning may belong to the partner
        for sec in SECTIONS:
            for text in res.get(sec, []):
                m = QT.search(text)
                if m:
                    set_id = res.get("set_id") or (res.get("openfda", {}).get("spl_set_id") or [""])[0]
                    return {"section": sec, "sentence": " ".join(m.group(0).split())[:400],
                            "label": (res.get("openfda", {}).get("brand_name") or [generic])[0],
                            "url": f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={set_id}"}, None
    return None, "no QT warning in the warning sections"


def main():
    names = sys.argv[1:] or CANDIDATES
    found, dropped = {}, {}
    if sys.argv[1:] and os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
        found, dropped = old["medicines"], old["not_listed"]
    for g in names:
        found.pop(g, None)
        dropped.pop(g, None)
        hit, why = (None, EXCLUDE[g]) if g in EXCLUDE else label_hits(g)
        if hit:
            found[g] = hit
        else:
            dropped[g] = why
        time.sleep(0.3)                          # openFDA: 240 requests a minute without a key
    data = {"source": "U.S. FDA-approved drug labels (Structured Product Labeling) via openFDA; QT prolongation "
                      "warned in the label's own warning sections",
            "url": "https://open.fda.gov/apis/drug/label/", "licence": "U.S. Government work (public domain); "
            "openFDA terms https://open.fda.gov/license/", "retrieved": time.strftime("%Y-%m-%d"),
            "medicines": dict(sorted(found.items())), "not_listed": dict(sorted(dropped.items()))}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    print(f"{len(found)} listed, {len(dropped)} not listed -> {OUT}")
    for g, why in (dropped.items() if not sys.argv[1:] else ((n, dropped[n]) for n in names if n in dropped)):
        print("  not listed:", g, "-", why[:80])
    return 0


if __name__ == "__main__":
    sys.exit(main())
