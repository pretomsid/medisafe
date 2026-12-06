"""API reference generated from the registered Flask routes, so it always matches the code.

  flask --app run export-api-docs     # writes ../docs/API.md and ../docs/openapi.json

For each endpoint: method, path, who may call it (public / logged-in patient / admin, read from the
login_required / admin_required decorators) and the first paragraph of the view's docstring.
"""
import json
import os
import re

import click
from flask import current_app
from flask.cli import with_appcontext

DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")
AUTH_LABEL = {"public": "Public", "login": "Logged in", "admin": "Admin"}
GROUPS = {"auth": "Accounts and sign-in", "data": "Profile, medicines, records, catalogue",
          "prescriptions": "Prescriptions", "interactions": "Interactions and safety report",
          "schedule": "Schedule, doses and reminders", "prices": "Prices", "assistant": "AI assistant",
          "admin": "Admin", "knowledge": "Medicine knowledge base and data review",
          "data_reports": "Reported issues and site text"}


# Endpoints whose view has no docstring are described here.
SUMMARIES = {
    "POST /api/auth/forgot": "Email a one-time password-reset link. Always answers the same way, so it can't reveal which emails are registered.",
    "POST /api/auth/register": "Create a patient account (name, email, password) and sign in.",
    "POST /api/auth/login": "Sign in with email and password; sets the session cookie. Repeated failures are locked for 15 minutes.",
    "POST /api/auth/logout": "Sign out (clears the session).",
    "POST /api/auth/change-password": "Change the password; needs the current password.",
    "POST /api/auth/reset": "Set a new password with a one-time reset token from the email link.",
    "GET /api/user": "The logged-in user's profile.",
    "PUT /api/user": "Update profile fields (name, phone, date of birth, allergies, conditions, emergency contact ...).",
    "GET /api/user/photo": "The user's profile photo (owner only).",
    "POST /api/user/photo": "Upload a profile photo (JPG/PNG/WebP, checked by content).",
    "DELETE /api/user/photo": "Remove the profile photo.",
    "GET /api/dashboard": "Dashboard summary: counts, today's doses, recent prescriptions and notifications.",
    "GET /api/meds": "The user's medicines (current and previous).",
    "POST /api/meds": "Add a medicine to My medicines; returns allergy/condition/duplicate warnings.",
    "PUT /api/meds/{mid}": "Edit a medicine, or mark it Previous.",
    "DELETE /api/meds/{mid}": "Delete a medicine from the list.",
    "PUT /api/meds/{mid}/schedule": "Set the medicine's reminder slots and times.",
    "PUT /api/meds/{mid}/reminders": "Turn reminders for one medicine on or off.",
    "GET /api/records": "The user's uploaded records (prescriptions, reports).",
    "POST /api/records": "Upload a prescription or record (JPG, PNG or PDF up to 10 MB, checked by content).",
    "GET /api/records/{rid}": "One uploaded record with its reading status.",
    "DELETE /api/records/{rid}": "Delete an uploaded record and its file.",
    "GET /api/records/{rid}/file": "Download the uploaded file (owner only; ?inline=1 to view).",
    "GET /api/records/{rid}/draft": "Editable draft of the medicines read from a record, for the review screen.",
    "GET /api/prescriptions": "Confirmed prescriptions, plus uploads still waiting for review.",
    "POST /api/prescriptions": "Save a reviewed prescription; optionally add its medicines to My medicines.",
    "GET /api/prescriptions/{pid}": "One prescription with every item, dates and cost estimate.",
    "PUT /api/prescriptions/{pid}": "Edit a saved prescription and its items.",
    "GET /api/prescriptions/compare": "Compare two prescriptions (?a=&b=): added, removed and changed medicines.",
    "POST /api/interactions/check": "Check a list of medicines pair by pair for duplicates and interactions.",
    "POST /api/interactions/report": "Safety report on current medicines plus chosen prescriptions: duplicates, drug class, "
                                     "interactions, allergies, conditions, total daily dose and food records.",
    "GET /api/schedule": "Today's (or ?date=) dose schedule with what was recorded.",
    "POST /api/doses": "Record a dose as taken, missed or snoozed (or clear it).",
    "GET /api/doses/history": "Dose history and adherence over recent days.",
    "POST /api/prices/estimate": ("Price a whole prescription: quantity from the schedule x duration (tablets/capsules) or "
                                  "bottles needed from an explicit ml dose (syrups), listed unit prices, the cheapest "
                                  "equivalent per line. Each line carries `quote` (listed_price, currency BDT, price_unit, "
                                  "source, source_url, fetched_at, last_updated, data_status), `data_status` (available / "
                                  "stale / unavailable / ambiguous) and `candidates` when several products fit a name. "
                                  "Response has `unpriced` and the `disclaimer`. Nothing is saved. See "
                                  "docs/MEDEX_INTEGRATION.md."),
    "GET /api/assistant/status": "Whether an AI key is configured for the assistant.",
    "POST /api/assistant": "Ask the assistant a medicine question; answers from recorded data plus a labelled AI explanation.",
    "GET /api/activity": "Recent activity in the user's account.",
    "GET /api/catalog": "Search the medicine catalogue (?q=, ?form=, ?limit=).",
    "GET /api/catalog/forms": "Dosage forms in the catalogue, most common first.",
    "GET /api/catalog/{pid}/live": "Live monograph for the product's first generic.",
    "GET /api/model-info": "Which AI models are connected (none until the team's new models are plugged in).",
    "GET /api/notifications": "The user's notifications.",
    "PUT /api/notifications/{nid}/read": "Mark one notification as read.",
    "DELETE /api/notifications/{nid}": "Delete one notification.",
    "POST /api/notifications/read-all": "Mark every notification as read.",
    "POST /api/data-reports": "Report that some medicine information looks wrong (at most 10 an hour).",
    "GET /api/admin/stats": "Platform statistics: users, prescriptions, catalogue size, top searches, reading results, 14-day series.",
    "GET /api/admin/users": "List accounts (name, email, role and counts only; no health data). ?q=, ?role=",
    "PUT /api/admin/users/{uid}": "Change an account's role or disable/enable it (not your own).",
    "GET /api/admin/products": "List catalogue products (?q=, ?maker=).",
    "POST /api/admin/products": "Add a product; its price goes into the price history.",
    "PUT /api/admin/products/{pid}": "Edit a product; a price change adds a price-history row.",
    "DELETE /api/admin/products/{pid}": "Delete a product (prescription items keep their text and lose the link).",
    "GET /api/admin/manufacturers": "Manufacturers with product and generic counts.",
    "PUT /api/admin/manufacturers": "Rename a manufacturer on every product.",
    "GET /api/admin/generics": "List generic monographs (?q=).",
    "PUT /api/admin/generics/{gid}": "Edit monograph sections of a generic.",
    "GET /api/admin/interactions": "List verified interaction records (?q=, ?severity=).",
    "POST /api/admin/interactions": "Add a verified interaction record (two ingredients, severity, text, source).",
    "PUT /api/admin/interactions/{iid}": "Edit an interaction record.",
    "DELETE /api/admin/interactions/{iid}": "Delete an interaction record.",
    "GET /api/admin/{kind}": "List maximum daily doses (kind=limits) or food and drink interactions (kind=food).",
    "POST /api/admin/{kind}": "Add a maximum daily dose or a food/drink record (always with a source).",
    "PUT /api/admin/{kind}/{rid}": "Edit a maximum daily dose or food/drink record.",
    "DELETE /api/admin/{kind}/{rid}": "Delete a maximum daily dose or food/drink record.",
    "GET /api/admin/reports": "Patients' reported issues (?status=open, resolved or rejected).",
    "PUT /api/admin/reports/{rid}": "Resolve or reject a reported issue with a note.",
    "GET /api/admin/audit": "Audit log of every admin change (?entity=).",
    "GET /api/admin/data-status": "Catalogue counts, connected models and the CSV import schemas.",
    "POST /api/admin/demo-data": "Load or remove the labelled DEMO catalogue.",
    "GET /api/generics/{gid}/brands": "Catalogue products that contain this ingredient.",
    "GET /api/admin/import-runs": "Import history: source, file, checksum, counts and errors of every dataset import (?kind=).",
    "GET /api/admin/review/ingredients": "Ingredient-to-DDInter mappings to review (?status=candidate, unmatched or reviewed), most-used first.",
    "PUT /api/admin/review/ingredients/{gid}": "Accept (with a DDInter drug name), reject or clear an ingredient mapping; audit-logged.",
    "GET /api/admin/review/duplicates": "Suspected duplicate products: same brand, strength, form and manufacturer.",
    "GET /api/admin/review/prices": "Products whose latest prices from different sources disagree.",
    "GET /api/admin/review/verification": "Products by DGDA registry status (?status=unverified, possible_match, verified_registry, not_matched or listed_oushodh).",
    "PUT /api/admin/products/{pid}/verification": "Set a product's registry status; 'verified_registry' needs the registry reference that was checked.",
    "GET /api/admin/sources": "Status of every data source: HF catalogue, DDInter 2.0 local records, Oushodh, DGDA registry.",
    "PUT /api/admin/content/{key}": "Save edited site text: the FAQ (key=faq) or the About page purpose text (key=about).",
}
PARAM = re.compile(r"<(?:([a-z]+)(?:\(([^)]*)\))?:)?([a-z_]+)>")


