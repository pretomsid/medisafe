"""DGDA (Directorate General of Drug Administration, Bangladesh) approved medicine prices.

Source: DGDA's public price search, linked from dgdagov.info ("Search Price"):
  {base}?Company_Information            all licensed companies (names)
  {base}Ajax_Company_Name_Search.php    company name -> company code (autocomplete, max 20 answers)
  {base}?Company_Wise_Search  POST post_id=<code>   that company's registered products + price page link
  {base}?Medicine_Price_Detail/<company>/<brand>/<generic>/<id>   pack sizes and approved unit price

Government data, no robots.txt or terms restricting access; the site itself offers CSV export of these tables.
Requests are throttled (DGDA_MIN_INTERVAL, default 2 s) and the crawl is resumable, so the public server is
never hammered. Only products whose brand + dosage form exist in our catalogue get a price page request.

  flask --app run crawl-dgda-prices     # DGDA -> data/raw/dgda/prices.jsonl (resumable)
  flask --app run import-dgda-prices    # prices.jsonl -> product.package / price / price_source (+ history)

Price rules (as DGDA writes them): for tablets/capsules/vials "Unit Price" is per unit; for liquids, creams etc.
the pack size is "50 ml in Bottle" / "25 gm in Tube Pack" and "Unit Price" is the price of that whole pack.
"""
import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime
from urllib.parse import quote

import click
import requests
from bs4 import BeautifulSoup
from flask.cli import with_appcontext

log = logging.getLogger(__name__)
DEFAULT_BASE = "http://180.211.137.202:9310/Allopathic/"
SOURCE_NAME = "DGDA approved price (Directorate General of Drug Administration)"
USER_AGENT = "MediSafe-academic/1.0 (DGDA public price list)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
DEFAULT_FILE = os.path.join(ROOT, "data", "raw", "dgda", "prices.jsonl")
TIMEOUT = 60
_last = {"t": 0.0}
_lock = threading.Lock()
_session = None


def base():
    return os.environ.get("DGDA_BASE_URL", DEFAULT_BASE).rstrip("/") + "/"


def _interval():
    try:
        return max(0.5, float(os.environ.get("DGDA_MIN_INTERVAL", "2")))
    except ValueError:
        return 2.0


def _http(method, url, data=None):
    """(status, text). Separate so tests replace it."""
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": USER_AGENT})
    r = _session.request(method, url, data=data, timeout=TIMEOUT)
    r.encoding = r.encoding or "utf-8"
    return r.status_code, r.text


def fetch(url, data=None, sleep=time.sleep, retries=3):
    for attempt in range(retries + 1):
        with _lock:
            wait = _interval() - (time.monotonic() - _last["t"])
            if wait > 0:
                sleep(wait)
            _last["t"] = time.monotonic()
        try:
            status, text = _http("POST" if data else "GET", url, data)
        except Exception as e:                        # timeout / connection reset: back off and retry
            if attempt == retries:
                raise
            log.warning("DGDA request failed (%s): %s", e, url)
            sleep(5 * 2 ** attempt)
            continue
        if status >= 500 and attempt < retries:
            sleep(5 * 2 ** attempt)
            continue
        if status >= 400:
            raise RuntimeError(f"DGDA HTTP {status}: {url}")
        return text
    raise RuntimeError(f"DGDA unreachable: {url}")


# ---------- parsing ----------
def _cells(tr):
    return [re.sub(r"\s+", " ", td.get_text(" ")).replace("\xa0", " ").strip() for td in tr.find_all(["td", "th"])]


def parse_companies(html):
    """?Company_Information table -> [company name]."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for tr in soup.find_all("tr"):
        c = _cells(tr)
        if len(c) >= 2 and c[0].isdigit() and c[1]:
            out.append(c[1])
    return out


def parse_company_products(html):
    """?Company_Wise_Search result -> [{company, brand, generic_strength, form, dar, path}]."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for tr in soup.find_all("tr"):
        c = _cells(tr)
        a = tr.find("a", href=re.compile(r"Medicine_Price_Detail"))
        if len(c) >= 6 and c[0].isdigit() and a:
            out.append({"company": c[1], "brand": c[2], "generic_strength": c[3], "form": c[4], "dar": c[5],
                        "path": a["href"].lstrip("./")})
    return out


_FIELDS = {"company name": "company", "brand name": "brand", "doses form": "form", "dosage form": "form",
           "generic name": "generic", "strength": "strength"}


