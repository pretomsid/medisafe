"use client";

import { useState } from "react";
import { Pencil } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/field";
import { ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Modal } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { Pager, SearchBox, Table, Td, type Page } from "@/components/admin/kit";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { GenericMonograph } from "@/lib/types";

const FIELDS: [keyof GenericMonograph, string, boolean][] = [
  ["drug_class", "Drug class", false], ["therapeutic_class", "Therapeutic class", false], ["indication", "Indication (short)", false],
  ["indication_text", "Uses", true], ["pharmacology", "How it works", true], ["side_effects", "Side effects", true],
  ["precautions", "Precautions", true], ["contraindications", "Contraindications", true], ["interactions", "Interactions", true],
  ["pregnancy", "Pregnancy & breastfeeding", true], ["storage", "Storage", true],
];

export default function GenericsPage() {
  const toast = useToast();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<Page<GenericMonograph>>(`/admin/generics?${new URLSearchParams({ q: dq, page: String(page) })}`);
  const [edit, setEdit] = useState<GenericMonograph | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    if (!edit) return;
    setSaving(true);
    try {
      await request("PUT", `/admin/generics/${edit.id}`, Object.fromEntries(FIELDS.map(([k]) => [k, edit[k]])));
      toast.success(`${edit.name} updated`);
      setEdit(null);
      mutate();
    } catch (e) { toast.error(e); } finally { setSaving(false); }
  }

  return (
    <>
      <PageHeader eyebrow="Catalogue" title="Generics & ingredients" description="Monograph text shown on medicine pages. Edit only from a verified source." />
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 p-4"><SearchBox value={q} onChange={(v) => { setQ(v); setPage(1); }} placeholder="Search generic name" /></div>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : (
          <Table head={["Generic", "Drug class", "Indication", "Sections filled", ""]}>
            {data.items.map((g) => (
              <tr key={g.id}>
                <Td className="font-semibold text-ink">{g.name}</Td>
                <Td className="max-w-56 truncate">{g.drug_class || "—"}</Td>
                <Td className="max-w-56 truncate">{g.indication || "—"}</Td>
                <Td>{FIELDS.filter(([k, , long]) => long && g[k]).length} / {FIELDS.filter(([, , long]) => long).length}</Td>
                <Td className="text-right"><button onClick={() => setEdit(g)} className="rounded-full p-2 text-slate-400 hover:bg-brand-50 hover:text-brand-600" aria-label={`Edit ${g.name}`}><Pencil className="size-4" /></button></Td>
              </tr>
            ))}
          </Table>
        )}
        <Pager data={data} onPage={setPage} />
      </Card>
      {edit && (
        <Modal open onClose={() => setEdit(null)} title={`Edit ${edit.name}`} size="lg"
          footer={<><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save} loading={saving}>Save</Button></>}>
          <div className="space-y-4">
            {FIELDS.map(([k, label, long]) => long
              ? <Textarea key={k} label={label} rows={4} value={String(edit[k] ?? "")} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} />
              : <Input key={k} label={label} value={String(edit[k] ?? "")} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} />)}
          </div>
        </Modal>
      )}
    </>
  );
}
