"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { ConfirmDialog, Modal } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { Pager, SearchBox, Table, Td, type Page } from "@/components/admin/kit";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem } from "@/lib/types";
import { fmtDate, taka } from "@/lib/utils";

type Form = Partial<Record<"brand" | "generic" | "strength" | "form" | "maker" | "package" | "price_source", string>> & { price?: string };

function ProductModal({ item, onClose, onSaved }: { item: CatalogItem | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [f, setF] = useState<Form>(item ? {
    brand: item.brand, generic: item.generic, strength: item.strength, form: item.form, maker: item.maker, package: item.package,
    price: item.price == null ? "" : String(item.price), price_source: item.price_source?.startsWith("MedEx") ? "" : item.price_source,
  } : {});
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  async function save() {
    if (!f.brand?.trim() || !f.generic?.trim()) return setErr("Brand and generic are required");
    if (f.price && (Number.isNaN(Number(f.price)) || Number(f.price) < 0)) return setErr("Price must be a positive number");
    setSaving(true);
    setErr("");
    const body = { ...f, price: f.price === "" || f.price == null ? null : Number(f.price) };
    try {
      if (item) await request("PUT", `/admin/products/${item.id}`, body);
      else await request("POST", "/admin/products", body);
      toast.success(item ? "Medicine updated" : "Medicine added");
      onSaved();
      onClose();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not save"); } finally { setSaving(false); }
  }

  return (
    <Modal open onClose={onClose} title={item ? `Edit ${item.brand}` : "Add medicine"} size="lg"
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={save} loading={saving}>Save</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {err && <Alert tone="danger" className="sm:col-span-2">{err}</Alert>}
        <Input label="Brand name" value={f.brand || ""} onChange={set("brand")} />
        <Input label="Generic (use + for combinations)" value={f.generic || ""} onChange={set("generic")} />
        <Input label="Strength" value={f.strength || ""} onChange={set("strength")} placeholder="500 mg" />
        <Input label="Dosage form" value={f.form || ""} onChange={set("form")} placeholder="Tablet" />
        <Input label="Manufacturer" value={f.maker || ""} onChange={set("maker")} className="sm:col-span-2" />
        <Input label="Pack / package text" value={f.package || ""} onChange={set("package")} className="sm:col-span-2"
          hint='Used for per-unit price, e.g. "Unit Price: ৳ 1.20" or "100 ml bottle: ৳ 40.00"' />
        <Input label="Listed price (৳)" type="number" min={0} step="0.01" value={f.price ?? ""} onChange={set("price")} />
        <Input label="Price source" value={f.price_source || ""} onChange={set("price_source")} placeholder="e.g. DGDA price list, Nov 2026" />
        <p className="text-xs text-slate-500 sm:col-span-2">Changing the price, pack or source sets the &ldquo;last updated&rdquo; date to today. Every change is recorded in the audit log.</p>
      </div>
    </Modal>
  );
}

function MedicinesInner() {
  const toast = useToast();
  const params = useSearchParams();
  const maker = params.get("maker") || "";
  const [q, setQ] = useState(params.get("q") || "");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<Page<CatalogItem>>(`/admin/products?${new URLSearchParams({ q: dq, maker, page: String(page) })}`);
  const [edit, setEdit] = useState<CatalogItem | null | "new">(null);
  const [del, setDel] = useState<CatalogItem | null>(null);
  const [busy, setBusy] = useState(false);

  async function remove() {
    if (!del) return;
    setBusy(true);
    try {
      await request("DELETE", `/admin/products/${del.id}`);
      toast.success(`${del.brand} deleted`);
      setDel(null);
      mutate();
    } catch (e) { toast.error(e); } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Medicines & prices" description={maker ? `Products by ${maker}` : "Brands, generics, strengths, dosage forms, manufacturers and listed prices."}
        actions={<Button onClick={() => setEdit("new")}><Plus className="size-4" /> Add medicine</Button>} />
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 p-4"><SearchBox value={q} onChange={(v) => { setQ(v); setPage(1); }} placeholder="Search brand or generic" /></div>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : (
          <Table head={["Brand", "Generic", "Strength / form", "Manufacturer", "Price", "Updated", ""]} minWidth={960}>
            {data.items.map((p) => (
              <tr key={p.id}>
                <Td className="font-semibold text-ink">{p.brand}</Td>
                <Td className="max-w-52 truncate">{p.generic}</Td>
                <Td>{p.strength} · {p.form}</Td>
                <Td className="max-w-44 truncate">{p.maker}</Td>
                <Td>{taka(p.price)}</Td>
                <Td className="text-xs text-slate-500"><span title={p.price_source}>{fmtDate(p.price_updated)}</span></Td>
                <Td className="text-right">
                  <div className="flex justify-end gap-1">
                    <button onClick={() => setEdit(p)} className="rounded-full p-2 text-slate-400 hover:bg-brand-50 hover:text-brand-600" aria-label={`Edit ${p.brand}`}><Pencil className="size-4" /></button>
                    <button onClick={() => setDel(p)} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Delete ${p.brand}`}><Trash2 className="size-4" /></button>
                  </div>
                </Td>
              </tr>
            ))}
          </Table>
        )}
        <Pager data={data} onPage={setPage} />
      </Card>
      {edit && <ProductModal item={edit === "new" ? null : edit} onClose={() => setEdit(null)} onSaved={() => mutate()} />}
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} onConfirm={remove} loading={busy} title={`Delete ${del?.brand}?`}>
        It is removed from search and comparisons. Patients&apos; confirmed prescriptions keep the medicine name, but lose the catalogue link.
      </ConfirmDialog>
    </>
  );
}

export default function MedicinesAdmin() {
  return <Suspense fallback={<SkeletonRows rows={6} />}><MedicinesInner /></Suspense>;
}
