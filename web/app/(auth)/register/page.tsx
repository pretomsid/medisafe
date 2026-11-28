"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { api } from "@/lib/api";
import { cn, EMAIL_RE, passwordProblem } from "@/lib/utils";

type Form = { name: string; email: string; password: string; confirm: string };

function validate(f: Form): Partial<Form> {
  return {
    name: f.name.trim() ? (f.name.length > 120 ? "Name is too long" : undefined) : "Enter your full name",
    email: EMAIL_RE.test(f.email.trim()) ? undefined : "Enter a valid email address",
    password: passwordProblem(f.password) || undefined,
    confirm: f.confirm && f.confirm === f.password ? undefined : "Passwords do not match",
  };
}

export default function RegisterPage() {
  const router = useRouter();
  const [f, setF] = useState<Form>({ name: "", email: "", password: "", confirm: "" });
  const [touched, setTouched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [formError, setFormError] = useState("");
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
      await api.register({ name: f.name.trim(), email: f.email.trim(), password: f.password });
      router.replace("/app/profile/?welcome=1");
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Registration failed");
      setLoading(false);
    }
  }

  return (
    <>
      <h1 className="text-3xl font-bold text-ink">Create account</h1>
      <p className="mt-2 text-slate-500">Free, private, and takes under a minute.</p>
      <form onSubmit={submit} noValidate className="mt-8 space-y-4">
        {formError && <Alert tone="danger">{formError}</Alert>}
        <Input label="Full name" autoComplete="name" value={f.name} onChange={set("name")} error={errs.name} />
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
