"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AlertOctagon, ArrowLeftRight, Globe, HeartPulse, Plus, Printer, Search, ShieldAlert, ShieldQuestion, X } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Alert, EmptyState, SkeletonRows } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { MedicalDisclaimer, RISK, RiskBadge, RiskCard } from "@/components/medicine/risk-card";
import { ExtraFindings } from "@/components/medicine/extra-findings";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem, InteractionReport, RiskLevel } from "@/lib/types";
import { cn } from "@/lib/utils";

type Med = { name: string; generic: string };
const MAX = 20;


/** Search box: catalogue suggestions (brand + generic); Enter adds what was typed. */
function AddMedicine({ onAdd, disabled }: { onAdd: (m: Med) => void; disabled: boolean }) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const dq = useDebounced(q.trim(), 250);
  const { data } = useApi<CatalogItem[]>(open && dq.length >= 2 ? `/catalog?${new URLSearchParams({ q: dq, limit: "8" })}` : null);
  const add = (m: Med) => { if (m.name.trim()) { onAdd(m); setQ(""); setOpen(false); } };
  return (
    <div className="relative">
      <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-slate-400" />
      <input value={q} disabled={disabled} aria-label="Add a medicine" placeholder={disabled ? `Up to ${MAX} medicines` : "Type a brand or generic name, e.g. Napa, warfarin"}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add({ name: q.trim(), generic: "" }); } }}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        className="h-13 w-full rounded-2xl border border-slate-200 bg-white pl-12 pr-4 text-base focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100 disabled:bg-slate-50" />
      {open && dq.length >= 2 && !!data?.length && (
        <ul className="absolute z-10 mt-1 max-h-80 w-full overflow-y-auto rounded-2xl border border-slate-200 bg-white p-1 shadow-lift">
          {data.map((p) => (
            <li key={p.id}><button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => add({ name: p.brand, generic: p.generic })}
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

function MultiCheck() {
  const params = useSearchParams();
  const t = useT();
  const toast = useToast();
  const [meds, setMeds] = useState<Med[]>(() => {
    const start = [params.get("a"), params.get("b"), ...(params.get("add") || "").split(",")];
    return [...new Set(start.map((s) => (s || "").trim()).filter(Boolean))].slice(0, MAX).map((name) => ({ name, generic: "" }));
  });
  const [live, setLive] = useState(true);
  const [report, setReport] = useState<InteractionReport | null>(null);
  const [running, setRunning] = useState(false);

  const add = (m: Med) => {
    if (meds.length >= MAX || meds.some((x) => x.name.toLowerCase() === m.name.toLowerCase())) return;
    setMeds([...meds, m]);
    setReport(null);
  };
  const remove = (name: string) => { setMeds(meds.filter((m) => m.name !== name)); setReport(null); };

  async function run() {
    if (meds.length < 2) return;
    setRunning(true);
    try {
      setReport(await api.report(meds.map((m) => ({ name: m.name, ingredient: m.generic, source: "manual" as const })), live,
        { prescription_ids: [], include_current: false, log: true }));
    } catch (err) { toast.error(err); } finally { setRunning(false); }
  }

  const assessed = useMemo(() => (report?.pairs ?? []).filter((p) => p.assessment)
    .sort((x, y) => y.assessment!.level - x.assessment!.level), [report]);
  const count = (r: RiskLevel) => assessed.filter((p) => p.assessment!.risk === r).length;
  const top: RiskLevel = (["high", "medium", "low", "unknown"] as RiskLevel[]).find((r) => count(r) > 0) ?? "unknown";
  const serious = assessed.filter((p) => ["high", "medium"].includes(p.assessment!.risk));
  const quiet = assessed.filter((p) => !["high", "medium"].includes(p.assessment!.risk));

  return (
    <>
      <PageHeader icon={ArrowLeftRight} eyebrow="Medicines" title="Check interaction"
        description="Add two or more medicines (brand or generic name). Every pair is checked, and each interaction found is explained with its source." />
      <Card className="p-4 sm:p-5">
        <AddMedicine onAdd={add} disabled={meds.length >= MAX} />
        {meds.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {meds.map((m) => (
              <span key={m.name} className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 py-1.5 pl-3.5 pr-1.5 text-sm font-semibold text-brand-800">
                {m.name}
                <button type="button" onClick={() => remove(m.name)} aria-label={`Remove ${m.name}`} className="rounded-full p-0.5 hover:bg-brand-100"><X className="size-4" /></button>
              </span>
            ))}
            <button type="button" onClick={() => { setMeds([]); setReport(null); }} className="px-2 text-sm font-semibold text-brand-600 hover:underline">Clear all</button>
          </div>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-4">
          <Button size="lg" onClick={run} loading={running} disabled={meds.length < 2}><ShieldAlert className="size-4" /> Check interactions</Button>
          <label className="flex cursor-pointer items-start gap-2 text-xs text-slate-600">
            <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} className="mt-0.5 size-3.5 accent-brand-600" />
            <span><Globe className="mr-1 inline size-3.5" />Include the live DDInter and U.S. FDA checks (recommended; takes a few seconds)</span>
          </label>
          <span className="text-xs text-slate-500">{`${meds.length} of ${MAX} medicines`}</span>
        </div>
      </Card>

      <div className="mt-5 space-y-4">
        {running ? <Card className="p-5"><SkeletonRows rows={4} /></Card> : !report ? (
          <Card><EmptyState icon={ShieldQuestion} title={meds.length < 2 ? "Add at least two medicines" : "Ready to check"}>
            Results are graded high, moderate, low or no data. A combination with no data is never shown as safe.
          </EmptyState></Card>
        ) : (
          <>
            <Card className={cn("p-5", top === "high" ? "bg-rose-50" : top === "medium" ? "bg-amber-50" : top === "low" ? "bg-emerald-50/60" : "bg-white")}>
              <div className="flex flex-wrap items-center gap-4">
                <div className={cn("grid size-12 place-items-center rounded-2xl", RISK[top].badge)}>
                  {top === "high" ? <AlertOctagon className="size-6" /> : <ShieldAlert className="size-6" />}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-lg font-bold text-ink">
                    {top === "high" ? "High risk found" : top === "medium" ? "Medium risk found" : top === "low" ? "No significant interaction found" : "Not enough data to check"}
                  </p>
                  <p className="text-sm text-slate-600">{`${report.medicines.length} medicines · ${report.pairs.length} pairs checked`}</p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(["high", "medium", "low", "unknown"] as RiskLevel[]).map((r) => count(r) > 0 && (
                    <span key={r} className={cn("rounded-full px-2.5 py-1 text-xs font-bold", RISK[r].badge)}>{`${count(r)} ${RISK[r].label.toLowerCase()}`}</span>
                  ))}
                </div>
                <Button variant="ghost" size="sm" onClick={() => window.print()} aria-label="Print"><Printer className="size-4" /></Button>
              </div>
              {(top === "high" || top === "medium") && (
                <p className="mt-3 rounded-xl bg-white/70 px-3 py-2 text-sm font-medium text-ink">Talk to your doctor or pharmacist about the combinations marked below before taking them together. Don&apos;t stop or change any medicine on your own.</p>
              )}
              {top === "low" && <p className="mt-3 text-sm text-slate-600">{t("noInteraction")}</p>}
              {report.truncated && <Alert tone="warning" className="mt-3">Only the first 20 medicines were checked. Run smaller groups to check the rest.</Alert>}
              {live && !report.live_checked && <p className="mt-3 text-xs text-slate-500">With this many medicines only the data stored in MediSafe was checked; the live DDInter and U.S. FDA lookups run for shorter lists.</p>}
            </Card>

            {report.safety.length > 0 && (
              <Card>
                <CardHeader icon={<HeartPulse className="size-4.5" />} title="Your allergies and conditions" description="Matched against your profile" />
                <CardBody className="space-y-2">
                  {report.safety.map((w, i) => <Alert key={i} tone={w.kind === "allergy" ? "danger" : "warning"} title={`${w.kind === "allergy" ? "Allergy" : "Condition"}: ${w.brand ?? ""}`}>{w.text}</Alert>)}
                </CardBody>
              </Card>
            )}

            {serious.map((p, i) => <RiskCard key={`${p.a}+${p.b}+${i}`} p={p} />)}

            <ExtraFindings report={report} />

            {quiet.length > 0 && (
              <Card className="p-5">
                <p className="font-semibold text-ink">{serious.length ? "Other pairs" : "All pairs"}</p>
                <ul className="mt-3 divide-y divide-slate-100">
                  {quiet.map((p, i) => (
                    <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
                      <span className="min-w-0 flex-1 font-medium text-ink">{`${p.a} + ${p.b}`}</span>
                      <RiskBadge risk={p.assessment!.risk} />
                      <span className="w-full text-xs text-slate-500">{p.assessment!.reason}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
            {report.unmatched.length > 0 && (
              <Alert tone="neutral" title="Interaction information unavailable for these medicines">
                {report.unmatched.join(", ")}: the active ingredient isn&apos;t known, so they couldn&apos;t be checked. Pick the medicine from the suggestions or type its generic name.
              </Alert>
            )}
            <Button variant="ghost" onClick={() => { setMeds([]); setReport(null); }}><Plus className="size-4" /> New check</Button>
          </>
        )}
      </div>
      <div className="mt-5 space-y-3">
        <p className="text-sm text-slate-500">
          <span>To check your prescriptions together, use the</span>{" "}
          <ButtonLink href="/app/interactions/" variant="ghost" size="sm" className="px-1">Interaction checker</ButtonLink>
        </p>
        <MedicalDisclaimer />
      </div>
    </>
  );
}

export default function CheckInteractionPage() {
  return <Suspense fallback={<SkeletonRows rows={4} />}><MultiCheck /></Suspense>;
}
