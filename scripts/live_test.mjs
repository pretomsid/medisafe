// Live-site browser test: safe to run against production. Uses one throwaway patient account (deleted at the end,
// even if a step fails), needs no admin rights and no catalogue data, and changes nothing else.
//   BASE=https://medisafe-portal.vercel.app node live_test.mjs
// Env: BASE, CHROME_PATH, OUT_DIR.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const BASE = (process.env.BASE || "https://medisafe-portal.vercel.app").replace(/\/$/, "");
const DIR = path.dirname(fileURLToPath(import.meta.url));
const OUT = (process.env.OUT_DIR || path.join(DIR, "..", "test-output", "live")) + "/";
fs.mkdirSync(OUT, { recursive: true });
const AXE = fs.readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

const b = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
const errs = [];
p.on("pageerror", (e) => errs.push(e.message));
p.on("response", (r) => r.status() >= 500 && errs.push(`${r.status()} ${r.url()}`));
await p.setViewport({ width: 1440, height: 1000 });
await p.evaluateOnNewDocument(() => {
  window.__downloads = [];
  const orig = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (this.download && this.href.startsWith("blob:")) {
      const name = this.download;
      fetch(this.href).then((r) => r.arrayBuffer()).then((buf) => window.__downloads.push({ name, size: buf.byteLength, head: String.fromCharCode(...new Uint8Array(buf.slice(0, 5))) }));
      return;
    }
    return orig.call(this);
  };
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const text = () => p.evaluate(() => document.body.innerText);
const waitText = (s, t = 45000) => p.waitForFunction((x) => document.body.innerText.includes(x), { timeout: t }, s);
const clickText = (s, tag = "button") => p.evaluate((x, tg) => { const e = [...document.querySelectorAll(tg)].find((n) => n.innerText.trim().includes(x)); e?.click(); return !!e; }, s, tag);
const api = (method, url, body) => p.evaluate(async (m, u, bd) => {
  const r = await fetch("/api" + u, { method: m, credentials: "include", headers: { "Content-Type": "application/json" }, body: bd ? JSON.stringify(bd) : undefined });
  return { status: r.status, body: await r.json().catch(() => null), headers: Object.fromEntries(r.headers) };
}, method, url, body);
let ok = 0, fail = 0;
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : String(x).slice(0, 300)); };
const step = async (n, fn) => { try { await fn(); } catch (e) { check(n, false, e.message); } };

const EMAIL = `livetest${Date.now()}@medisafe.test`;
const PW = "Livetest12345";
console.log("Test account:", EMAIL, "(deleted at the end)");

