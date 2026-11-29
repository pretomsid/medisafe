// Typing help for prescriptions that could not be read (handwriting): catalogue suggestions in the typed list.
// Run against a test server on a COPY of the database with the real catalogue (it creates an account):
//   BASE=http://127.0.0.1:5002 node typing_help_ui_test.mjs
// Start that server with OCRIA_ENABLED=0 and no LLAMA_CLOUD_API_KEY, so the upload is not read automatically.
// Env: BASE, CHROME_PATH.
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE || "http://127.0.0.1:5002";
const b = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
const errs = [];
p.on("pageerror", (e) => errs.push(e.message));
p.on("response", (r) => r.status() >= 500 && errs.push(`${r.status()} ${r.url()}`));
await p.setViewport({ width: 1440, height: 1000 });
let ok = 0, fail = 0;
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : x); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const value = () => p.$eval("textarea", (t) => t.value);
const chips = () => p.$$eval("button", (bs) => bs.filter((x) => x.className.includes("rounded-full bg-brand-50")).map((x) => x.innerText));
const waitChips = (t = 8000) => p.waitForFunction(() => [...document.querySelectorAll("button")].some((x) => x.className.includes("rounded-full bg-brand-50")), { timeout: t });
const clickChip = (brand, form = "") => p.evaluate((br, fm) => {
  const e = [...document.querySelectorAll("button")].find((x) => x.className.includes("rounded-full bg-brand-50")
    && x.innerText.split(" ")[0] === br && x.innerText.includes(fm));
  e?.click(); return !!e;
}, brand, form);
const clear = async () => { await p.click("textarea", { clickCount: 3 }); await p.keyboard.down("Control"); await p.keyboard.press("A"); await p.keyboard.up("Control"); await p.keyboard.press("Backspace"); };

// ---- a prescription photo that nothing could read ----
await p.goto(BASE + "/login/", { waitUntil: "networkidle0" });
const email = `typing${Date.now()}@medisafe.test`;
await p.evaluate(async (em) => fetch("/api/auth/register", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ name: "Typing Tester", email: em, password: "Typingtest123" }) }), email);
const rec = await p.evaluate(async () => {
  const png = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, ...new Array(64).fill(0x30)]);
  const fd = new FormData();
  fd.append("file", new Blob([png], { type: "image/png" }), "handwritten.png");
  fd.append("cat", "Prescription"); fd.append("title", "Handwritten"); fd.append("date", new Date().toISOString().slice(0, 10));
  return (await fetch("/api/records", { method: "POST", credentials: "include", body: fd })).json();
});
check("upload saved but not read (no reader on this test server)", rec.id && rec.extracted?.status !== "ok", JSON.stringify(rec.extracted));

await p.goto(`${BASE}/app/review/?record=${rec.id}`, { waitUntil: "networkidle0" });
await p.waitForSelector("textarea");
check("review page offers typing", (await p.evaluate(() => document.body.innerText)).includes("couldn't read the medicines"));
check("typing box explains the suggestions", (await p.evaluate(() => document.body.innerText)).includes("Matching medicines from the catalogue appear as you type"));

// ---- 1. suggestions appear for a partly typed name, and nothing changes until one is picked ----
await p.type("textarea", "Nap");
await waitChips();
const first = await chips();
check("suggestions for 'Nap' come from the catalogue", first.some((c) => c.startsWith("Napa")), first.join(" | "));
check("each suggestion shows strength, form and generic", first.every((c) => c.split("·").length === 3), first.join(" | "));
check("typed text is not changed on its own", (await value()) === "Nap");
check("the line number is shown", (await p.evaluate(() => document.body.innerText)).includes("Matching medicines for line 1"));

