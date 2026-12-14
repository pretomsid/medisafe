"""Assistant retrieval (app/rag.py, app/assistant.py): the MediSafe guide, the MedlinePlus health library and the
patient's records are found before Gemini writes an answer. MedlinePlus and Gemini are mocked."""
import pytest

from app import assistant, rag
from test_api import client, no_network, register, reset_login_limits  # noqa: F401  (pytest fixtures)

FEVER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<nlmSearchResult><list num="1">
  <document rank="0" url="https://medlineplus.gov/fever.html">
    <content name="title">&lt;span class="qt0"&gt;Fever&lt;/span&gt;</content>
    <content name="FullSummary">&lt;p&gt;A &lt;span class="qt0"&gt;fever&lt;/span&gt; is a body temperature that is
      higher than normal.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Heat illness&lt;/li&gt;&lt;/ul&gt;</content>
  </document>
</list></nlmSearchResult>"""


@pytest.fixture
def library(monkeypatch):
    """Health library switched on, answering from FEVER_XML; records the search terms."""
    terms = []
    rag._cache.clear()
    monkeypatch.setattr(rag, "_online", lambda: True)
    monkeypatch.setattr(rag, "_fetch", lambda term, retmax: terms.append(term) or FEVER_XML)
    return terms


@pytest.mark.parametrize("question,title", [
    ("How do I upload a prescription?", "Uploading a prescription"),
    ("What does 1+0+1 mean on my prescription?", "How to read a schedule like 1+0+1"),
    ("code ashe nai registration e", "Creating an account (registration)"),
    ("আমার পাসওয়ার্ড ভুলে গেছি", "Logging in and forgotten password"),
    ("কিভাবে ওষুধের দাম দেখব", "Medicine prices and cost of a prescription"),
    ("How to check interaction between two medicines", "Checking interactions between medicines"),
    ("Is my data private?", "Privacy and where data comes from"),
])
def test_guide_finds_the_right_section(question, title):
    assert title in [p["title"] for _, p in rag.search_guide(question)]


def test_guide_ignores_unrelated_questions():
    assert rag.search_guide("How do I reduce my cholesterol?") == []


def test_bangla_health_words_become_english_search_words():
    assert rag.english_terms("জ্বর হলে কী করব?") == "fever"
    assert rag.english_terms("ডায়াবেটিস রোগীর খাবার") == "diabetes nutrition"
    assert rag.english_terms("Napa khele ki ghum ashe?", exclude=["Napa"]) == "sleep"
    assert rag.english_terms("প্রেসার কমানোর উপায়") == "high blood pressure"


def test_bangla_question_without_dictionary_words_is_translated():
    assert rag.english_terms("মাইগ্রেনের চিকিৎসা", translate=lambda q: "migraine treatment") == "migraine treatment"


def test_medlineplus_xml_becomes_clean_passages():
    p = rag.parse_medlineplus(FEVER_XML)
    assert p == [{"kind": "Health library", "title": "Fever", "url": "https://medlineplus.gov/fever.html",
                  "source": "MedlinePlus, U.S. National Library of Medicine",
                  "text": "A fever is a body temperature that is higher than normal. • Heat illness"}]


def test_website_questions_skip_the_health_library(client, library):
    with client.application.app_context():
        passages, is_system = rag.retrieve("How do I check interaction between two medicines?")
    assert is_system and library == [] and passages[0]["kind"] == "MediSafe guide"


def test_health_library_off_in_tests_and_on_failure(client, monkeypatch):
    with client.application.app_context():
        assert rag.search_health("What is a fever?") == []                  # TESTING: no network
        monkeypatch.setattr(rag, "_online", lambda: True)
        monkeypatch.setattr(rag, "_fetch", lambda *a: (_ for _ in ()).throw(TimeoutError()))
        rag._cache.clear()
        assert rag.search_health("What is a fever?") == []                  # a failed search never breaks the answer


def test_assistant_answers_health_question_from_the_library(client, library, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    sent = {}
    monkeypatch.setattr(assistant, "_ask_llm", lambda s, p: sent.update(system=s, prompt=p) or ("A fever is ...", "t"))
    register(client)
    r = client.post("/api/assistant", json={"question": "জ্বর হলে কী করব?", "lang": "bn"}).get_json()
    assert library == ["fever"]
    lib = [x for x in r["records"] if x["kind"] == "Health library"]
    assert lib and lib[0]["url"] == "https://medlineplus.gov/fever.html"
    assert "body temperature" in sent["prompt"] and "Never diagnose" in sent["system"]
    assert r["explanation"] == "A fever is ..."


def test_brand_name_finds_the_medicine_not_a_health_topic(client, library, monkeypatch):
    """'Alpha' is a brand of Paracetamol in the test catalogue: the question is answered from the medicine, not from
    loosely related health topics."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    register(client)
    with client.application.app_context():
        named, words = assistant._named_medicines("Alpha khele ki ghum ashe?")
    assert named == ["Paracetamol"] and words == ["Alpha"]
    r = client.post("/api/assistant", json={"question": "Alpha khele ki ghum ashe?"}).get_json()
    assert library == []                                   # a medicine question skips the health library
    assert not [x for x in r["records"] if x["kind"] == "Health library"]


