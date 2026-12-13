"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { api, ApiError } from "@/lib/api";

function safeNext(n: string | null) {
  return n && n.startsWith("/") && !n.startsWith("//") ? n : "/app/";
}

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<{ email?: string; password?: string }>({});
  const [formError, setFormError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const errs = {
      email: email.trim().length >= 3 ? undefined : "Enter your email or username",
      password: password ? undefined : "Enter your password",
    };
    setErrors(errs);
    if (errs.email || errs.password) return;
    setLoading(true);
    setFormError("");
    try {
      await api.login(email.trim(), password);
      router.replace(safeNext(params.get("next")));
    } catch (err) {
      if (err instanceof ApiError && err.data.unverified) {       // registration still waiting for its email code
        const q = new URLSearchParams({ verify: String(err.data.email), masked: String(err.data.email_masked || "") });
        router.replace(`/register/?${q}`);
        return;
      }
      setFormError(err instanceof Error ? err.message : "Login failed");
      setLoading(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-5">
      {params.get("reset") && <Alert tone="success">Password updated. Log in with your new password.</Alert>}
      {formError && <Alert tone="danger">{formError}</Alert>}
      <Input label="Email or username" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} placeholder="you@example.com or your username" />
      <div>
        <Input label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} error={errors.password} />
        <div className="mt-2 text-right">
          <Link href="/forgot-password/" className="text-sm font-medium text-brand-600 hover:text-brand-700">Forgot password?</Link>
        </div>
      </div>
      <Button type="submit" size="lg" className="w-full" loading={loading}>Log in</Button>
    </form>
  );
}

export default function LoginPage() {
  return (
    <>
      <h1 className="text-3xl font-bold text-ink">Welcome back</h1>
      <p className="mt-2 text-slate-500">Log in to see your prescriptions and today&apos;s schedule.</p>
      <div className="mt-8">
        <Suspense fallback={null}><LoginForm /></Suspense>
      </div>
      <p className="mt-8 text-center text-sm text-slate-500">
        New to MediSafe? <Link href="/register/" className="font-semibold text-brand-600 hover:text-brand-700">Create an account</Link>
      </p>
    </>
  );
}
