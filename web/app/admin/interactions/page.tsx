"use client";

import { useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Alert, ErrorState, SeverityBadge, SkeletonRows } from "@/components/ui/feedback";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { Pager, SearchBox, Table, Td, type Page } from "@/components/admin/kit";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";

type Ix = { id?: number; generic_a: string; generic_b: string; severity: "high" | "moderate" | "low"; text: string; source: string };

export default function InteractionsAdmin() {
  const toast = useToast();
  const [q, setQ] = useState("");
  const [sev, setSev] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<Page<Ix>>(`/admin/interactions?${new URLSearchParams({ q: dq, severity: sev, page: String(page) })}`);
  const [edit, setEdit] = useState<Ix | null>(null);
  const [del, setDel] = useState<Ix | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function save() {
    if (!edit) return;
    setBusy(true);
    setErr("");
    try {
      if (edit.id) await request("PUT", `/admin/interactions/${edit.id}`, edit);
      else await request("POST", "/admin/interactions", edit);
      toast.success("Interaction record saved");
      setEdit(null);
      mutate();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not save"); } finally { setBusy(false); }
  }
  async function remove() {
    if (!del) return;
    setBusy(true);
    try { await request("DELETE", `/admin/interactions/${del.id}`); toast.success("Deleted"); setDel(null); mutate(); }
    catch (e) { toast.error(e); } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader eyebrow="Safety data" title="Drug interaction records" description="Verified pairs used by the interaction checker. Every record needs a severity, explanation and source."
        actions={<Button onClick={() => { setEdit({ generic_a: "", generic_b: "", severity: "moderate", text: "", source: "" }); setErr(""); }}><Plus className="size-4" /> Add record</Button>} />
      <Card className="overflow-hidden">
        <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-[1fr_200px]">
          <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1); }} placeholder="Search ingredient(s), e.g. warfarin aspirin" />
          <Select value={sev} onChange={(e) => { setSev(e.target.value); setPage(1); }} aria-label="Severity">
            <option value="">All severities</option><option value="high">High</option><option value="moderate">Moderate</option><option value="low">Low</option>
          </Select>
        </div>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : (
          <Table head={["Ingredient A", "Ingredient B", "Severity", "Explanation", "Source", ""]} minWidth={900}>
            {data.items.map((r) => (
              <tr key={r.id}>
                <Td className="font-medium capitalize text-ink">{r.generic_a}</Td>
                <Td className="font-medium capitalize text-ink">{r.generic_b}</Td>
                <Td><SeverityBadge severity={r.severity} /></Td>
                <Td className="max-w-64 truncate text-slate-600">{r.text}</Td>
                <Td className="max-w-44 truncate text-xs text-slate-500">{r.source}</Td>
                <Td className="text-right">
                  <div className="flex justify-end gap-1">
                    <button onClick={() => { setEdit(r); setErr(""); }} className="rounded-full p-2 text-slate-400 hover:bg-brand-50 hover:text-brand-600" aria-label="Edit"><Pencil className="size-4" /></button>
                    <button onClick={() => setDel(r)} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label="Delete"><Trash2 className="size-4" /></button>
                  </div>
                </Td>
              </tr>
            ))}
          </Table>
        )}
        <Pager data={data} onPage={setPage} />
      </Card>

      {edit && (
        <Modal open onClose={() => setEdit(null)} title={edit.id ? "Edit interaction record" : "Add interaction record"}
          footer={<><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save} loading={busy}>Save</Button></>}>
          <div className="grid gap-4 sm:grid-cols-2">
            {err && <Alert tone="danger" className="sm:col-span-2">{err}</Alert>}
            <Input label="Ingredient A (generic name)" value={edit.generic_a} onChange={(e) => setEdit({ ...edit, generic_a: e.target.value })} />
            <Input label="Ingredient B (generic name)" value={edit.generic_b} onChange={(e) => setEdit({ ...edit, generic_b: e.target.value })} />
            <Select label="Severity" value={edit.severity} onChange={(e) => setEdit({ ...edit, severity: e.target.value as Ix["severity"] })}>
              <option value="high">High</option><option value="moderate">Moderate</option><option value="low">Low</option>
            </Select>
            <Input label="Evidence / source" value={edit.source} onChange={(e) => setEdit({ ...edit, source: e.target.value })} placeholder="e.g. DDInter 2.0, BNF, label" />
            <Input label="Explanation and precaution" className="sm:col-span-2" value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} maxLength={255} />
            <p className="text-xs text-slate-500 sm:col-span-2">Use the generic names as they appear in the catalogue. Records from a published source only; this is shown to patients as verified.</p>
          </div>
        </Modal>
      )}
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} onConfirm={remove} loading={busy} title="Delete this interaction record?">
        <span className="capitalize">{del?.generic_a} + {del?.generic_b}</span> will no longer be reported as verified.
      </ConfirmDialog>
    </>
  );
}
