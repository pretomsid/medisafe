"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { api } from "@/lib/api";
import { passwordProblem } from "@/lib/utils";

function ResetForm() {
  const token = useSearchParams().get("token") || "";
  const router = useRouter();
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errs, setErrs] = useState<{ pw?: string; confirm?: string }>({});
  const [formError, setFormError] = useState("");
  const [loading, setLoading] = useState(false);

  if (!token) {
    return <Alert tone="warning" title="This link is incomplete">Open the reset link from your email again, or <Link className="underline" href="/forgot-password/">request a new one</Link>.</Alert>;
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const next = { pw: passwordProblem(pw) || undefined, confirm: pw === confirm ? undefined : "Passwords do not match" };
    setErrs(next);
    if (next.pw || next.confirm) return;
    setLoading(true);
    setFormError("");
    try {
      await api.reset(token, pw);
      router.replace("/login/?reset=1");
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Reset failed");
      setLoading(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-5">
      {formError && <Alert tone="danger">{formError}</Alert>}
      <Input label="New password" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} error={errs.pw}
        hint="8+ characters with at least one letter and one number" />
      <Input label="Confirm new password" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} error={errs.confirm} />
      <Button type="submit" size="lg" className="w-full" loading={loading}>Update password</Button>
    </form>
  );
}

export default function ResetPage() {
  return (
    <>
      <h1 className="text-3xl font-bold text-ink">Choose a new password</h1>
      <p className="mt-2 text-slate-500">You&apos;ll use it the next time you log in.</p>
      <div className="mt-8"><Suspense fallback={null}><ResetForm /></Suspense></div>
    </>
  );
}
