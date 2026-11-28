"use client";

import { useState } from "react";
import { Gauge, Pencil, Plus, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Alert, Badge, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { Pager, SearchBox, Table, Td, type Page } from "@/components/admin/kit";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";

type Limit = { id?: number; ingredient: string; max_daily_mg: number | string; source: string; note: string };
type Food = { id?: number; ingredient: string; food: string; severity: "high" | "moderate" | "low"; advice: string; source: string };
type Kind = "limits" | "food";
const TONE = { high: "rose", moderate: "amber", low: "sky" } as const;

export default function SafetyDataAdmin() {
  const toast = useToast();
  const [kind, setKind] = useState<Kind>("limits");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<Page<Limit & Food>>(`/admin/${kind}?${new URLSearchParams({ q: dq, page: String(page) })}`);
  const [edit, setEdit] = useState<(Limit | Food) | null>(null);
  const [del, setDel] = useState<(Limit | Food) | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  function startNew() {
    setErr("");
    setEdit(kind === "limits" ? { ingredient: "", max_daily_mg: "", source: "", note: "" }
      : { ingredient: "", food: "", severity: "moderate", advice: "", source: "" });
  }
  async function save() {
    if (!edit) return;
    setBusy(true);
    setErr("");
    try {
      const body = kind === "limits" ? { ...edit, max_daily_mg: Number((edit as Limit).max_daily_mg) } : edit;
      if (edit.id) await request("PUT", `/admin/${kind}/${edit.id}`, body);
      else await request("POST", `/admin/${kind}`, body);
      toast.success("Saved");
      setEdit(null);
      mutate();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not save"); } finally { setBusy(false); }
  }
  async function remove() {
    if (!del) return;
    setBusy(true);
    try { await request("DELETE", `/admin/${kind}/${del.id}`); toast.success("Deleted"); setDel(null); mutate(); }
    catch (e) { toast.error(e); } finally { setBusy(false); }
  }
  const actions = (r: Limit | Food) => (
    <div className="flex justify-end gap-1">
      <button onClick={() => { setEdit(r); setErr(""); }} className="rounded-full p-2 text-slate-400 hover:bg-brand-50 hover:text-brand-600" aria-label="Edit"><Pencil className="size-4" /></button>
      <button onClick={() => setDel(r)} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label="Delete"><Trash2 className="size-4" /></button>
    </div>
  );

  return (
    <>
      <PageHeader icon={Gauge} eyebrow="Safety data" title="Daily dose limits and food interactions"
        description="Published values only, each with its source. The safety report compares total daily doses with these limits and lists food and drink records. Without a record, patients are told there is no data, never that something is safe."
        actions={<Button onClick={startNew}><Plus className="size-4" /> {kind === "limits" ? "Add limit" : "Add food record"}</Button>} />
      <Tabs className="mb-4" value={kind} onChange={(k) => { setKind(k); setPage(1); setQ(""); }}
        tabs={[{ id: "limits", label: "Maximum daily doses" }, { id: "food", label: "Food and drink" }]} />
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 p-4">
          <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1); }} placeholder="Search ingredient, e.g. paracetamol" />
        </div>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : kind === "limits" ? (
          <Table head={["Ingredient", "Max per day", "Source", "Note", ""]} minWidth={760}>
            {data.items.map((r) => (
              <tr key={r.id}>
                <Td className="font-medium capitalize text-ink">{r.ingredient}</Td>
                <Td>{Number(r.max_daily_mg).toLocaleString()} mg</Td>
                <Td className="max-w-44 truncate text-xs text-slate-500">{r.source}</Td>
                <Td className="max-w-64 truncate text-slate-600">{r.note}</Td>
                <Td className="text-right">{actions(r)}</Td>
              </tr>
            ))}
          </Table>
        ) : (
          <Table head={["Ingredient", "Food / drink", "Severity", "Advice", "Source", ""]} minWidth={900}>
            {data.items.map((r) => (
              <tr key={r.id}>
                <Td className="font-medium capitalize text-ink">{r.ingredient}</Td>
                <Td>{r.food}</Td>
                <Td><Badge tone={TONE[r.severity]}>{r.severity}</Badge></Td>
                <Td className="max-w-64 truncate text-slate-600">{r.advice}</Td>
                <Td className="max-w-44 truncate text-xs text-slate-500">{r.source}</Td>
                <Td className="text-right">{actions(r)}</Td>
              </tr>
            ))}
          </Table>
        )}
        {data && data.items.length === 0 && <p className="p-5 text-sm text-slate-500">No records yet. Add them here or import a CSV under Catalogue → Data import.</p>}
        <Pager data={data} onPage={setPage} />
      </Card>

      {edit && (
        <Modal open onClose={() => setEdit(null)} title={`${edit.id ? "Edit" : "Add"} ${kind === "limits" ? "maximum daily dose" : "food record"}`}
          footer={<><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save} loading={busy}>Save</Button></>}>
          <div className="grid gap-4 sm:grid-cols-2">
            {err && <Alert tone="danger" className="sm:col-span-2">{err}</Alert>}
            <Input label="Ingredient (generic name)" value={edit.ingredient} onChange={(e) => setEdit({ ...edit, ingredient: e.target.value })} />
            {"max_daily_mg" in edit ? (
              <>
                <Input label="Maximum per day (mg)" type="number" min={0} step="any" value={edit.max_daily_mg}
                  onChange={(e) => setEdit({ ...edit, max_daily_mg: e.target.value })} />
                <Input label="Source" value={edit.source} onChange={(e) => setEdit({ ...edit, source: e.target.value })} placeholder="e.g. BNF, product label" />
                <Input label="Note (optional)" value={edit.note} onChange={(e) => setEdit({ ...edit, note: e.target.value })} placeholder="e.g. adults; lower in liver disease" maxLength={255} />
              </>
            ) : (
              <>
                <Input label="Food or drink" value={(edit as Food).food} onChange={(e) => setEdit({ ...(edit as Food), food: e.target.value })} placeholder="e.g. Alcohol, Grapefruit juice" />
                <Select label="Severity" value={(edit as Food).severity} onChange={(e) => setEdit({ ...(edit as Food), severity: e.target.value as Food["severity"] })}>
                  <option value="high">High</option><option value="moderate">Moderate</option><option value="low">Low</option>
                </Select>
                <Input label="Source" value={edit.source} onChange={(e) => setEdit({ ...edit, source: e.target.value })} />
                <Input label="Advice shown to patients" className="sm:col-span-2" value={(edit as Food).advice}
                  onChange={(e) => setEdit({ ...(edit as Food), advice: e.target.value })} maxLength={500} />
              </>
            )}
            <p className="text-xs text-slate-500 sm:col-span-2">Enter values from a published source only. Patients see them with the source you give.</p>
          </div>
        </Modal>
      )}
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} onConfirm={remove} loading={busy} title="Delete this record?">
        <span className="capitalize">{del?.ingredient}</span> will no longer be checked against it.
      </ConfirmDialog>
    </>
  );
}
