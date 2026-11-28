"""Data-quality audit of the Hugging Face all-Bangladeshi-medicines CSV (data/raw/hf/medicine.csv).

    python scripts/data/audit_catalog.py [--json out.json]

Measures only what is in the file: schema, row count, missing values, duplicates, manufacturers, generics,
ingredients, dosage forms, product types, strengths and prices embedded in the pack text. Nothing is corrected here.
"""
import argparse
import collections
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from app import pricing  # noqa: E402  (pure functions, no app needed)

PATH = os.path.join(ROOT, "data", "raw", "hf", "medicine.csv")
PRICE = re.compile(r"৳\s*([\d,]+(?:\.\d+)?)")
STRENGTH_PART = re.compile(r"\d+(?:\.\d+)?\s*(?:(?:mg|mcg|µg|g|gm|ml|iu|unit|units|mmol|meq|billion|million)\b|%)", re.I)


def audit(path=PATH):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames
        rows = list(reader)
    n = len(rows)
    out = {"file": os.path.relpath(path, ROOT), "rows": n, "columns": cols}

    # types and missing values
    def is_int(v):
        return re.fullmatch(r"-?\d+", v or "") is not None
    out["types"] = {c: ("integer" if all(is_int(r[c]) for r in rows if r[c]) else "text") for c in cols}
    out["missing"] = {c: sum(1 for r in rows if not (r[c] or "").strip()) for c in cols}

    # duplicates
    def dups(key):
        c = collections.Counter(key(r) for r in rows)
        return {"keys_repeated": sum(1 for v in c.values() if v > 1), "extra_rows": sum(v - 1 for v in c.values() if v > 1)}
    norm = lambda s: re.sub(r"\s+", " ", (s or "").strip().casefold())
    out["duplicates"] = {
        "brand_id": dups(lambda r: r["brand id"]),
        "slug": dups(lambda r: r["slug"]),
        "identical_rows": dups(lambda r: tuple(r[c] for c in cols)),
        "brand+strength+form+manufacturer": dups(lambda r: (norm(r["brand name"]), norm(r["strength"]), norm(r["dosage form"]), norm(r["manufacturer"]))),
        "same_except_brand_id": dups(lambda r: tuple(norm(r[c]) for c in cols if c != "brand id")),
    }

    # categories
    out["unique"] = {"brand names": len({norm(r["brand name"]) for r in rows}), "manufacturers": len({norm(r["manufacturer"]) for r in rows}),
                     "generic strings": len({norm(r["generic"]) for r in rows}), "dosage forms": len({norm(r["dosage form"]) for r in rows})}
    out["type_counts"] = dict(collections.Counter(r["type"] for r in rows).most_common())
    out["top_dosage_forms"] = collections.Counter(r["dosage form"] for r in rows).most_common(25)
    out["top_manufacturers"] = collections.Counter(r["manufacturer"] for r in rows).most_common(15)
    mf_variants = collections.defaultdict(set)
    for r in rows:
        mf_variants[re.sub(r"[^a-z0-9]", "", r["manufacturer"].casefold().replace("limited", "ltd"))].add(r["manufacturer"])
    out["manufacturer_spelling_variants"] = [sorted(v) for v in mf_variants.values() if len(v) > 1][:20]
    out["manufacturer_spelling_variant_groups"] = sum(1 for v in mf_variants.values() if len(v) > 1)

    # ingredients and combinations
    ingredients = collections.Counter()
    combos = 0
    sep_issues = 0
    for r in rows:
        g = r["generic"] or ""
        parts = [p.strip() for p in g.split("+") if p.strip()]
        if len(parts) > 1:
            combos += 1
        if "+" in g and re.search(r"\S\+|\+\S", g):
            sep_issues += 1
        for p in parts:
            ingredients[norm(p)] += 1
    out["ingredients"] = {"unique_ingredient_names": len(ingredients), "combination_products": combos,
                          "single_ingredient_products": n - combos, "generic_with_unspaced_plus": sep_issues,
                          "most_common": ingredients.most_common(20)}
    salts = [i for i in ingredients if re.search(r"\b(hydrochloride|sodium|potassium|calcium|maleate|sulphate|sulfate|"
                                                  r"citrate|phosphate|mesylate|besilate|besylate|tartrate|fumarate|acetate|"
                                                  r"bromide|succinate|hyclate|trihydrate|dihydrate|monohydrate)\b", i)]
    out["ingredients"]["names_with_salt_or_hydrate_words"] = len(salts)

    # strengths
    mismatch, per_volume, unparsed, empty = 0, 0, 0, 0
    examples = []
    for r in rows:
        s = r["strength"] or ""
        if not s.strip():
            empty += 1
            continue
        k = len([p for p in (r["generic"] or "").split("+") if p.strip()])
        vals = STRENGTH_PART.findall(s.split("/")[0] if "/" in s and "(" not in s else s.split(")/")[0])
        if "/" in s:
            per_volume += 1
        if not vals:
            unparsed += 1
            if len(examples) < 8:
                examples.append(s)
        elif len(vals) != k:
            mismatch += 1
    out["strength"] = {"empty": empty, "per_volume_or_per_unit_container": per_volume, "no_numeric_strength": unparsed,
                       "count_differs_from_ingredient_count": mismatch, "unparsed_examples": examples}

    # prices embedded in "package container"
    kinds = collections.Counter()
    multi, none_, zero = 0, 0, 0
    pack_examples = collections.defaultdict(list)
    for r in rows:
        pc = r["package container"] or ""
        amounts = PRICE.findall(pc)
        if not amounts:
            none_ += 1
            kinds["no price"] += 1
            continue
        if len(amounts) > 1:
            multi += 1
        if any(float(a.replace(",", "")) == 0 for a in amounts):
            zero += 1
        up, unit = pricing.normalized_price(pc)
        k = f"per {unit}" if unit else "price present, unit not parsed"
        kinds[k] += 1
        if len(pack_examples[k]) < 3:
            pack_examples[k].append(pc)
    out["prices"] = {"currency_symbol": "৳ (BDT)", "rows_without_price": none_, "rows_with_several_prices": multi,
                     "rows_with_a_zero_price": zero, "normalized_unit_counts": dict(kinds.most_common()),
                     "examples": dict(pack_examples), "price_date_in_file": False}
    ps = collections.Counter(bool((r["Package Size"] or "").strip()) for r in rows)
    out["package_size_column"] = {"filled": ps[True], "empty": ps[False],
                                  "examples": [r["Package Size"] for r in rows if r["Package Size"].strip()][:5]}

    # basic validity
    out["invalid"] = {"empty_brand": out["missing"]["brand name"], "empty_generic": out["missing"]["generic"],
                      "brand_id_not_integer": sum(1 for r in rows if not is_int(r["brand id"]))}
    out["provenance_in_file"] = {"source_column": False, "record_id": "brand id (integer)", "slug": True,
                                 "update_date": False}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="also write the full result to this file")
    a = ap.parse_args()
    res = audit()
    text = json.dumps(res, indent=2, ensure_ascii=False)
    if a.json:
        open(a.json, "w", encoding="utf-8").write(text)
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
