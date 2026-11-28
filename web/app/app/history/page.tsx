"use client";

import Link from "next/link";
import { useState } from "react";
import { Activity as ActivityIcon, CalendarCheck2, Check, FileText, History, Pill, X } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { useApi, useMeds } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { Activity, DoseHistory, PrescriptionList } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

type Tab = "timeline" | "doses" | "medicines";

export default function HistoryPage() {
  const t = useT();
  const [tab, setTab] = useState<Tab>("timeline");
  const rx = useApi<PrescriptionList>("/prescriptions");
  const act = useApi<Activity[]>("/activity?limit=100");
  const doses = useApi<DoseHistory>("/doses/history?days=30");
  const meds = useMeds();

  const prev = meds.data?.filter((m) => m.status === "Previous") ?? [];
  const adherence = doses.data?.summary.adherence;

  return (
    <>
      <PageHeader eyebrow="Schedule" title="Medical history" description="Your prescriptions over time, the doses you've recorded and everything you've done in MediSafe." />

      <div className="mb-5 grid gap-4 sm:grid-cols-3">
        {[
          { icon: FileText, label: "Confirmed prescriptions", value: rx.data?.prescriptions.length ?? "—" },
          { icon: CalendarCheck2, label: "Doses recorded as taken (30 days)", value: doses.data?.summary.taken ?? "—" },
          { icon: Check, label: "Taken vs missed (30 days)", value: adherence == null ? "—" : `${adherence}%` },
        ].map((s) => (
          <Card key={s.label} className="flex items-center gap-4 p-5">
            <div className="grid size-11 place-items-center rounded-2xl bg-brand-50 text-brand-600"><s.icon className="size-5" /></div>
            <div><p className="font-display text-2xl font-bold text-ink">{s.value}</p><p className="text-xs text-slate-500">{s.label}</p></div>
          </Card>
        ))}
      </div>

      <Tabs value={tab} onChange={setTab} className="mb-4 w-fit" tabs={[
        { id: "timeline", label: "Prescriptions" }, { id: "doses", label: "Dose log" }, { id: "medicines", label: "Past medicines", count: prev.length },
      ]} />

      {tab === "timeline" && (
        <div className="grid gap-5 lg:grid-cols-[1.2fr_1fr]">
          <Card>
            <CardHeader icon={<FileText className="size-4.5" />} title="Prescription timeline" />
            <CardBody>
              {rx.error ? <ErrorState error={rx.error} /> : !rx.data ? <SkeletonRows rows={3} /> : !rx.data.prescriptions.length ? (
                <EmptyState icon={FileText} title="No prescriptions yet" />
              ) : (
                <ol className="relative space-y-5 border-l-2 border-brand-100 pl-6">
                  {rx.data.prescriptions.map((p) => (
                    <li key={p.id} className="relative">
                      <span className="absolute -left-[31px] top-1 size-3.5 rounded-full border-2 border-white bg-brand-500 ring-2 ring-brand-100" />
                      <p className="text-xs font-semibold text-brand-600">{fmtDate(p.rx_date)}</p>
                      <Link href={`/app/prescriptions/view/?id=${p.id}`} className="font-semibold text-ink hover:text-brand-700">{p.title}</Link>
                      {p.doctor && <p className="text-sm text-slate-500">{p.doctor}</p>}
                      <p className="mt-1 text-sm text-slate-600">{p.medicines?.join(" · ")}</p>
                    </li>
                  ))}
                </ol>
              )}
            </CardBody>
          </Card>
          <Card>
            <CardHeader icon={<ActivityIcon className="size-4.5" />} title="Recent activity" />
            <CardBody>
              {!act.data ? <SkeletonRows rows={4} /> : !act.data.length ? <p className="text-sm text-slate-500">No activity yet.</p> : (
                <ul className="space-y-3">
                  {act.data.map((a, i) => (
                    <li key={i} className="flex gap-3 text-sm">
                      <span className="w-20 shrink-0 text-xs text-slate-400">{fmtDate(a.date)}</span>
                      <span className="text-slate-700">{a.text}</span>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </div>
      )}

      {tab === "doses" && (
        <Card>
          {!doses.data ? <div className="p-5"><SkeletonRows rows={4} /></div> : !doses.data.logs.length ? (
            <EmptyState icon={History} title="No doses recorded in the last 30 days">Mark doses as taken or missed on the Schedule page.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {doses.data.logs.map((l) => (
                <li key={l.id} className="flex items-center gap-4 px-5 py-3 text-sm">
                  <span className="w-24 shrink-0 text-slate-500">{fmtDate(l.date)}</span>
                  <span className="w-20 shrink-0 text-slate-500">{t(l.slot)}</span>
                  <span className="flex-1 font-medium text-ink">{l.name}</span>
                  {l.status === "taken" ? <Badge tone="teal"><Check className="size-3" /> {t("taken")}</Badge>
                    : l.status === "missed" ? <Badge tone="rose"><X className="size-3" /> {t("missed")}</Badge>
                    : <Badge tone="amber">Snoozed</Badge>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {tab === "medicines" && (
        <Card>
          {!meds.data ? <div className="p-5"><SkeletonRows rows={3} /></div> : !prev.length ? (
            <EmptyState icon={Pill} title="No past medicines">When you stop a medicine, choose &ldquo;Move to previous&rdquo; on My medicines to keep it here.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {prev.map((m) => (
                <li key={m.id} className="flex flex-wrap items-center gap-3 px-5 py-4 text-sm">
                  <span className="flex-1 font-semibold text-ink">{m.name} <span className="font-normal text-slate-500">{m.strength}</span></span>
                  <span className="text-slate-500">{m.start ? fmtDate(m.start) : "?"} – {m.end ? fmtDate(m.end) : "?"}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </>
  );
}
