"""Prescription text -> candidate medicines.

The text comes from OCRia-nano-1 on the server (ocria.py) or is typed by the patient. No paid API or key is
needed. This module finds medicines in the text by:
  1. a registered medicine-name recogniser (set_recogniser; none yet: the old model was removed),
  2. matching words against the medicine catalogue (whatever has been imported, or the demo catalogue),
  3. otherwise, recognising lines that look like prescription lines ("Tab. X 500 mg 1+0+1 7 days").
     These are always marked uncertain so the patient checks them against the paper.
Handwriting is unreliable, so every result is shown for review."""
import difflib
import re

# Words that are also brand names in the catalog or are common prescription words: never match these alone
STOP = {"tablet", "tablets", "capsule", "capsules", "syrup", "daily", "after", "before", "with", "take", "name",
        "date", "once", "twice", "dose", "days", "week", "weeks", "meal", "meals", "night", "morning", "patient",
        "doctor", "advice", "water", "fever", "pain", "cold", "drops", "cream", "ointment", "injection", "tabs",
        "this", "that", "from", "have", "years", "year", "male", "female", "weight", "phone", "address", "hospital",
        "clinic", "chamber", "signature", "regd", "mbbs", "nutrition", "diet", "follow", "review", "visit", "test"}
# \b starts a number only at its first digit, so a long run of digits is scanned once, not once per digit.
STRENGTH_RE = re.compile(r"\b(\d+(?:\.\d+)?)[ \t]*(mg|mcg|µg|g|ml|iu)\b", re.I)
_GLUED = re.compile(r"(?<=[A-Za-z])(?=\d)")


class _Strength:
    """STRENGTH.search(line): also finds a strength glued to the name ("Napa500mg") by searching a copy of the line
    with a space between a letter and a digit."""
    @staticmethod
    def search(line):
        return STRENGTH_RE.search(_GLUED.sub(" ", line or ""))


STRENGTH = _Strength()
# The a+b+c schedule ends at the next Latin letter or digit, not at a word boundary: Bangla "টি" glued after it
# ("1+0+1টি") is a Unicode word character, so \b would never match there.
# A part may be a half or quarter tablet: "½+0+½", "1/2+0+1/2" (Bangla "১/২" arrives as "1/2"), "0.5+0+0.5".
# A fraction is taken whole, never as its last digit ("1/2+0+1/2" is not "2+0+1"), so "/" may not touch the schedule.
_PART = r"(?:[13][ \t]?/[ \t]?[24]|[½¼¾]|\d(?:\.\d{1,2})?)"
FREQ = re.compile(rf"(?<![0-9A-Za-z/.]){_PART}\s*[+\-]\s*{_PART}\s*[+\-]\s*{_PART}(?:\s*[+\-]\s*{_PART})?(?![0-9A-Za-z/])|"
                  r"\b(?:bd|bid|tds|tid|qid|od|sos|stat|hs)\b|\b(?:once|twice|thrice)\s+(?:a\s+)?daily\b", re.I)
_FRACTION = re.compile(r"([13])[ \t]?/[ \t]?([24])|[½¼¾]")
_FRACTION_VALUE = {"½": "0.5", "¼": "0.25", "¾": "0.75", "1/2": "0.5", "1/4": "0.25", "3/4": "0.75"}


def _plain_fractions(freq):
    """"½+0+1/2" -> "0.5+0+0.5": one way of writing a half, which the schedule parser (rx_parse) reads."""
    return _FRACTION.sub(lambda m: _FRACTION_VALUE.get(m.group(0) if not m.group(1) else f"{m.group(1)}/{m.group(2)}",
                                                       m.group(0)), freq)


def _implausible(freq):
    """More than 4 units at one time ("0+0+5") is almost always a misread digit (Bangla ১ read as 5)."""
    return any(float(n) > 4 for n in re.findall(r"\d+(?:\.\d+)?", freq or ""))
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
BN_DURATION = re.compile(r"(?<!\d)(\d{1,3})[ \t]{0,3}(দিন|সপ্তাহ|মাস)")   # bounded: a long digit run stays fast
BN_UNIT = {"দিন": "days", "সপ্তাহ": "weeks", "মাস": "months"}
# OCR keeps a page's columns apart with wide gaps ("History      2. Tab. Myosit 750 mg"): each column is read alone
COLUMN_GAP = re.compile(r"[ \t]{3,}")
ADVICE = re.compile(r"(?i)\b(?:adv|advice|advices|follow[\s\-]*up)\b|উপদেশ|পরামর্শ")
# words a dosing-only line may hold ("1 tab 1 - 20 days"): such a line belongs to the medicine above it
DOSING_WORDS = {"tab", "tabs", "cap", "caps", "day", "month", "months", "daily", "time", "times", "hour", "hours",
                "drop", "drops", "tsp", "spoon"}
