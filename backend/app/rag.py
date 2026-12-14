"""Retrieval for the assistant (RAG): finds the passages an answer may use, before Gemini writes it.

Two libraries are searched here (the patient's own records and medicine labels are gathered in assistant.py):
  MediSafe guide : app/data/medisafe_guide.md, one passage per "## " section, ranked with BM25. Answers questions
                   about using the website. Offline, no key.
  Health library : MedlinePlus health topics (U.S. National Library of Medicine), searched live through its free web
                   service (no key; NLM asks for at most 85 requests a minute, results are cached). English only, so
                   a Bangla question is first turned into English search words: a small dictionary of common health
                   words, then Gemini if the dictionary finds nothing and a key is set.
HEALTH_LIBRARY=off switches the live library off; it is also off in tests unless a test turns it on.
"""
import html
import math
import os
import re
import time
from collections import Counter
from xml.etree import ElementTree

import requests
from flask import current_app

GUIDE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "medisafe_guide.md")
MEDLINEPLUS = "https://wsearch.nlm.nih.gov/ws/query"
SYSTEM_SCORE = 5.0      # a guide passage this relevant means the question is about the website itself
MIN_SCORE = 3.0         # weaker guide matches are noise

STOP = set("""a an and are as at be but by can could do does did for from had has have how i if in into is it its me my
no not of on or our should so than that the their them then there these they this to too us was we what when where which
who why will with would you your about am any been being after before also get got just more most much only very please
tell know want need take taking use used using medicine medicines kotha ki kivabe keno kothay ami amar amake ar ba hobe
korbo kori kore koro jodi khele khawa khaw khabo jabe jay hole hoy hoye ashe ache keno dao den bolo bolen
er e te ta ti each used work works mean means oshudh osudh ওষুধ ঔষধ আমি আমার কী কি কিভাবে কীভাবে কেন কোথায় হলে করব করবো দেখব""".split())
BN_SUFFIXES = ("গুলোর", "গুলো", "দের", "ের", "কে", "তে", "টার", "টা", "টি", "র", "ে")

# Common Bangla / Banglish health words -> English search words for the (English-only) health library.
BN_TERMS = {
    "জ্বর": "fever", "jor": "fever", "jwor": "fever", "মাথাব্যথা": "headache", "মাথা ব্যথা": "headache",
    "matha betha": "headache", "ব্যথা": "pain", "betha": "pain", "কাশি": "cough", "kashi": "cough",
    "সর্দি": "common cold", "ঠান্ডা": "common cold", "thanda": "common cold", "ডায়াবেটিস": "diabetes",
    "সুগার": "diabetes", "sugar": "diabetes", "ডায়বেটিস": "diabetes", "প্রেসার": "high blood pressure",
    "উচ্চ রক্তচাপ": "high blood pressure", "রক্তচাপ": "blood pressure", "pressure": "blood pressure",
    "গ্যাস্ট্রিক": "gastritis", "gastric": "gastritis", "অম্বল": "heartburn", "বুক জ্বালা": "heartburn",
    "ডায়রিয়া": "diarrhea", "পাতলা পায়খানা": "diarrhea", "পেট খারাপ": "diarrhea", "কোষ্ঠকাঠিন্য": "constipation",
    "বমি": "vomiting", "bomi": "vomiting", "বমি বমি": "nausea", "এলার্জি": "allergy", "অ্যালার্জি": "allergy",
    "হাঁপানি": "asthma", "শ্বাসকষ্ট": "shortness of breath", "হার্ট": "heart disease", "হৃদরোগ": "heart disease",
    "বুকে ব্যথা": "chest pain", "কোলেস্টেরল": "cholesterol", "কিডনি": "kidney disease", "লিভার": "liver disease",
    "জন্ডিস": "jaundice", "গর্ভাবস্থা": "pregnancy", "গর্ভবতী": "pregnancy", "pregnant": "pregnancy",
    "বুকের দুধ": "breastfeeding", "ঘুম": "sleep", "অনিদ্রা": "insomnia", "দুশ্চিন্তা": "anxiety",
    "বিষণ্ণতা": "depression", "ডেঙ্গু": "dengue", "dengue": "dengue", "ম্যালেরিয়া": "malaria", "টাইফয়েড": "typhoid fever",
    "যক্ষ্মা": "tuberculosis", "চুলকানি": "itching", "চর্মরোগ": "skin conditions", "ব্রণ": "acne",
    "ওজন": "weight", "মোটা": "obesity", "রক্তশূন্যতা": "anemia", "রক্তস্বল্পতা": "anemia", "থাইরয়েড": "thyroid",
    "মাসিক": "menstruation", "প্রস্রাব": "urination", "প্রস্রাবে জ্বালা": "urinary tract infections",
    "চোখ": "eye diseases", "দাঁত": "tooth disorders", "কান": "ear infections", "ভিটামিন": "vitamins",
    "ক্যালসিয়াম": "calcium", "আয়রন": "iron", "শিশু": "children", "বাচ্চা": "children", "বয়স্ক": "older adults",
    "অ্যান্টিবায়োটিক": "antibiotics", "antibiotic": "antibiotics", "ব্যায়াম": "exercise", "খাবার": "nutrition",
    "ধূমপান": "smoking", "ghum": "sleep", "মদ": "alcohol", "স্ট্রোক": "stroke", "ক্যান্সার": "cancer", "করোনা": "covid-19",
}

