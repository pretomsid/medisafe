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
from app import normalize  # noqa: E402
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


def run(a_name, b_name, live=False):
    """The patient's path: names as typed -> catalogue / ingredient -> check -> assessment. None if not found."""
    a, b = as_item(SimpleNamespace(name=a_name, ingredient="")), as_item(SimpleNamespace(name=b_name, ingredient=""))
    if not a or not b:
        return None
    return check_pair(a, b, live=live)["assessment"]["risk"]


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
        a_rows, a_detail, a_missing, a_live = [], [], Counter(), []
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
                    if LIVE:
                        a_live.append(("high", run(x, y, live=True)))
            a_detail.append((row, got_row, a_missing[row]))
        # ---------- B. DDInter sample as brands ----------
        to_ing = ddinter_to_ingredient()
        want = {"high": 60, "moderate": 60, "low": 40, "unknown": 30}
        b_rows, b_examples = [], []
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
                g = run(ba[0], bb[0])
                if g is None:
                    continue
                exp = {"high": "high", "moderate": "medium", "low": "low", "unknown": "medium"}[sev]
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
        d_rows = []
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
                g = run(ba[0], bb[0])
                if g:
                    d_rows.append(("low", g))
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

    flagged = sum(1 for _, g in a_rows if g in ("high", "medium"))
    lines += ["# Interaction checker: evaluation", "",
              f"Generated {date.today().isoformat()} by `scripts/eval/ddi_eval.py` (seed {SEED}), live lookups off.",
              "", "**No model was trained or evaluated.** MediSafe has no trained interaction model; this measures the "
              "rule- and record-based pipeline a patient actually uses (name, then catalogue, then ingredients, then "
              "DDInter 2.0 match, then records and rules, then High / Medium / Low / Unknown). There are no labelled "
              "Bangladeshi outcome data, and a model trained on DDInter would only repeat DDInter, so no risk "
              "percentage is shown anywhere.", "",
              "## A. Independent reference: ONC high-priority interactions", "", f"Source: {ONC_CITATION}.", "",
              f"Every listed member pair is expected to be **High**. Pairs evaluated: **{len(a_rows)}** "
              f"(member pairs whose medicines aren't in the catalogue or ingredient list: {sum(a_missing.values())}).", "",
              f"- Recall for **High**: **{pct(sum(1 for _, g in a_rows if g == 'high') / len(a_rows) if a_rows else None)}**",
              f"- Flagged at all (High or Medium): **{pct(flagged / len(a_rows) if a_rows else None)}**",
              f"- Shown as Low: {sum(1 for _, g in a_rows if g == 'low')} · Unknown: {sum(1 for _, g in a_rows if g == 'unknown')}",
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
    lines += ["", "## C. Same active ingredient in two brands", ""]
    lines += table(c_rows, "Duplicate ingredient (expected High)")
    lines += ["", "## D. No record, and ingredients not matched", ""]
    lines += table(d_rows, "Negatives",
                   "Expected Low (\"no significant interaction recorded\", never \"safe\") when both ingredients "
                   "are matched to DDInter but no record exists; Unknown when an ingredient isn't matched.")
    lines += ["", "## Overall (B + C + D)", ""]
    lines += table(b_rows + c_rows + d_rows, "All catalogue-based sets together")
    out = os.path.join(ROOT, "docs", "INTERACTION_EVALUATION.md")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("\nWrote", out)


if __name__ == "__main__":
    main()
