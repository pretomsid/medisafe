"use client";

import Link from "next/link";
import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import {
  ArrowLeft, BookOpenText, Calculator, CalendarDays, Download, FileDown, FileText, GitCompareArrows, Pencil, Scale, ShieldAlert, Stethoscope,
} from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ButtonLink } from "@/components/ui/button";
import { Badge, Disclaimer, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { ScheduleChips } from "@/components/prescription/schedule-chips";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { PrescriptionDetail } from "@/lib/types";
import { fmtDate, taka } from "@/lib/utils";

function Detail() {
  const id = Number(useSearchParams().get("id"));
  const t = useT();
  const { data: rx, error, mutate } = useApi<PrescriptionDetail>(id ? `/prescriptions/${id}` : null);
  if (!id) return <EmptyState icon={FileText} title="No prescription selected" action={<ButtonLink href="/app/prescriptions/">My prescriptions</ButtonLink>} />;
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!rx) return <div className="space-y-4"><Skeleton className="h-28" /><Skeleton className="h-96" /></div>;

  const interactionQuery = rx.items.map((i) => i.name).join(",");

  return (
    <>
      <Link href="/app/prescriptions/" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-ink"><ArrowLeft className="size-4" /> My prescriptions</Link>
      <PageHeader eyebrow="Prescription" title={rx.title}
        description={<span className="flex flex-wrap gap-x-4 gap-y-1">
          <span className="inline-flex items-center gap-1.5"><CalendarDays className="size-4" /> {fmtDate(rx.rx_date)}</span>
          {rx.doctor && <span className="inline-flex items-center gap-1.5"><Stethoscope className="size-4" /> {rx.doctor}</span>}
        </span>}
        actions={<>
          <ButtonLink variant="outline" href={`/app/review/?prescription=${rx.id}`}><Pencil className="size-4" /> Correct</ButtonLink>
          <ButtonLink variant="outline" href={`/app/report/?id=${rx.id}`}><FileDown className="size-4" /> Report (PDF)</ButtonLink>
          <ButtonLink href={`/app/interactions/?add=${encodeURIComponent(interactionQuery)}`}><ShieldAlert className="size-4" /> Check interactions</ButtonLink>
        </>} />

      <div className="grid gap-5 xl:grid-cols-[1fr_320px]">
        <Card className="overflow-hidden">
          <CardHeader title="Medicines and dosage" description="Exactly as you confirmed from the prescription." />
          <ul className="mt-4 divide-y divide-slate-100 border-t border-slate-100">
            {rx.items.map((i) => (
              <li key={i.id} className="grid gap-3 px-6 py-5 md:grid-cols-[1.1fr_1fr]">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    {i.product_id ? (
                      <Link href={`/app/medicine/?id=${i.product_id}`} className="text-base font-semibold text-ink hover:text-brand-700">{i.name}</Link>
                    ) : <span className="text-base font-semibold text-ink">{i.name}</span>}
                    {i.strength && <span className="text-sm text-slate-500">{i.strength}</span>}
                    {!i.product_id && <Badge tone="amber">Not in catalogue</Badge>}
                  </div>
                  <p className="text-sm text-slate-500">{i.generic || "Ingredient unknown"}{i.form && ` · ${i.form}`}</p>
                  {i.raw_text && <p className="mt-2 truncate font-mono text-xs text-slate-400" title={i.raw_text}>&ldquo;{i.raw_text}&rdquo;</p>}
                  <div className="mt-2 flex flex-wrap gap-3">
                    {i.product_id && (
                      <Link href={`/app/compare-brands/?id=${i.product_id}`} className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline">
                        <Scale className="size-3.5" /> Compare brands
                      </Link>
                    )}
                    <Link href={`/app/medicine-info/?name=${encodeURIComponent((i.generic || i.name).split("+")[0]!.trim())}`}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline">
                      <BookOpenText className="size-3.5" /> About this medicine
                    </Link>
                  </div>
                </div>
                <div className="space-y-2 text-sm">
                  <ScheduleChips pattern={i.pattern} compact />
                  <div className="flex flex-wrap gap-1.5">
                    {i.dose && <Badge>{i.dose} per time</Badge>}
                    {i.frequency && <Badge>Written: {i.frequency}</Badge>}
                    {i.meal && <Badge tone="teal">{t(i.meal === "before" ? "beforeMeal" : "afterMeal")}</Badge>}
                  </div>
                  {i.duration_days ? (
                    <p className="text-slate-600">{i.duration_days} days{i.start && <> · {fmtDate(i.start)} – {fmtDate(i.end)}</>}</p>
                  ) : <p className="text-amber-700">{t("durationMissing")}</p>}
                  {i.instructions && <p className="text-slate-600">{i.instructions}</p>}
                </div>
              </li>
            ))}
          </ul>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<Calculator className="size-4.5" />} title="Estimated cost" description="Listed price × quantity from your schedule" />
            <CardBody className="space-y-3">
              {rx.items.map((i) => (
                <div key={i.id} className="flex items-start justify-between gap-3 text-sm">
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink">{i.name}</p>
                    {i.cost.estimate != null
                      ? <p className="text-xs text-slate-500">{taka(i.cost.unit_price)} × {i.cost.quantity}</p>
                      : <p className="text-xs text-slate-400">{i.cost.reason}</p>}
                  </div>
                  <p className="shrink-0 font-semibold">{i.cost.estimate != null ? taka(i.cost.estimate) : "—"}</p>
                </div>
              ))}
              <div className="flex items-center justify-between rounded-2xl bg-brand-950 px-4 py-3 text-white">
                <span className="text-sm text-brand-200">Total ({rx.cost_priced}/{rx.items.length} priced)</span>
                <span className="font-display text-xl font-bold">{taka(rx.cost_total)}</span>
              </div>
              <p className="text-[11px] leading-snug text-slate-400">Listed catalogue prices (see each medicine for its source), not live. Missing quantities are never guessed.</p>
            </CardBody>
          </Card>
          <Card>
            <CardHeader icon={<FileText className="size-4.5" />} title="Original file" />
            <CardBody className="space-y-2 text-sm">
              {rx.record?.has_file ? (
                <>
                  <a href={api.recordInlineUrl(rx.record.id)} target="_blank" rel="noopener noreferrer" className="block font-semibold text-brand-600 hover:underline">View {rx.record.file}</a>
                  <a href={api.recordFileUrl(rx.record.id)} className="inline-flex items-center gap-1.5 text-slate-500 hover:text-ink"><Download className="size-4" /> Download</a>
                </>
              ) : <p className="text-slate-500">Typed in manually; no file.</p>}
            </CardBody>
          </Card>
          <ButtonLink variant="secondary" className="w-full" href={`/app/compare-prescriptions/?b=${rx.id}`}><GitCompareArrows className="size-4" /> Compare with another</ButtonLink>
          <Disclaimer />
        </div>
      </div>
    </>
  );
}

export default function PrescriptionView() {
  return <Suspense fallback={<Skeleton className="h-96" />}><Detail /></Suspense>;
}