_guide = {}       # parsed guide + BM25 statistics, built once per process
_cache = {}       # health-library query -> (time, passages)
CACHE_SECONDS = 6 * 3600


def tokens(text):
    """Lower-case words; Bangla words are kept whole (vowel signs included) and lose a common case ending (ওষুধের ->
    ওষুধ). English plurals lose their "s". A schedule such as 1+0+1 stays one word."""
    out = []
    for w in re.findall(r"\d(?:\+\d){2,3}|[a-z0-9ঀ-৿]+", (text or "").casefold()):
        if w in STOP:
            continue
        if w.isascii():
            if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is", "es")):
                w = w[:-1]
        else:
            for suf in BN_SUFFIXES:
                if w.endswith(suf) and len(w) - len(suf) >= 2:
                    w = w[:-len(suf)]
                    break
        if w not in STOP and len(w) >= 2:
            out.append(w)
    return out


def _load_guide():
    if _guide:
        return _guide
    with open(GUIDE_PATH, encoding="utf-8") as f:
        raw = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S)
    docs = []
    for block in re.split(r"^## ", raw, flags=re.M)[1:]:
        title, _, body = block.partition("\n")
        keywords = "".join(re.findall(r"^Keywords:(.*)$", body, flags=re.M))
        text = re.sub(r"^Keywords:.*$", "", body, flags=re.M).strip()
        text = re.sub(r"\s*\n\s*", " ", text)
        words = tokens(title) * 2 + tokens(text) + tokens(keywords) * 2   # titles and keywords weigh double
        docs.append({"title": title.strip(), "text": text, "tf": Counter(words), "len": len(words)})
    n = len(docs)
    df = Counter(w for d in docs for w in d["tf"])
    _guide.update(docs=docs, avg=sum(d["len"] for d in docs) / max(n, 1),
                  idf={w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()})
    return _guide


def _bm25(query_words, doc, idf, avg, k1=1.4, b=0.75):
    s = 0.0
    for w in query_words:
        tf = doc["tf"].get(w)
        if tf:
            s += idf[w] * tf * (k1 + 1) / (tf + k1 * (1 - b + b * doc["len"] / avg))
    return s


def _phrases(question):
    """Bangla/Banglish phrases from the dictionary found in the question (multi-word ones count as one word)."""
    q = question.casefold()
    return [k for k in BN_TERMS if (k in q if not k.isascii() else re.search(rf"\b{re.escape(k)}\b", q))]