// ---- 2. picking one puts the brand (and its strength, as the line had none) in place of the typed name ----
const napa = first.find((c) => c.startsWith("Napa "));
check("clicked Napa", await clickChip("Napa"));
await sleep(300);
const strength = napa.split(" ").slice(1).join(" ").split("·")[0].trim();
check("line becomes the brand with its strength", (await value()) === `Napa ${strength}`, await value());
await p.keyboard.type(" 1+0+1 7 days");
check("caret was left at the end of the line", (await value()) === `Napa ${strength} 1+0+1 7 days`, await value());

// ---- 3. the second line: prefix and schedule kept, the first line untouched ----
await p.keyboard.press("Enter");
await p.keyboard.type("Tab. Secl 1+0+0");
for (let i = 0; i < " 1+0+0".length; i++) await p.keyboard.press("ArrowLeft");    // caret after the name
await p.keyboard.press("ArrowRight"); await p.keyboard.press("ArrowLeft");
await waitChips();
const second = await chips();
check("suggestions follow the line being typed", second.some((c) => c.startsWith("Seclo")), second.join(" | "));
check("line 2 is named", (await p.evaluate(() => document.body.innerText)).includes("Matching medicines for line 2"));
const capsule = second.find((c) => c.startsWith("Seclo ") && c.includes("Capsule"));
check("brands with several forms are offered separately (capsule and injection)", !!capsule && second.some((c) => c.startsWith("Seclo ") && !c.includes("Capsule")), second.join(" | "));
check("clicked the Seclo capsule", await clickChip("Seclo", "Capsule"));
await sleep(300);
const lines = (await value()).split("\n");
const capStrength = capsule.split(" ").slice(1).join(" ").split("·")[0].trim();
check("line 1 unchanged", lines[0] === `Napa ${strength} 1+0+1 7 days`, lines[0]);
check("line 2 keeps 'Tab.', gets the picked product's strength and keeps the schedule", lines[1] === `Tab. Seclo ${capStrength} 1+0+0`, lines[1]);

// ---- 4. a line that already has a strength keeps it ----
await clear();
await p.type("textarea", "Amdoca 10 mg");
for (let i = 0; i < " 10 mg".length; i++) await p.keyboard.press("ArrowLeft");
await p.keyboard.press("ArrowRight"); await p.keyboard.press("ArrowLeft");
await waitChips();
await clickChip("Amdocal");
await sleep(300);
check("written strength is kept, not replaced", (await value()) === "Amdocal 10 mg", await value());

// ---- 5. no suggestions for an exact brand or an unknown word ----
await clear();
await p.type("textarea", "Zzqxv");
await sleep(1200);
check("no suggestions for a name that isn't in the catalogue", (await chips()).length === 0);
check("unknown name is kept as typed", (await value()) === "Zzqxv");

// ---- 6. the typed list goes on to the review form ----
await clear();
await p.type("textarea", "Nap");
await waitChips();
await clickChip("Napa");
await sleep(200);
await p.keyboard.type(" 1+0+1 7 days");
await p.evaluate(() => [...document.querySelectorAll("button")].find((x) => x.innerText.includes("Continue with typed list"))?.click());
await p.waitForFunction(() => document.body.innerText.includes("Confirm prescription"), { timeout: 15000 });
const body = await p.evaluate(() => document.body.innerText);
check("review form opens with the typed medicine", body.includes("Napa") && body.includes("Confirm prescription"));
check("the medicine is matched to the catalogue", body.includes("Matched: Paracetamol"), body.slice(body.indexOf("Napa"), body.indexOf("Napa") + 300));

// ---- 7. the same box on the upload page's typing tab ----
await p.goto(`${BASE}/app/upload/`, { waitUntil: "networkidle0" });
await p.evaluate(() => [...document.querySelectorAll("button,[role=tab]")].find((x) => /type/i.test(x.innerText) && !/upload/i.test(x.innerText))?.click());
await p.waitForSelector("textarea");
await p.type("textarea", "Secl");
await waitChips();
check("upload page typing tab suggests too", (await chips()).some((c) => c.startsWith("Seclo")));

check("no page errors or server errors", errs.length === 0, errs.join(" | "));
await b.close();
console.log(`\n${ok} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
