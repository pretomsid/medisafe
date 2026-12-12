// Full browser test of MediSafe, driven like a user (click / type) in headless Chrome.
//
// Run against a TEST server on a COPY of the database (it registers accounts, uploads files, changes prices):
//   cp backend/instance/medisafe.db /tmp/test.db
//   DATABASE_URL=sqlite:////tmp/test.db PORT=5002 python backend/run.py          (keep it running; log goes to server.log)
//   cd scripts && npm install && BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node ui_test.mjs server.log
// Env: BASE, TEST_DB_URL (for the create-admin CLI step), CHROME_PATH, PYTHON, OUT_DIR. Arg 1: the server's log file
// (used to read the password-reset link). Live OpenFDA/DDInter steps need internet.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";

const CHROME = process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe";

const BASE = process.env.BASE || "http://127.0.0.1:5000";
const DIR = path.dirname(fileURLToPath(import.meta.url));
const OUT = process.env.OUT_DIR || path.join(DIR, "..", "test-output", "ui");
const LOG = process.argv[2];            // server log file (for the password-reset link)
const REPO = path.resolve(DIR, "..");
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const problems = [];
let step = "start";
const pass = (n) => { results.push(["PASS", n]); console.log("PASS", n); };
const fail = (n, e) => { results.push(["FAIL", n, String(e).slice(0, 300)]); console.log("FAIL", n, String(e).slice(0, 300)); };
async function t(name, fn) { step = name; try { await fn(); pass(name); } catch (e) { fail(name, e?.message || e); await snap("FAIL-" + name.replace(/\W+/g, "_")); } }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const expect = (c, msg) => { if (!c) throw new Error(msg); };

const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, args: ["--no-sandbox"] });
const ctx = await browser.createBrowserContext();
let page = await ctx.newPage();
function watch(p) {
  p.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && problems.push(`[${step}] console: ${m.text()}`));
  p.on("pageerror", (e) => problems.push(`[${step}] pageerror: ${e.message}`));
  p.on("response", (r) => {
    const u = r.url();
    if (r.status() >= 500) problems.push(`[${step}] ${r.status()} ${u}`);
    if (r.status() === 404 && !u.includes("/api/")) problems.push(`[${step}] 404 ${u}`);
  });
}
watch(page);
await page.setViewport({ width: 1366, height: 900 });

async function snap(name) { try { await page.screenshot({ path: path.join(OUT, name + ".png"), fullPage: true }); } catch {} }
async function go(url) { await page.goto(BASE + url, { waitUntil: "networkidle0" }); await sleep(400); }
async function text() { return page.evaluate(() => document.body.innerText); }
async function waitText(s, timeout = 15000) {
  await page.waitForFunction((x) => document.body.innerText.toLowerCase().includes(x.toLowerCase()), { timeout }, s);
}
async function field(label, nth = 0) {
  const h = await page.evaluateHandle((l, n) => {
    const labs = [...document.querySelectorAll("label")].filter((x) => x.textContent.trim().toLowerCase().startsWith(l.toLowerCase()));
    const lab = labs[n];
    return lab ? document.getElementById(lab.htmlFor) || lab.querySelector("input,select,textarea") : null;
  }, label, nth);
  const el = h.asElement();
  if (!el) throw new Error(`field "${label}" not found`);
  return el;
}
async function fill(label, value, nth = 0) {
  const el = await field(label, nth);
  await el.click({ clickCount: 3 });
  await el.evaluate((e) => { if (e.tagName !== "SELECT") e.select?.(); });
  await page.keyboard.press("Backspace");
  if (value) await el.type(String(value));
}
async function select(label, value) { const el = await field(label); await el.select(value); }
async function click(txt, { tag = "button,a", exact = false, nth = 0 } = {}) {
  const ok = await page.evaluate((s, tg, ex, n) => {
    const els = [...document.querySelectorAll(tg)].filter((e) => {
      const tx = e.innerText.trim();
      return (ex ? tx === s : tx.includes(s)) && e.offsetParent !== null && !e.disabled;
    });
    const el = els[n];
    if (el) { el.click(); return true; }
    return false;
  }, txt, tag, exact, nth);
  if (!ok) throw new Error(`clickable "${txt}" not found`);
  await sleep(500);
}
async function api(method, url, body) {
  return page.evaluate(async (m, u, b) => {
    const r = await fetch(u, { method: m, credentials: "include", headers: b ? { "Content-Type": "application/json" } : {}, body: b ? JSON.stringify(b) : undefined });
    return { status: r.status, data: await r.json().catch(() => null) };
  }, method, url, body);
}

const stamp = Date.now();
const EMAIL = `uitest${stamp}@medisafe.test`;
const PW = "Uitest" + String(stamp).slice(-6) + "a";
const PW2 = PW + "Z9";

// ---------------- Public site ----------------
for (const [url, must] of [["/", "Your prescription,"], ["/features/", "Tools that make"], ["/how-it-works/", "Four steps"], ["/about/", "Data sources"], ["/does-not-exist/", "Page not found"]]) {
  await t(`public page ${url}`, async () => { await go(url); expect((await text()).includes(must), `missing "${must}"`); });
}
await t("landing nav + FAQ accordion", async () => {
  await go("/");
  await click("Where do the prices come from?", { tag: "summary" });
  await waitText("never shown as live pharmacy prices");
  await click("Features", { tag: "header a" });
  await page.waitForFunction(() => location.pathname.startsWith("/features"));
});
await t("protected page redirects to login", async () => {
  await go("/app/medicines/");
  await page.waitForFunction(() => location.pathname.startsWith("/login"), { timeout: 10000 });
  expect(page.url().includes("next="), "no next param");
});

