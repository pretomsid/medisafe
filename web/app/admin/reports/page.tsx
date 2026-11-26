"use client";

import Link from "next/link";
import { useState } from "react";
import { Flag } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Badge, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { Pager, type Page } from "@/components/admin/kit";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtDate } from "@/lib/utils";

type R = { id: number; field: string; message: string; status: "open" | "resolved" | "rejected"; admin_note: string; created: string; product: { id: number; brand: string; generic: string } | null };

export default function ReportsAdmin() {
  const toast = useToast();
  const [status, setStatus] = useState<"open" | "resolved" | "rejected">("open");
  const [page, setPage] = useState(1);
  const { data, error, mutate } = useApi<Page<R>>(`/admin/reports?status=${status}&page=${page}`);
  const [notes, setNotes] = useState<Record<number, string>>({});

  async function set(r: R, st: R["status"]) {
    try {
      await request("PUT", `/admin/reports/${r.id}`, { status: st, admin_note: notes[r.id] ?? r.admin_note });
      toast.success(`Marked as ${st}`);
      mutate();
    } catch (e) { toast.error(e); }
  }

  return (
    <>
      <PageHeader eyebrow="Quality" title="Reported issues" description="Patients' reports of medicine information that looks wrong. Fix the record, then resolve." />
      <Tabs value={status} onChange={(v) => { setStatus(v); setPage(1); }} className="mb-4 w-fit"
        tabs={[{ id: "open", label: "Open" }, { id: "resolved", label: "Resolved" }, { id: "rejected", label: "Rejected" }]} />
      <Card className="overflow-hidden">
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={3} /></div>
          : !data.items.length ? <EmptyState icon={Flag} title={`No ${status} reports`} /> : (
            <ul className="divide-y divide-slate-100">
              {data.items.map((r) => (
                <li key={r.id} className="space-y-3 px-5 py-4">
                  <div className="flex flex-wrap items-center gap-2">
                    {r.product ? <Link href={`/app/medicine/?id=${r.product.id}`} className="font-semibold text-ink hover:text-brand-700">{r.product.brand}</Link> : <span className="font-semibold text-slate-500">Deleted medicine</span>}
                    {r.field && <Badge>{r.field}</Badge>}
                    <span className="text-xs text-slate-400">{fmtDate(r.created)}</span>
                  </div>
                  <p className="text-sm text-slate-700">{r.message}</p>
                  <div className="flex flex-wrap items-center gap-2">
                    <Input className="min-w-64 flex-1" placeholder="Note (optional)" value={notes[r.id] ?? r.admin_note} onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })} aria-label="Admin note" />
                    {r.product && <Link href={`/admin/medicines/?q=${encodeURIComponent(r.product.brand)}`} className="text-sm font-semibold text-brand-600">Edit medicine</Link>}
                    {status !== "resolved" && <Button size="sm" onClick={() => set(r, "resolved")}>Resolve</Button>}
                    {status !== "rejected" && <Button size="sm" variant="outline" onClick={() => set(r, "rejected")}>Reject</Button>}
                    {status !== "open" && <Button size="sm" variant="ghost" onClick={() => set(r, "open")}>Reopen</Button>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        <Pager data={data} onPage={setPage} />
      </Card>
    </>
  );
}
