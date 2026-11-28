"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertOctagon, ChevronDown, FileText, Globe, HeartPulse, Pill, Plus, Search, ShieldAlert, ShieldQuestion, X,
} from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Badge, Disclaimer, EmptyState, SEVERITY, SeverityBadge, SkeletonRows } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useApi, useMeds } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem, InteractionPair, InteractionReport, PrescriptionList } from "@/lib/types";
import { cn, fmtDate } from "@/lib/utils";
import { ExtraFindings } from "@/components/medicine/extra-findings";

const BASIS: Record<string, { label: string; tone: "teal" | "violet" | "amber" | "neutral" }> = {
  verified: { label: "Verified database", tone: "teal" },
  rule: { label: "MediSafe rule (same ingredient or class)", tone: "teal" },
  documented: { label: "Mentioned in monograph", tone: "violet" },
  predicted: { label: "Model estimate (not verified)", tone: "amber" },
  none: { label: "No record", tone: "neutral" },
};

const PRECAUTION: Record<string, string> = {
  high: "Don't stop either medicine on your own. Contact your doctor or pharmacist soon and tell them you take both.",
  duplicate: "Check with your pharmacist whether you should take both. Together they may exceed the safe total amount of the shared ingredient.",
  class_duplicate: "Ask your pharmacist whether both are meant to be taken together. Medicines of the same class can add to each other's effects and side effects.",
  moderate: "Ask your doctor or pharmacist whether you need monitoring or a different timing.",
  ungraded: "An interaction is recorded but its severity isn't graded. Ask your pharmacist whether it matters for you.",
  low: "Usually minor. Mention it at your next visit or ask your pharmacist.",
  documented: "The monograph mentions this combination. Ask your pharmacist what it means for you.",
};

