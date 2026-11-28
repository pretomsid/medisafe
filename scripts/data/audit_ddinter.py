"""Data-quality audit of the DDInter 2.0 downloadable CSVs (data/raw/ddinter/*.csv) and their overlap with the
ingredients in the Hugging Face catalogue.

    python scripts/data/audit_ddinter.py [--json out.json]

The overlap numbers use a plain lower-case comparison and a simple "drop the salt word" comparison. They are
estimates for planning, not the final ingredient matching (that is backend/app/normalize.py).
"""
import argparse
import collections
import csv
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DDI = os.path.join(ROOT, "data", "raw", "ddinter")
HF = os.path.join(ROOT, "data", "raw", "hf", "medicine.csv")
SALT = re.compile(r"\s+(hydrochloride|hcl|sodium|potassium|calcium|magnesium|maleate|sulphate|sulfate|citrate|phosphate|"
                  r"mesylate|besilate|besylate|tartrate|fumarate|acetate|bromide|succinate|hyclate|trihydrate|dihydrate|"
                  r"monohydrate|hydrobromide|dipropionate|propionate|valerate|furoate)\b", re.I)


def audit():
    files = sorted(glob.glob(os.path.join(DDI, "*.csv")))
    rows, per_file, headers = [], {}, set()
    for f in files:
        with open(f, encoding="utf-8-sig", newline="") as fh:
            r = csv.DictReader(fh)
            headers.add(tuple(r.fieldnames))
            fr = list(r)
        per_file[os.path.basename(f)] = len(fr)
        rows += fr
    out = {"files": per_file, "rows_total": len(rows), "headers": [list(h) for h in headers]}
    missing = {c: sum(1 for r in rows if not (r.get(c) or "").strip()) for c in next(iter(headers))}
    out["missing"] = missing

    pair = lambda r: tuple(sorted([r["DDInterID_A"], r["DDInterID_B"]]))
    pairs = collections.defaultdict(set)
    for r in rows:
        pairs[pair(r)].add(r["Level"])
    out["unique_pairs"] = len(pairs)
    out["duplicate_rows_across_files"] = len(rows) - len(pairs)
    out["pairs_with_conflicting_levels"] = sum(1 for v in pairs.values() if len(v) > 1)
    out["self_pairs"] = sum(1 for a, b in pairs if a == b)
    lvl = collections.Counter()
    for v in pairs.values():
        lvl[" / ".join(sorted(v))] += 1
    out["level_distribution_unique_pairs"] = dict(lvl.most_common())

    names = collections.defaultdict(set)
    for r in rows:
        names[r["DDInterID_A"]].add(r["Drug_A"])
        names[r["DDInterID_B"]].add(r["Drug_B"])
    out["unique_drug_ids"] = len(names)
    out["ids_with_several_names"] = sum(1 for v in names.values() if len(v) > 1)
    by_name = collections.defaultdict(set)
    for i, ns in names.items():
        for n in ns:
            by_name[n.casefold()].add(i)
    out["names_with_several_ids"] = sum(1 for v in by_name.values() if len(v) > 1)
    out["mechanism_or_management_columns"] = any(c.lower() in ("mechanism", "management") for h in headers for c in h)

    # overlap with the HF catalogue ingredients
    if os.path.exists(HF):
        with open(HF, encoding="utf-8-sig", newline="") as fh:
            hf_rows = list(csv.DictReader(fh))
        ing = collections.Counter()
        for r in hf_rows:
            for p in (r["generic"] or "").split("+"):
                if p.strip():
                    ing[re.sub(r"\s+", " ", p.strip().casefold())] += 1
        ddi_names = set(by_name)
        exact = {i for i in ing if i in ddi_names}
        base = {i for i in ing if i not in exact and SALT.sub("", i).strip() in ddi_names}
        prod_cov = sum(1 for r in hf_rows if all(
            (re.sub(r"\s+", " ", p.strip().casefold()) in ddi_names or SALT.sub("", re.sub(r"\s+", " ", p.strip().casefold())).strip() in ddi_names)
            for p in (r["generic"] or "").split("+") if p.strip()))
        top_missing = [(i, c) for i, c in ing.most_common() if i not in exact and i not in base][:25]
        out["overlap_with_hf_catalogue"] = {
            "hf_unique_ingredients": len(ing), "exact_name_matches": len(exact), "match_after_dropping_salt_word": len(base),
            "unmatched": len(ing) - len(exact) - len(base),
            "hf_products_with_all_ingredients_found": prod_cov, "hf_products_total": len(hf_rows),
            "most_common_unmatched_ingredients": top_missing,
            "note": "estimate: lower-case and salt-word stripping only; no synonyms (e.g. paracetamol vs acetaminophen)"}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    res = audit()
    text = json.dumps(res, indent=2, ensure_ascii=False)
    if a.json:
        open(a.json, "w", encoding="utf-8").write(text)
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