def search_guide(question, k=2):
    """-> [(score, passage)] best first. Passage: kind, title, text, source."""
    g = _load_guide()
    words = set(tokens(question))
    words |= {t for p in _phrases(question) for t in tokens(p)}
    scored = sorted(((_bm25(words, d, g["idf"], g["avg"]), d) for d in g["docs"]), key=lambda x: -x[0])
    best = scored[0][0] if scored else 0
    return [(round(s, 2), {"kind": "MediSafe guide", "title": d["title"], "text": d["text"],
                           "source": "MediSafe user guide"}) for s, d in scored[:k] if s >= max(MIN_SCORE, best / 2)]


def guide_section(title):
    """One guide section as a passage, by its title (e.g. "Emergencies")."""
    for d in _load_guide()["docs"]:
        if d["title"] == title:
            return {"kind": "MediSafe guide", "title": d["title"], "text": d["text"], "source": "MediSafe user guide"}
    return None


# ---------- Health library (MedlinePlus) ----------

def _online():
    if os.environ.get("HEALTH_LIBRARY", "on").lower() in ("off", "0", "false"):
        return False
    return not (current_app and current_app.config.get("TESTING"))


def _fetch(term, retmax):
    r = requests.get(MEDLINEPLUS, params={"db": "healthTopics", "term": term, "retmax": retmax}, timeout=6,
                     headers={"User-Agent": "MediSafe-academic/1.0"})
    r.raise_for_status()
    return r.text


def _clean(fragment):
    text = re.sub(r"<li>", " • ", html.unescape(fragment or ""))
    text = re.sub(r"</p>|</li>", " ", text)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text)).strip()


def parse_medlineplus(xml_text, limit=2, chars=1200):
    """MedlinePlus search XML -> passages (title, summary, url)."""
    out = []
    for doc in ElementTree.fromstring(xml_text).iter("document"):
        fields = {}
        for c in doc.iter("content"):
            fields.setdefault(c.get("name"), c.text or "")
        summary = _clean(fields.get("FullSummary") or fields.get("snippet"))
        if not summary:
            continue
        if len(summary) > chars:
            summary = summary[:chars].rsplit(" ", 1)[0] + " …"
        out.append({"kind": "Health library", "title": _clean(fields.get("title")), "text": summary,
                    "source": "MedlinePlus, U.S. National Library of Medicine", "url": doc.get("url")})
        if len(out) >= limit:
            break
    return out


def english_terms(question, translate=None, exclude=()):
    """Search words for the English-only health library. Bangla words come from the dictionary; if a Bangla question
    has none, `translate(question)` (Gemini) may supply them. `exclude`: medicine names, which the health library
    doesn't cover (their labels are found elsewhere) and which would pull in unrelated topics."""
    skip = {t for e in exclude for t in tokens(e)}
    words = [w for w in tokens(question) if w.isascii() and w.isalpha() and w not in BN_TERMS and w not in skip]
    words += [w for p in _phrases(question) for w in BN_TERMS[p].split()]
    has_bangla = bool(re.search(r"[ঀ-৿]", question))
    if has_bangla and not _phrases(question) and translate:
        try:
            words += tokens(translate(question))
        except Exception as e:      # the dictionary words (if any) are still used
            current_app.logger.info("rag: query translation failed: %s", e)
    return " ".join(dict.fromkeys(words))[:120]


def search_health(question, translate=None, k=2, exclude=()):
    if not _online():
        return []
    term = english_terms(question, translate, exclude)
    if not term:
        return []
    hit = _cache.get(term)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1][:k]
    try:
        passages = parse_medlineplus(_fetch(term, 4), limit=k)
    except Exception as e:          # the library is extra: the answer still has the other passages
        current_app.logger.info("rag: MedlinePlus search failed: %s", e)
        return []
    _cache[term] = (time.time(), passages)
    return passages


def retrieve(question, translate=None, exclude=(), health=True):
    """-> (passages, is_system). The website guide is always searched; the health library only when the question is
    not clearly about the website (and health=True). `exclude`: medicine names in the question (see english_terms)."""
    guide = search_guide(question)
    is_system = bool(guide) and guide[0][0] >= SYSTEM_SCORE
    passages = [p for _, p in guide]
    if health and not is_system:
        passages += search_health(question, translate, exclude=exclude)
    return passages, is_system