def _path(rule):
    return PARAM.sub(lambda m: "{" + m.group(3) + "}", rule)


def _summary(fn):
    doc = (fn.__doc__ or "").strip()
    if not doc:
        return ""
    first = re.split(r"\n\s*\n", doc)[0]
    return " ".join(first.split())


def routes(app=None):
    app = app or current_app
    out = []
    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith("/api/"):
            continue
        fn = app.view_functions[rule.endpoint]
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            out.append({"method": method, "path": rule.rule, "group": rule.endpoint.split(".")[0],
                        "auth": getattr(fn, "auth", "public"), "name": rule.endpoint,
                        "summary": SUMMARIES.get(f"{method} {_path(rule.rule)}") or _summary(fn)})
    order = list(GROUPS)
    return sorted(out, key=lambda r: (order.index(r["group"]) if r["group"] in order else 99, r["path"], r["method"]))


def markdown(rows):
    lines = ["# MediSafe API reference", "",
             "Generated from the Flask routes by `flask --app run export-api-docs`. Do not edit by hand.", "",
             "- Base URL: same origin as the website (`/api/...`). Requests and responses are JSON unless noted.",
             "- Sign-in uses an HttpOnly session cookie set by `POST /api/auth/login`.",
             "- **Logged in** endpoints return `401` without a session; **Admin** endpoints return `403` for patients.",
             "- Errors look like `{\"error\": \"message\"}`. Write, upload, sign-in and AI requests are rate limited per "
             "minute and return `429` with `Retry-After` when exceeded.",
             "- Patients only ever see their own data: every query is filtered by the logged-in user.",
             "- On Vercel, `GET /api/health` (api/index.py) also reports database and storage status.", "",
             f"{len(rows)} endpoints.", ""]
    group = None
    for r in rows:
        if r["group"] != group:
            group = r["group"]
            lines += ["", f"## {GROUPS.get(group, group)}", "", "| Method | Path | Access | What it does |", "|---|---|---|---|"]
        path = _path(r["path"])
        summary = r["summary"].replace("|", "\\|") or "—"
        lines.append(f"| `{r['method']}` | `{path}` | {AUTH_LABEL[r['auth']]} | {summary} |")
    return "\n".join(lines) + "\n"


