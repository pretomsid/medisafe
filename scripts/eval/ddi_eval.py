"""Evaluation of MediSafe's interaction checker (backend/app/interactions.py + risk.py), with real numbers.

Run on a COPY of the database (the checker only reads, but start-up may add columns):
    cp backend/instance/medisafe.db /tmp/eval.db
    cd backend && DATABASE_URL=sqlite:////tmp/eval.db .venv/Scripts/python ../scripts/eval/ddi_eval.py
Writes docs/INTERACTION_EVALUATION.md. Live lookups are off (live=False): the numbers describe the stored data and
the rules, which is what works offline and on every check.

No model is trained or evaluated here: MediSafe has no trained interaction model (interactions.set_predictor is
empty). What is evaluated is the full pipeline a patient uses: medicine name -> catalogue -> active ingredients ->
match to DDInter 2.0 -> records and rules -> High / Medium / Low / Unknown.

Test sets
  A. Independent: ONC high-priority drug-drug interactions (Phansalkar S, et al. J Am Med Inform Assoc 2012;19(5):735-43,
     doi:10.1136/amiajnl-2011-000612, Table 2, the 15 accepted pairs and the example members it lists). Expected: High.
     Rows without listed members (QT-prolonging agents) and class sides without members (TCAs) are skipped, never
     filled in from elsewhere.
  B. Not independent (same data): a random sample of DDInter 2.0 pairs, entered as Bangladeshi BRAND names, to test
     brand -> ingredient -> DDInter matching. Expected risk from the DDInter level.
  C. Rules: brand pairs with the same single active ingredient (expected High: double dose).
  D. Negatives: brand pairs whose ingredients are both matched to DDInter but have no record (expected Low, never
     "safe"); and ingredients not matched to DDInter (expected Unknown).
"""
import os
import random
import sys
from collections import Counter
from datetime import date
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app import create_app  # noqa: E402
from app import enzyme_rules, normalize  # noqa: E402
from app import interactions as interactions_mod  # noqa: E402
from app.interactions import as_item, check_pair  # noqa: E402
from app.models import Generic, KnownInteraction, Product, db  # noqa: E402

SEED = 20261213
LEVELS = ["high", "medium", "low", "unknown"]
ONC_CITATION = ("Phansalkar S, Desai AA, Bell D, et al. High-priority drug-drug interactions for use in electronic "
                "health records. J Am Med Inform Assoc. 2012;19(5):735-743. doi:10.1136/amiajnl-2011-000612 (Table 2)")

MAOI = ["Tranylcypromine", "Phenelzine", "Isocarboxazid", "Procarbazine", "Selegiline"]
PI = ["Ritonavir", "Nelfinavir", "Atazanavir", "Indinavir", "Saquinavir", "Amprenavir", "Darunavir", "Lopinavir",
      "Tipranavir", "Fosamprenavir"]
CYP3A4_INH = PI + ["Clarithromycin", "Erythromycin", "Telithromycin", "Amiodarone", "Verapamil", "Diltiazem",
                   "Ketoconazole", "Itraconazole", "Fluconazole", "Voriconazole", "Nefazodone"]