# OCR often reads the digit 0 as the letter O ("O+0+1"). Only inside the strict a+b+c notation, with at least one
# real digit, is O read back as 0; such a line is marked uncertain so the patient checks it against the paper.
# Spaces are bounded ({0,3}) so a long run of characters can never make the search slow.
OCR_FREQ = re.compile(r"(?<![A-Za-z0-9])([0-9Oo])[ \t]{0,3}([+\-])[ \t]{0,3}([0-9Oo])[ \t]{0,3}\2[ \t]{0,3}([0-9Oo])"
                      r"(?:[ \t]{0,3}\2[ \t]{0,3}([0-9Oo]))?(?![A-Za-z0-9])")


def _freq(line, ocr=True):
    """(frequency as written, or corrected from OCR's O/0 mix-up; True when it was corrected).
    ocr=False (typed text): only what was written."""
    m = FREQ.search(line)
    if m:
        return _plain_fractions(m.group(0)), False
    m = OCR_FREQ.search(line) if ocr else None
    if m and any(c and c.isdigit() for c in m.groups()):
        parts = [c for c in (m.group(1), m.group(3), m.group(4), m.group(5)) if c]
        return m.group(2).join(c.replace("O", "0").replace("o", "0") for c in parts), True
    return None, False


DOSE = re.compile(r"\b(\d+(?:\.\d+)?|half|one|two)\s*(tab(?:let)?s?|cap(?:sule)?s?|ml|tsp|drops?)\b", re.I)
DURATION = re.compile(r"\b(?:for\s+)?(\d+)\s*(days?|weeks?|months?)\b", re.I)
WORD = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")


def _duration(line):
    """Duration as written ("7 days"), or a Bangla one in English ("২ মাস" -> "2 months"); None if none."""
    m = DURATION.search(line)
    if m:
        return m.group(0)
    m = BN_DURATION.search(line.translate(BN_DIGITS))
    return f"{m.group(1)} {BN_UNIT[m.group(2)]}" if m else None
PREFIX = re.compile(r"^\s*(?:\d+\s*[\.\)]\s*)?(?:tab(?:let)?s?|cap(?:sule)?s?|syp|syrup|inj(?:ection)?|drops?)?\.?\s*", re.I)


# Header and footer lines of a prescription pad: the doctor's name and degrees, the clinic, registration numbers.
# Words on them are never medicines, even when one is also a brand ("Joshna" ~ Joshina, "Eye Care" ~ Care).
HEADER = re.compile(r"\b(?:dr|mbbs|bmdc|bds|fcps|frcs|mrcp|mph|mcps|ccd|bcs|fcgp|regd?|registration|reg\.? no|"
                    r"foundation|hospital|clinic|chamber|diagnostic|centre|center|medical college|signature|consultant|"
                    r"professor|lecturer|phone|mobile|cell|tel|email|address|visiting|course|age|sex|patient)\b", re.I)
# Signs that a line is about a medicine: a form word, an eye/ear drop mark, or dosing details.
DROP = re.compile(r"(?:^|\s)(?:e/?d|ear/?d|e/?o|eye\s*drops?|drops?|oint|gel|cream)\b", re.I)


def _is_header(line):
    return bool(HEADER.search(line))


PERCENT = re.compile(r"(?<![0-9.])[0-9]+(?:[.][0-9]+)?[ ]?%")     # eye drops and creams: "0.2%", "5 %"


def _has_dosing(line, ocr=True):
    return bool(MED_PREFIX.match(line) or DROP.search(line) or STRENGTH.search(line) or PERCENT.search(line)
                or _freq(line, ocr)[0] or DOSE.search(line) or _duration(line))


_recogniser = None


def set_recogniser(fn):
    """Integration hook for a future medicine-name recognition model: fn(text) -> list of medicine dicts."""
    global _recogniser
    _recogniser = fn


