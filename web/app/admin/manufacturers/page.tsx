"use client";

import Link from "next/link";
import { useState } from "react";
import { Pencil } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Modal } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { SearchBox, Table, Td } from "@/components/admin/kit";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";

type M = { name: string; products: number; generics: number };

export default function ManufacturersPage() {
  const toast = useToast();
  const [q, setQ] = useState("");
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<M[]>(`/admin/manufacturers?q=${encodeURIComponent(dq)}`);
  const [edit, setEdit] = useState<M | null>(null);
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);

  async function rename() {
    if (!edit || !name.trim()) return;
    setSaving(true);
    try {
      const r = await request<{ updated: number }>("PUT", "/admin/manufacturers", { from: edit.name, to: name.trim() });
      toast.success(`Renamed on ${r.updated} products`);
      setEdit(null);
      mutate();
    } catch (e) { toast.error(e); } finally { setSaving(false); }
  }

  return (
    <>
      <PageHeader eyebrow="Catalogue" title="Manufacturers" description="Pharmaceutical companies in the catalogue. Rename to merge spelling variants." />
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 p-4"><SearchBox value={q} onChange={setQ} placeholder="Search manufacturers" /></div>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : (
          <Table head={["Manufacturer", "Products", "Generics", ""]} minWidth={560}>
            {data.map((m) => (
              <tr key={m.name}>
                <Td><Link href={`/admin/medicines/?maker=${encodeURIComponent(m.name)}`} className="font-semibold text-ink hover:text-brand-700">{m.name}</Link></Td>
                <Td>{m.products.toLocaleString()}</Td>
                <Td>{m.generics.toLocaleString()}</Td>
                <Td className="text-right">
                  <button onClick={() => { setEdit(m); setName(m.name); }} className="rounded-full p-2 text-slate-400 hover:bg-brand-50 hover:text-brand-600" aria-label={`Rename ${m.name}`}><Pencil className="size-4" /></button>
                </Td>
              </tr>
            ))}
          </Table>
        )}
        {data && <p className="px-5 py-3 text-xs text-slate-400">Showing up to 200, largest first.</p>}
      </Card>
      <Modal open={!!edit} onClose={() => setEdit(null)} title={`Rename ${edit?.name}`} size="sm"
        footer={<><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={rename} loading={saving}>Rename</Button></>}>
        <Input label="New name" value={name} onChange={(e) => setName(e.target.value)} hint={`Updates ${edit?.products} products.`} />
      </Modal>
    </>
  );
}
