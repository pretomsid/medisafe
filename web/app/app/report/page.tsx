"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Download, FileText, Printer } from "lucide-react";
import { LogoMark } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, SEVERITY, Skeleton } from "@/components/ui/feedback";
import { useApi } from "@/lib/hooks";
import { downloadFile } from "@/lib/api";
import { useToast } from "@/components/ui/toast";
import type { PrescriptionDetail, Severity } from "@/lib/types";
import { fmtDate, taka } from "@/lib/utils";

type Report = Omit<PrescriptionDetail, "items"> & {
  items: (PrescriptionDetail["items"][number] & { generics: { name: string; drug_class: string; indication: string; storage: string }[] })[];
  interactions: { a: string; b: string; category: Severity; verified: string[]; predicted: string | null }[];
  unchecked: string[];
  patient: { name: string; allergies: string[]; conditions: string[] };
  generated: string;
};

const sched = (p: Report["items"][number]["pattern"]) =>
  p ? `${p.morning} + ${p.noon}${p.evening ? ` + ${p.evening}` : ""} + ${p.night}` : "Not specified";

function H({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-3 mt-8 border-b border-slate-200 pb-1.5 text-base font-bold text-ink break-after-avoid">{children}</h2>;
}

function ReportInner() {
  const id = Number(useSearchParams().get("id"));
  const { data: r, error, mutate } = useApi<Report>(id ? `/prescriptions/${id}/report` : null);
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!id) return <EmptyState icon={FileText} title="No prescription selected" />;
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!r) return <Skeleton className="h-[80vh]" />;
  const found = r.interactions.filter((x) => x.category !== "unknown");

  return (
    <>
      <div className="no-print mb-5 flex flex-wrap items-center justify-between gap-3">
        <Link href={`/app/prescriptions/view/?id=${r.id}`} className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-ink"><ArrowLeft className="size-4" /> Back to prescription</Link>
        <div className="flex items-center gap-3">
          <Button variant="secondary" onClick={() => window.print()}><Printer className="size-4" /> Print</Button>
          <Button loading={busy} onClick={async () => {
            setBusy(true);
            try { await downloadFile("GET", `/prescriptions/${r.id}/report.pdf`, "medisafe-prescription.pdf"); }
            catch (e) { toast.error(e); } finally { setBusy(false); }
          }}><Download className="size-4" /> Download PDF</Button>
        </div>
      </div>

      <article className="mx-auto max-w-[820px] rounded-3xl bg-white p-8 text-[13px] leading-relaxed text-slate-700 shadow-soft print:max-w-none print:rounded-none print:p-0 print:shadow-none sm:p-12">
        <header className="flex items-start justify-between gap-6 border-b-2 border-brand-600 pb-5">
          <div className="flex items-center gap-3">
            <LogoMark className="size-10" />
            <div>
              <p className="font-display text-xl font-bold text-ink">MediSafe prescription report</p>
              <p className="text-xs text-slate-500">Generated {fmtDate(r.generated)} · For personal use</p>
            </div>
          </div>
          <div className="text-right text-xs">
            <p className="font-semibold text-ink">{r.patient.name}</p>
            <p>Confidential health information</p>
          </div>
        </header>

        <H>Prescription overview</H>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-1.5 sm:grid-cols-4">
          {[["Title", r.title], ["Date", fmtDate(r.rx_date)], ["Doctor", r.doctor || "Not recorded"], ["Medicines", String(r.items.length)]].map(([k, v]) => (
            <div key={k}><dt className="text-[11px] uppercase tracking-wider text-slate-400">{k}</dt><dd className="font-medium text-ink">{v}</dd></div>
          ))}
        </dl>
        {(r.patient.allergies.length > 0 || r.patient.conditions.length > 0) && (
          <p className="mt-3 text-xs">Allergies: {r.patient.allergies.join(", ") || "none recorded"} · Conditions: {r.patient.conditions.join(", ") || "none recorded"}</p>
        )}

        <H>Medicines and dosage (as confirmed from the prescription)</H>
        <table className="w-full border-collapse text-left text-[12px]">
          <thead><tr className="border-b border-slate-300 text-[11px] uppercase tracking-wider text-slate-500">
            <th className="py-2 pr-2">Medicine</th><th className="py-2 pr-2">Schedule (M+N+E+Nt)</th><th className="py-2 pr-2">Duration</th><th className="py-2 pr-2">Meal</th><th className="py-2">Instructions</th>
          </tr></thead>
          <tbody>
            {r.items.map((i) => (
              <tr key={i.id} className="border-b border-slate-100 align-top break-inside-avoid">
                <td className="py-2 pr-2"><p className="font-semibold text-ink">{i.name} {i.strength}</p><p className="text-slate-500">{i.generic || "Ingredient unknown"}</p></td>
                <td className="py-2 pr-2 font-mono">{sched(i.pattern)}{i.dose && <p className="font-sans text-slate-500">{i.dose} per time</p>}</td>
                <td className="py-2 pr-2">{i.duration_days ? `${i.duration_days} days` : "Duration not specified in prescription."}</td>
                <td className="py-2 pr-2">{i.meal ? `${i.meal} meal` : "—"}</td>
                <td className="py-2">{i.instructions || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <H>About these medicines</H>
        <ul className="space-y-2">
          {r.items.map((i) => (
            <li key={i.id} className="break-inside-avoid">
              <span className="font-semibold text-ink">{i.name}: </span>
              {i.generics.length ? i.generics.map((g) => `${g.name}${g.drug_class ? ` (${g.drug_class})` : ""}${g.indication ? `, used for ${g.indication.toLowerCase()}` : ""}`).join("; ")
                : "No monograph information in our data source."}
              {i.generics[0]?.storage && <span className="text-slate-500"> Storage: {i.generics[0].storage}</span>}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-[11px] text-slate-400">Source: MediSafe catalogue monographs, where available.</p>

        <H>Potential interactions between these medicines</H>
        {found.length === 0 ? (
          <p>No known interaction was identified in the available database. This does not guarantee that the combination is completely safe.</p>
        ) : (
          <ul className="space-y-2">
            {found.map((x, k) => (
              <li key={k} className="break-inside-avoid">
                <span className="font-semibold text-ink">{x.a} + {x.b}: {SEVERITY[x.category]?.label ?? x.category}. </span>
                {x.verified[0] || x.predicted}
              </li>
            ))}
          </ul>
        )}
        {r.unchecked.length > 0 && <p className="mt-2 text-xs">Not checked (ingredient unknown): {r.unchecked.join(", ")}.</p>}
        <p className="mt-2 text-[11px] text-slate-400">Sources: MediSafe verified records, duplicate-ingredient rule. Checked {fmtDate(r.generated)}.</p>

        <H>Estimated medicine cost</H>
        <table className="w-full text-[12px]">
          <tbody>
            {r.items.map((i) => (
              <tr key={i.id} className="border-b border-slate-100">
                <td className="py-1.5">{i.name}</td>
                <td className="py-1.5 text-slate-500">{i.cost.estimate != null ? `${taka(i.cost.unit_price)} × ${i.cost.quantity}` : i.cost.reason}</td>
                <td className="py-1.5 text-right font-medium">{i.cost.estimate != null ? taka(i.cost.estimate) : "—"}</td>
              </tr>
            ))}
            <tr><td className="pt-2 font-bold text-ink" colSpan={2}>Estimated total ({r.cost_priced} of {r.items.length} priced)</td><td className="pt-2 text-right font-bold text-ink">{taka(r.cost_total)}</td></tr>
          </tbody>
        </table>
        <p className="mt-2 text-[11px] text-slate-400">Listed catalogue prices; not live pharmacy prices. DEMO items have made-up prices.</p>

        <H>Important</H>
        <ul className="list-disc space-y-1 pl-5 text-xs">
          <li>This report summarises what you confirmed from your prescription. It is not a prescription and not medical advice.</li>
          <li>Do not start, stop or change any medicine, dose or brand without asking your doctor or pharmacist.</li>
          <li>&ldquo;No interaction found&rdquo; means none is recorded in the data checked, not that a combination is safe.</li>
          <li>In an emergency, contact a doctor or call 999.</li>
        </ul>
      </article>
    </>
  );
}

export default function ReportPage() {
  return <Suspense fallback={<Skeleton className="h-[80vh]" />}><ReportInner /></Suspense>;
}
