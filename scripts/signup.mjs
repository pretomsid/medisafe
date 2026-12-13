// Shared by the browser test scripts: create a verified account and log in, in the given page.
// Registration only creates the account after the emailed code; the scripts finish it the way an operator would
// (flask confirm-registration on the TEST database), then log in. The code screen itself is tested in ui_test.mjs.
import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

const post = (page, url, body) => page.evaluate(async (u, b) => {
  const r = await fetch("/api" + u, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
  return { status: r.status, body: await r.json().catch(() => null) };
}, url, body);

export function usernameFor(email) {
  return (email.split("@")[0].toLowerCase().replace(/[^a-z0-9_.]/g, "") + "_" + Math.floor(Math.random() * 1e4)).slice(0, 30);
}

/** Register, finish the registration on the test database, log in. Returns the register response. */
export async function signup(page, { name, email, password, username = usernameFor(email) }) {
  const r = await post(page, "/auth/register", { name, username, email, password, confirm: password });
  if (r.status !== 202) return r;
  execFileSync(process.env.PYTHON || `${REPO}/backend/.venv/Scripts/python.exe`, ["-m", "flask", "--app", "run", "confirm-registration", email],
    { cwd: `${REPO}/backend`, env: { ...process.env, ...(process.env.TEST_DB_URL ? { DATABASE_URL: process.env.TEST_DB_URL } : {}) } });
  await post(page, "/auth/login", { login: email, password });
  return r;
}