try {
  // ---- health and public pages ----
  await step("health", async () => {
    await p.goto(BASE + "/api/health", { waitUntil: "networkidle0" });
    const h = JSON.parse(await p.evaluate(() => document.body.innerText));
    check("API health: ok, persistent storage", h.ok === true && h.persistent_storage === true, JSON.stringify(h));
  });
  for (const [u, must] of [["/", "Analyze your prescription"], ["/features/", "Features"], ["/how-it-works/", "How it works"], ["/about/", "Our purpose"], ["/login/", "Welcome back"], ["/register/", "Create account"]]) {
    await step(`page ${u}`, async () => {
      await p.goto(BASE + u, { waitUntil: "networkidle0" });
      await waitText(must, 20000);
      await p.evaluate(AXE);
      // eslint-disable-next-line no-undef
      const v = await p.evaluate(async () => (await axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] } })).violations.map((x) => x.id));
      check(`page ${u} loads, no WCAG A/AA violations`, v.length === 0, v.join(","));
    });
  }
  await step("FAQ from the server", async () => {
    const r = await api("GET", "/content/faq");
    check("site text API answers", r.status === 200 && "value" in r.body, JSON.stringify(r.body).slice(0, 100));
  });

  // ---- register through the real form ----
  await step("register", async () => {
    await p.goto(BASE + "/register/", { waitUntil: "networkidle0" });
    const fill = async (label, v) => { const h = await p.evaluateHandle((l) => { const lab = [...document.querySelectorAll("label")].find((n) => n.innerText.trim().startsWith(l)); return lab?.htmlFor ? document.getElementById(lab.htmlFor) : lab?.querySelector("input"); }, label); await h.asElement().type(v); };
    await fill("Full name", "Live Test");
    await fill("Email", EMAIL);
    await fill("Password", PW);
    await fill("Confirm password", PW);
    await clickText("Create account");
    await p.waitForFunction(() => location.pathname.startsWith("/app"), { timeout: 30000 });
    await waitText("Live", 30000);
    check("register through the form, land in the app", true);
  });

  // ---- a typed prescription, confirmed ----
  let rxId = null;
  await step("typed prescription", async () => {
    rxId = await p.evaluate(async () => {
      const rec = await (await fetch("/api/records/typed", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: "Napa 500 mg 1+0+1 5 days\nSeclo 20 mg 1+0+0 before meal 14 days", title: "Live test Rx" }) })).json();
      const d = await (await fetch(`/api/records/${rec.id}/draft`, { credentials: "include" })).json();
      const r = await (await fetch("/api/prescriptions", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ record_id: rec.id, title: "Live test Rx", rx_date: new Date().toISOString().slice(0, 10), items: d.items, add_to_medicines: true }) })).json();
      return r.prescription?.id ?? null;
    });
    check("typed prescription read and confirmed", !!rxId);
    await p.goto(`${BASE}/app/prescriptions/view/?id=${rxId}`, { waitUntil: "networkidle0" });
    await waitText("Napa");
    const t = await text();
    check("prescription page: schedule and duration kept as written", t.includes("5 days") && t.includes("14 days"), t.slice(0, 300));
  });

  // ---- PDF report (server-made) ----
  await step("prescription PDF", async () => {
    await p.goto(`${BASE}/app/report/?id=${rxId}`, { waitUntil: "networkidle0" });
    await waitText("MediSafe prescription report");
    await clickText("Download PDF");
    await p.waitForFunction(() => window.__downloads.length > 0, { timeout: 45000 });
    const d = await p.evaluate(() => window.__downloads[0]);
    check("prescription report downloads as a real PDF", d.head === "%PDF-" && d.size > 1500, JSON.stringify(d));
    const headers = (await api("GET", `/prescriptions/${rxId}/report.pdf`)).headers;
    check("PDF is not cached", headers["cache-control"] === "no-store", headers["cache-control"]);
  });

  // ---- live medicine information (OpenFDA) ----
  await step("medicine info", async () => {
    await p.goto(BASE + "/app/medicine-info/?name=Omeprazole", { waitUntil: "networkidle0" });
    await waitText("FDA", 60000);
    check("medicine information loads the live FDA label", /side effects|Warnings|indications/i.test(await text()));
  });

  // ---- safety report + PDF, live DDInter/FDA ----
  await step("safety report", async () => {
    await p.goto(BASE + "/app/safety-report/", { waitUntil: "networkidle0" });
    await waitText("Generate report");
    await sleep(500);
    await clickText("Generate report");
    await waitText("MediSafe medicine safety report", 120000);
    const t = await text();
    check("safety report generated", t.includes("Total daily dose") && t.includes("Food and drink"));
    await p.evaluate(() => { window.__downloads = []; });
    await clickText("Download PDF");
    await p.waitForFunction(() => window.__downloads.length > 0, { timeout: 120000 });
    const d = await p.evaluate(() => window.__downloads[0]);
    check("safety report downloads as a real PDF", d.head === "%PDF-", JSON.stringify(d));
  });

  // ---- other patient pages render ----
  for (const [u, must] of [["/app/", "Today's medicine schedule"], ["/app/medicines/", "My medicines"], ["/app/schedule/", "Today"], ["/app/prices/", "Medicine price checker"],
    ["/app/interactions/", "Interaction checker"], ["/app/history/", "Medical history"], ["/app/profile/", "Your health profile"], ["/app/settings/", "Settings"]]) {
    await step(`page ${u}`, async () => {
      await p.goto(BASE + u, { waitUntil: "networkidle0" });
      await waitText(must, 30000);
      check(`page ${u} loads`, true);
    });
  }
  await step("admin blocked", async () => {
    check("patient gets 403 from the admin API", (await api("GET", "/admin/stats")).status === 403);
  });

  // ---- Bangla ----
  await step("bangla", async () => {
    await p.goto(BASE + "/app/", { waitUntil: "networkidle0" });
    await clickText("বাংলা");
    await waitText("আজকের ওষুধের সময়সূচি", 15000);
    check("switch to Bangla", (await p.evaluate(() => document.documentElement.lang)) === "bn");
    await p.goto(BASE + "/app/medicines/", { waitUntil: "networkidle0" });
    await sleep(800);
    check("Bangla stays on after navigating", (await text()).includes("আমার ওষুধ"));
    await p.screenshot({ path: OUT + "live-bangla.png" });
    await clickText("English");
    await waitText("My medicines", 15000);
    check("switch back to English", true);
  });

  await step("mobile", async () => {
    await p.setViewport({ width: 390, height: 844, isMobile: true });
    await p.goto(BASE + "/app/", { waitUntil: "networkidle0" });
    check("no horizontal overflow on mobile", (await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)) <= 2);
    await p.setViewport({ width: 1440, height: 1000 });
  });
} finally {
  const r = await api("DELETE", "/user", { password: PW }).catch(() => ({ status: 0 }));
  check("test account deleted", r.status === 200 || r.status === 401, r.status);
}
check("no page errors or server errors", errs.length === 0, errs.join(" | "));
console.log(`\n${ok} passed, ${fail} failed`);
await b.close();
process.exit(fail ? 1 : 0);