// ---------------- Register ----------------
await t("register validation messages", async () => {
  await go("/register/");
  await click("Create account", { tag: "button[type=submit]" });
  await waitText("Enter your full name");
  await fill("Full name", "UI Tester");
  await fill("Username", "a");
  await fill("Email", "bad-email");
  await fill("Password", "short");
  await fill("Confirm password", "different");
  await click("Create account", { tag: "button[type=submit]" });
  const tx = await text();
  expect(tx.includes("valid email") && tx.includes("8+ characters") && tx.includes("do not match") && tx.includes("3 to 30 characters"), "validation not shown");
});
const USERNAME = `ui${Date.now() % 1e8}`;
const emailCodes = () => [...fs.readFileSync(LOG, "utf8").matchAll(new RegExp(`verification code for ${EMAIL.replace(/[.+]/g, "\\$&")} \\(email not configured\\): (\\d{6})`, "g"))].map((m) => m[1]);
await t("register sends an email code; the account exists only after the code", async () => {
  await fill("Username", USERNAME);
  await fill("Email", EMAIL);
  await fill("Password", PW);
  await fill("Confirm password", PW);
  await click("Create account", { tag: "button[type=submit]" });
  await waitText("Check your email", 15000);
  expect((await text()).includes("Resend code in"), "no resend cooldown shown");
  expect((await api("GET", "/api/user")).status === 401, "logged in before verifying");
  await sleep(500);
  const codes = emailCodes();
  expect(codes.length, "no verification code in server log");
  const wrong = codes.at(-1) === "000000" ? "111111" : "000000";
  await (await page.$('input[aria-label="Digit 1"]')).type(wrong);
  await click("Verify and create account", { tag: "button[type=submit]" });
  await waitText("Wrong code", 10000);
  await (await page.$('input[aria-label="Digit 1"]')).type(codes.at(-1));
  await click("Verify and create account", { tag: "button[type=submit]" });
  await page.waitForFunction(() => location.pathname.startsWith("/app/profile"), { timeout: 15000 });
  await waitText("Welcome to MediSafe");
});
await t("duplicate email and username rejected", async () => {
  let r = await api("POST", "/api/auth/register", { name: "X", username: "someone_new", email: EMAIL, password: PW });
  expect(r.status === 409, "expected 409 for email, got " + r.status);
  r = await api("POST", "/api/auth/register", { name: "X", username: USERNAME, email: "fresh" + EMAIL, password: PW });
  expect(r.status === 409, "expected 409 for username, got " + r.status);
});

// ---------------- Profile ----------------
await t("profile save with allergies, conditions and validation", async () => {
  await fill("Phone", "12345");
  await click("Save changes", { nth: 0 });
  await waitText("valid Bangladeshi");
  await fill("Phone", "01712345678");
  await fill("Date of birth", "");
  const dob = await field("Date of birth");
  await dob.type("01011990");
  await select("Blood group", "B+");
  const allergy = await page.$('input[aria-label="Known allergies"]');
  await allergy.type("Penicillin"); await page.keyboard.press("Enter");
  const cond = await page.$('input[aria-label="Chronic (long-term) conditions"]');
  await cond.type("Hypertension"); await page.keyboard.press("Enter");
  await click("Save changes", { nth: 0 });
  await waitText("Profile saved");
  const u = await api("GET", "/api/user");
  expect(u.data.allergies.includes("Penicillin") && u.data.chronicConditions.includes("Hypertension") && u.data.blood === "B+", JSON.stringify(u.data));
});
await snap("profile");

