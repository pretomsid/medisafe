"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { HeartPulse, Lock, PartyPopper, Phone, UserRound } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Alert, Skeleton } from "@/components/ui/feedback";
import { TagInput } from "@/components/ui/tag-input";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useUser } from "@/lib/hooks";
import type { User } from "@/lib/types";
import { initials } from "@/lib/utils";

const BD_PHONE = /^(\+?88)?01[3-9]\d{8}$/;

function age(dob: string) {
  if (!dob) return null;
  const d = new Date(dob), n = new Date();
  let a = n.getFullYear() - d.getFullYear();
  if (n < new Date(n.getFullYear(), d.getMonth(), d.getDate())) a--;
  return a >= 0 && a < 130 ? a : null;
}

function ProfileForm() {
  const welcome = useSearchParams().get("welcome");
  const { data: user, mutate } = useUser();
  const toast = useToast();
  const [edits, setEdits] = useState<Partial<User>>({});
  const [errs, setErrs] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const f: User | null = user ? { ...user, ...edits } : null;

  if (!f) return <div className="space-y-4"><Skeleton className="h-32" /><Skeleton className="h-96" /></div>;
  const set = <K extends keyof User>(k: K, v: User[K]) => setEdits((e) => ({ ...e, [k]: v }));
  const txt = (k: keyof User) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => set(k, e.target.value as never);
  const a = age(f.dob);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!f) return;
    const v: Record<string, string> = {};
    if (!f.name.trim()) v.name = "Name is required";
    if (f.phone && !BD_PHONE.test(f.phone.replace(/[\s-]/g, ""))) v.phone = "Enter a valid Bangladeshi number, e.g. 01712345678";
    if (f.ecPhone && !BD_PHONE.test(f.ecPhone.replace(/[\s-]/g, ""))) v.ecPhone = "Enter a valid Bangladeshi number";
    if (f.height != null && (f.height < 30 || f.height > 250)) v.height = "30–250 cm";
    if (f.weight != null && (f.weight < 1 || f.weight > 400)) v.weight = "1–400 kg";
    if (f.dob && new Date(f.dob) > new Date()) v.dob = "Date of birth can't be in the future";
    setErrs(v);
    if (Object.keys(v).length) return;
    setSaving(true);
    try {
      const saved = await api.saveProfile(f);
      await mutate(saved, false);
      setEdits({});
      toast.success("Profile saved");
    } catch (err) { toast.error(err); } finally { setSaving(false); }
  }

  const num = (k: "height" | "weight") => (e: React.ChangeEvent<HTMLInputElement>) => set(k, e.target.value === "" ? null : Number(e.target.value));

  return (
    <form onSubmit={save} noValidate>
      <PageHeader title="Your profile" description="Only you can see this. Health details are optional and are used to flag allergy and condition warnings."
        actions={<Button type="submit" loading={saving}>Save changes</Button>} />

      {welcome && (
        <Alert tone="success" className="mb-5" title={<span className="inline-flex items-center gap-2"><PartyPopper className="size-4" /> Welcome to MediSafe, {f.name.split(" ")[0]}!</span>}>
          Add any allergies and long-term conditions now, so MediSafe can warn you when a medicine might not suit you. You can skip this and come back later.
        </Alert>
      )}

      <div className="grid gap-5 lg:grid-cols-[320px_1fr]">
        <Card className="h-fit p-6 text-center">
          <div className="mx-auto grid size-24 place-items-center rounded-full bg-brand-100 font-display text-3xl font-bold text-brand-700">{initials(f.name)}</div>
          <p className="mt-4 text-lg font-semibold text-ink">{f.name}</p>
          <p className="text-sm text-slate-500">{f.email}</p>
          <dl className="mt-6 grid grid-cols-3 gap-2 text-center">
            {[["Age", a ?? "—"], ["Blood", f.blood || "—"], ["BMI", f.height && f.weight ? (f.weight / (f.height / 100) ** 2).toFixed(1) : "—"]].map(([k, v]) => (
              <div key={k as string} className="rounded-2xl bg-canvas py-3"><dt className="text-xs text-slate-400">{k}</dt><dd className="font-semibold text-ink">{v}</dd></div>
            ))}
          </dl>
          <p className="mt-6 flex items-start gap-2 text-left text-xs leading-relaxed text-slate-500">
            <Lock className="mt-0.5 size-3.5 shrink-0" /> Your health details never leave your account. Admins can&apos;t see them.
          </p>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<UserRound className="size-4.5" />} title="Personal information" />
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <Input label="Full name" value={f.name} onChange={txt("name")} error={errs.name} className="sm:col-span-2" />
              <Input label="Date of birth" optional type="date" value={f.dob} onChange={txt("dob")} error={errs.dob} hint={a != null ? `${a} years old` : undefined} />
              <Select label="Gender" optional value={f.gender} onChange={txt("gender")}>
                <option value="">Prefer not to say</option><option>Female</option><option>Male</option><option>Other</option>
              </Select>
              <Input label="Height (cm)" optional type="number" value={f.height ?? ""} onChange={num("height")} error={errs.height} />
              <Input label="Weight (kg)" optional type="number" value={f.weight ?? ""} onChange={num("weight")} error={errs.weight} />
              <Select label="Blood group" optional value={f.blood} onChange={txt("blood")}>
                <option value="">Unknown</option>{["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((b) => <option key={b}>{b}</option>)}
              </Select>
              <Input label="Phone" optional type="tel" value={f.phone} onChange={txt("phone")} error={errs.phone} placeholder="01XXXXXXXXX" />
            </CardBody>
          </Card>

          <Card>
            <CardHeader icon={<HeartPulse className="size-4.5" />} title="Health information" description="Used only to screen your medicines. Press Enter after each item." />
            <CardBody className="space-y-5">
              <TagInput label="Known allergies" value={f.allergies} onChange={(v) => set("allergies", v)} placeholder="e.g. Penicillin"
                suggestions={["Penicillin", "Sulfa", "NSAIDs", "Aspirin", "Cephalosporin", "Iodine"]} />
              <TagInput label="Medical & chronic conditions" value={f.conditions} onChange={(v) => set("conditions", v)} placeholder="e.g. Hypertension"
                suggestions={["Hypertension", "Diabetes", "Asthma", "Kidney disease", "Liver disease", "Pregnancy", "Peptic ulcer"]} />
              <p className="text-sm text-slate-500">Current medicines are managed on the <a href="/app/medicines/" className="font-medium text-brand-600 hover:underline">My medicines</a> page.</p>
            </CardBody>
          </Card>

          <Card>
            <CardHeader icon={<Phone className="size-4.5" />} title="Emergency contact" />
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <Input label="Name" optional value={f.ecName} onChange={txt("ecName")} />
              <Input label="Phone" optional type="tel" value={f.ecPhone} onChange={txt("ecPhone")} error={errs.ecPhone} />
            </CardBody>
          </Card>
          <div className="flex justify-end"><Button type="submit" loading={saving}>Save changes</Button></div>
        </div>
      </div>
    </form>
  );
}

export default function ProfilePage() {
  return <Suspense fallback={<Skeleton className="h-96" />}><ProfileForm /></Suspense>;
}
