"""Medicine name normalization: the layer between Bangladeshi labels, DDInter, Oushodh and the DGDA registry.

Pure functions (no database). Rules:
  - The original text is always kept next to the normalized form.
  - A combination ("Paracetamol + Caffeine") is split into separate ingredients; every one is checked.
  - Salts, esters and hydrates ("metformin hydrochloride") are separated from the active moiety ("metformin") and
    the salt is kept. Interactions are recorded per active moiety, so lookups use the moiety.
  - Spelling variants (sulphate/sulfate) and verified synonyms (paracetamol = acetaminophen) are applied only from
    explicit lists. Look-alike names are only ever *candidates* for admin review, never accepted automatically.

Match grades, strongest first: exact, normalized, synonym, candidate, unmatched.
"""
import difflib
import re
import unicodedata

# ---------- text ----------
_SPACE = re.compile(r"\s+")
_BRACKET = re.compile(r"\s*[\[(]([^\])]*)[\])]\s*")

# British/US spelling differences that never change the substance (applied word by word).
SPELLING = {
    "sulphate": "sulfate", "sulphamethoxazole": "sulfamethoxazole", "sulphasalazine": "sulfasalazine",
    "sulphadiazine": "sulfadiazine", "methylsulphate": "methylsulfate", "aluminium": "aluminum",
    "colecalciferol": "cholecalciferol", "cefradine": "cephradine", "cefalexin": "cephalexin",
    "amoxycillin": "amoxicillin", "phenobarbitone": "phenobarbital", "oestradiol": "estradiol",
}

# Verified synonyms: different official names for the same substance (INN / BAN / USAN). Only well-established,
# unambiguous pairs. Group names such as "vitamin b complex" or "vitamin b12" are deliberately not mapped.
VERIFIED_SYNONYMS = {
    "paracetamol": "acetaminophen",
    "aspirin": "acetylsalicylic acid",
    "salbutamol": "albuterol",
    "frusemide": "furosemide",
    "adrenaline": "epinephrine",
    "noradrenaline": "norepinephrine",
    "glyceryl trinitrate": "nitroglycerin",
    "lignocaine": "lidocaine",
    "glibenclamide": "glyburide",
    "rifampicin": "rifampin",
    "vitamin d3": "cholecalciferol",
    "vitamin d2": "ergocalciferol",
    "vitamin c": "ascorbic acid",
    "vitamin b1": "thiamine",
    "vitamin b2": "riboflavin",
    "vitamin b6": "pyridoxine",
    "vitamin k1": "phytonadione",
    "phytomenadione": "phytonadione",
    "levothyroxine sodium": "levothyroxine",
    "thyroxine": "levothyroxine",
    "sodium valproate": "valproic acid",
    "esomeprazole magnesium": "esomeprazole",
    # INN / USAN spelling or spacing variants of one substance
    "ethinyl estradiol": "ethinylestradiol",
    "phenoxymethyl penicillin": "phenoxymethylpenicillin",
    "benzyl penicillin": "benzylpenicillin",
    "glycerine": "glycerin",
    "glycerol": "glycerin",
    "betacarotene": "beta carotene",
    "valacyclovir": "valaciclovir",
    "torsemide": "torasemide",
    "polymixin b": "polymyxin b",
    "ibandronic acid": "ibandronate",
    "alendronic acid": "alendronate",
    "risedronic acid": "risedronate",
    "ferrous sulfate": "ferrous sulfate anhydrous",
}

# Salt, ester and hydrate words that may follow the active moiety. Removed only from the end of the name, and only
# when what remains is a known substance (see match_ingredient).
SALT_WORDS = {
    "hydrochloride", "hcl", "dihydrochloride", "hydrobromide", "sodium", "disodium", "potassium", "calcium",
    "magnesium", "zinc", "maleate", "sulfate", "sulphate", "methylsulfate", "methylsulphate", "citrate", "phosphate",
    "mesylate", "mesilate", "besylate", "besilate", "tartrate", "bitartrate", "fumarate", "hemifumarate", "acetate",
    "bromide", "succinate", "hyclate", "hydrate", "monohydrate", "dihydrate", "trihydrate", "sesquihydrate",
    "hemihydrate", "pentahydrate", "anhydrous", "axetil", "proxetil", "medoxomil", "tromethamine", "trometamol",
    "dipropionate", "propionate", "valerate", "furoate", "pivoxil", "cilexetil", "malate", "lactate", "gluconate",
    "nitrate", "oxalate", "pamoate", "embonate", "stearate", "palmitate", "estolate", "ethylsuccinate", "xinafoate",
    "dimesylate", "carbonate", "bicarbonate", "chloride", "iodide", "sulfide", "base", "bisulfate", "bisulphate",
    "acetonide", "dihydrochloride", "hydrogen", "decanoate", "enanthate", "cypionate",
}


