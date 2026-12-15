"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertOctagon, FileText, Globe, HeartPulse, Pill, Plus, ShieldAlert, ShieldQuestion, X,
} from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Badge, Disclaimer, EmptyState, SEVERITY, SkeletonRows } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useApi, useMeds } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { InteractionReport, PrescriptionList } from "@/lib/types";
import { cn, fmtDate } from "@/lib/utils";
import { ExtraFindings } from "@/components/medicine/extra-findings";
import { ManualAdd, PairCard, UnmatchedPanel, reportCounts } from "@/components/medicine/interaction-cards";
import { MedicalDisclaimer } from "@/components/medicine/risk-card";

function Checker() {
  const params = useSearchParams();
  const t = useT();
  const toast = useToast();
  const rxList = useApi<PrescriptionList>("/prescriptions");
  const meds = useMeds();
  const [includeCurrent, setIncludeCurrent] = useState(true);
  const [rxIds, setRxIds] = useState<number[]>([]);
  const [manual, setManual] = useState<{ name: string; generic: string }[]>(() =>
    (params.get("add") || "").split(",").map((s) => s.trim()).filter(Boolean).slice(0, 10).map((name) => ({ name, generic: "" })));
  const [live, setLive] = useState(true);
  const [report, setReport] = useState<InteractionReport | null>(null);
  const [running, setRunning] = useState(false);

  const currentCount = meds.data?.filter((m) => m.status !== "Previous").length ?? 0;
  const ready = (includeCurrent && currentCount > 0) || rxIds.length > 0 || manual.length > 0;

  async function run(list = manual) {
    setRunning(true);
    try {
      setReport(await api.report(list.map((m) => ({ name: m.name, ingredient: m.generic, source: "manual" as const })), live,
        { prescription_ids: rxIds, include_current: includeCurrent, log: true }));
    } catch (e) { toast.error(e); } finally { setRunning(false); }
  }

  /** the patient typed the active ingredient of a medicine that couldn't be matched: check again with it */
  function withIngredient(name: string, generic: string) {
    const key = name.toLowerCase();
    const next = manual.some((m) => m.name.toLowerCase() === key)
      ? manual.map((m) => (m.name.toLowerCase() === key ? { ...m, generic } : m))
      : [...manual, { name, generic }];
    setManual(next);
    void run(next);
  }

  const groups = useMemo(() => {
    if (!report) return null;
    const found = report.pairs.filter((p) => p.category !== "unknown").sort((a, b) => SEVERITY[b.category].rank - SEVERITY[a.category].rank);
    return { found, none: report.pairs.filter((p) => p.category === "unknown") };
  }, [report]);

  return (
    <>
      <PageHeader icon={ShieldAlert} eyebrow="Safety" title="Interaction checker" description="Combine medicines from several prescriptions, your current list and any you add, then check them together." />
      <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
        <div className="space-y-5">
          <Card>
            <CardHeader icon={<Pill className="size-4.5" />} title="What to check" />
            <CardBody className="space-y-4">
              <label className="flex cursor-pointer items-center gap-3 rounded-2xl border border-slate-200 p-3 text-sm">
                <input type="checkbox" checked={includeCurrent} onChange={(e) => setIncludeCurrent(e.target.checked)} className="size-4 accent-brand-600" />
                <span className="flex-1"><span className="font-semibold text-ink">My current medicines</span><span className="block text-xs text-slate-500">{currentCount} medicines</span></span>
              </label>
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Prescriptions</p>
                {!rxList.data ? <SkeletonRows rows={2} /> : !rxList.data.prescriptions.length ? (
                  <p className="text-sm text-slate-500">No confirmed prescriptions yet.</p>
                ) : (
                  <ul className="max-h-64 space-y-2 overflow-y-auto">
                    {rxList.data.prescriptions.map((p) => (
                      <li key={p.id}>
                        <label className="flex cursor-pointer items-start gap-3 rounded-2xl border border-slate-200 p-3 text-sm has-[:checked]:border-brand-300 has-[:checked]:bg-brand-50/50">
                          <input type="checkbox" checked={rxIds.includes(p.id)} className="mt-0.5 size-4 accent-brand-600"
                            onChange={(e) => setRxIds(e.target.checked ? [...rxIds, p.id].slice(0, 10) : rxIds.filter((x) => x !== p.id))} />
                          <span className="min-w-0 flex-1">
                            <span className="flex items-center gap-1.5 font-semibold text-ink"><FileText className="size-3.5 text-slate-400" /><span className="truncate">{p.title}</span></span>
                            <span className="block truncate text-xs text-slate-500">{fmtDate(p.rx_date)} · {p.medicines?.join(", ")}</span>
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Add medicines</p>
                <ManualAdd onAdd={(name, generic) => !manual.some((m) => m.name.toLowerCase() === name.toLowerCase()) && setManual([...manual, { name, generic }].slice(0, 10))} />
                {manual.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {manual.map((m) => (
                      <span key={m.name} className="inline-flex items-center gap-1 rounded-full bg-brand-50 py-1 pl-2.5 pr-1 text-sm font-medium text-brand-700">
                        {m.name}
                        <button onClick={() => setManual(manual.filter((x) => x !== m))} className="rounded-full p-0.5 hover:bg-brand-100" aria-label={`Remove ${m.name}`}><X className="size-3.5" /></button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
              <label className="flex cursor-pointer items-start gap-2 text-xs text-slate-600">
                <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} className="mt-0.5 size-3.5 accent-brand-600" />
                <span><Globe className="mr-1 inline size-3.5" />Include the live DDInter and U.S. FDA checks (recommended; takes a few seconds)</span>
              </label>
              <Button className="w-full" size="lg" onClick={() => run()} loading={running} disabled={!ready}><ShieldAlert className="size-4" /> Check interactions</Button>
            </CardBody>
          </Card>
          <Disclaimer />
          <MedicalDisclaimer />
        </div>

        <div className="space-y-4">
          {!report ? (
            <Card><EmptyState icon={ShieldQuestion} title="Choose medicines and run a check">
              Results are graded high, moderate, low or no data. A combination with no data is never shown as safe.
            </EmptyState></Card>
          ) : (
            <>
              <Card className={cn("p-5", report.level === "high" ? "bg-rose-50" : report.level === "moderate" ? "bg-amber-50" : "bg-white")}>
                <div className="flex flex-wrap items-center gap-4">
                  <div className={cn("grid size-12 place-items-center rounded-2xl",
                    report.level === "high" ? "bg-rose-600 text-white" : report.level === "moderate" ? "bg-amber-400 text-amber-950" : "bg-slate-100 text-slate-600")}>
                    {report.level === "high" ? <AlertOctagon className="size-6" /> : <ShieldAlert className="size-6" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-lg font-bold text-ink">
                      {report.level === "high" ? "Serious findings to discuss" : report.level === "moderate" ? "Findings to review" : report.level === "low" ? "Minor findings" : "No known interactions found"}
                    </p>
                    <p className="text-sm text-slate-600">{reportCounts(report)} · {fmtDate(report.checked_at)}</p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(["high", "duplicate", "class_duplicate", "moderate", "ungraded", "low", "documented", "unknown"] as const).map((k) => (report.counts[k] ?? 0) > 0 && (
                      <Badge key={k} tone={SEVERITY[k].tone}>{report.counts[k]} {SEVERITY[k].label.toLowerCase()}</Badge>
                    ))}
                    {!!report.dose_checks?.filter((c) => c.over).length && <Badge tone="rose">{report.dose_checks.filter((c) => c.over).length} above daily maximum</Badge>}
                    {!!report.combinations?.length && <Badge tone="rose">{report.combinations.length} combined risk</Badge>}
                    {!!report.food?.length && <Badge tone="amber">{report.food.length} food / drink</Badge>}
                  </div>
                </div>
                {report.level === "none" && <p className="mt-3 text-sm text-slate-600">{t("noInteraction")}</p>}
                {report.unmatched.length > 0 && <div className="mt-3"><UnmatchedPanel report={report} onIngredient={withIngredient} busy={running} /></div>}
                {report.truncated && <Alert tone="warning" className="mt-3">Only the first 20 medicines were checked. Run smaller groups to check the rest.</Alert>}
              </Card>

              {!!report.repeats?.length && (
                <Card>
                  <CardHeader icon={<FileText className="size-4.5" />} title="Listed more than once" description="The same medicine appears in several of the lists you checked" />
                  <CardBody className="space-y-2">
                    {report.repeats.map((r) => (
                      <Alert key={r.name} tone="warning" title={r.name}>
                        Appears in: {r.origins.join(" · ")}. Make sure you aren&apos;t taking it twice. If both prescriptions are current, ask your doctor or pharmacist which one to follow.
                      </Alert>
                    ))}
                  </CardBody>
                </Card>
              )}

              {report.safety.length > 0 && (
                <Card>
                  <CardHeader icon={<HeartPulse className="size-4.5" />} title="Your allergies and conditions" description="Matched against your profile" />
                  <CardBody className="space-y-2">
                    {report.safety.map((w, i) => <Alert key={i} tone={w.kind === "allergy" ? "danger" : "warning"} title={`${w.kind === "allergy" ? "Allergy" : "Condition"}: ${w.brand ?? ""}`}>{w.text}</Alert>)}
                  </CardBody>
                </Card>
              )}

              <ExtraFindings report={report} />

              {groups!.found.map((p, i) => <PairCard key={i} p={p} />)}

              {groups!.none.length > 0 && (
                <Card className="p-5">
                  <p className="font-semibold text-ink">No interaction record ({groups!.none.length} pairs)</p>
                  <p className="mt-1 text-sm text-slate-500">{t("noInteraction")}</p>
                  <p className="mt-3 text-sm text-slate-600">{groups!.none.map((p) => `${p.a} + ${p.b}`).join(" · ")}</p>
                </Card>
              )}
              {!report.connected && <p className="text-xs text-slate-400">The interaction model isn&apos;t loaded on this server; results use the verified database and monographs only.</p>}
              <Button variant="ghost" onClick={() => setReport(null)}><Plus className="size-4" /> New check</Button>
            </>
          )}
        </div>
      </div>
    </>
  );
}

export default function InteractionsPage() {
  return <Suspense fallback={<SkeletonRows rows={4} />}><Checker /></Suspense>;
}
