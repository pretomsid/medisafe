"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AlertOctagon, ArrowLeftRight, Globe, HeartPulse, Search, ShieldAlert, ShieldQuestion, X } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Alert, Disclaimer, EmptyState, SkeletonRows } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { PairCard } from "@/components/medicine/interaction-cards";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem, InteractionReport } from "@/lib/types";
import { cn } from "@/lib/utils";

type Pick = { name: string; generic: string };

/** One medicine box: type a brand or generic name; catalogue suggestions fill in the ingredient. */
function MedicineBox({ label, value, onChange }: { label: string; value: Pick; onChange: (v: Pick) => void }) {
  const [open, setOpen] = useState(false);
  const dq = useDebounced(value.name.trim(), 250);
  const { data } = useApi<CatalogItem[]>(open && dq.length >= 2 ? `/catalog?${new URLSearchParams({ q: dq, limit: "6" })}` : null);
  return (
    <div className="relative">
      <label className="mb-1.5 block text-sm font-semibold text-ink">{label}</label>
      <div className="relative">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4.5 -translate-y-1/2 text-slate-400" />
        <input value={value.name} aria-label={label} placeholder="Brand or generic name, e.g. Napa"
          onChange={(e) => { onChange({ name: e.target.value, generic: "" }); setOpen(true); }}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          className="h-12 w-full rounded-2xl border border-slate-200 bg-white pl-10 pr-10 text-base focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100" />
        {value.name && (
          <button type="button" onClick={() => onChange({ name: "", generic: "" })} aria-label={`Clear ${label}`}
            className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-1 text-slate-400 hover:bg-slate-100"><X className="size-4" /></button>
        )}
      </div>
      {value.generic && <p className="mt-1 text-xs text-slate-500">{`Contains: ${value.generic}`}</p>}
      {open && dq.length >= 2 && !!data?.length && (
        <ul className="absolute z-10 mt-1 w-full rounded-2xl border border-slate-200 bg-white p-1 shadow-lift">
          {data.map((p) => (
            <li key={p.id}><button type="button" onMouseDown={(e) => e.preventDefault()}
              onClick={() => { onChange({ name: p.brand, generic: p.generic }); setOpen(false); }}
              className="w-full rounded-xl px-3 py-2 text-left hover:bg-brand-50">
              <p className="text-sm font-semibold">{p.brand} <span className="font-normal text-slate-500">{p.strength} {p.form}</span></p>
              <p className="text-xs text-slate-500">{p.generic}</p>
            </button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

function TwoMedicineCheck() {
  const params = useSearchParams();
  const t = useT();
  const toast = useToast();
  const [a, setA] = useState<Pick>({ name: params.get("a") || "", generic: "" });
  const [b, setB] = useState<Pick>({ name: params.get("b") || "", generic: "" });
  const [live, setLive] = useState(true);
  const [report, setReport] = useState<InteractionReport | null>(null);
  const [running, setRunning] = useState(false);
  const ready = a.name.trim().length >= 2 && b.name.trim().length >= 2;

  async function run(e?: React.FormEvent) {
    e?.preventDefault();
    if (!ready) return;
    setRunning(true);
    try {
      setReport(await api.report([a, b].map((m) => ({ name: m.name.trim(), ingredient: m.generic, source: "manual" as const })), live,
        { prescription_ids: [], include_current: false, log: true }));
    } catch (err) { toast.error(err); } finally { setRunning(false); }
  }

  const found = report?.pairs.filter((p) => p.category !== "unknown") ?? [];
  const none = report?.pairs.filter((p) => p.category === "unknown") ?? [];

  return (
    <>
      <PageHeader icon={ArrowLeftRight} eyebrow="Medicines" title="Check interaction"
        description="Enter two medicines (brand or generic name) to see whether they interact with each other." />
      <div className="grid gap-5 lg:grid-cols-[400px_1fr]">
        <div className="space-y-5">
          <Card>
            <CardBody>
              <form onSubmit={run} className="space-y-4">
                <MedicineBox label="First medicine" value={a} onChange={(v) => { setA(v); setReport(null); }} />
                <MedicineBox label="Second medicine" value={b} onChange={(v) => { setB(v); setReport(null); }} />
                <label className="flex cursor-pointer items-start gap-2 text-xs text-slate-600">
                  <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} className="mt-0.5 size-3.5 accent-brand-600" />
                  <span><Globe className="mr-1 inline size-3.5" />Include the live DDInter and U.S. FDA checks (recommended; takes a few seconds)</span>
                </label>
                <Button type="submit" className="w-full" size="lg" loading={running} disabled={!ready}><ShieldAlert className="size-4" /> Check interaction</Button>
              </form>
            </CardBody>
          </Card>
          <p className="text-sm text-slate-500">
            <span>To check more than two medicines, or your prescriptions together, use the</span>{" "}
            <ButtonLink href="/app/interactions/" variant="ghost" size="sm" className="px-1">Interaction checker</ButtonLink>
          </p>
          <Disclaimer />
        </div>

        <div className="space-y-4">
          {running ? <Card className="p-5"><SkeletonRows rows={3} /></Card> : !report ? (
            <Card><EmptyState icon={ShieldQuestion} title="Enter two medicines">
              Results are graded high, moderate, low or no data. A combination with no data is never shown as safe.
            </EmptyState></Card>
          ) : (
            <>
              <Card className={cn("p-5", report.level === "high" ? "bg-rose-50" : report.level === "moderate" ? "bg-amber-50" : "bg-white")}>
                <div className="flex items-center gap-4">
                  <div className={cn("grid size-12 place-items-center rounded-2xl",
                    report.level === "high" ? "bg-rose-600 text-white" : report.level === "moderate" ? "bg-amber-400 text-amber-950" : "bg-slate-100 text-slate-600")}>
                    {report.level === "high" ? <AlertOctagon className="size-6" /> : <ShieldAlert className="size-6" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-lg font-bold text-ink">
                      {report.level === "high" ? "Serious interaction recorded" : report.level === "moderate" ? "Interaction to review" : report.level === "low" ? "Minor interaction recorded" : "No known interaction found"}
                    </p>
                    <p className="text-sm text-slate-600">{`${a.name.trim()} + ${b.name.trim()}`}</p>
                  </div>
                </div>
                {report.level === "none" && <p className="mt-3 text-sm text-slate-600">{t("noInteraction")}</p>}
              </Card>

              {report.safety.length > 0 && (
                <Card>
                  <CardHeader icon={<HeartPulse className="size-4.5" />} title="Your allergies and conditions" description="Matched against your profile" />
                  <CardBody className="space-y-2">
                    {report.safety.map((w, i) => <Alert key={i} tone={w.kind === "allergy" ? "danger" : "warning"} title={`${w.kind === "allergy" ? "Allergy" : "Condition"}: ${w.brand ?? ""}`}>{w.text}</Alert>)}
                  </CardBody>
                </Card>
              )}

              {found.map((p, i) => <PairCard key={i} p={p} />)}

              {none.length > 0 && found.length === 0 && (
                <Card className="p-5">
                  <p className="font-semibold text-ink">No interaction record</p>
                  <p className="mt-1 text-sm text-slate-500">{t("noInteraction")}</p>
                </Card>
              )}
              {report.unmatched.length > 0 && (
                <Alert tone="neutral" title="Interaction information unavailable for these medicines">
                  {report.unmatched.join(", ")}: the active ingredient isn&apos;t known, so they couldn&apos;t be checked. Pick the medicine from the suggestions or type its generic name.
                </Alert>
              )}
            </>
          )}
        </div>
      </div>
    </>
  );
}

export default function CheckInteractionPage() {
  return <Suspense fallback={<SkeletonRows rows={4} />}><TwoMedicineCheck /></Suspense>;
}