function ManualAdd({ onAdd }: { onAdd: (name: string, generic: string) => void }) {
  const [q, setQ] = useState("");
  const dq = useDebounced(q.trim(), 250);
  const { data } = useApi<CatalogItem[]>(dq.length >= 2 ? `/catalog?${new URLSearchParams({ q: dq, limit: "6" })}` : null);
  return (
    <div className="relative">
      <Search className="pointer-events-none absolute left-3 top-3 size-4 text-slate-400" />
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Add a medicine by name" aria-label="Add a medicine"
        onKeyDown={(e) => { if (e.key === "Enter" && q.trim()) { onAdd(q.trim(), ""); setQ(""); } }}
        className="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
      {dq.length >= 2 && !!data?.length && (
        <ul className="absolute z-10 mt-1 w-full rounded-2xl border border-slate-200 bg-white p-1 shadow-lift">
          {data.map((p) => (
            <li key={p.id}><button onClick={() => { onAdd(p.brand, p.generic); setQ(""); }} className="w-full rounded-xl px-3 py-2 text-left hover:bg-brand-50">
              <p className="text-sm font-semibold">{p.brand} <span className="font-normal text-slate-500">{p.strength}</span></p>
              <p className="text-xs text-slate-500">{p.generic}</p>
            </button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

function PairCard({ p }: { p: InteractionPair }) {
  const [open, setOpen] = useState(p.category === "high" || p.category === "duplicate");
  const sev = SEVERITY[p.category];
  const basis = BASIS[p.basis || "none"]!;
  const border = { high: "border-l-rose-500", duplicate: "border-l-rose-500", class_duplicate: "border-l-amber-400", moderate: "border-l-amber-400", ungraded: "border-l-amber-400", low: "border-l-sky-400", documented: "border-l-violet-400", unknown: "border-l-slate-300" }[p.category];
  return (
    <Card className={cn("overflow-hidden border-l-4", border)}>
      <button onClick={() => setOpen((o) => !o)} className="flex w-full flex-wrap items-center gap-3 px-5 py-4 text-left" aria-expanded={open}>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-ink">{p.a} <span className="text-slate-400">+</span> {p.b}</p>
          {(p.a_origin || p.b_origin) && <p className="mt-0.5 truncate text-xs text-slate-500">{p.a_origin} · {p.b_origin}</p>}
        </div>
        <SeverityBadge severity={p.category} />
        <Badge tone={basis.tone}>{basis.label}</Badge>
        <ChevronDown className={cn("size-4 text-slate-400 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-4 border-t border-slate-100 px-5 py-4 text-sm">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">What is recorded</p>
              <ul className="mt-1.5 space-y-1.5 text-slate-700">
                {p.verified.length ? p.verified.slice(0, 4).map((v, i) => <li key={i}>{v}</li>) : <li>{p.predicted}</li>}
              </ul>
              {p.predicted && p.verified.length > 0 && <p className="mt-2 text-xs text-amber-700">Model estimate: {p.predicted}</p>}
            </div>
            <div className="space-y-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Why it matters</p>
                <p className="mt-1.5 text-slate-700">{sev.help}</p>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Recommended precaution</p>
                <p className="mt-1.5 text-slate-700">{p.management || PRECAUTION[p.category]}</p>
              </div>
            </div>
          </div>
          {!!p.records?.length && (
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Records found ({p.records.length})</p>
              <ul className="mt-1.5 divide-y divide-slate-100 rounded-xl border border-slate-200">
                {p.records.slice(0, 8).map((r, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-xs">
                    <span className="font-semibold text-ink">{r.pair}</span>
                    <span className="text-slate-700">{r.severity === "ungraded" ? "Severity not graded" : r.level_raw}</span>
                    <span className="text-slate-500">{r.source}{r.license && ` · ${r.license}`}</span>
                    {r.source_url && <a href={r.source_url} target="_blank" rel="noopener noreferrer" className="text-brand-600 hover:underline">Source</a>}
                  </li>
                ))}
              </ul>
              {p.conflict && <Alert tone="warning" className="mt-2">The sources grade this combination differently. Both are shown; ask your pharmacist which applies to you.</Alert>}
            </div>
          )}
          {!!p.mapping_uncertain?.length && (
            <Alert tone="info">Potential match — review required: {p.mapping_uncertain.join(", ")}. These ingredients aren&apos;t reliably matched to the interaction database yet, so interactions involving them may be missing.</Alert>
          )}
          {!!p.sources_unavailable?.length && (
            <Alert tone="warning">External source unavailable: {p.sources_unavailable.join(", ")}. The result uses the data stored in MediSafe only.</Alert>
          )}
          {p.references.length > 0 && (
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Sources</p>
              <ul className="mt-1.5 space-y-1 text-xs text-slate-500">
                {p.references.slice(0, 4).map((r, i) => (
                  <li key={i}>{r.link ? <a href={r.link} target="_blank" rel="noopener noreferrer" className="text-brand-600 hover:underline">{r.citation}</a> : r.citation}{r.source && ` (${r.source})`}</li>
                ))}
              </ul>
            </div>
          )}
          {p.basis === "predicted" && <Alert tone="warning">This grade is a statistical estimate from a model trained on DDInter, not a verified record. Treat it as a prompt to ask your pharmacist.</Alert>}
        </div>
      )}
    </Card>
  );
}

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

  async function run() {
    setRunning(true);
    try {
      setReport(await api.report(manual.map((m) => ({ name: m.name, ingredient: m.generic, source: "manual" as const })), live,
        { prescription_ids: rxIds, include_current: includeCurrent, log: true }));
    } catch (e) { toast.error(e); } finally { setRunning(false); }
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
              <Button className="w-full" size="lg" onClick={run} loading={running} disabled={!ready}><ShieldAlert className="size-4" /> Check interactions</Button>
            </CardBody>
          </Card>
          <Disclaimer />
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
                    <p className="text-sm text-slate-600">{report.medicines.length} medicines · {report.pairs.length} pairs checked · {fmtDate(report.checked_at)}</p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(["high", "duplicate", "class_duplicate", "moderate", "ungraded", "low", "documented", "unknown"] as const).map((k) => (report.counts[k] ?? 0) > 0 && (
                      <Badge key={k} tone={SEVERITY[k].tone}>{report.counts[k]} {SEVERITY[k].label.toLowerCase()}</Badge>
                    ))}
                    {!!report.dose_checks?.filter((c) => c.over).length && <Badge tone="rose">{report.dose_checks.filter((c) => c.over).length} above daily maximum</Badge>}
                    {!!report.food?.length && <Badge tone="amber">{report.food.length} food / drink</Badge>}
                  </div>
                </div>
                {report.level === "none" && <p className="mt-3 text-sm text-slate-600">{t("noInteraction")}</p>}
                {report.truncated && <Alert tone="warning" className="mt-3">Only the first 10 medicines were checked. Run smaller groups to check the rest.</Alert>}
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
              {report.unmatched.length > 0 && (
                <Alert tone="neutral" title="Interaction information unavailable for these medicines">
                  {report.unmatched.join(", ")}: the active ingredient isn&apos;t known, so they couldn&apos;t be checked. Link them to the catalogue on the prescription&apos;s review screen.
                </Alert>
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