MED_PREFIX = re.compile(r"^\s*(?:\d+\s*[\.\)]\s*)?(?:tab(?:let)?s?|cap(?:sule)?s?|syp|syr(?:up)?|susp|inj(?:ection)?|"
                        r"drops?|oint(?:ment)?|cream|gel|inh(?:aler)?|sachet)\b\.?", re.I)


def _line_candidate(line, ocr=True):
    """A line that looks like a prescription line becomes an (uncertain) medicine, without any catalogue."""
    strength, dur, dose = STRENGTH.search(line), _duration(line), DOSE.search(line)
    freq, _ = _freq(line, ocr)
    # a "Tab./Cap./Syp." prefix alone isn't enough ("Tablets are kept dry"): it needs dosing details too
    if not ((MED_PREFIX.match(line) and (strength or freq or dur or dose)) or (strength and (freq or dur))):
        return None
    clean = PREFIX.sub("", line.strip(), count=1)
    m = re.match(r"[A-Za-z][A-Za-z\-\. ]*?(?=\s+\d|\s*[,;(]|\s*$)", clean)
    name = (m.group(0) if m else "").strip(" .-")[:120]
    if len(name) < 3 or name.lower() in STOP:
        return None
    return {"name": name, "strength": f"{strength.group(1)} {strength.group(2).lower()}" if strength else None,
            "dose": dose.group(0) if dose else None, "frequency": freq,
            "duration": dur, "raw": line.strip()[:200], "uncertain": True}


def _is_dosing_only(seg, brands):
    """A piece of text that only gives dosing ("1+0+1টি ---- খাওয়ার পরে", "1 tab 1 - 20 days", "২ মাস") and no
    medicine of its own, so it belongs to the medicine written above it."""
    if MED_PREFIX.match(seg) or not (_freq(seg)[0] or _duration(seg) or DOSE.search(seg) or STRENGTH.search(seg)):
        return False
    words = [w.lower() for w in WORD.findall(seg)]
    return not any(w in brands or (w not in STOP and w not in DOSING_WORDS) for w in words)


def _segments(text, brands, ocr=True):
    """OCR text -> logical lines. Bangla digits become ASCII. For OCR text, columns separated by wide gaps are read
    apart (the left column's "M/H: Regular" never joins the medicine beside it), and a dosing-only piece is joined to
    the medicine above it: printed prescriptions put the schedule on the line under the name."""
    out, last = [], None
    for line in (text or "").splitlines():
        line = line.translate(BN_DIGITS)
        for seg in ([p for p in COLUMN_GAP.split(line) if p.strip()] if ocr else [line]):
            if ocr and last is not None and _is_dosing_only(seg, brands):
                out[last] += " " + seg.strip()
                continue
            out.append(seg)
            if ADVICE.search(seg):
                last = None                         # advice and follow-up: nothing after it is a medicine's dosing
            elif MED_PREFIX.match(seg) or (ocr and _has_dosing(seg) and not _is_header(seg)):
                last = len(out) - 1
    return out