// ---------------- Upload: real image through the browser reader ----------------
const imgPath = path.join(OUT, "rx.png");
await t("make a prescription photo", async () => {
  const p2 = await ctx.newPage();
  await p2.setViewport({ width: 1000, height: 700 });
  await p2.setContent(`<body style="font:34px Arial;padding:40px;background:#fff">
    <div style="font-weight:bold">Dr. Rahim Uddin, MBBS</div><div>Date: 20/11/2026</div><br>
    <div>Napa 500 mg 1+0+1 7 days</div><div>Seclo 20 mg 1+0+0 14 days</div><div>Fexo 120 mg 0+0+1 10 days</div></body>`);
  await p2.screenshot({ path: imgPath });
  await p2.close();
  expect(fs.existsSync(imgPath), "no image");
});
let recordId = null;
await t("upload rejects a bad file type", async () => {
  await go("/app/upload/");
  const bad = path.join(OUT, "bad.txt"); fs.writeFileSync(bad, "hello");
  const input = await page.$("input[type=file]");
  await input.uploadFile(bad);
  await waitText("Only JPG, PNG or PDF");
});
await t("upload photo -> read -> review screen", async () => {
  await go("/app/upload/");
  await fill("Title", "UI test Rx A");
  const input = await page.$("input[type=file]");
  await input.uploadFile(imgPath);
  await waitText("rx.png");
  await click("Upload & read");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review") || /Review/.test(document.body.innerText) && /recognised|no medicines could|PDFs need/.test(document.body.innerText), { timeout: 120000 });
  if (!page.url().includes("/app/review")) await click("Review");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review"), { timeout: 15000 });
  recordId = Number(new URL(page.url()).searchParams.get("record"));
  await sleep(1500);
});
await snap("review-from-photo");
await t("review: OCR found medicines or offered manual entry", async () => {
  const tx = await text();
  if (tx.includes("couldn't read the medicines automatically")) {
    const ta = await page.$("textarea");
    await ta.type("Napa 500 mg 1+0+1 7 days\nSeclo 20 mg 1+0+0 14 days\nFexo 120 mg 0+0+1 10 days");
    await click("Continue with typed list");
    await waitText("Medicines (", 20000);
    console.log("   note: browser OCR found nothing; manual path used");
  } else {
    await waitText("Medicines (");
    console.log("   note: browser OCR read the photo");
  }
  const names = await page.$$eval('label', (ls) => ls.filter((l) => l.textContent.startsWith("Medicine name")).length);
  expect(names >= 1, "no medicine rows");
});
await t("review: image of original shown", async () => {
  const ok = await page.$$eval("img[alt='Uploaded prescription']", (i) => i.length && i[0].naturalWidth > 0);
  expect(ok, "original image not displayed");
});
await t("review: edit a row, add a missed medicine, check uncertain lines, confirm", async () => {
  // add a missed medicine
  await click("Add a medicine that was missed");
  const rows = await page.$$eval("label", (ls) => ls.filter((l) => l.textContent.startsWith("Medicine name")).length);
  await fill("Medicine name", "Zzqx unknown", rows - 1);
  // tick every "I've checked it"
  const boxes = await page.$$("label input[type=checkbox]");
  for (const b of boxes) {
    const isCheck = await b.evaluate((e) => e.parentElement.innerText.includes("checked it"));
    if (isCheck && !(await b.evaluate((e) => e.checked))) await b.click();
  }
  await waitText("Safety preview", 15000);
  await click("Confirm prescription");
  await waitText("Prescription saved", 20000);
  await click("View prescription");
  await page.waitForFunction(() => location.pathname.startsWith("/app/prescriptions/view"), { timeout: 15000 });
  await waitText("Medicines and dosage");
  const tx = await text();
  expect(tx.includes("Zzqx unknown") && tx.includes("Not in catalogue"), "added row missing");
  expect(tx.includes("Duration not specified in prescription."), "missing-duration text not shown");
});
await snap("prescription-detail");
const rxA = Number(new URL(page.url()).searchParams.get("id"));

await t("confirm blocked while an uncertain line is unchecked", async () => {
  await go("/app/upload/");
  await click("Type medicines");
  await (await page.$("textarea")).type("Napa 500 mg 1+1+1 3 days\nQwerty 5 mg");
  await click("Continue to review");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review"), { timeout: 15000 });
  await waitText("Please check this line");
  await click("Confirm prescription");
  await waitText("highlighted line");
});
await t("second prescription via typed entry", async () => {
  await fill("Title", "UI test Rx B");
  const boxes = await page.$$("label input[type=checkbox]");
  for (const b of boxes) if (await b.evaluate((e) => e.parentElement.innerText.includes("checked it"))) await b.click();
  await click("Confirm prescription");
  await waitText("Prescription saved", 20000);
  await click("View prescription");
  await page.waitForFunction(() => location.pathname.startsWith("/app/prescriptions/view"), { timeout: 15000 });
});
const rxB = Number(new URL(page.url()).searchParams.get("id"));

await t("correct an existing prescription", async () => {
  await click("Correct");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review"), { timeout: 10000 });
  await waitText("Correct prescription");
  await fill("Duration (days)", "5");
  await click("Save corrections");
  await page.waitForFunction(() => location.pathname.startsWith("/app/prescriptions/view"), { timeout: 15000 });
  await waitText("5 days");
});
await t("prescriptions list: search and date filter", async () => {
  await go("/app/prescriptions/");
  await waitText("UI test Rx A");
  await (await page.$('input[aria-label="Search prescriptions"]')).type("Rx B");
  await sleep(300);
  const tx = await text();
  expect(tx.includes("UI test Rx B") && !tx.includes("UI test Rx A"), "search filter failed");
});
await t("compare prescriptions", async () => {
  await go(`/app/compare-prescriptions/?a=${rxA}&b=${rxB}`);
  await waitText("Unchanged", 15000);
  const tx = await text();
  expect(tx.includes("Added") && tx.includes("Removed") && tx.includes("Changed"), "groups missing");
});
await snap("compare-prescriptions");
await t("printable report", async () => {
  await go(`/app/report/?id=${rxA}`);
  await waitText("MediSafe prescription report", 15000);
  const tx = await text();
  expect(tx.includes("Potential interactions") && tx.includes("Estimated medicine cost") && tx.includes("Important"), "report sections missing");
  const pdf = await page.pdf({ path: path.join(OUT, "report.pdf"), format: "A4" });
  expect(pdf.length > 10000, "pdf too small");
});

