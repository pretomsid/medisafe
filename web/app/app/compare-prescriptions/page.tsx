"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, GitCompareArrows, Minus, Plus, RefreshCw, Equal } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { ButtonLink } from "@/components/ui/button";
import { Select } from "@/components/ui/field";
import { Alert, Disclaimer, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { useApi } from "@/lib/hooks";
import type { ComparisonResult, DraftItem, PrescriptionList } from "@/lib/types";
import { cn, fmtDate } from "@/lib/utils";

const LABEL: Record<string, string> = {
  strength: "Strength", dose: "Dose", frequency: "Frequency", duration_days: "Duration", meal: "Meal timing", instructions: "Instructions",
};
const show = (field: string, v: unknown) =>
  v === null || v === undefined || v === "" ? "not specified" : field === "duration_days" ? `${v} days` : field === "meal" ? `${v} meal` : String(v);

function Line({ i }: { i: DraftItem }) {
  return (
    <div>
      <p className="font-semibold text-ink">{i.name} <span className="font-normal text-slate-500">{i.strength}</span></p>
      <p className="text-xs text-slate-500">{[i.generic, i.frequency, i.duration_days ? `${i.duration_days} days` : ""].filter(Boolean).join(" · ")}</p>
    </div>
  );
}

function Group({ title, icon: Icon, tone, count, children }: { title: string; icon: React.ComponentType<{ className?: string }>; tone: string; count: number; children: React.ReactNode }) {
  return (
    <Card className="overflow-hidden">
      <div className={cn("flex items-center gap-2 px-5 py-3 text-sm font-semibold", tone)}>
        <Icon className="size-4" /> {title} <span className="ml-auto rounded-full bg-white/70 px-2 text-xs">{count}</span>
      </div>
      <div className="divide-y divide-slate-100">{count ? children : <p className="px-5 py-4 text-sm text-slate-400">None</p>}</div>
    </Card>
  );
}

function CompareInner() {
  const p = useSearchParams();
  const router = useRouter();
  const [a, setA] = useState(p.get("a") || "");
  const [b, setB] = useState(p.get("b") || "");
  const list = useApi<PrescriptionList>("/prescriptions");
  const ready = a && b && a !== b;
  const { data, error, mutate } = useApi<ComparisonResult>(ready ? `/prescriptions/compare?a=${a}&b=${b}` : null);

  const opts = list.data?.prescriptions ?? [];
  const pick = (which: "a" | "b", v: string) => {
    if (which === "a") setA(v); else setB(v);
    const q = new URLSearchParams({ a: which === "a" ? v : a, b: which === "b" ? v : b });
    router.replace(`/app/compare-prescriptions/?${q}`, { scroll: false });
  };

  if (list.data && opts.length < 2) {
    return (
      <>
        <PageHeader eyebrow="Prescriptions" title="Compare prescriptions" />
        <Card><EmptyState icon={GitCompareArrows} title="You need at least two confirmed prescriptions" action={<ButtonLink href="/app/upload/">Upload a prescription</ButtonLink>}>
          Compare an old and a new prescription to see what changed.
        </EmptyState></Card>
      </>
    );
  }

  return (
    <>
      <PageHeader eyebrow="Prescriptions" title="Compare prescriptions" description="See what was added, removed or changed between two prescriptions." />
      <Card className="mb-5 grid items-end gap-3 p-5 md:grid-cols-[1fr_auto_1fr]">
        <Select label="Earlier prescription" value={a} onChange={(e) => pick("a", e.target.value)}>
          <option value="">Choose…</option>
          {opts.map((o) => <option key={o.id} value={o.id} disabled={String(o.id) === b}>{o.title} · {fmtDate(o.rx_date)}</option>)}
        </Select>
        <ArrowRight className="mx-auto mb-3 hidden size-5 text-slate-400 md:block" />
        <Select label="Later prescription" value={b} onChange={(e) => pick("b", e.target.value)}>
          <option value="">Choose…</option>
          {opts.map((o) => <option key={o.id} value={o.id} disabled={String(o.id) === a}>{o.title} · {fmtDate(o.rx_date)}</option>)}
        </Select>
      </Card>

      {!ready ? (
        <Card><EmptyState icon={GitCompareArrows} title="Choose two prescriptions">Pick the earlier one on the left and the later one on the right.</EmptyState></Card>
      ) : error ? <ErrorState error={error} onRetry={() => mutate()} /> : !data ? <Skeleton className="h-80" /> : (
        <div className="space-y-5">
          <div className="grid gap-5 lg:grid-cols-2">
            <Group title="Added" icon={Plus} tone="bg-teal-50 text-teal-800" count={data.added.length}>
              {data.added.map((i, k) => <div key={k} className="px-5 py-3"><Line i={i} /></div>)}
            </Group>
            <Group title="Removed" icon={Minus} tone="bg-rose-50 text-rose-800" count={data.removed.length}>
              {data.removed.map((i, k) => <div key={k} className="px-5 py-3"><Line i={i} /></div>)}
            </Group>
          </div>
          <Group title="Changed" icon={RefreshCw} tone="bg-amber-50 text-amber-900" count={data.changed.length}>
            {data.changed.map((c, k) => (
              <div key={k} className="px-5 py-4">
                <p className="font-semibold text-ink">{c.after.name} {c.after.name !== c.before.name && <span className="font-normal text-slate-500">(was {c.before.name})</span>}</p>
                <ul className="mt-2 space-y-1.5">
                  {c.changes.map((d) => (
                    <li key={d.field} className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="w-28 shrink-0 text-slate-500">{LABEL[d.field] ?? d.field}</span>
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600 line-through decoration-slate-400">{show(d.field, d.before)}</span>
                      <ArrowRight className="size-3.5 text-slate-400" />
                      <span className="rounded-md bg-amber-100 px-2 py-0.5 font-medium text-amber-900">{show(d.field, d.after)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </Group>
          <Group title="Unchanged" icon={Equal} tone="bg-slate-50 text-slate-700" count={data.unchanged.length}>
            {data.unchanged.map((u, k) => <div key={k} className="px-5 py-3"><Line i={u.after} /></div>)}
          </Group>
          <Alert tone="info">{data.note} Medicines are matched by generic name and dosage form, or by name if they aren&apos;t in the catalogue.</Alert>
          <Disclaimer>These differences are not a medical recommendation. Verify prescription changes with the prescribing clinician.</Disclaimer>
        </div>
      )}
    </>
  );
}

export default function ComparePrescriptionsPage() {
  return <Suspense fallback={<Skeleton className="h-80" />}><CompareInner /></Suspense>;
}
