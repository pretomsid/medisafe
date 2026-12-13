"use client";

import { useState } from "react";
import { ClipboardList, Download, FileText, Printer, ShieldAlert } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { LogoMark } from "@/components/brand/logo";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, SEVERITY, SkeletonRows } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { api, downloadFile } from "@/lib/api";
import { useApi, useMeds, useUser } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { InteractionReport, PrescriptionList } from "@/lib/types";
import { fmtDate } from "@/lib/utils";
import { DoseSummary } from "@/components/medicine/extra-findings";
import { MedicalDisclaimer } from "@/components/medicine/risk-card";

function H({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-3 mt-8 border-b border-slate-200 pb-1.5 text-base font-bold text-ink break-after-avoid">{children}</h2>;
}

export default function SafetyReportPage() {
  const t = useT();
  const toast = useToast();
  const { data: user } = useUser();
  const meds = useMeds();
  const rx = useApi<PrescriptionList>("/prescriptions");
  const [ids, setIds] = useState<number[]>([]);
  const [rep, setRep] = useState<InteractionReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const current = meds.data?.filter((m) => m.status !== "Previous") ?? [];

  async function run() {
    setBusy(true);
    try { setRep(await api.report([], true, { prescription_ids: ids, include_current: true, log: true })); }
    catch (e) { toast.error(e); } finally { setBusy(false); }
  }

  async function pdf() {
    setPdfBusy(true);
    try { await downloadFile("POST", "/interactions/report.pdf", "medisafe-safety-report.pdf", { extra: [], live: !!rep?.live_checked, prescription_ids: ids, include_current: true }); }
    catch (e) { toast.error(e); } finally { setPdfBusy(false); }
  }

  const found = rep?.pairs.filter((p) => p.category !== "unknown").sort((a, b) => SEVERITY[b.category].rank - SEVERITY[a.category].rank) ?? [];
  const none = rep?.pairs.filter((p) => p.category === "unknown") ?? [];

  return (
    <>
      <div className="no-print">
        <PageHeader icon={ClipboardList} eyebrow="Safety" title="Medicine safety report"
          description="One report for everything you take: duplicate medicines and ingredients, allergy and condition warnings, and potential interactions. Download it as a PDF to show your doctor or pharmacist."
          actions={rep && (
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => window.print()}><Printer className="size-4" /> Print</Button>
              <Button onClick={pdf} loading={pdfBusy}><Download className="size-4" /> Download PDF</Button>
            </div>
          )} />
        <Card className="mb-5 p-5">
          <p className="text-sm font-semibold text-ink">Included</p>
          <p className="mt-1 text-sm text-slate-500">Your {current.length} current medicines{rx.data?.prescriptions.length ? ", plus any prescriptions you tick:" : "."}</p>
          {!rx.data ? <SkeletonRows rows={1} /> : (
            <div className="mt-3 flex flex-wrap gap-2">
              {rx.data.prescriptions.map((p) => (
                <label key={p.id} className="flex cursor-pointer items-center gap-2 rounded-full border border-slate-200 px-3 py-1.5 text-sm has-[:checked]:border-brand-300 has-[:checked]:bg-brand-50">
                  <input type="checkbox" className="size-4 accent-brand-600" checked={ids.includes(p.id)}
                    onChange={(e) => setIds(e.target.checked ? [...ids, p.id].slice(0, 10) : ids.filter((x) => x !== p.id))} />
                  <FileText className="size-3.5 text-slate-400" /> {p.title} · {fmtDate(p.rx_date)}
                </label>
              ))}
            </div>
          )}
          <Button className="mt-4" onClick={run} loading={busy} disabled={!current.length && !ids.length}>
            <ShieldAlert className="size-4" /> {rep ? "Regenerate report" : "Generate report"}
          </Button>
          {busy && <p className="mt-2 text-xs text-slate-500">Checking recorded data and the live DDInter / FDA sources. This can take a few seconds.</p>}
        </Card>
      </div>

      {!rep ? (
        <Card className="no-print"><EmptyState icon={ClipboardList} title="No report yet">Choose what to include and generate the report.</EmptyState></Card>
      ) : (
        <article className="mx-auto max-w-[820px] rounded-3xl bg-white p-8 text-[13px] leading-relaxed text-slate-700 shadow-soft ring-1 ring-slate-200/70 print:max-w-none print:rounded-none print:p-0 print:shadow-none print:ring-0 sm:p-12">
          <header className="flex items-start justify-between gap-6 border-b-2 border-brand-600 pb-5">
            <div className="flex items-center gap-3">
              <LogoMark className="size-10" />
              <div>
                <p className="font-display text-xl font-bold text-ink">MediSafe medicine safety report</p>
                <p className="text-xs text-slate-500">Checked {fmtDate(rep.checked_at)} · {rep.medicines.length} medicines · {rep.pairs.length} pairs</p>
              </div>
            </div>
            <div className="text-right text-xs"><p className="font-semibold text-ink">{user?.name}</p><p>Confidential health information</p></div>
          </header>

          <H>Medicines checked</H>
          <ul className="grid gap-1 sm:grid-cols-2">
            {rep.medicines.map((m) => <li key={m.name}><span className="font-semibold text-ink">{m.name}</span> <span className="text-slate-500">({m.origin})</span></li>)}
          </ul>
          {rep.unmatched.length > 0 && <p className="mt-2 text-xs">Not checked (active ingredient unknown): {rep.unmatched.join(", ")}.</p>}

          <H>Listed more than once</H>
          {rep.repeats?.length ? (
            <ul className="space-y-1">{rep.repeats.map((r) => <li key={r.name}><span className="font-semibold text-ink">{r.name}</span>: {r.origins.join(" · ")}. Make sure it isn&apos;t taken twice.</li>)}</ul>
          ) : <p>No medicine appears in more than one list.</p>}

          <H>Allergy and condition warnings</H>
          {rep.safety.length ? (
            <ul className="space-y-1">{rep.safety.map((w, i) => <li key={i}><span className="font-semibold text-ink">{w.kind === "allergy" ? "Allergy" : "Condition"}, {w.brand}:</span> {w.text}</li>)}</ul>
          ) : <p>None found for the allergies and conditions in your profile.</p>}

          <H>Total daily dose</H>
          <DoseSummary report={rep} />

          <H>Food and drink</H>
          {rep.food?.length ? (
            <ul className="space-y-1">{rep.food.map((f) => <li key={`${f.medicine}-${f.id}`}><span className="font-semibold text-ink">{f.medicine} + {f.food} ({f.severity}):</span> {f.advice} <span className="text-slate-500">Source: {f.source}.</span></li>)}</ul>
          ) : <p>No food or drink record for these medicines. This does not mean there is none: ask your pharmacist.</p>}

          <H>Duplicate ingredients, same drug class and interactions</H>
          {found.length ? (
            <ul className="space-y-2">
              {found.map((p, i) => (
                <li key={i} className="break-inside-avoid">
                  <span className="font-semibold text-ink">{p.a} + {p.b}: {SEVERITY[p.category].label}.</span>{" "}
                  {p.verified[0] || p.predicted}
                  {p.basis === "predicted" && <span className="text-amber-700"> (model estimate, not verified)</span>}
                </li>
              ))}
            </ul>
          ) : <p>{t("noInteraction")}</p>}
          {none.length > 0 && found.length > 0 && <p className="mt-2 text-xs">No record for: {none.map((p) => `${p.a} + ${p.b}`).join(", ")}. This does not mean they are safe together.</p>}

          <H>Important</H>
          <ul className="list-disc space-y-1 pl-5 text-xs">
            <li>Sources: duplicate-ingredient and drug-class rules, published maximum daily doses and food records (each with its source), your profile, MediSafe&apos;s verified records, and the live DDInter and U.S. FDA label services.</li>
            <li>This is not medical advice. Don&apos;t start, stop or change any medicine without asking your doctor or pharmacist.</li>
            <li>&ldquo;No interaction found&rdquo; means none is recorded in the data checked, not that the combination is safe.</li>
          </ul>
          <MedicalDisclaimer />
        </article>
      )}
    </>
  );
}