# (row, object side, precipitant side), members exactly as Table 2 lists them
ONC = [
    ("#3 Amphetamine and derivatives + MAO inhibitors",
     ["Dexmethylphenidate", "Dextroamphetamine", "Methylphenidate", "Lisdexamfetamine", "Methamphetamine",
      "Phendimetrazine", "Pseudoephedrine", "Amphetamine", "Benzphetamine", "Diethylpropion", "Phentermine",
      "Atomoxetine"], MAOI),
    ("#4 Atazanavir + proton pump inhibitors", ["Atazanavir"],
     ["Omeprazole", "Lansoprazole", "Pantoprazole", "Rabeprazole", "Esomeprazole"]),
    ("#6 Febuxostat + azathioprine / mercaptopurine", ["Febuxostat"], ["Azathioprine", "Mercaptopurine"]),
    ("#8 SSRIs + MAO inhibitors",
     ["Fluoxetine", "Paroxetine", "Citalopram", "Escitalopram", "Sertraline", "Fluvoxamine", "Duloxetine",
      "Nefazodone", "Desvenlafaxine", "Milnacipran", "Venlafaxine"], MAOI),
    ("#11 Irinotecan + CYP3A4 inhibitors", ["Irinotecan"], CYP3A4_INH + ["Aprepitant", "Cimetidine"]),
    ("#16 Narcotic analgesics + MAO inhibitors",
     ["Meperidine", "Methadone", "Tapentadol", "Fentanyl", "Tramadol", "Dextromethorphan"], MAOI),
    ("#22 Ramelteon + CYP1A2 inhibitors", ["Ramelteon"], ["Fluvoxamine", "Amiodarone", "Ticlopidine", "Ciprofloxacin"]),
    ("#23 Strong CYP3A4 inducers + protease inhibitors",
     ["Bosentan", "Rifapentine", "Carbamazepine", "Rifabutin", "Rifampicin", "St John's wort"], PI),
    ("#25 Simvastatin / lovastatin + CYP3A4 inhibitors", ["Simvastatin", "Lovastatin"], CYP3A4_INH),
    ("#27 CYP3A4 inhibitors + ergot alkaloids",
     PI[:9] + ["Clarithromycin", "Erythromycin", "Telithromycin", "Ketoconazole", "Itraconazole", "Voriconazole"],
     ["Ergotamine", "Methylergonovine", "Dihydroergotamine", "Ergonovine"]),
    ("#28 Tizanidine + CYP1A2 inhibitors", ["Tizanidine"],
     ["Ciprofloxacin", "Fluvoxamine", "Mexiletine", "Propafenone", "Zileuton", "Amiodarone", "Ticlopidine"]),
    ("#30 Tranylcypromine + procarbazine", ["Tranylcypromine"], ["Procarbazine"]),
    ("#31 Triptans + MAO inhibitors", ["Sumatriptan", "Zolmitriptan", "Rizatriptan"],
     ["Tranylcypromine", "Phenelzine", "Isocarboxazid", "Moclobemide", "Methylene blue"]),
]
ONC_SKIPPED = ["#20 TCAs + MAO inhibitors (the table lists no TCA members)",
               "#21 QT-prolonging agents + QT-prolonging agents (no members listed; it points to torsades.org)"]


LIVE = "--live" in sys.argv     # section A also with the live DDInter / OpenFDA lookups (slow; needs internet)


RULE_ON = [True]                # switched off only to measure the "before" column of section A


def run(a_name, b_name, live=False, full=False):
    """The patient's path: names as typed -> catalogue / ingredient -> check -> assessment. None if not found."""
    a, b = as_item(SimpleNamespace(name=a_name, ingredient="")), as_item(SimpleNamespace(name=b_name, ingredient=""))
    if not a or not b:
        return None
    real = enzyme_rules.check
    if not RULE_ON[0]:
        interactions_mod.enzyme_rules.check = lambda ia, ib: []
    try:
        res = check_pair(a, b, live=live)["assessment"]
    finally:
        interactions_mod.enzyme_rules.check = real
    return res if full else res["risk"]


def fda_rule_vs_ddinter():
    """Section E: every pair the FDA liver-enzyme rule grades among single-ingredient catalogue medicines whose
    ingredients are matched to DDInter, against DDInter's own grade for that pair (an independent source)."""
    t = enzyme_rules.table()
    fda_names = set()
    for e in t["enzymes"].values():
        for v in e.values():
            fda_names |= set(v)
    present = {}                                     # FDA name -> (catalogue ingredient, DDInter name)
    for g in Generic.query.filter(Generic.ddinter_name.isnot(None), Generic.match_status.in_(normalize.ACCEPTED)):
        if "+" in g.name_key:
            continue
        k = enzyme_rules._key(g.name_key)
        if k in fda_names and Product.active().filter(db.func.lower(Product.generic) == g.name_key).first():
            present.setdefault(k, (g.name_key, g.ddinter_name.casefold()))
    rows, seen = [], set()
    names = sorted(present)
    for x in names:
        for y in names:
            if x >= y:
                continue
            hits = enzyme_rules.check([present[x][0]], [present[y][0]])
            if not hits or (x, y) in seen:
                continue
            seen.add((x, y))
            da, db_ = sorted([present[x][1], present[y][1]])
            rec = KnownInteraction.query.filter_by(source="DDInter 2.0", generic_a=da, generic_b=db_).first()
            rows.append((hits[0]["level"], (rec.severity if rec else "no record"), f"{x} + {y}"))
    return rows, len(present)


