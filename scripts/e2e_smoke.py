"""End-to-end smoke test against a running MediSafe server.

Usage:  python scripts/e2e_smoke.py [http://127.0.0.1:5000]
Creates two throwaway accounts, exercises the main flows, then deletes both accounts."""
import atexit
import os
import random
import subprocess
import sys
import time

import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
for _ in range(30):
    try:
        requests.get(BASE + "/", timeout=2)
        break
    except Exception:
        time.sleep(1)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def signup(session, name, email, password):
    """Register, finish the registration (flask confirm-registration on the database in TEST_DB_URL or
    DATABASE_URL; the emailed code itself is tested in ui_test.mjs), then log in. Returns the register response."""
    r = session.post(BASE + "/api/auth/register", json={"name": name, "username": email.split("@")[0][:24].lower(),
                                                          "email": email, "password": password, "confirm": password})
    if r.status_code == 202:
        env = {**os.environ, **({"DATABASE_URL": os.environ["TEST_DB_URL"]} if os.environ.get("TEST_DB_URL") else {})}
        py = os.environ.get("PYTHON") or os.path.join(REPO, "backend", ".venv", "Scripts", "python.exe")
        subprocess.run([py, "-m", "flask", "--app", "run", "confirm-registration", email], cwd=os.path.join(REPO, "backend"),
                       env=env, check=True, capture_output=True)
        session.post(BASE + "/api/auth/login", json={"login": email, "password": password})
    return r


ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print("PASS", name)
    else:
        fail += 1
        print("FAIL", name, extra)


s = requests.Session()
email = f"e2e{random.randint(1000, 999999)}@medisafe.test"
print(f"Test accounts: {email} and o{email} (deleted at the end, even if a check fails)")


@atexit.register
def cleanup():
    """Delete both throwaway accounts however the run ends (a failed check or a crash included)."""
    for e in (email, "o" + email):
        c = requests.Session()
        if c.post(BASE + "/api/auth/login", json={"email": e, "password": "Testpass123"}).status_code == 200:
            c.delete(BASE + "/api/user", json={"password": "Testpass123"})
for path in ["/", "/features/", "/login/", "/register/", "/app/", "/app/upload/", "/app/review/", "/admin/", "/app/report/"]:
    r = requests.get(BASE + path)
    check(f"page {path}", r.status_code == 200 and "<html" in r.text[:500].lower(), r.status_code)

r = signup(s, "E2E Patient", email, "Testpass123")
check("register (pending until the email code)", r.status_code == 202 and r.json().get("pending"), r.text)
check("verified and logged in", s.get(BASE + "/api/user").status_code == 200)
r = s.put(BASE + "/api/user", json={"allergies": ["Penicillin"], "conditions": ["Hypertension"], "dob": "1990-01-01"})
check("profile save", r.status_code == 200 and r.json()["allergies"] == ["Penicillin"], r.text)

cat = s.get(BASE + "/api/catalog", params={"q": "DEMO Paramol"}).json()
check("catalog search (demo catalogue)", any(p["brand"] == "DEMO Paramol" and p["is_demo"] for p in cat), [p["brand"] for p in cat][:5])
para = next(p for p in cat if p["brand"] == "DEMO Paramol")
info = s.get(BASE + "/api/medicine-info", params={"name": "Paracetamol"}).json()
check("medicine info from live OpenFDA label", info["label"] and info["label"]["found"], (info.get("label") or {}).get("source"))
alt = s.get(BASE + f"/api/alternatives/{para['id']}").json()
check("brand comparison", len(alt["alternatives"]) >= 2, len(alt.get("alternatives", [])))
mi = s.get(BASE + "/api/model-info").json()
check("no trained model connected", not any(m["connected"] for m in mi["models"].values()), mi["models"])

rec = s.post(BASE + "/api/records/typed", json={"title": "E2E Rx 1", "text": "DEMO Paramol 500 mg 1+0+1 5 days\nDEMO Omez 20 mg 1+0+0 before meal 14 days\nZzqx 5 mg"}).json()
draft = s.get(BASE + f"/api/records/{rec['id']}/draft").json()
names = [(i["name"], i["uncertain"], i["duration_days"]) for i in draft["items"]]
check("draft parsed", names[0][2] == 5 and names[2][1] is True and names[2][2] is None, names)
r = s.post(BASE + "/api/prescriptions", json={"record_id": rec["id"], "title": "E2E Rx 1", "rx_date": time.strftime("%Y-%m-%d"),
                                              "items": draft["items"], "add_to_medicines": True})
check("confirm prescription", r.status_code == 201, r.text[:300])
rx1 = r.json()["prescription"]["id"]
det = s.get(BASE + f"/api/prescriptions/{rx1}").json()
check("cost estimate", det["cost_total"] is not None and det["items"][2]["cost"]["estimate"] is None, det["cost_total"])

rec2 = s.post(BASE + "/api/records/typed", json={"title": "E2E Rx 2", "text": "DEMO Feverin 500 mg 1+1+1 3 days\nDEMO Amoxa 500 mg 1+1+1 7 days"}).json()
d2 = s.get(BASE + f"/api/records/{rec2['id']}/draft").json()
rx2 = s.post(BASE + "/api/prescriptions", json={"record_id": rec2["id"], "title": "E2E Rx 2", "rx_date": time.strftime("%Y-%m-%d"),
                                                "items": d2["items"]}).json()["prescription"]["id"]
rep = s.post(BASE + "/api/interactions/report", json={"prescription_ids": [rx1, rx2], "include_current": False}).json()
cats = {(p["a"], p["b"]): p["category"] for p in rep["pairs"]}
check("duplicate paracetamol across prescriptions", any(c == "duplicate" for c in cats.values()), cats)
check("penicillin allergy flagged", any(w["kind"] == "allergy" for w in rep["safety"]), rep["safety"])
cmp = s.get(BASE + f"/api/prescriptions/compare?a={rx1}&b={rx2}").json()
check("compare prescriptions", cmp["added"] or cmp["removed"] or cmp["changed"], list(cmp.keys()))
report = s.get(BASE + f"/api/prescriptions/{rx1}/report").json()
check("report", report["patient"]["name"] == "E2E Patient" and "interactions" in report)

sch = s.get(BASE + "/api/schedule").json()
check("schedule", sch["summary"]["total"] >= 3, sch["summary"])
dose = sch["doses"][0]
r = s.post(BASE + "/api/doses", json={"medication_id": dose["medication_id"], "slot": dose["slot"], "status": "taken"})
check("mark taken", r.status_code == 200)
dash = s.get(BASE + "/api/dashboard").json()
check("dashboard", dash["prescriptions"] == 2 and dash["today"]["summary"]["taken"] == 1, dash["today"]["summary"])

other = requests.Session()
signup(other, "Other", "o" + email, "Testpass123")
check("other user can't read prescription", other.get(BASE + f"/api/prescriptions/{rx1}").status_code == 404)
check("other user can't read file", other.get(BASE + f"/api/records/{rec['id']}/file").status_code == 404)
check("patient can't use admin API", s.get(BASE + "/api/admin/stats").status_code == 403)

r = s.delete(BASE + "/api/user", json={"password": "Testpass123"})
check("delete account", r.status_code == 200 and s.get(BASE + "/api/user").status_code == 401)
other.delete(BASE + "/api/user", json={"password": "Testpass123"})
print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