def parse_price_detail(html):
    """?Medicine_Price_Detail page -> {company, brand, form, generic, strength, packs: [[label, price]]}."""
    soup = BeautifulSoup(html, "html.parser")
    text = re.sub(r"\s+", " ", soup.get_text(" ").replace("\xa0", " "))
    out = {v: "" for v in _FIELDS.values()}
    labels = "|".join(re.escape(k) for k in _FIELDS)
    for m in re.finditer(rf"({labels})\s*:\s*(.*?)(?=\s(?:{labels})\s*:|\sSL\s+Pack Size|$)", text, re.I):
        out[_FIELDS[m.group(1).lower()]] = m.group(2).strip()
    packs = []
    for tr in soup.find_all("tr"):
        c = _cells(tr)
        if len(c) >= 3 and c[0].isdigit():
            m = re.search(r"([\d,]+(?:\.\d+)?)", c[2])
            if m:
                packs.append([c[1], float(m.group(1).replace(",", ""))])
    out["packs"] = packs
    return out


_MEASURE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(ml|gm|g|mg)\b\s*(?:in\s+)?(.*)$", re.I)
_COUNT = re.compile(r"^\s*(\d+)\s*(?:[xX×]\s*(\d+))?\b")


_DOSE_FORM = re.compile(r"inhal|aerosol|spray|puff", re.I)
_SINGLE_FORM = re.compile(r"inject|infusion|vial|ampoule", re.I)
SUSPICIOUS = 3.0          # a new price more than 3x (or under 1/3) the current one is held back for review


def package_text(packs, form=""):
    """DGDA packs -> the catalogue's package format, read by pricing.normalized_price.
    [["50 ml in Bottle", 200.61]] -> "50 ml bottle: ৳ 200.61"
    [["10 x 10 in Blister Pack", 2.51]] -> "Unit Price: ৳ 2.51 (10 x 10: ৳ 251.00)"."""
    if not packs:
        return ""
    label, price = packs[0]
    if _DOSE_FORM.search(form or "") or re.search(r"puff|dose", label, re.I):
        n = re.match(r"^\s*(\d+)\s*(?:puffs?|doses?|metered|pack)?\b", label, re.I)
        return f"{n.group(1)} metered doses: ৳ {price:.2f}" if n and int(n.group(1)) > 1 else f"Unit Price: ৳ {price:.2f}"
    if _SINGLE_FORM.search(form or ""):
        return f"Unit Price: ৳ {price:.2f}"               # per vial / ampoule / infusion bag
    m = _MEASURE.match(label)
    if m:
        unit = "gm" if m.group(2).lower() == "g" else m.group(2).lower()
        parts = []
        for lb, pr in packs:
            mm = _MEASURE.match(lb)
            if mm:
                u = "gm" if mm.group(2).lower() == "g" else mm.group(2).lower()
                box = (mm.group(3).split() or ["pack"])[0].lower()
                parts.append(f"{float(mm.group(1)):g} {u} {box}: ৳ {pr:.2f}")
        return ", ".join(dict.fromkeys(parts)) if parts else f"{label}: ৳ {price:.2f}"
    text = f"Unit Price: ৳ {price:.2f}"
    c = _COUNT.match(label)
    if c:
        n = int(c.group(1)) * (int(c.group(2)) if c.group(2) else 1)
        size = f"{c.group(1)} x {c.group(2)}" if c.group(2) else f"{n}'s pack"
        if n > 1:
            text += f" ({size}: ৳ {n * price:.2f})"
    return text


# ---------- matching ----------
def _keys():
    from .medex.normalizer import form_key, name_key
    return name_key, form_key


_TO_MG = {"mcg": 0.001, "µg": 0.001, "ug": 0.001, "mg": 1.0, "g": 1000.0, "gm": 1000.0}
_PER_DOSE = re.compile(r"/(?:puff|spray|metered\w*|actuation|dose|inhalation|tablet|capsule|sachet|vial|ampoule)\w*$")


