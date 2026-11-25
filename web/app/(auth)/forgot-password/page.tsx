"use client";

import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { api } from "@/lib/api";
import { EMAIL_RE } from "@/lib/utils";

export default function ForgotPage() {
  const [email, setEmail] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!EMAIL_RE.test(email.trim())) return setErr("Enter a valid email address");
    setErr("");
    setLoading(true);
    try {
      const r = await api.forgot(email.trim());
      setDone(r.message || "If an account exists for this email, we've sent a link to reset the password.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <h1 className="text-3xl font-bold text-ink">Reset your password</h1>
      <p className="mt-2 text-slate-500">Enter the email you signed up with and we&apos;ll send you a reset link.</p>
      {done ? (
        <div className="mt-8 space-y-5">
          <Alert tone="success" title="Request received">{done}</Alert>
          <p className="text-sm text-slate-500">The link expires in 30 minutes.</p>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="mt-8 space-y-5">
          <Input label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={err} placeholder="you@example.com" />
          <Button type="submit" size="lg" className="w-full" loading={loading}>Send reset link</Button>
        </form>
      )}
      <p className="mt-8 text-center text-sm text-slate-500">
        Remembered it? <Link href="/login/" className="font-semibold text-brand-600 hover:text-brand-700">Back to log in</Link>
      </p>
    </>
  );
}
