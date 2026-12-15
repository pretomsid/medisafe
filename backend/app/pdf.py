"""Server-made PDF reports (reportlab): the prescription report and the medicine safety report.

Same content and wording as the on-screen reports. Built from data the patient confirmed plus recorded sources;
nothing is generated or inferred here. Sent only to the logged-in owner, with Cache-Control: no-store.

The built-in PDF fonts cover Latin text only, so the Taka sign is written "Tk" and any other character they can't
show is replaced with "?" (names stay readable; the on-screen report shows the original text).
"""
import io
from datetime import date

from flask import make_response
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

BRAND = colors.HexColor("#0d9488")
INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
LINE = colors.HexColor("#e2e8f0")
DANGER = colors.HexColor("#be123c")

SEVERITY = {"high": "High risk", "duplicate": "Duplicate ingredient", "class_duplicate": "Same drug class",
            "moderate": "Moderate", "low": "Low", "documented": "Mentioned in monograph", "unknown": "No data"}
RANK = {"high": 5, "duplicate": 4, "class_duplicate": 3, "moderate": 3, "low": 2, "documented": 1, "unknown": 0}
LEVEL = {"high": "Serious findings to discuss", "moderate": "Findings to discuss", "low": "Minor findings",
         "none": "Nothing recorded in the data checked"}

_ss = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_ss["Normal"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=11, textColor=MUTED)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=16, leading=20)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=12, spaceAfter=4,
                    textColor=INK)
RIGHT = ParagraphStyle("right", parent=SMALL, alignment=TA_RIGHT)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.5, leading=11)
CELL_HEAD = ParagraphStyle("cellh", parent=CELL, fontName="Helvetica-Bold", textColor=MUTED, fontSize=7.5)


def clean(v):
    """Text safe for the built-in Latin fonts and for reportlab's mini-markup."""
    s = str(v if v is not None else "").replace("৳", "Tk ").replace("–", "-").replace("—", "-")
    s = s.replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"')
    s = "".join(ch if ord(ch) < 256 else "?" for ch in s)
    return escape(s)


def P(text, style=BODY):
    return Paragraph(text, style)


def b(text):
    return f"<b>{clean(text)}</b>"


def taka(n):
    return "-" if n is None else f"Tk {n:,.2f}"


def mg(n):
    return f"{n:,.2f}".rstrip("0").rstrip(".") + " mg"


def fmt_date(iso):
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d %b %Y")
    except (TypeError, ValueError):
        return "No date"


def bullets(items, style=BODY):
    return ListFlowable([ListItem(P(t, style), leftIndent=10) for t in items], bulletType="bullet", start="-",
                        leftIndent=10, bulletFontSize=8)