def strength_sig(s):
    """Unit-free comparison key: '65 mg + 500 mg' == '500 mg+65 mg'; '1 gm/100 gm' == '1%' == '10 mg/ml';
    '(100 mg+1 mg)/3 ml' == '1 mg + 100 mg/3 ml'; '100 mcg/Spray' == '100 mcg/puff'; '1 gm' == '1000 mg'."""
    s = re.sub(r"[\s()]|w/w|w/v|v/v", "", (s or "").lower())
    if not s:
        return ""
    if "%" in s:
        return "+".join(sorted(f"{float(x):.2g}%" for x in re.findall(r"(\d+(?:\.\d+)?)%", s)))
    s = _PER_DOSE.sub("", s)
    denom = None
    m = re.search(r"/(\d+(?:\.\d+)?)?(ml|gm|g|l)$", s)
    if m:
        denom = float(m.group(1) or 1) * (1000.0 if m.group(2) == "l" else 1.0)
        s = s[:m.start()]
    vals = []
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)(mcg|µg|ug|mg|gm|g|iu|ml)?", s):
        v = float(num)
        if unit == "iu":
            vals.append(f"{v:g}iu")
        elif denom:
            vals.append(f"{v * _TO_MG.get(unit or 'mg', 1.0) / denom / 10:.2g}%")    # mg per ml(g) -> %
        else:
            vals.append(f"{v * _TO_MG.get(unit or 'mg', 1.0):.4g}")
    return "+".join(sorted(vals))