def openapi(rows):
    paths = {}
    for r in rows:
        params = PARAM.findall(r["path"])
        path = _path(r["path"])
        op = {"summary": (r["summary"][:120] or r["name"]), "description": r["summary"], "operationId": r["name"] + "_" + r["method"].lower(),
              "tags": [GROUPS.get(r["group"], r["group"])],
              "responses": {"200": {"description": "OK"}, "400": {"description": "Invalid input"},
                            "429": {"description": "Too many requests"}}}
        if params:
            op["parameters"] = [{"name": name, "in": "path", "required": True,
                                 "schema": {"type": "integer"} if conv == "int" else
                                 {"type": "string", "enum": [x.strip() for x in args.split(",")]} if conv == "any" else
                                 {"type": "string"}} for conv, args, name in params]
        if r["auth"] != "public":
            op["security"] = [{"session": []}]
            op["responses"]["401"] = {"description": "Not logged in"}
        if r["auth"] == "admin":
            op["responses"]["403"] = {"description": "Admin access required"}
        paths.setdefault(path, {})[r["method"].lower()] = op
    return {"openapi": "3.0.3",
            "info": {"title": "MediSafe API", "version": "1.0",
                     "description": "Generated from the Flask routes. Request and response bodies are described in each "
                                    "endpoint's summary and in the code."},
            "servers": [{"url": "/"}],
            "components": {"securitySchemes": {"session": {"type": "apiKey", "in": "cookie", "name": "session"}}},
            "paths": paths}


@click.command("export-api-docs")
@with_appcontext
def export_api_docs_command():
    """Write docs/API.md and docs/openapi.json from the registered routes."""
    rows = routes()
    with open(os.path.join(DOCS, "API.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(markdown(rows))
    with open(os.path.join(DOCS, "openapi.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(openapi(rows), f, indent=2, ensure_ascii=False)
        f.write("\n")
    click.echo(f"Wrote {len(rows)} endpoints to docs/API.md and docs/openapi.json")