def find_medicines(text, brands, limit=30, ocr=True):
    """text: OCR output. brands: {lowercase brand: canonical brand} (may be empty). Returns medicine dicts.
    ocr=False for text the user typed: OCR corrections (O read back as 0) are not applied."""
    if _recogniser:
        return _recogniser(text)[:limit]
    found, seen = [], set()
    by_first = {}
    for low in brands:
        by_first.setdefault(low[:1], []).append(low)
    for line in _segments(text, brands, ocr):
        cut = False
        if ocr and _is_header(line):
            cut = True
            # doctor, clinic, registration: never medicines. A reader sometimes runs several lines of the paper into
            # one, so only the part from the header word on is dropped ("Lacrigel E/D ... Dr. Joshna" keeps Lacrigel)
            line = line[:HEADER.search(line).start()]
            if len(line.strip()) < 3 or not _has_dosing(line, ocr):   # "Deep Eye Care" (Foundation) is no medicine
                continue
        # a line with no form word and no dosing ("Deep Eye Care Foundation") only gives a medicine when it is
        # little more than a brand name written exactly; a near-miss there is more likely a name or a place
        # (a dosing line under the name is already joined to it by _segments)
        plain = ocr and not _has_dosing(line, ocr)
        if plain and len(WORD.findall(line)) > 3:
            continue
        words = [w.lower() for w in WORD.findall(line)]
        hits, src = [], []          # src: the word as read, to find where each medicine sits in the line
        i = 0
        while i < len(words):
            w = words[i]
            # longest brand first (3, then 2 words, e.g. "Napa Extra"), and words already used by a match are not
            # matched again: "DEMO Paramol" is one medicine, not also "Paramol"
            multi = next((n for n in (3, 2) if i + n <= len(words) and " ".join(words[i:i + n]) in brands), 0)
            if multi:
                hits.append((" ".join(words[i:i + multi]), False))
                src.append(w)
                i += multi
                continue
            if len(w) >= 4 and w not in STOP and w in brands:
                after = re.search(rf"(?i)\b{re.escape(w)}\s+([a-z0-9]{{1,2}})\b", line)   # "Patadin DS", "Napa ER"
                two = f"{w} {after.group(1).lower()}" if after else ""
                hits.append((two if two in brands else w, False))
                src.append(w)
            elif len(w) >= 5 and w not in STOP and w[:1] in by_first:       # OCR typo: Seclo -> Sec1o
                cand = [b for b in by_first[w[:1]] if abs(len(b) - len(w)) <= 2 and " " not in b]
                # on a line that is clearly a medicine line (Tab., E/D, a dose...), handwriting earns a little more
                # slack for longer names ("Pafadin" -> Patadin); a correction is always marked uncertain
                m = difflib.get_close_matches(w, cand, n=1, cutoff=0.8 if len(w) >= 6 else 0.88)
                if m and not plain:
                    after = re.search(rf"(?i){re.escape(w)}\s+([a-z0-9]{{1,6}})", line)   # short words like "DS"
                    two = f"{m[0]} {after.group(1).lower()}" if after else ""  # "Patadin" + "DS" -> "Patadin DS"
                    hits.append((two if two in brands else m[0], True))
                    src.append(w)
                    if two in brands and i + 1 < len(words) and words[i + 1] == after.group(1).lower():
                        i += 1
            i += 1
        if cut and len(hits) > 1:
            # several lines of the paper run together: each medicine needs its own dosing text, up to the next one
            # ("Lacrigel E/D 4 times ... Deep Eye Care" keeps Lacrigel, not the "Care" of the clinic's name)
            low_line = line.lower()
            at = [low_line.find(w) for w in src] + [len(line)]
            hits = [h for k, h in enumerate(hits) if _has_dosing(line[at[k]:max(at[k + 1], at[k])], ocr)]
        for low, fuzzy in hits:
            if low in seen:
                continue
            seen.add(low)
            strength = STRENGTH.search(line)
            freq, corrected = _freq(line, ocr)
            dose = DOSE.search(line)
            found.append({"name": brands[low],
                          "strength": f"{strength.group(1)} {strength.group(2).lower()}" if strength else None,
                          "dose": dose.group(0) if dose else None,
                          "frequency": freq,
                          "duration": _duration(line),
                          "raw": line.strip()[:200],
                          "uncertain": bool(fuzzy or corrected or _implausible(freq))})
            if len(found) >= limit:
                return found
        if not hits and (cand := _line_candidate(line, ocr)) and cand["name"].lower() not in seen:
            seen.add(cand["name"].lower())
            found.append(cand)
            if len(found) >= limit:
                return found
    return found


RX_LINE = re.compile(r"^\s*(?:\d+\s*[\.\):]\s*\S|(?:tab|cap|syp|syr|susp|inj|drops?)\b)", re.I)


def medicine_line_count(text):
    """How many lines look like medicine lines ("1) ...", "Tab. ...") whatever the reader made of the words.
    Used to tell whether a reading found every medicine on the prescription."""
    return sum(1 for line in _segments(text, {}) if RX_LINE.match(line) and re.search(r"[A-Za-z]{3}", line))


def reading_is_complete(text, meds):
    """True when every medicine line gave a medicine and every medicine has a schedule as written. False for a
    partial reading (typical of handwriting): some lines missed or schedules garbled ("1+0H1", "O+OM")."""
    return bool(meds) and len(meds) >= medicine_line_count(text) and all(m.get("frequency") for m in meds)