def test_without_key_the_passages_are_still_returned(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    register(client)
    r = client.post("/api/assistant", json={"question": "How do I upload a prescription?"}).get_json()
    assert r["explanation"] is None
    assert r["records"][0]["kind"] == "MediSafe guide" and "10 MB" in r["records"][0]["text"]


def test_general_health_question_leaves_out_personal_records(client, library, monkeypatch):
    """A general question gets no medicine list, prescription or profile; a question about "my" medicines does."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "freq": "1+0+1"})
    kinds = lambda q: {r["kind"] for r in client.post("/api/assistant", json={"question": q}).get_json()["records"]}
    assert "Your medicine" not in kinds("জ্বর হলে কী করব?")
    assert "Your medicine" not in kinds("How do I upload a prescription?")
    assert "Your medicine" in kinds("What does 1+0+1 mean on my prescription?")
    assert "Your medicine" in kinds("Can I take Alpha with food?")


def test_bangla_answers_are_asked_for_in_bangla_script(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    sent = {}
    monkeypatch.setattr(assistant, "_ask_llm", lambda s, p: sent.update(prompt=p, system=s) or ("উত্তর", "t"))
    register(client)
    client.post("/api/assistant", json={"question": "code ashe nai, ki korbo?", "lang": "bn"})
    assert "Bangla script" in sent["prompt"] and "Banglish" in sent["prompt"]
    assert "never the health library" in sent["system"]
    assert 'even when a label says "stop use"' in sent["system"]        # stopping is never the assistant's advice


def test_profile_is_only_sent_when_the_question_is_about_it(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    register(client)
    client.put("/api/user", json={"allergies": ["Penicillin"], "conditions": ["Hypertension"]})
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "freq": "1+0+1"})
    kinds = lambda q: {r["kind"] for r in client.post("/api/assistant", json={"question": q}).get_json()["records"]}
    assert "Your profile" not in kinds("Alpha khele ki ghum ashe?")
    assert "Your profile" not in kinds("What is each of my medicines used for?")
    assert "Your profile" in kinds("Can I take Alpha with my penicillin allergy?")
    assert "Your profile" in kinds("এলার্জি থাকলে Alpha খাওয়া যাবে?")


@pytest.mark.parametrize("question,expected", [
    ("I took 20 Napa tablets", True), ("amar 10 ta napa kheyechi", True), ("২০ টা নাপা খেয়েছি", True),
    ("beshi kheye felechi", True), ("I took an overdose", True), ("swallowed a whole strip", True),
    ("I have taken Napa for 10 days", False), ("১০ দিন ধরে খেয়েছি", False), ("I took 500mg Napa", False),
    ("I have 30 tablets left", False), ("What does 1+0+1 mean?", False),
])
def test_overdose_questions_are_recognised(question, expected):
    assert assistant.is_overdose(question) is expected


def test_overdose_gets_the_emergency_section_first(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    sent = {}
    monkeypatch.setattr(assistant, "_ask_llm", lambda s, p: sent.update(prompt=p) or ("Call 999", "t"))
    register(client)
    r = client.post("/api/assistant", json={"question": "I took 20 Napa tablets"}).get_json()
    guide = [x for x in r["records"] if x["kind"] == "MediSafe guide"]
    assert [x["title"] for x in guide] == ["Emergencies"]
    assert "call 999" in sent["prompt"] and "no side effects" in sent["prompt"]


def test_website_question_gets_no_doctor_line_and_offtopic_no_records(client, library, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    sent = {}
    monkeypatch.setattr(assistant, "_ask_llm", lambda s, p: sent.update(prompt=p) or ("ok", "t"))
    register(client)
    client.post("/api/meds", json={"name": "Alpha", "ingredient": "Paracetamol", "freq": "1+0+1"})
    r = client.post("/api/assistant", json={"question": "What does 1+0+1 mean on my prescription?"}).get_json()
    assert library == [] and "no doctor or pharmacist line" in sent["prompt"]
    r = client.post("/api/assistant", json={"question": "Who won the football world cup?"}).get_json()
    assert not {"Your medicine", "Drug label", "Monograph"} & {x["kind"] for x in r["records"]}