def norm_name(s):
    """Lower case, Unicode-normalized, single spaces, spelling variants unified. 'Sulphamethoxazole ' -> 'sulfamethoxazole'."""
    t = unicodedata.normalize("NFKC", s or "").casefold().replace("&", " and ")
    t = re.sub(r"[‐-―]", "-", t)
    t = _SPACE.sub(" ", t).strip(" ,.;:")
    return " ".join(SPELLING.get(w, w) for w in t.split(" ")) if t else ""


def strip_notes(s):
    """'Colecalciferol [Vitamin D3]' -> ('Colecalciferol', ['Vitamin D3']). Bracketed notes are kept separately."""
    notes = [n.strip() for n in _BRACKET.findall(s or "") if n.strip()]
    return _SPACE.sub(" ", _BRACKET.sub(" ", s or "")).strip(), notes


def split_generic(generic):
    """'Paracetamol + Caffeine' -> ['Paracetamol', 'Caffeine']. Also handles '+' without spaces. Original text kept."""
    return [p.strip() for p in (generic or "").split("+") if p.strip()]


def salt_moiety(name):
    """'metformin hydrochloride' -> ('metformin', 'hydrochloride'). Only trailing salt words are separated;
    'calcium carbonate' -> ('calcium', 'carbonate'). Returns (moiety, salt or '')."""
    words = norm_name(name).split(" ")
    salt = []
    while len(words) > 1 and words[-1] in SALT_WORDS:
        salt.insert(0, words.pop())
    return " ".join(words), " ".join(salt)


# ---------- strength ----------
_UNIT = {"mg": "mg", "mcg": "mcg", "µg": "mcg", "ug": "mcg", "g": "g", "gm": "g", "ml": "ml", "iu": "IU", "%": "%",
         "unit": "unit", "units": "unit", "mmol": "mmol", "meq": "mEq", "billion": "billion", "million": "million",
         "lac": "lakh", "lakh": "lakh"}
_STR_VALUE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ug|gm|g|ml|iu|units?|mmol|meq|billion|million|lac|lakh|%)(?![a-z])", re.I)


def parse_strength(strength, n_ingredients=1):
    """Per-ingredient strengths, only when they line up with the ingredient list. Never guessed.

    '500 mg'                        -> parsed, [(500, 'mg')], per None
    '(10 mg+30 mg+1.25 mg)/5 ml'    -> parsed, three values, per '5 ml'
    '4 mg/5 ml'                     -> parsed, [(4, 'mg')], per '5 ml'
    '500 mg/vial'                   -> parsed, [(500, 'mg')], per 'vial'
    'vitamin B complex' strings that don't match the ingredient count -> 'unparsed' (values None)
    """
    s = (strength or "").strip()
    if not s:
        return {"status": "empty", "values": None, "per": None, "original": s}
    per = None
    body = s
    m = re.match(r"^\((.*)\)\s*/\s*(.+)$", s)
    if m:
        body, per = m.group(1), m.group(2).strip()
    elif "/" in s and "+" not in s:
        body, per = s.split("/", 1)
        per = per.strip()
    vals = [(float(v), _UNIT[u.lower()]) for v, u in _STR_VALUE.findall(body)]
    if not vals or len(vals) != n_ingredients:
        return {"status": "unparsed", "values": None, "per": per, "original": s}
    return {"status": "parsed", "values": vals, "per": per, "original": s}


# ---------- dosage form ----------
_FORMS = [
    ("inhaler", r"inhal|metered|rotacap|respule|nebuli"), ("eye/ear drops", r"ophthalmic|eye|otic|ear"),
    ("nasal", r"nasal"), ("infusion", r"infusion"), ("injection", r"inject|\bim\b|\biv\b|\bsc\b|vial|ampoule"),
    ("suppository", r"suppositor|rectal|vaginal (?:tablet|pessar)|pessar"), ("cream", r"cream"),
    ("ointment", r"ointment"), ("gel", r"\bgel\b|jelly"), ("lotion", r"lotion|shampoo|liniment|spray|topical"),
    ("powder for suspension", r"powder for (?:oral )?suspension"), ("suspension", r"suspension"),
    ("syrup", r"syrup|elixir|linctus"), ("drops", r"drops"), ("solution", r"solution|mouthwash|gargle|liquid"),
    ("capsule", r"capsule|softgel|soft gel"), ("tablet", r"tablet|caplet|lozenge"),
    ("powder", r"powder|sachet|granule"),
]
_RELEASE = re.compile(r"extended|sustained|modified|controlled|delayed|enteric|timed|prolonged|\bxr\b|\bsr\b|\bmr\b|\ber\b|\bcr\b", re.I)