def header(title, subtitle, name):
    t = Table([[P(f"<font color='#0d9488'>MediSafe</font><br/>{clean(title)}", H1),
                P(f"<b>{clean(name)}</b><br/>Confidential health information", RIGHT)],
               [P(clean(subtitle), SMALL), ""]], colWidths=[120 * mm, 54 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, -1), (-1, -1), 1.5, BRAND),
                           ("BOTTOMPADDING", (0, -1), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def table(head, rows, widths):
    data = [[P(clean(h), CELL_HEAD) for h in head]] + [[c if not isinstance(c, str) else P(c, CELL) for c in r] for r in rows]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#cbd5e1")),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "MediSafe - not medical advice. Ask your doctor or pharmacist before changing any medicine.")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build(story, title):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=title, author="MediSafe")
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def send(data, filename):
    resp = make_response(data)
    resp.headers["Content-Type"] = "application/pdf"
    resp.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp.headers["Cache-Control"] = "no-store"
    return resp


IMPORTANT = ["Do not start, stop or change any medicine, dose or brand without asking your doctor or pharmacist.",
             "\"No interaction found\" means none is recorded in the data checked, not that a combination is safe.",
             "In an emergency, contact a doctor or call 999."]


def _sched(p):
    if not p:
        return "Not specified"
    v = {k: p.get(k) or 0 for k in ("morning", "noon", "evening", "night")}      # same layout as the web report
    return " + ".join(f"{v[k]:g}" for k in ("morning", "noon", "evening", "night") if k != "evening" or v[k])


def prescription_report(r):
    """r: the dict from prescriptions._report_data()."""
    s = [header("Prescription report", f"Generated {fmt_date(r['generated'])} - for personal use", r["patient"]["name"]),
         Spacer(1, 6), P("Prescription overview", H2),
         table(["Title", "Date", "Doctor", "Medicines"],
               [[clean(r["title"]), fmt_date(r["rx_date"]), clean(r["doctor"] or "Not recorded"), str(len(r["items"]))]],
               [70, 34, 46, 24])]
    pt = r["patient"]
    if pt["allergies"] or pt["conditions"]:
        s.append(P(f"Allergies: {clean(', '.join(pt['allergies']) or 'none recorded')} - "
                   f"Conditions: {clean(', '.join(pt['conditions']) or 'none recorded')}", SMALL))

    s.append(P("Medicines and dosage (as confirmed from the prescription)", H2))
    rows = []
    for i in r["items"]:
        rows.append([f"{b(i['name'] + ' ' + i['strength'])}<br/><font color='#64748b'>{clean(i['generic'] or 'Ingredient unknown')}</font>",
                     clean(_sched(i["pattern"])) + (f"<br/>{clean(i['dose'])} per time" if i["dose"] else ""),
                     f"{i['duration_days']} days" if i["duration_days"] else "Duration not specified in prescription.",
                     clean(f"{i['meal']} meal") if i["meal"] else "-", clean(i["instructions"] or "-")])
    s.append(table(["Medicine", "Schedule (M+N+E+Nt)", "Duration", "Meal", "Instructions"], rows, [52, 34, 32, 20, 36]))

    s.append(P("About these medicines", H2))
    about = []
    for i in r["items"]:
        if i["generics"]:
            txt = "; ".join(clean(g["name"] + (f" ({g['drug_class']})" if g["drug_class"] else "")
                                  + (f", used for {g['indication'].lower()}" if g["indication"] else "")) for g in i["generics"])
            if i["generics"][0]["storage"]:
                txt += f" <font color='#64748b'>Storage: {clean(i['generics'][0]['storage'])}</font>"
        else:
            txt = "No monograph information in our data source."
        about.append(f"{b(i['name'])}: {txt}")
    s += [bullets(about), P("Source: MediSafe catalogue monographs, where available.", SMALL)]

    s.append(P("Potential interactions between these medicines", H2))
    found = sorted([x for x in r["interactions"] if x["category"] != "unknown"], key=lambda x: -RANK.get(x["category"], 0))
    if found:
        s.append(bullets([f"{b(x['a'] + ' + ' + x['b'] + ': ' + SEVERITY.get(x['category'], x['category']) + '.')} "
                          f"{clean((x['verified'] or [x.get('predicted') or ''])[0])}" for x in found]))
    else:
        s.append(P("No known interaction was identified in the available database. This does not guarantee that the "
                   "combination is completely safe."))
    if r["unchecked"]:
        s.append(P(f"Not checked (ingredient unknown): {clean(', '.join(r['unchecked']))}.", SMALL))
    s.append(P(f"Sources: MediSafe verified records, duplicate-ingredient and drug-class rules. Checked {fmt_date(r['generated'])}.", SMALL))

    s.append(P("Estimated medicine cost", H2))
    rows = [[clean(i["name"]),
             clean(f"{taka(i['cost']['unit_price'])} x {i['cost']['quantity']:g}") if i["cost"].get("estimate") is not None
             else clean(i["cost"].get("reason") or ""),
             taka(i["cost"].get("estimate"))] for i in r["items"]]
    rows.append([b(f"Estimated total ({r['cost_priced']} of {len(r['items'])} priced)"), "", b(taka(r["cost_total"]))])
    s += [table(["Medicine", "Calculation", "Estimate"], rows, [64, 80, 30]),
          P("Listed catalogue prices; not live pharmacy prices. DEMO items have made-up prices.", SMALL)]

    s += [P("Important", H2), bullets(["This report summarises what you confirmed from your prescription. It is not a "
                                       "prescription and not medical advice."] + [clean(x) for x in IMPORTANT], SMALL)]
    return build(s, f"MediSafe prescription report - {r['title']}")


def safety_report(rep, user):
    """rep: the dict from interactions.build_report()."""
    s = [header("Medicine safety report", f"Checked {fmt_date(rep['checked_at'])} - {len(rep['medicines'])} medicines - "
                f"{len(rep['pairs'])} pairs", user.name), Spacer(1, 6),
         P(f"Overall: {b(LEVEL.get(rep['level'], rep['level']))}", BODY)]

    s.append(P("Medicines checked", H2))
    s.append(bullets([f"{b(m['name'])} <font color='#64748b'>({clean(m['origin'])})</font>" for m in rep["medicines"]] or ["None"]))
    if rep["unmatched"]:
        s.append(P(f"Not checked (active ingredient unknown): {clean(', '.join(rep['unmatched']))}.", SMALL))

    s.append(P("Listed more than once", H2))
    s.append(bullets([f"{b(x['name'])}: {clean(' - '.join(x['origins']))}. Make sure it isn't taken twice." for x in rep["repeats"]])
             if rep["repeats"] else P("No medicine appears in more than one list."))

    s.append(P("Allergy and condition warnings", H2))
    s.append(bullets([f"{b(('Allergy' if w.get('kind') == 'allergy' else 'Condition') + ', ' + str(w.get('brand', '')) + ':')} "
                      f"{clean(w.get('text'))}" for w in rep["safety"]])
             if rep["safety"] else P("None found for the allergies and conditions in your profile."))

    s.append(P("Total daily dose", H2))
    if rep["dose_checks"]:
        s.append(bullets([f"{b(c['ingredient'] + ': ' + mg(c['total_mg']) + ' a day')} "
                          + ("<font color='#be123c'><b>above</b></font>" if c["over"] else "within")
                          + f" the published maximum of {mg(c['limit_mg'])} "
                          f"({clean(', '.join(p['name'] + ' ' + mg(p['mg_per_day']) for p in c['parts']))}). "
                          f"<font color='#64748b'>Source: {clean(c['source'])}.</font>" for c in rep["dose_checks"]]))
    else:
        s.append(P("No total could be compared with a published maximum daily dose."))
    if rep["dose_no_limit"]:
        s.append(P(f"No maximum-dose data for: {clean(', '.join(rep['dose_no_limit']))}. This does not mean any amount is safe.", SMALL))
    s.append(P("Totals use only explicit schedules (e.g. 1+0+1) and per-tablet strengths; others are left out.", SMALL))

    s.append(P("Food and drink", H2))
    s.append(bullets([f"{b(f['medicine'] + ' + ' + f['food'] + ' (' + f['severity'] + '):')} {clean(f['advice'])} "
                      f"<font color='#64748b'>Source: {clean(f['source'])}.</font>" for f in rep["food"]])
             if rep["food"] else P("No food or drink record for these medicines. This does not mean there is none: ask your pharmacist."))

    s.append(P("Medicines that add up together", H2))
    combos = rep.get("combinations") or []
    s.append(bullets([f"{b(c['title'] + ' (' + c['severity'] + '):')} "
                      f"{clean(' + '.join(c['medicines']))}. {clean(c['risk'])} {clean(c['next_step'])} "
                      f"<font color='#64748b'>Source: {clean(c['source'])}.</font>" for c in combos])
             if combos else P("No combined-effect rule matched these medicines. This covers only a few known groups "
                              "(kidney, breathing, serotonin, bleeding, potassium, heart rhythm/QT) and does not mean the combination is safe."))

    s.append(P("Duplicate ingredients, same drug class and interactions", H2))
    found = sorted([p for p in rep["pairs"] if p["category"] != "unknown"], key=lambda p: -RANK.get(p["category"], 0))
    none = [p for p in rep["pairs"] if p["category"] == "unknown"]
    if found:
        s.append(bullets([f"{b(p['a'] + ' + ' + p['b'] + ': ' + SEVERITY.get(p['category'], p['category']) + '.')} "
                          f"{clean((p.get('verified') or [p.get('predicted') or ''])[0])}"
                          + (" <font color='#b45309'>(model estimate, not verified)</font>" if p.get("basis") == "predicted" else "")
                          for p in found]))
    else:
        s.append(P("No interaction was found in the data checked. This does not mean the combination is safe."))
    if none and found:
        s.append(P(f"No record for: {clean(', '.join(p['a'] + ' + ' + p['b'] for p in none))}. This does not mean they are safe together.", SMALL))

    s.append(KeepTogether([P("Important", H2), bullets(
        ["Sources: duplicate-ingredient and drug-class rules, published maximum daily doses and food records (each with its "
         "source), your profile, MediSafe's verified records" + (", and the live DDInter and U.S. FDA label services."
                                                                 if rep.get("live_checked") else ".")]
        + ["This is not medical advice. Don't start, stop or change any medicine without asking your doctor or pharmacist."]
        + [clean(x) for x in IMPORTANT[1:]], SMALL)]))
    return build(s, "MediSafe medicine safety report")