def metrics(rows):
    """rows: [(expected, got)]. Per-class precision / recall / F1 and the confusion matrix."""
    cm = Counter(rows)
    out = {}
    for c in LEVELS:
        tp = cm[(c, c)]
        fp = sum(v for (e, g), v in cm.items() if g == c and e != c)
        fn = sum(v for (e, g), v in cm.items() if e == c and g != c)
        p = tp / (tp + fp) if tp + fp else None
        r = tp / (tp + fn) if tp + fn else None
        f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
        out[c] = {"precision": p, "recall": r, "f1": f, "support": tp + fn}
    return out, cm


def single_brands(name_key, limit=2):
    """Bangladeshi brands whose only active ingredient is this one."""
    rows = Product.active().with_entities(Product.brand).filter(db.func.lower(Product.generic) == name_key,
                                                                ~Product.generic.contains("+")).distinct().limit(40).all()
    brands = sorted({r[0] for r in rows if r[0] and not r[0].lower().startswith("demo")})
    return brands[:limit]


def ddinter_to_ingredient():
    """DDInter drug name -> a catalogue ingredient key matched to it (exact / normalized / verified synonym)."""
    out = {}
    for g in Generic.query.filter(Generic.ddinter_name.isnot(None), Generic.match_status.in_(normalize.ACCEPTED)):
        if "+" not in g.name_key:
            out.setdefault(g.ddinter_name.casefold(), g.name_key)
    return out


