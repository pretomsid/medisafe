"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { AlertTriangle, CalendarDays, ChevronRight, FileClock, FileText, Search, Stethoscope, Trash2, Upload } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { ButtonLink } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Badge, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { ConfirmDialog } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { PendingRecord, PrescriptionList, PrescriptionSummary } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

export default function PrescriptionsPage() {
  const { data, error, mutate } = useApi<PrescriptionList>("/prescriptions");
  const toast = useToast();
  const [q, setQ] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [del, setDel] = useState<PrescriptionSummary | null>(null);
  const [delPending, setDelPending] = useState<PendingRecord | null>(null);
  const [withFile, setWithFile] = useState(true);
  const [busy, setBusy] = useState(false);

  const list = useMemo(() => (data?.prescriptions ?? []).filter((p) => {
    const t = q.trim().toLowerCase();
    if (t && ![p.title, p.doctor, ...(p.medicines ?? [])].some((x) => x?.toLowerCase().includes(t))) return false;
    if (from && (p.rx_date || "") < from) return false;
    if (to && (p.rx_date || "9999") > to) return false;
    return true;
  }), [data, q, from, to]);

  async function remove() {
    setBusy(true);
    try {
      if (del) await api.deletePrescription(del.id, withFile);
      if (delPending) await api.deleteRecord(delPending.record_id);
      toast.success("Deleted");
      setDel(null); setDelPending(null);
      mutate();
    } catch (e) { toast.error(e); } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader eyebrow="Prescriptions" title="My prescriptions" description="Confirmed prescriptions and any uploads still waiting for your review."
        actions={<ButtonLink href="/app/upload/"><Upload className="size-4" /> Upload prescription</ButtonLink>} />

      {error ? <ErrorState error={error} onRetry={() => mutate()} /> : !data ? <SkeletonRows rows={4} /> : (
        <>
          {data.pending.length > 0 && (
            <section className="mb-6">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-amber-800"><FileClock className="size-4" /> Waiting for your review ({data.pending.length})</h2>
              <div className="grid gap-3 md:grid-cols-2">
                {data.pending.map((p) => (
                  <Card key={p.record_id} className="flex items-center gap-4 border-amber-200 bg-amber-50/40 p-4">
                    <div className="grid size-11 shrink-0 place-items-center rounded-2xl bg-amber-100 text-amber-700"><AlertTriangle className="size-5" /></div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold text-ink">{p.title}</p>
                      <p className="text-xs text-slate-500">{fmtDate(p.date)} · {p.found ? `${p.found} medicines detected` : "No medicines detected yet"}</p>
                    </div>
                    <button onClick={() => setDelPending(p)} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Delete ${p.title}`}><Trash2 className="size-4" /></button>
                    <ButtonLink size="sm" href={`/app/review/?record=${p.record_id}`}>Review</ButtonLink>
                  </Card>
                ))}
              </div>
            </section>
          )}

          <Card className="mb-4 grid gap-3 p-4 sm:grid-cols-[1fr_auto_auto]">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by title, doctor or medicine" aria-label="Search prescriptions"
                className="h-11 w-full rounded-xl border border-slate-200 pl-10 pr-3 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100" />
            </div>
            <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="From date" />
            <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} aria-label="To date" />
          </Card>

          {data.prescriptions.length === 0 ? (
            <Card><EmptyState icon={FileText} title="No confirmed prescriptions yet" action={<ButtonLink href="/app/upload/">Upload your first prescription</ButtonLink>}>
              Upload a photo or type the medicines in. You&apos;ll review everything before it&apos;s saved.
            </EmptyState></Card>
          ) : list.length === 0 ? (
            <Card><EmptyState icon={Search} title="No prescriptions match your filters" /></Card>
          ) : (
            <div className="grid gap-3">
              {list.map((p) => (
                <Card key={p.id} className="group flex items-center gap-4 p-4 transition-shadow hover:shadow-lift sm:p-5">
                  <Link href={`/app/prescriptions/view/?id=${p.id}`} className="flex min-w-0 flex-1 items-center gap-4">
                    <div className="grid size-12 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-600"><FileText className="size-5" /></div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold text-ink group-hover:text-brand-700">{p.title}</p>
                      <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                        <span className="inline-flex items-center gap-1"><CalendarDays className="size-3.5" /> {fmtDate(p.rx_date)}</span>
                        {p.doctor && <span className="inline-flex items-center gap-1"><Stethoscope className="size-3.5" /> {p.doctor}</span>}
                      </p>
                      <p className="mt-1.5 truncate text-sm text-slate-600">{p.medicines?.join(" · ")}</p>
                    </div>
                    <div className="hidden shrink-0 flex-col items-end gap-1 sm:flex">
                      <Badge tone="brand">{p.item_count} medicines</Badge>
                      {!!p.uncertain && <Badge tone="amber">{p.uncertain} unmatched</Badge>}
                    </div>
                    <ChevronRight className="size-5 text-slate-300" />
                  </Link>
                  <button onClick={() => { setDel(p); setWithFile(true); }} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Delete ${p.title}`}>
                    <Trash2 className="size-4" />
                  </button>
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      <ConfirmDialog open={!!del || !!delPending} onClose={() => { setDel(null); setDelPending(null); }} onConfirm={remove} loading={busy}
        title={`Delete ${del?.title || delPending?.title}?`}>
        {del ? (
          <div className="space-y-3">
            <p>The confirmed prescription will be deleted. Medicines you added from it stay in My medicines.</p>
            {del.has_file && (
              <label className="flex items-center gap-2"><input type="checkbox" checked={withFile} onChange={(e) => setWithFile(e.target.checked)} className="size-4 accent-rose-600" /> Also delete the uploaded file</label>
            )}
          </div>
        ) : <p>The uploaded file and anything read from it will be deleted.</p>}
      </ConfirmDialog>
    </>
  );
}