# ---------- crawl ----------
def _done(path):
    seen, companies, codes = set(), set(), {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("kind") == "price":
                    seen.add(r["path"])
                elif r.get("kind") == "company_done":
                    companies.add(r["code"])
                elif r.get("kind") == "codes":
                    codes.update(r["codes"])
    return seen, companies, codes


def crawl(out_path=DEFAULT_FILE, echo=print, limit_companies=None):
    """Resumable crawl. Writes one JSON line per price page ("kind": "price") and per finished company."""
    from ..models import Product
    name_key, form_key = _keys()
    wanted = {(name_key(b), form_key(f)) for b, f in Product.active().with_entities(Product.brand, Product.form)}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if os.path.exists(out_path) and os.path.getsize(out_path):
        with open(out_path, "rb+") as fh:          # power cut mid-line: start the next record on a new line
            fh.seek(-1, os.SEEK_END)
            if fh.read(1) != b"\n":
                fh.write(b"\n")
    seen, finished, codes = _done(out_path)
    names = [] if codes else parse_companies(fetch(base() + "?Company_Information"))
    echo(f"{len(names)} companies listed" if names else f"{len(codes)} company codes from earlier run")
    for nm in names:
        try:
            ans = json.loads(fetch(base() + "Ajax_Company_Name_Search.php?term=" + quote(nm)) or "[]")
        except (ValueError, RuntimeError) as e:
            echo(f"  company code lookup failed for {nm}: {e}")
            continue
        for a in ans:
            if a.get("value"):
                codes.setdefault(a["value"], a.get("label", ""))
    if names:
        with open(out_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": "codes", "codes": codes}, ensure_ascii=False) + "\n")
        echo(f"{len(codes)} company codes")
    stats = {"pages": 0, "skipped_not_in_catalogue": 0, "already": 0, "errors": 0}
    t0 = time.time()
    with open(out_path, "a", encoding="utf-8") as fh:
        for ci, (code, label) in enumerate(sorted(codes.items()), 1):
            if limit_companies and ci > limit_companies:
                break
            if code in finished:
                continue
            try:
                rows = parse_company_products(fetch(base() + "?Company_Wise_Search", data={"post_id": code}))
            except Exception as e:
                echo(f"  {code} {label}: list failed: {e}")
                stats["errors"] += 1
                continue
            for r in rows:
                if r["path"] in seen:
                    stats["already"] += 1
                    continue
                if (name_key(r["brand"]), form_key(r["form"])) not in wanted:
                    stats["skipped_not_in_catalogue"] += 1
                    continue
                url = base() + quote(r["path"], safe="?/=&,+().'-")
                try:
                    d = parse_price_detail(fetch(url))
                except Exception as e:
                    echo(f"  price page failed: {url}: {e}")
                    stats["errors"] += 1
                    continue
                d.update(kind="price", path=r["path"], url=url, code=code, dar=r["dar"],
                         list_form=r["form"], list_brand=r["brand"],
                         fetched_at=datetime.now().isoformat(timespec="seconds"))
                fh.write(json.dumps(d, ensure_ascii=False) + "\n")
                seen.add(r["path"])
                stats["pages"] += 1
            fh.write(json.dumps({"kind": "company_done", "code": code, "label": label, "products": len(rows)}) + "\n")
            fh.flush()
            el = time.time() - t0
            echo(f"[{ci}/{len(codes)}] {code} {label[:40]}: {len(rows)} products | {stats} | {el / 3600:.2f} h")
    return stats


# ---------- import ----------
def load(path=DEFAULT_FILE):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("kind") == "price" and r.get("packs"):
                yield r


def import_prices(path=DEFAULT_FILE, dry_run=False, today=None):
    """Apply crawled DGDA prices to catalogue products matched on brand + dosage form + strength (+ maker when
    several products share those). Returns counts. A product's previous price stays in its price history."""
    from .. import pricing
    from ..models import Product, db
    from .medex.normalizer import maker_head
    name_key, form_key = _keys()
    today = today or date.today().isoformat()
    index, by_brand_form = {}, {}
    for p in Product.active().all():
        by_brand_form.setdefault((name_key(p.brand), form_key(p.form)), []).append(p)
        index.setdefault((name_key(p.brand), form_key(p.form), strength_sig(p.strength)), []).append(p)
    counts = {"pages": 0, "matched": 0, "updated": 0, "unchanged": 0, "no_match": 0, "no_price": 0, "suspicious": 0}
    held = []
    done = set()
    for r in load(path):
        counts["pages"] += 1
        pkg = package_text(r["packs"], r.get("form") or r.get("list_form") or "")
        if pricing.normalized_price(pkg)[0] is None:
            counts["no_price"] += 1
            continue
        prods = index.get((name_key(r.get("brand") or r.get("list_brand")), form_key(r.get("form") or r.get("list_form")),
                           strength_sig(r.get("strength"))), [])
        if len(prods) > 1:
            same = [p for p in prods if maker_head(p.maker) == maker_head(r.get("company"))]
            prods = same or prods
        if not prods:
            loose = by_brand_form.get((name_key(r.get("brand") or r.get("list_brand")),
                                       form_key(r.get("form") or r.get("list_form"))), [])
            if len(loose) == 1 and not (loose[0].strength or "").strip():
                prods = loose                     # catalogue gives no strength (multivitamins): only one candidate
        if not prods:
            counts["no_match"] += 1
            continue
        for p in prods:
            if p.id in done:
                continue
            done.add(p.id)
            counts["matched"] += 1
            if p.package == pkg and p.price_source == SOURCE_NAME:
                counts["unchanged"] += 1
                continue
            new, old = pricing.normalized_price(pkg), pricing.normalized_price(p.package)
            if new[0] and old[0] and new[1] == old[1] and not (1 / SUSPICIOUS <= new[0] / old[0] <= SUSPICIOUS):
                counts["suspicious"] += 1                  # DGDA sometimes lists a strip/box price as unit price
                held.append(f"{p.brand} {p.strength} {p.form}: {p.package} -> {pkg}")
                continue
            p.package = pkg[:255]
            p.price = pricing.first_price(pkg)
            p.price_source = SOURCE_NAME
            p.price_updated = today
            p.source_url = (r.get("url") or "")[:255]
            p.retrieved_at = r.get("fetched_at") or ""
            pricing.record_price(p, force=True)
            counts["updated"] += 1
    if dry_run:
        db.session.rollback()
    else:
        db.session.commit()
    for h in held[:20]:
        log.warning("DGDA price held back (more than %sx change): %s", SUSPICIOUS, h)
    counts["held_examples"] = held[:5]
    return counts


@click.command("crawl-dgda-prices")
@with_appcontext
@click.option("--out", default=DEFAULT_FILE, help="JSONL file to append to (resumable)")
@click.option("--companies", type=int, default=None, help="Stop after this many companies (trial run)")
def crawl_dgda_prices_command(out, companies):
    """Fetch DGDA approved prices for catalogue products (throttled, resumable)."""
    click.echo(f"done: {crawl(out, echo=click.echo, limit_companies=companies)}")


@click.command("import-dgda-prices")
@with_appcontext
@click.argument("path", required=False, default=DEFAULT_FILE)
@click.option("--dry-run", is_flag=True, help="Count matches, change nothing")
def import_dgda_prices_command(path, dry_run):
    """Apply crawled DGDA prices to the catalogue (price history kept)."""
    if not os.path.exists(path):
        raise click.ClickException(f"{path} not found. Run: flask --app run crawl-dgda-prices")
    click.echo(f"{'dry run' if dry_run else 'imported'}: {import_prices(path, dry_run=dry_run)}")