def main():
    rnd = random.Random(SEED)
    app = create_app()
    lines = []
    with app.app_context():
        # ---------- A. ONC (independent) ----------
        a_rows, a_detail, a_missing, a_live, a_before = [], [], Counter(), [], []
        for row, obj, prec in ONC:
            got_row = Counter()
            for x in obj:
                for y in prec:
                    if x == y:
                        continue
                    g = run(x, y)
                    if g is None:
                        a_missing[row] += 1
                        continue
                    a_rows.append(("high", g))
                    got_row[g] += 1
                    RULE_ON[0] = False
                    a_before.append(("high", run(x, y)))
                    RULE_ON[0] = True
                    if LIVE:
                        a_live.append(("high", run(x, y, live=True)))
            a_detail.append((row, got_row, a_missing[row]))
        e_rows, e_present = fda_rule_vs_ddinter()
        # ---------- B. DDInter sample as brands ----------
        to_ing = ddinter_to_ingredient()
        want = {"high": 60, "moderate": 60, "low": 40, "unknown": 30}
        b_rows, b_examples, b_raised = [], [], []
        for sev, n in want.items():
            recs = KnownInteraction.query.filter_by(source="DDInter 2.0", severity=sev).all()
            rnd.shuffle(recs)
            taken = 0
            for r in recs:
                ia, ib = to_ing.get(r.generic_a), to_ing.get(r.generic_b)
                if not ia or not ib or ia == ib:
                    continue
                ba, bb = single_brands(ia, 1), single_brands(ib, 1)
                if not ba or not bb:
                    continue
                full = run(ba[0], bb[0], full=True)
                if full is None:
                    continue
                g = full["risk"]
                exp = {"high": "high", "moderate": "medium", "low": "low", "unknown": "medium"}[sev]
                if full["reason_kind"] == "enzyme":
                    b_raised.append(f"{ba[0]} ({ia}) + {bb[0]} ({ib}): DDInter {r.level_raw} -> {g} (FDA enzyme rule)")
                b_rows.append((exp, g))
                if len(b_examples) < 8 and exp != g:
                    b_examples.append(f"{ba[0]} ({ia}) + {bb[0]} ({ib}): DDInter {r.level_raw} -> {g}")
                taken += 1
                if taken >= n:
                    break
        # ---------- C. duplicates ----------
        c_rows = []
        keys = [k for (k,) in db.session.query(Generic.name_key).filter(~Generic.name_key.contains("+")).limit(4000)]
        rnd.shuffle(keys)
        for k in keys:
            br = single_brands(k, 2)
            if len(br) == 2:
                c_rows.append(("high", run(br[0], br[1]) or "unknown"))
            if len(c_rows) >= 60:
                break
        # ---------- D. negatives ----------
        d_rows, d_raised = [], []
        mapped = list(to_ing.items())
        rnd.shuffle(mapped)
        pairs_with_record = {(r.generic_a, r.generic_b) for r in KnownInteraction.query.filter_by(source="DDInter 2.0")
                             .with_entities(KnownInteraction.generic_a, KnownInteraction.generic_b)}
        tries = 0
        while len(d_rows) < 60 and tries < 4000:
            tries += 1
            (da, ia), (db_, ib) = rnd.sample(mapped, 2)
            if tuple(sorted([da, db_])) in pairs_with_record or ia == ib:
                continue
            ba, bb = single_brands(ia, 1), single_brands(ib, 1)
            if ba and bb:
                full = run(ba[0], bb[0], full=True)
                if full:
                    d_rows.append(("low", full["risk"]))
                    if full["reason_kind"] == "enzyme":
                        d_raised.append(f"{ba[0]} ({ia}) + {bb[0]} ({ib}) -> {full['risk']}")
        unmatched = [g.name_key for g in Generic.query.filter(Generic.match_status.in_(["unmatched", ""]))
                     .filter(~Generic.name_key.contains("+")).limit(400)]
        rnd.shuffle(unmatched)
        for k in unmatched:
            br = single_brands(k, 1)
            partner = single_brands(rnd.choice(list(to_ing.values())), 1)
            if br and partner:
                g = run(br[0], partner[0])
                if g:
                    d_rows.append(("unknown", g))
            if sum(1 for e, _ in d_rows if e == "unknown") >= 40:
                break

    def pct(v):
        return "n/a" if v is None else f"{v * 100:.1f}%"

    def table(rows, title, note=""):
        m, cm = metrics(rows)
        L = [f"### {title}", "", note, "", f"Pairs evaluated: **{len(rows)}**", "",
             "| Class | Precision | Recall | F1 | Support |", "|---|---|---|---|---|"]
        L += [f"| {c} | {pct(m[c]['precision'])} | {pct(m[c]['recall'])} | {pct(m[c]['f1'])} | {m[c]['support']} |"
              for c in LEVELS if m[c]["support"] or any(g == c for _, g in rows)]
        L += ["", "Confusion matrix (rows: expected, columns: MediSafe):", "",
              "| expected \\ got | " + " | ".join(LEVELS) + " |", "|---" * (len(LEVELS) + 1) + "|"]
        L += [f"| {e} | " + " | ".join(str(cm[(e, g)]) for g in LEVELS) + " |" for e in LEVELS if any(x == e for x, _ in rows)]
        return L

    def share(rows, levels):
        return sum(1 for _, g in rows if g in levels) / len(rows) if rows else None

    def count(rows, level):
        return sum(1 for _, g in rows if g == level)

    lines += ["# Interaction checker: evaluation", "",
              f"Generated {date.today().isoformat()} by `scripts/eval/ddi_eval.py` (seed {SEED}), live lookups off.",
              "", "**No model was trained or evaluated.** MediSafe has no trained interaction model; this measures the "
              "rule- and record-based pipeline a patient actually uses (name, then catalogue, then ingredients, then "
              "DDInter 2.0 match, then records and rules, including the U.S. FDA liver-enzyme rule, then High / "
              "Medium / Low / Unknown). There are no labelled Bangladeshi outcome data, and a model trained on DDInter "
              "would only repeat DDInter, so no risk percentage is shown anywhere.", "",
              "## A. Independent reference: ONC high-priority interactions", "", f"Source: {ONC_CITATION}.", "",
              f"Every listed member pair is expected to be **High**. Pairs evaluated: **{len(a_rows)}** "
              f"(member pairs whose medicines aren't in the catalogue or ingredient list: {sum(a_missing.values())}).", "",
              "| | Without the FDA enzyme rule | With the FDA enzyme rule |", "|---|---|---|",
              f"| Recall for **High** | {pct(share(a_before, ('high',)))} | **{pct(share(a_rows, ('high',)))}** |",
              f"| Flagged at all (High or Medium) | {pct(share(a_before, ('high', 'medium')))} | **{pct(share(a_rows, ('high', 'medium')))}** |",
              f"| Shown as Low | {count(a_before, 'low')} | {count(a_rows, 'low')} |",
              f"| Unknown | {count(a_before, 'unknown')} | {count(a_rows, 'unknown')} |", "",
              "Per ONC row, with the rule:",
              "", "| ONC row | High | Medium | Low | Unknown | not in catalogue |", "|---|---|---|---|---|---|"]
    lines += [f"| {r} | {c['high']} | {c['medium']} | {c['low']} | {c['unknown']} | {miss} |" for r, c, miss in a_detail]
    if a_live:
        lh = sum(1 for _, g in a_live if g == "high") / len(a_live)
        lf = sum(1 for _, g in a_live if g in ("high", "medium")) / len(a_live)
        lines += ["", f"**With the live DDInter and U.S. FDA lookups on** (the default on the Check interaction page for "
                  f"short lists): recall for High **{pct(lh)}**, flagged at all **{pct(lf)}**, shown as Low "
                  f"{sum(1 for _, g in a_live if g == 'low')} of {len(a_live)}."]
    lines += ["", "Not evaluated (nothing invented to fill them): " + "; ".join(ONC_SKIPPED) + ".", ""]
    lines += ["## B. DDInter 2.0 sample entered as Bangladeshi brand names (not independent)", ""]
    lines += table(b_rows, "Brand to ingredient to DDInter matching",
                   "Expected: Major = High, Moderate = Medium, Minor = Low, Unknown level = Medium. This checks matching "
                   "and the rules, not clinical truth (the reference is the same data).")
    if b_examples:
        lines += ["", "Examples that differ:", ""] + [f"- {e}" for e in b_examples]
    lines += ["", f"Pairs graded above DDInter by the FDA enzyme rule: **{len(b_raised)}** of {len(b_rows)} "
              "(the higher grade is shown, with both reasons)."] + [f"- {e}" for e in b_raised[:10]]
    lines += ["", "## C. Same active ingredient in two brands", ""]
    lines += table(c_rows, "Duplicate ingredient (expected High)")
    lines += ["", "## D. No record, and ingredients not matched", ""]
    lines += table(d_rows, "Negatives",
                   "Expected Low (\"no significant interaction recorded\", never \"safe\") when both ingredients "
                   "are matched to DDInter but no record exists; Unknown when an ingredient isn't matched.")
    lines += ["", f"Negatives flagged by the FDA enzyme rule although DDInter has no record: **{len(d_raised)}**"
              + (":" if d_raised else ".")] + [f"- {e}" for e in d_raised[:10]]
    lines += ["", "## Overall (B + C + D)", ""]
    lines += table(b_rows + c_rows + d_rows, "All catalogue-based sets together")
    # ---------- E ----------
    ecm = Counter((lvl, sev) for lvl, sev, _ in e_rows)
    sevs = ["high", "moderate", "low", "unknown", "no record"]
    names_sev = {"high": "Major", "moderate": "Moderate", "low": "Minor", "unknown": "Unknown level", "no record": "no record"}
    hi = [s for l, s, _ in e_rows if l == "high"]
    md = [s for l, s, _ in e_rows if l == "medium"]
    lines += ["", "## E. FDA enzyme rule against DDInter (two independent sources)", "",
              f"Every pair the rule grades among the {e_present} FDA-table medicines that are sold in the catalogue as "
              f"single-ingredient products and matched to DDInter: **{len(e_rows)} pairs**. DDInter's grade for the same "
              "pair is the comparison. Neither source is a gold standard; agreement means two independent sources say "
              "the same thing, and 'no record' means DDInter's download doesn't contain the pair.", "",
              "| FDA rule \\ DDInter | " + " | ".join(names_sev[s] for s in sevs) + " |", "|---" * (len(sevs) + 1) + "|"]
    lines += [f"| {lvl} | " + " | ".join(str(ecm[(lvl, s)]) for s in sevs) + " |" for lvl in ("high", "medium")]
    if hi:
        lines += ["", f"- Rule **High** pairs that DDInter grades Major: **{pct(hi.count('high') / len(hi))}**; "
                  f"recorded at any grade: {pct(sum(1 for s in hi if s != 'no record') / len(hi))}; "
                  f"DDInter Minor: {hi.count('low')}."]
    if md:
        lines += [f"- Rule **Medium** pairs that DDInter grades Moderate or Major: "
                  f"**{pct(sum(1 for s in md if s in ('moderate', 'high')) / len(md))}**; DDInter Minor: {md.count('low')}."]
    low_hi = [n for l, s, n in e_rows if l == "high" and s == "low"]
    if low_hi:
        lines += ["", "Rule High where DDInter says Minor (shown as High, with both reasons):", ""] + [f"- {n}" for n in low_hi[:15]]
    out = os.path.join(ROOT, "docs", "INTERACTION_EVALUATION.md")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("\nWrote", out)


if __name__ == "__main__":
    main()
