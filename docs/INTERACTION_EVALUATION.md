# Interaction checker: evaluation

Generated 2026-12-13 by `scripts/eval/ddi_eval.py` (seed 20261213), live lookups off.

**No model was trained or evaluated.** MediSafe has no trained interaction model; this measures the rule- and record-based pipeline a patient actually uses (name, then catalogue, then ingredients, then DDInter 2.0 match, then records and rules, then High / Medium / Low / Unknown). There are no labelled Bangladeshi outcome data, and a model trained on DDInter would only repeat DDInter, so no risk percentage is shown anywhere.

## A. Independent reference: ONC high-priority interactions

Source: Phansalkar S, Desai AA, Bell D, et al. High-priority drug-drug interactions for use in electronic health records. J Am Med Inform Assoc. 2012;19(5):735-743. doi:10.1136/amiajnl-2011-000612 (Table 2).

Every listed member pair is expected to be **High**. Pairs evaluated: **61** (member pairs whose medicines aren't in the catalogue or ingredient list: 303).

- Recall for **High**: **37.7%**
- Flagged at all (High or Medium): **49.2%**
- Shown as Low: 23 · Unknown: 8

| ONC row | High | Medium | Low | Unknown | not in catalogue |
|---|---|---|---|---|---|
| #3 Amphetamine and derivatives + MAO inhibitors | 0 | 0 | 0 | 0 | 60 |
| #4 Atazanavir + proton pump inhibitors | 0 | 0 | 0 | 0 | 5 |
| #6 Febuxostat + azathioprine / mercaptopurine | 2 | 0 | 0 | 0 | 0 |
| #8 SSRIs + MAO inhibitors | 0 | 0 | 0 | 0 | 55 |
| #11 Irinotecan + CYP3A4 inhibitors | 6 | 6 | 1 | 0 | 10 |
| #16 Narcotic analgesics + MAO inhibitors | 0 | 0 | 0 | 0 | 30 |
| #22 Ramelteon + CYP1A2 inhibitors | 0 | 1 | 3 | 0 | 0 |
| #23 Strong CYP3A4 inducers + protease inhibitors | 0 | 0 | 9 | 0 | 51 |
| #25 Simvastatin / lovastatin + CYP3A4 inhibitors | 11 | 0 | 1 | 0 | 30 |
| #27 CYP3A4 inhibitors + ergot alkaloids | 3 | 0 | 5 | 8 | 44 |
| #28 Tizanidine + CYP1A2 inhibitors | 1 | 0 | 4 | 0 | 2 |
| #30 Tranylcypromine + procarbazine | 0 | 0 | 0 | 0 | 1 |
| #31 Triptans + MAO inhibitors | 0 | 0 | 0 | 0 | 15 |

**With the live DDInter and U.S. FDA lookups on** (the default on the Check interaction page for short lists): recall for High **73.8%**, flagged at all **91.8%**, shown as Low 5 of 61.

Not evaluated (nothing invented to fill them): #20 TCAs + MAO inhibitors (the table lists no TCA members); #21 QT-prolonging agents + QT-prolonging agents (no members listed; it points to torsades.org).

## B. DDInter 2.0 sample entered as Bangladeshi brand names (not independent)

### Brand to ingredient to DDInter matching

Expected: Major = High, Moderate = Medium, Minor = Low, Unknown level = Medium. This checks matching and the rules, not clinical truth (the reference is the same data).

Pairs evaluated: **190**

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| high | 100.0% | 100.0% | 100.0% | 60 |
| medium | 100.0% | 100.0% | 100.0% | 90 |
| low | 100.0% | 100.0% | 100.0% | 40 |

Confusion matrix (rows: expected, columns: MediSafe):

| expected \ got | high | medium | low | unknown |
|---|---|---|---|---|
| high | 60 | 0 | 0 | 0 |
| medium | 0 | 90 | 0 | 0 |
| low | 0 | 0 | 40 | 0 |

## C. Same active ingredient in two brands

### Duplicate ingredient (expected High)



Pairs evaluated: **60**

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| high | 100.0% | 100.0% | 100.0% | 60 |

Confusion matrix (rows: expected, columns: MediSafe):

| expected \ got | high | medium | low | unknown |
|---|---|---|---|---|
| high | 60 | 0 | 0 | 0 |

## D. No record, and ingredients not matched

### Negatives

Expected Low ("no significant interaction recorded", never "safe") when both ingredients are matched to DDInter but no record exists; Unknown when an ingredient isn't matched.

Pairs evaluated: **100**

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| low | 100.0% | 100.0% | 100.0% | 60 |
| unknown | 100.0% | 100.0% | 100.0% | 40 |

Confusion matrix (rows: expected, columns: MediSafe):

| expected \ got | high | medium | low | unknown |
|---|---|---|---|---|
| low | 0 | 0 | 60 | 0 |
| unknown | 0 | 0 | 0 | 40 |

## Overall (B + C + D)

### All catalogue-based sets together



Pairs evaluated: **350**

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| high | 100.0% | 100.0% | 100.0% | 120 |
| medium | 100.0% | 100.0% | 100.0% | 90 |
| low | 100.0% | 100.0% | 100.0% | 100 |
| unknown | 100.0% | 100.0% | 100.0% | 40 |

Confusion matrix (rows: expected, columns: MediSafe):

| expected \ got | high | medium | low | unknown |
|---|---|---|---|---|
| high | 120 | 0 | 0 | 0 |
| medium | 0 | 90 | 0 | 0 |
| low | 0 | 0 | 100 | 0 |
| unknown | 0 | 0 | 0 | 40 |