// ---------------- Medicines ----------------
await t("medicine search with suggestions and filters", async () => {
  await go("/app/search/");
  await click("Paracetamol", { tag: "button", exact: true });
  await waitText("matches", 15000);
  const makers = await page.$$eval('select[aria-label="Manufacturer"] option', (o) => o.map((x) => x.value));
  expect(makers.includes("Sample Labs Ltd.") && makers.includes("Demo Pharma Ltd."), "manufacturer list missing");
  await page.select('select[aria-label="Manufacturer"]', "Sample Labs Ltd.");
  await sleep(1200);
  await waitText("Demo catalogue: fictional brands");      // the filter leaves only demo products
  const tx = await text();
  expect(tx.includes("DEMO Feverin") && !tx.includes("DEMO Pyrex"), "maker filter wrong");
});
await t("no-results state", async () => {
  await go("/app/search/?q=zzzzqqqq");
  await waitText("No medicines found", 15000);
});
await t("medicine detail tabs all render with sources", async () => {
  await go("/app/search/?q=DEMO Paramol");
  await waitText("matches", 15000);
  await page.evaluate(() => [...document.querySelectorAll("a")].find((a) => a.href.includes("/app/medicine/?id="))?.click());
  await page.waitForFunction(() => location.pathname.startsWith("/app/medicine/"), { timeout: 10000 });
  await waitText("Listed price", 15000);
  await waitText("Demo catalogue: fictional brands");
  for (const tab of ["Uses", "Side effects", "Precautions", "Interactions", "Overview"]) {
    await click(tab, { tag: "[role=tab]" });
    // either the live U.S. FDA label text (labelled with its source) or an honest "not available" note
    await page.waitForFunction(() => /Source: OpenFDA|not available in our data source/i.test(document.body.innerText), { timeout: 20000 });
  }
  await click("Uses", { tag: "[role=tab]" });
  await waitText("Source: OpenFDA", 20000);
  await click("Ingredients", { tag: "[role=tab]" });
  await waitText("About Paracetamol");
});
await snap("medicine-detail");
await t("add medicine to my list from detail page", async () => {
  await click("Add to my medicines");
  await waitText("Add to my medicines");
  await fill("Frequency", "1+0+1");
  await click("Save", { tag: "dialog button", exact: true });
  await sleep(1500);
  const tx = await text();
  expect(tx.includes("added to your medicines") || tx.includes("Saved, with something to check"), "no confirmation");
  if (tx.includes("Got it")) await click("Got it");
});
await t("report an issue on a medicine", async () => {
  await click("Report an issue");
  await (await page.$("dialog textarea")).type("Price looks outdated in my pharmacy");
  await click("Send report");
  await waitText("An admin will review it");
});
await t("alternative medicine sort + lowest highlight", async () => {
  await click("Alternative medicine");
  await page.waitForFunction(() => location.pathname.startsWith("/app/compare-brands"), { timeout: 10000 });
  await waitText("Matching brands", 15000);
  const sel = await page.$('select[aria-label="Sort"]');
  await sel.select("maker");
  await sleep(300);
  const tx = await text();
  expect(tx.includes("Your brand") && tx.includes("Confirm any brand substitution"), "missing badge/disclaimer");
});
await snap("compare-brands");
await t("price checker estimate", async () => {
  await go("/app/prices/?mode=single");
  await (await page.$('input[aria-label="Search medicines"]')).type("DEMO Paramol");
  await page.waitForSelector('button[aria-label^="Add "]', { timeout: 15000 });
  await page.click('button[aria-label^="Add "]');
  const qty = await page.waitForSelector('input[aria-label^="Quantity of"]');
  await qty.type("14");
  await sleep(300);
  const tx = await text();
  expect(/Estimated total \(1 of 1 priced\)/.test(tx) && /৳\d/.test(tx), "no total");
});
await t("my medicines: edit, move to previous, delete with confirm", async () => {
  await go("/app/medicines/");
  await waitText("Current");
  await page.click('button[aria-label^="Actions for"]');
  await page.evaluate(() => [...document.querySelectorAll("[role=menuitem]")].find((b) => b.innerText.includes("Edit")).dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
  await waitText("Edit medicine");
  await fill("Dose", "1 tablet");
  await click("Save", { tag: "dialog button", exact: true });
  await sleep(1200);
  if ((await text()).includes("Got it")) await click("Got it");
  await page.click('button[aria-label^="Actions for"]');
  await page.evaluate(() => [...document.querySelectorAll("[role=menuitem]")].find((b) => b.innerText.includes("Move to previous")).dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
  await waitText("moved to previous");
  await click("Previous", { tag: "[role=tab]" });
  await page.click('button[aria-label^="Actions for"]');
  await page.evaluate(() => [...document.querySelectorAll("[role=menuitem]")].find((b) => b.innerText.includes("Delete")).dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
  await waitText("This removes it permanently");
  await click("Delete", { tag: "dialog button", exact: true });
  await waitText("deleted");
});

// ---------------- Interactions ----------------
await t("interaction checker across two prescriptions + manual", async () => {
  await go("/app/interactions/?add=Amoxicillin");
  await waitText("UI test Rx A", 15000);
  const boxes = await page.$$("label input[type=checkbox]");
  for (const b of boxes) if (await b.evaluate((e) => e.parentElement.innerText.includes("UI test Rx"))) await b.click();
  await click("Check interactions", { tag: "button" });
  await waitText("pairs checked", 30000);
  const tx = await text();
  expect(/Serious findings|Findings to review|Minor findings|No known interactions/.test(tx), "no summary");
  expect(tx.includes("Listed more than once") && tx.includes("Napa"), "Napa in both prescriptions should be flagged as listed twice");
  expect(tx.includes("Allergy"), "penicillin allergy vs Amoxicillin should be flagged");
});
await snap("interactions");

// ---------------- Schedule ----------------
await t("schedule: mark taken, undo, snooze, missed; day navigation", async () => {
  await go("/app/schedule/");
  await waitText("Morning", 15000);
  await click("Taken", { exact: true });
  await waitText("1/");
  await click("Undo");
  await sleep(800);
  await page.click('button[aria-label="Snooze 10 minutes"]');
  await waitText("Snoozed");
  await page.click('button[aria-label="Mark as missed"]');
  await sleep(800);
  await page.click('button[aria-label="Next day"]');
  await waitText("view-only");
  await click("Back to today");
});
await t("schedule: edit times and reminders", async () => {
  await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.querySelector("p") && /Times not set|Morning|Night/.test(b.innerText) && b.closest("ul"))?.click());
  await waitText("Remind me at these times");
  const cb = await page.$$("dialog input[type=checkbox]");
  await cb[cb.length - 1].click();
  await click("Save", { tag: "dialog button", exact: true });
  await waitText("Schedule saved");
});
await snap("schedule");
await t("history page tabs", async () => {
  await go("/app/history/");
  await waitText("Prescription timeline", 15000);
  await click("Dose log", { tag: "[role=tab]" });
  await waitText("Missed");
  await click("Past medicines", { tag: "[role=tab]" });
});
await t("dashboard shows stats, schedule, recent", async () => {
  await go("/app/");
  await waitText("Recent prescriptions", 15000);
  const tx = await text();
  expect(tx.includes("UI test Rx") && tx.includes("Today's medicine schedule"), "dashboard incomplete");
});
await snap("dashboard");
await t("notifications menu opens and marks read", async () => {
  await page.click('button[aria-label^="Notifications"]');
  await waitText("Notifications");
  if ((await text()).includes("Mark all read")) { await click("Mark all read"); await sleep(600); }
});

// ---------------- New pages ----------------
await t("top-bar menus reach every section", async () => {
  await go("/app/");
  expect(!(await page.$("aside")), "sidebar should not be present");
  for (const [menu, item, url] of [["Prescriptions", "My prescriptions", "/app/prescriptions"], ["Medicines", "Check interaction", "/app/check-interaction"],
    ["Medicines", "Price checker", "/app/prices"], ["Schedule", "Reminders", "/app/reminders"], ["Schedule", "Notifications", "/app/notifications"]]) {
    await click(menu, { tag: "header nav button" });
    await click(item, { tag: "header nav a" });
    await page.waitForFunction((u) => location.pathname.startsWith(u), { timeout: 10000 }, url);
  }
  for (const [link, url] of [["Safety", "/app/safety-report"], ["Assistant", "/app/assistant"]]) {   // direct links
    await click(link, { tag: "header nav a" });
    await page.waitForFunction((u) => location.pathname.startsWith(u), { timeout: 10000 }, url);
  }
  expect(!(await page.evaluate(() => document.querySelector("header")?.innerText.includes("Interaction checker"))),
    "Interaction checker is no longer in the menu");
});
await t("medicine search shows uses, side effects and warnings (live OpenFDA label)", async () => {
  await go("/app/search/");
  await click("Omeprazole", { tag: "button", exact: true });
  await waitText("Source: OpenFDA", 20000);
  await click("Side effects", { tag: "[role=tab]" });
  await page.waitForFunction(() => document.querySelectorAll("h3").length && /Source: OpenFDA/.test(document.body.innerText), { timeout: 10000 });
  await waitText("DEMO Omez");
  await go("/app/medicine-info/?name=Omeprazole");               // old links are sent to search
  await page.waitForFunction(() => location.pathname.startsWith("/app/search") && location.search.includes("Omeprazole"), { timeout: 10000 });
});
await snap("medicine-info");
await t("check interaction: several medicines as chips", async () => {
  await go("/app/check-interaction/");
  const box = await page.$('input[aria-label="Add a medicine"]');
  for (const m of ["DEMO Paramol", "DEMO Feverin", "DEMO Omez"]) { await box.type(m); await box.press("Enter"); await sleep(200); }
  let tx = await text();
  expect(tx.includes("3 of 20 medicines"), "chips not added");
  await click("Check interactions", { tag: "button" });
  await waitText("pairs checked", 90000);
  tx = await text();
  expect(tx.includes("3 medicines · 3 pairs checked") && tx.includes("High risk found") && tx.includes("High risk"), "overall result missing");
  expect(tx.includes("Both contain Paracetamol") && tx.includes("Too much of the same medicine (overdose)"), "reason / risks missing");
  expect(!tx.includes("Grade based on"), "details should start collapsed");
  expect(tx.includes("Medical Disclaimer"), "disclaimer missing");
  expect(!/\d+(\.\d+)?\s?%/.test(tx.slice(tx.indexOf("High risk found"), tx.indexOf("Medical Disclaimer"))), "a percentage is shown in the results");
  await click("Details: sources and what is recorded", { tag: "button" });
  await waitText("Grade based on", 5000);
  await click("Clear all", { tag: "button" });
  await sleep(300);
  expect((await text()).includes("Add at least two medicines"), "clear all did not empty the list");
});
await t("reminders page: set times, toggle on and off", async () => {
  await api("POST", "/api/meds", { name: "Remindol", freq: "1+0+0" });
  await go("/app/reminders/");
  await waitText("Remindol", 15000);
  await page.click('button[aria-label="Reminders for Remindol"]');            // no times yet -> opens the editor
  await waitText("Remind me at these times");
  const cbs = await page.$$("dialog input[type=checkbox]");
  await cbs[0].click();                                                          // morning
  await cbs[cbs.length - 1].click();                                             // reminders on
  await click("Save", { tag: "dialog button", exact: true });
  await waitText("Schedule saved");
  await sleep(500);
  expect(await page.$eval('button[aria-label="Reminders for Remindol"]', (b) => b.getAttribute("aria-checked")) === "true", "not on");
  await sleep(4500);                                   // let the "saved" toast (bottom-right) disappear first
  await page.click('button[aria-label="Reminders for Remindol"]');
  await waitText("Reminders off for Remindol");
});
await snap("reminders");
await t("notifications page: filter, mark read, delete", async () => {
  await go("/app/notifications/");
  await waitText("Notifications", 15000);
  await click("Safety", { tag: "[role=tab]" });
  await click("All", { tag: "[role=tab]" });
  const before = await page.$$eval('button[aria-label^="Delete "]', (b) => b.length);
  if (before) {
    await page.click('button[aria-label^="Delete "]');
    await sleep(800);
    const after = await page.$$eval('button[aria-label^="Delete "]', (b) => b.length);
    expect(after === before - 1, "delete didn't remove");
  }
});
await t("safety report: generate and PDF", async () => {
  await go("/app/safety-report/");
  await waitText("UI test Rx A", 15000);
  await page.evaluate(() => [...document.querySelectorAll("label")].filter((l) => l.innerText.includes("UI test Rx")).forEach((l) => l.querySelector("input").click()));
  await click("Generate report");
  await waitText("MediSafe medicine safety report", 60000);
  const tx = await text();
  expect(tx.includes("Listed more than once") && tx.includes("Allergy and condition warnings") && tx.includes("Duplicate ingredients, same drug class and interactions")
    && tx.includes("Total daily dose") && tx.includes("Food and drink"), "sections missing");
  const pdf = await page.pdf({ path: path.join(OUT, "safety-report.pdf"), format: "A4" });
  expect(pdf.length > 10000, "pdf too small");
});
await snap("safety-report");
await t("assistant answers with records (and AI text only if a key is set)", async () => {
  await go("/app/assistant/");
  await click("What is each of my medicines used for?");
  await waitText("From your records and drug labels", 60000);
  const tx = await text();
  expect(tx.includes("switched off") || tx.includes("AI-generated explanation"), "no status shown");
});
await snap("assistant");
await t("profile: photo upload, chronic conditions, medical history", async () => {
  await go("/app/profile/");
  await waitText("Chronic (long-term) conditions", 15000);
  const chronic = await page.$('input[aria-label="Chronic (long-term) conditions"]');
  await chronic.type("Diabetes"); await page.keyboard.press("Enter");
  await fill("Relevant medical history", "Appendix removed in 2019");
  await (await page.$('input[aria-label="Upload profile photo"]')).uploadFile(imgPath);
  await waitText("Photo updated", 15000);
  await click("Save changes", { nth: 0 });
  await waitText("Profile saved");
  const u = await api("GET", "/api/user");
  expect(u.data.chronicConditions.includes("Diabetes") && u.data.medicalHistory.includes("Appendix") && u.data.hasPhoto, JSON.stringify(u.data));
  expect(await page.$$eval('img[src^="/api/user/photo"]', (i) => i.some((x) => x.naturalWidth > 0)), "photo not shown");
});
await snap("profile");

// ---------------- Settings ----------------
await t("language toggle to Bangla and back", async () => {
  await go("/app/settings/");
  await click("বাংলা", { tag: "[role=radio]" });
  await go("/app/schedule/");
  await waitText("সকাল", 10000);
  await go("/app/settings/");
  await click("English", { tag: "[role=radio]" });
});
await t("change password (wrong current, then right)", async () => {
  await go("/app/settings/");
  await fill("Current password", "wrongpass1");
  await fill("New password", PW2);
  await fill("Confirm new password", PW2);
  await click("Update password");
  await waitText("Current password is incorrect");
  await fill("Current password", PW);
  await click("Update password");
  await waitText("Password changed");
});
await t("logout via user menu, then login with new password", async () => {
  await page.click('button[aria-haspopup="menu"]');
  await click("Log out", { tag: "[role=menuitem]" });
  await page.waitForFunction(() => location.pathname.startsWith("/login"), { timeout: 10000 });
  await fill("Email", EMAIL);
  await fill("Password", PW);
  await click("Log in", { tag: "button[type=submit]" });
  await waitText("Incorrect email, username or password");
  await fill("Password", PW2);
  await click("Log in", { tag: "button[type=submit]" });
  await page.waitForFunction(() => location.pathname.startsWith("/app"), { timeout: 15000 });
});
await t("forgot + reset password via emailed (logged) link", async () => {
  await page.click('button[aria-haspopup="menu"]');
  await click("Log out", { tag: "[role=menuitem]" });
  await page.waitForFunction(() => location.pathname.startsWith("/login"));
  await click("Forgot password?");
  await fill("Email", EMAIL);
  await click("Send reset link");
  await waitText("Request received");
  await sleep(800);
  const log = fs.readFileSync(LOG, "utf8");
  const links = [...log.matchAll(/(http\S+\/reset-password\/\?token=[\w-]+)/g)].map((m) => m[1]);
  expect(links.length, "no reset link in server log");
  const link = links.at(-1).replace(/^https?:\/\/[^/]+/, BASE);
  await page.goto(link, { waitUntil: "networkidle0" });
  await fill("New password", PW);
  await fill("Confirm new password", PW);
  await click("Update password");
  await page.waitForFunction(() => location.pathname.startsWith("/login"), { timeout: 10000 });
  await waitText("Password updated");
  await fill("Email", USERNAME);                   // log in with the username this time
  await fill("Password", PW);
  await click("Log in", { tag: "button[type=submit]" });
  await page.waitForFunction(() => location.pathname.startsWith("/app"), { timeout: 15000 });
});

// ---------------- Security from the UI side ----------------
await t("patient sees 'Admins only' on admin pages", async () => {
  await go("/admin/");
  await waitText("Admins only", 10000);
  const r = await api("GET", "/api/admin/stats");
  expect(r.status === 403, "admin API not 403");
});

// ---------------- Admin ----------------
await t("promote to admin (CLI) and open admin overview", async () => {
  execFileSync(process.env.PYTHON || `${REPO}/backend/.venv/Scripts/python.exe`, ["-m", "flask", "--app", "run", "create-admin", EMAIL],
    { cwd: `${REPO}/backend`, env: { ...process.env, DATABASE_URL: process.env.TEST_DB_URL } });
  await go("/admin/");
  await waitText("Registered users", 15000);
});
await snap("admin");
await t("admin users: search, role badge", async () => {
  await go("/admin/users/");
  await (await page.$('input[aria-label="Search name or email"]')).type("uitest");
  await sleep(800);
  await waitText("(you)");
});
await t("admin medicines: edit price -> visible to patients with source", async () => {
  await go("/admin/medicines/?q=DEMO Paramol");
  await waitText("Brand", 15000);
  await page.click('button[aria-label="Edit DEMO Paramol"]');
  await waitText("Edit DEMO Paramol");
  await fill("Listed price", "1.25");
  await fill("Price source", "UI test price list");
  await click("Save", { tag: "dialog button", exact: true });
  await waitText("Medicine updated");
  const c = await api("GET", "/api/catalog?q=DEMO Paramol");
  const napa = c.data.find((p) => p.brand === "DEMO Paramol");
  expect(napa.price === 1.25 && napa.price_source === "UI test price list", JSON.stringify(napa));
});
await t("admin medicines: add and delete a medicine", async () => {
  await click("Add medicine");
  await fill("Brand name", "Uitestol");
  await fill("Generic", "Paracetamol");
  await fill("Strength", "500 mg");
  await fill("Dosage form", "Tablet");
  await fill("Manufacturer", "UI Test Pharma");
  await click("Save", { tag: "dialog button", exact: true });
  await waitText("Medicine added");
  await go("/admin/medicines/?q=Uitestol");
  await page.waitForSelector('button[aria-label="Delete Uitestol"]', { timeout: 10000 });
  await page.click('button[aria-label="Delete Uitestol"]');
  await click("Delete", { tag: "dialog button", exact: true });
  await waitText("Uitestol deleted");
});
await t("admin manufacturers list", async () => {
  await go("/admin/manufacturers/");
  await waitText("Products", 15000);
});
await t("admin generics list loads (empty, or the imported ingredients)", async () => {
  await go("/admin/generics/");
  await waitText("total", 15000);
});
await t("admin data import: upload a CSV, then remove it again", async () => {
  await go("/admin/import/");
  await waitText("Upload CSV files", 15000);
  const csv = path.join(OUT, "products.csv");
  fs.writeFileSync(csv, "brand,generic,strength,form,manufacturer,package\nUiImportol,Cetirizine,10 mg,Tablet,UI Import Co,\"Unit Price: ৳ 2.00\"\n");
  await (await page.$('input[aria-label="products CSV file"]')).uploadFile(csv);
  await fill("Source of this data", "UI test dataset");
  await click("Import", { tag: "button", exact: true });
  await waitText("products: 1 imported", 15000);
  const c = await api("GET", "/api/catalog?q=UiImportol");
  expect(c.data[0]?.price_source === "UI test dataset" && c.data[0]?.is_demo === false, JSON.stringify(c.data[0]));
  await api("DELETE", `/api/admin/products/${c.data[0].id}`);
});
await t("admin demo data reload", async () => {
  await click("Load / reset demo data");
  await click("Load demo data", { tag: "dialog button" });
  await waitText("Loaded 12 demo products");
});
await t("admin interactions: add, verify in checker, delete", async () => {
  await go("/admin/interactions/");
  await click("Add record");
  await fill("Ingredient A", "Fexofenadine Hydrochloride");
  await fill("Ingredient B", "Omeprazole");
  await select("Severity", "low");
  await fill("Evidence / source", "UI test source");
  await fill("Explanation and precaution", "UI test record");
  await click("Save", { tag: "dialog button", exact: true });
  await waitText("Interaction record saved");
  // the search runs over every stored record (about 160,000 with DDInter loaded): wait for its answer, then page
  const searched = page.waitForResponse((r) => r.url().includes("/api/admin/interactions?q=fexofenadine"), { timeout: 30000 });
  await (await page.$('input[aria-label^="Search ingredient"]')).type("fexofenadine omeprazole");
  await searched;
  await sleep(500);
  for (let i = 0; i < 10 && !(await text()).includes("UI test record"); i++) {
    const next = await page.$('button[aria-label="Next page"]');
    if (!next) { await sleep(1500); continue; }
    await next.click();
    await sleep(900);
  }
  await waitText("UI test record");
  await page.evaluate(() => [...document.querySelectorAll("tr")].find((r) => r.innerText.includes("UI test record")).querySelector('button[aria-label="Delete"]').click());
  await click("Delete", { tag: "dialog button", exact: true });
  await waitText("Deleted");
});
await t("admin reports: resolve the patient's report", async () => {
  await go("/admin/reports/");
  await waitText("Price looks outdated", 15000);
  await click("Resolve", { tag: "button", exact: true });
  await waitText("Marked as resolved");
});
await t("admin sources + audit log record the changes", async () => {
  await go("/admin/sources/");
  await waitText("Not connected", 15000);
  await waitText("Live APIs");
  await go("/admin/activity/");
  await waitText("product", 15000);
  const tx = await text();
  expect(tx.includes("update") && tx.includes("delete") && tx.includes("interaction"), "audit entries missing");
});
await t("admin top-bar menu works", async () => {
  await go("/admin/");
  await click("Catalogue", { tag: "header nav button" });
  await click("Data import", { tag: "header nav a" });
  await page.waitForFunction(() => location.pathname.startsWith("/admin/import"), { timeout: 10000 });
});
await t("admin can switch to patient view", async () => {
  await page.click('button[aria-haspopup="menu"]');
  await click("Patient view", { tag: "[role=menuitem]" });
  await page.waitForFunction(() => location.pathname === "/app/" || location.pathname === "/app", { timeout: 10000 });
});

// ---------------- Mobile ----------------
await t("mobile: every patient page renders without horizontal overflow", async () => {
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  const bad = [];
  for (const u of ["/", "/login/", "/app/", "/app/upload/", "/app/prescriptions/", `/app/prescriptions/view/?id=${rxA}`, "/app/medicines/",
    "/app/search/?q=paracetamol", "/app/prices/", "/app/interactions/", "/app/schedule/", "/app/history/", "/app/profile/", "/app/settings/",
    `/app/compare-prescriptions/?a=${rxA}&b=${rxB}`, "/app/reminders/", "/app/notifications/", "/app/safety-report/", "/app/assistant/",
    "/app/search/?q=Omeprazole", "/app/check-interaction/", "/app/compare-brands/", "/admin/", "/admin/medicines/", "/admin/import/"]) {
    for (const [w, h] of [[390, 844], [820, 1180]]) {
      await page.setViewport({ width: w, height: h, isMobile: w < 500, hasTouch: true });
      await go(u);
      await sleep(700);
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (over > 2) bad.push(`${u} @${w} (+${over}px)`);
    }
  }
  await snap("mobile-last");
  expect(!bad.length, "overflow: " + bad.join(", "));
});
await t("mobile: menu panel navigates and closes", async () => {
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await go("/app/");
  await page.click('button[aria-label="Open menu"]');
  await click("Today's schedule", { tag: "nav[aria-label=Mobile] a" });
  await page.waitForFunction(() => location.pathname.startsWith("/app/schedule"), { timeout: 10000 });
  await sleep(400);
  const drawerOpen = await page.evaluate(() => !!document.querySelector('button[aria-label="Close menu"]'));
  expect(!drawerOpen, "drawer stayed open after navigating");
});
await page.setViewport({ width: 1366, height: 900 });

// ---------------- Delete account ----------------
await t("delete account from settings", async () => {
  await go("/app/settings/");
  await click("Delete my account");
  await fill("Enter your password to confirm", PW);
  await click("Delete permanently");
  await page.waitForFunction(() => location.pathname === "/", { timeout: 15000 });
  const r = await api("POST", "/api/auth/login", { email: EMAIL, password: PW });
  expect(r.status === 401, "account still exists");
});

await browser.close();
const failed = results.filter((r) => r[0] === "FAIL");
fs.writeFileSync(path.join(OUT, "results.json"), JSON.stringify({ results, problems }, null, 2));
console.log(`\n${results.length - failed.length} passed, ${failed.length} failed`);
console.log(problems.length ? "PROBLEMS:\n" + [...new Set(problems)].join("\n") : "No console errors, page errors, 5xx or missing files.");
process.exit(failed.length || problems.length ? 1 : 0);
