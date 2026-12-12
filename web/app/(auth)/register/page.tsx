"use client";

import Link from "next/link";
import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Check, MailCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { api, ApiError } from "@/lib/api";
import { cn, EMAIL_RE, passwordProblem } from "@/lib/utils";

type Form = { name: string; username: string; email: string; password: string; confirm: string };
const USERNAME_RE = /^[a-z0-9_.]{3,30}$/;

function validate(f: Form): Partial<Form> {
  return {
    name: f.name.trim() ? (f.name.length > 120 ? "Name is too long" : undefined) : "Enter your full name",
    username: USERNAME_RE.test(f.username.trim().toLowerCase()) ? undefined : "3 to 30 characters: letters, numbers, dot or underscore",
    email: EMAIL_RE.test(f.email.trim()) ? undefined : "Enter a valid email address",
    password: passwordProblem(f.password) || undefined,
    confirm: f.confirm && f.confirm === f.password ? undefined : "Passwords do not match",
  };
}

/** Six boxes for the emailed code; typing moves on, pasting fills them all. */
function CodeBoxes({ value, onChange, disabled }: { value: string; onChange: (v: string) => void; disabled: boolean }) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  const digits = value.padEnd(6, " ").slice(0, 6).split("");
  const put = (i: number, raw: string) => {
    const d = raw.replace(/\D/g, "");
    if (d.length > 1) {                                    // pasted the whole code
      onChange(d.slice(0, 6));
      refs.current[Math.min(d.length, 6) - 1]?.focus();
      return;
    }
    const next = digits.slice();
    next[i] = d || " ";
    onChange(next.join("").replace(/\s+$/, ""));
    if (d && i < 5) refs.current[i + 1]?.focus();
  };
  return (
    <div className="flex justify-center gap-2 sm:gap-3" role="group" aria-label="Verification code">
      {digits.map((d, i) => (
        <input key={i} ref={(el) => { refs.current[i] = el; }} value={d.trim()} disabled={disabled} inputMode="numeric"
          autoComplete={i === 0 ? "one-time-code" : "off"} aria-label={`Digit ${i + 1}`} maxLength={6}
          onChange={(e) => put(i, e.target.value)}
          onKeyDown={(e) => { if (e.key === "Backspace" && !d.trim() && i > 0) refs.current[i - 1]?.focus(); }}
          onFocus={(e) => e.target.select()}
          className="h-14 w-11 rounded-2xl border border-slate-200 bg-white text-center text-2xl font-bold text-ink focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100 sm:w-12" />
      ))}
    </div>
  );
}

function VerifyStep({ email, masked, expiresIn, resendIn, onBack }: { email: string; masked: string; expiresIn: number; resendIn: number; onBack: () => void }) {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");
  const [expiresAt, setExpiresAt] = useState(() => Date.now() + expiresIn * 1000);
  const [resendAt, setResendAt] = useState(() => Date.now() + resendIn * 1000);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  const left = Math.max(0, Math.round((expiresAt - now) / 1000));
  const wait = Math.max(0, Math.round((resendAt - now) / 1000));

  async function verify(e?: React.FormEvent) {
    e?.preventDefault();
    if (code.length !== 6) return setErr("Enter the 6-digit code from the email.");
    setBusy(true);
    setErr("");
    try {
      await api.verifyEmail(email, code);
      router.replace("/app/profile/?welcome=1");
    } catch (x) {
      setErr(x instanceof Error ? x.message : "Verification failed");
      setCode("");
      setBusy(false);
    }
  }

  async function resend() {
    setErr("");
    setNote("");
    try {
      const r = await api.resendOtp(email);
      setResendAt(Date.now() + r.resend_in * 1000);
      setExpiresAt(Date.now() + (r.expires_in ?? 300) * 1000);
      setNote("A new code is on its way. The previous code no longer works.");
    } catch (x) {
      const s = x instanceof ApiError ? Number(x.data.resend_in || 0) : 0;
      if (s) setResendAt(Date.now() + s * 1000);
      setErr(x instanceof Error ? x.message : "Couldn't send a new code");
    }
  }

  return (
    <>
      <div className="grid size-14 place-items-center rounded-2xl bg-brand-50 text-brand-600"><MailCheck className="size-7" /></div>
      <h1 className="mt-5 text-3xl font-bold text-ink">Check your email</h1>
      <p className="mt-2 text-slate-500"><span>We sent a 6-digit code to</span> <b className="text-ink">{masked}</b>. <span>Enter it to finish creating your account.</span></p>
      <form onSubmit={verify} noValidate className="mt-8 space-y-5">
        {err && <Alert tone="danger">{err}</Alert>}
        {note && <Alert tone="success">{note}</Alert>}
        <CodeBoxes value={code} onChange={setCode} disabled={busy} />
        <p className={cn("text-center text-sm", left ? "text-slate-500" : "font-medium text-rose-600")}>
          {left ? `The code expires in ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` : "The code has expired. Ask for a new one."}
        </p>
        <Button type="submit" size="lg" className="w-full" loading={busy} disabled={code.length !== 6}>Verify and create account</Button>
        <div className="flex items-center justify-between text-sm">
          <button type="button" onClick={onBack} className="font-medium text-slate-500 hover:text-ink">Change details</button>
          <button type="button" onClick={resend} disabled={wait > 0} className="font-semibold text-brand-600 hover:text-brand-700 disabled:text-slate-400">
            {wait > 0 ? `Resend code in ${wait}s` : "Resend code"}
          </button>
        </div>
        <p className="text-center text-xs leading-relaxed text-slate-400">Didn&apos;t get it? Check your spam folder. The code is only valid for a few minutes.</p>
      </form>
    </>
  );
}