def parse_manual(text, brands, limit=30):
    """Typed list, one medicine per line ("Napa 500 mg 1+1+1"). Unlike find_medicines, names that are not in the
    catalog are kept too (the user typed them on purpose), so nothing they enter is silently dropped."""
    meds, seen = [], set()
    for raw in (text or "").splitlines():
        line = raw.strip()
        if len(line) < 2:
            continue
        hits = find_medicines(line, brands, ocr=False)[:1]   # one medicine per typed line
        if not hits:
            clean = PREFIX.sub("", line, count=1)
            m = re.match(r"[A-Za-z][A-Za-z\-\. ]*?(?=\s+\d|\s*[,;(]|\s*$)", clean)
            name = (m.group(0) if m else clean.split()[0] if clean.split() else "").strip(" .-")[:120]
            if len(name) < 2:
                continue
            strength, freq, dose, dur = STRENGTH.search(line), FREQ.search(line), DOSE.search(line), DURATION.search(line)
            hits = [{"name": name, "strength": f"{strength.group(1)} {strength.group(2).lower()}" if strength else None,
                     "dose": dose.group(0) if dose else None, "frequency": _plain_fractions(freq.group(0)) if freq else None,
                     "duration": dur.group(0) if dur else None, "raw": line[:200], "uncertain": False}]
        for h in hits:
            if h["name"].lower() not in seen:
                seen.add(h["name"].lower())
                meds.append(h)
        if len(meds) >= limit:
            break
    return meds[:limit]


_LOOKALIKE = str.maketrans({"0": "o", "1": "l", "5": "s", "8": "b"})   # digits OCR and handwriting confuse with letters


def _fuzzy_brand(name, brands, by_first, has_strength=None, strength=None):
    """Closest catalogue brand for a misread name (same first letter, similar length), preferring one sold in the
    written strength. None if nothing is close enough. Short names need a closer match."""
    low = name.lower()
    pool = [b for b in by_first.get(low[:1], []) if abs(len(b) - len(low)) <= 2]
    cutoff = 0.84 if len(low) <= 4 else 0.8      # one letter off in a 5-letter name is 0.8
    close = difflib.get_close_matches(low, pool, n=3, cutoff=cutoff)
    if not close:
        return None
    if has_strength and strength:
        for c in close:
            if has_strength(brands[c], strength):
                return c
    return close[0]


def ground(meds, brands, has_strength=None):
    """Medicines read by a vision model -> the same medicines with names checked against the catalogue.
    - "Tab. Napa 500" -> name "Napa", strength "500 mg" when the strength wasn't given separately.
    - A name in the catalogue is written as the catalogue writes it.
    - A misread name close to one brand ("Maxpru" -> "Maxpro") is NOT replaced: the name stays as read, the brand is
      offered as `suggestion` ("Did you mean Maxpro?") and the line is marked uncertain. A wrong automatic
      correction could turn one medicine into another, so only the patient accepts a suggestion.
    - A name that isn't in the catalogue at all is kept as read and marked uncertain.
    has_strength(brand, strength) -> bool lets the written strength pick between close brands."""
    by_first = {}
    for low in brands:
        by_first.setdefault(low[:1], []).append(low)
    out = []
    for m in meds:
        m = dict(m)
        name = PREFIX.sub("", (m.get("name") or "").strip(), count=1).strip(" .-")
        st = STRENGTH.search(name)
        if st:
            m["strength"] = m.get("strength") or f"{st.group(1)} {st.group(2).lower()}"
            name = name[:STRENGTH_RE.search(_GLUED.sub(" ", name)).start()].strip(" .-") or name
        name = re.sub(r"\s+\d[\d.]*\s*$", "", name).strip() or name        # "Napa 500" (unit missing)
        low = name.lower()
        fixed = low.translate(_LOOKALIKE) if re.search(r"[a-z][0-9]|[0-9][a-z]", low) else low   # "sec1o" -> "seclo"
        words = low.split()
        prefix = next((" ".join(words[:n]) for n in range(len(words) - 1, 0, -1) if " ".join(words[:n]) in brands), None)
        if low in brands:
            m["name"] = brands[low]
        elif fixed != low and fixed in brands:
            m["name"], m["suggestion"], m["uncertain"] = name, brands[fixed], True
        elif len(low) >= 4 and (fz := _fuzzy_brand(fixed, brands, by_first, has_strength, m.get("strength"))):
            m["name"], m["suggestion"], m["uncertain"] = name, brands[fz], True
        elif prefix and len(prefix) >= 4:          # "Napa Plus" is not a brand, "Napa" is
            m["name"], m["suggestion"], m["uncertain"] = name, brands[prefix], True
        else:
            m["name"], m["uncertain"] = name, True
        out.append(m)
    return out