def norm_form(form):
    """'Tablet (Extended Release)' -> {'family': 'tablet', 'modified_release': True, 'original': ...}."""
    f = (form or "").strip()
    low = f.casefold()
    fam = next((name for name, rx in _FORMS if re.search(rx, low)), "other" if f else "")
    return {"family": fam, "modified_release": bool(_RELEASE.search(low)), "original": f}


# ---------- matching ----------
EXACT, NORMALIZED, SYNONYM, CANDIDATE, UNMATCHED = "exact", "normalized", "synonym", "candidate", "unmatched"
GRADES = (EXACT, NORMALIZED, SYNONYM, CANDIDATE, UNMATCHED)
ACCEPTED = (EXACT, NORMALIZED, SYNONYM)          # usable for interaction lookups without review


def build_index(names):
    """Prepare target names (e.g. every DDInter drug name) for match_ingredient. Both sides get the same spelling
    unification, so 'Cefradine' (DDInter) and 'Cephradine' (label) meet."""
    exact, normed = {}, {}
    for nm in names:
        if not nm:
            continue
        exact.setdefault(re.sub(r"\s+", " ", nm.strip().casefold()), nm)
        normed.setdefault(norm_name(nm), nm)
    return {"exact": exact, "norm": normed, "pool": list(normed)}


def match_ingredient(name, index, synonyms=None, candidate_cutoff=0.88):
    """Find `name` among the targets in `index` (from build_index).

    Returns {"status", "target", "method", "salt", "original"}. Order:
      exact       the name as written (case-insensitive) is a target
      normalized  same after spelling unification / dropping bracketed notes / separating trailing salt words
      synonym     a verified synonym (VERIFIED_SYNONYMS or `synonyms`, e.g. admin-approved) leads to a target
      candidate   a look-alike target by string similarity: for review only, never used automatically
      unmatched   nothing
    """
    original = (name or "").strip()
    syn = {**{norm_name(k): norm_name(v) for k, v in VERIFIED_SYNONYMS.items()},
           **{norm_name(k): norm_name(v) for k, v in (synonyms or {}).items()}}
    res = lambda status, target=None, method="", salt="": {"status": status, "target": target, "method": method,
                                                            "salt": salt, "original": original}
    if not original:
        return res(UNMATCHED)
    exact, normed = index["exact"], index["norm"]
    low = re.sub(r"\s+", " ", original.casefold())
    if low in exact:
        return res(EXACT, exact[low], "as written")
    base, notes = strip_notes(original)
    n = norm_name(base)
    if n in normed:
        return res(NORMALIZED, normed[n], "spelling / notes")
    # drop trailing salt / hydrate words one at a time, most specific first:
    # "zinc sulfate monohydrate" -> "zinc sulfate" (a DDInter drug) before "zinc"
    words = n.split(" ")
    for cut in range(len(words) - 1, 0, -1):
        if words[cut] not in SALT_WORDS:
            break
        head = " ".join(words[:cut])
        if head in normed:
            return res(NORMALIZED, normed[head], "salt separated", " ".join(words[cut:]))
    moiety, salt = salt_moiety(base)
    for key in (n, moiety, *[norm_name(x) for x in notes]):
        alt = syn.get(key)
        if alt and alt in normed:
            return res(SYNONYM, normed[alt], f"synonym of {key}", salt if key == moiety else "")
    close = difflib.get_close_matches(moiety or n, index["pool"], n=1, cutoff=candidate_cutoff)
    if close:
        return res(CANDIDATE, normed[close[0]], "similar spelling (needs review)")
    return res(UNMATCHED)


def duplicate_key(brand, strength, form, maker):
    """Products with the same brand, strength, dosage form and manufacturer are suspected duplicates."""
    return tuple(norm_name(x) for x in (brand, strength, form, maker))