function RegisterInner() {
  const params = useSearchParams();
  const [f, setF] = useState<Form>({ name: "", username: "", email: "", password: "", confirm: "" });
  const [touched, setTouched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [formError, setFormError] = useState("");
  // ?verify=<email>: came from the login page with a registration that still needs its code
  const resume = params.get("verify");
  const [pending, setPending] = useState<{ email: string; masked: string; expiresIn: number; resendIn: number } | null>(
    resume ? { email: resume, masked: params.get("masked") || resume, expiresIn: 0, resendIn: 0 } : null);
  const errs = touched ? validate(f) : {};
  const set = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  const rules = [
    { ok: f.password.length >= 8, t: "8+ characters" },
    { ok: /[A-Za-z]/.test(f.password), t: "A letter" },
    { ok: /\d/.test(f.password), t: "A number" },
  ];

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (Object.values(validate(f)).some(Boolean)) return;
    setLoading(true);
    setFormError("");
    try {
      const r = await api.register({ name: f.name.trim(), username: f.username.trim().toLowerCase(), email: f.email.trim(), password: f.password, confirm: f.confirm });
      setPending({ email: r.email, masked: r.email_masked, expiresIn: r.expires_in, resendIn: r.resend_in });
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  if (pending) return <VerifyStep {...pending} onBack={() => setPending(null)} />;

  return (
    <>
      <h1 className="text-3xl font-bold text-ink">Create account</h1>
      <p className="mt-2 text-slate-500">Free, private, and takes under a minute. We&apos;ll email you a code to confirm your address.</p>
      <form onSubmit={submit} noValidate className="mt-8 space-y-4">
        {formError && <Alert tone="danger">{formError}</Alert>}
        <Input label="Full name" autoComplete="name" value={f.name} onChange={set("name")} error={errs.name} />
        <Input label="Username" autoComplete="username" value={f.username} onChange={set("username")} error={errs.username} placeholder="e.g. rina_akter"
          hint="You can log in with your username or your email." />
        <Input label="Email" type="email" autoComplete="email" value={f.email} onChange={set("email")} error={errs.email} placeholder="you@example.com" />
        <div>
          <Input label="Password" type="password" autoComplete="new-password" value={f.password} onChange={set("password")} error={errs.password} />
          <ul className="mt-2 flex flex-wrap gap-2" aria-label="Password requirements">
            {rules.map((r) => (
              <li key={r.t} className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium",
                r.ok ? "bg-teal-50 text-teal-700" : "bg-slate-100 text-slate-500")}>
                <Check className={cn("size-3", !r.ok && "opacity-40")} strokeWidth={3} /> {r.t}
              </li>
            ))}
          </ul>
        </div>
        <Input label="Confirm password" type="password" autoComplete="new-password" value={f.confirm} onChange={set("confirm")} error={errs.confirm} />
        <Button type="submit" size="lg" className="w-full" loading={loading}>Create account</Button>
        <p className="text-center text-xs leading-relaxed text-slate-400">
          You can add health details like allergies and conditions afterwards. They&apos;re optional.
        </p>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Already have an account? <Link href="/login/" className="font-semibold text-brand-600 hover:text-brand-700">Log in</Link>
      </p>
    </>
  );
}

export default function RegisterPage() {
  return <Suspense fallback={null}><RegisterInner /></Suspense>;
}
