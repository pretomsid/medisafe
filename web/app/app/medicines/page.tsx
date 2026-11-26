"use client";

import Link from "next/link";
import { useState } from "react";
import { Archive, MoreHorizontal, Pencil, Pill, Plus, RotateCcw, Search, ShieldAlert, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { ConfirmDialog } from "@/components/ui/modal";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { MedicineFormModal } from "@/components/medicine/add-medicine-modal";
import { api } from "@/lib/api";
import { useMeds } from "@/lib/hooks";
import type { Medication } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

function RowMenu({ m, onEdit, onToggle, onDelete }: { m: Medication; onEdit: () => void; onToggle: () => void; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <button onClick={() => setOpen((o) => !o)} onBlur={() => setTimeout(() => setOpen(false), 150)}
        className="rounded-full p-2 text-slate-400 hover:bg-slate-100 hover:text-ink" aria-label={`Actions for ${m.name}`} aria-haspopup="menu">
        <MoreHorizontal className="size-5" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-10 mt-1 w-52 animate-fade-in rounded-2xl border border-slate-200 bg-white p-1.5 shadow-lift">
          <button role="menuitem" onMouseDown={onEdit} className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm hover:bg-slate-100"><Pencil className="size-4 text-slate-400" /> Edit</button>
          <button role="menuitem" onMouseDown={onToggle} className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm hover:bg-slate-100">
            {m.status === "Current" ? <><Archive className="size-4 text-slate-400" /> Move to previous</> : <><RotateCcw className="size-4 text-slate-400" /> Mark as current</>}
          </button>
          <button role="menuitem" onMouseDown={onDelete} className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-rose-600 hover:bg-rose-50"><Trash2 className="size-4" /> Delete</button>
        </div>
      )}
    </div>
  );
}

export default function MedicinesPage() {
  const { data, error, mutate } = useMeds();
  const toast = useToast();
  const [tab, setTab] = useState<"Current" | "Previous">("Current");
  const [form, setForm] = useState<{ edit?: Medication } | null>(null);
  const [del, setDel] = useState<Medication | null>(null);
  const [busy, setBusy] = useState(false);

  const list = (data ?? []).filter((m) => (m.status || "Current") === tab);
  const counts = { Current: data?.filter((m) => m.status !== "Previous").length ?? 0, Previous: data?.filter((m) => m.status === "Previous").length ?? 0 };

  async function toggle(m: Medication) {
    try {
      await api.updateMed(m.id, { status: m.status === "Current" ? "Previous" : "Current" });
      toast.success(m.status === "Current" ? `${m.name} moved to previous medicines` : `${m.name} marked as current`);
      mutate();
    } catch (e) { toast.error(e); }
  }
  async function remove() {
    if (!del) return;
    setBusy(true);
    try {
      await api.deleteMed(del.id);
      toast.success(`${del.name} deleted`);
      setDel(null);
      mutate();
    } catch (e) { toast.error(e); } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader eyebrow="Medicines" title="My medicines" description="Everything you take now, and what you took before. Added medicines are checked against each other, your allergies and your conditions."
        actions={<>
          <ButtonLink href="/app/interactions/" variant="outline"><ShieldAlert className="size-4" /> Check interactions</ButtonLink>
          <Button onClick={() => setForm({})}><Plus className="size-4" /> Add medicine</Button>
        </>} />

      <Tabs value={tab} onChange={setTab} className="w-fit" tabs={[{ id: "Current", label: "Current", count: counts.Current }, { id: "Previous", label: "Previous", count: counts.Previous }]} />

      <Card className="mt-4">
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div>
          : !data ? <div className="p-5"><SkeletonRows rows={4} /></div>
          : list.length === 0 ? (
            <EmptyState icon={Pill} title={tab === "Current" ? "No current medicines" : "No previous medicines"}
              action={tab === "Current" && <div className="flex flex-wrap justify-center gap-2"><ButtonLink href="/app/upload/">Upload a prescription</ButtonLink><Button variant="outline" onClick={() => setForm({})}>Add manually</Button></div>}>
              {tab === "Current" ? "Add medicines from a prescription or type them in yourself." : "Medicines you stop taking move here, so your history is kept."}
            </EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {list.map((m) => (
                <li key={m.id} className="flex items-center gap-4 px-5 py-4">
                  <div className="grid size-11 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-600"><Pill className="size-5" /></div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-semibold text-ink">{m.name}</p>
                      {m.strength && <span className="text-sm text-slate-500">{m.strength}</span>}
                    </div>
                    <p className="truncate text-sm text-slate-500">{m.ingredient || "Ingredient not recorded"}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {m.dose && <Badge>{m.dose}</Badge>}
                      {m.freq ? <Badge tone="brand">{m.freq}</Badge> : <Badge tone="amber">Frequency not recorded</Badge>}
                      {m.start && <Badge>From {fmtDate(m.start)}</Badge>}
                      {m.end && <Badge>Until {fmtDate(m.end)}</Badge>}
                    </div>
                  </div>
                  <Link href={`/app/search/?q=${encodeURIComponent(m.name)}`} className="hidden rounded-full p-2 text-slate-400 hover:bg-brand-50 hover:text-brand-600 sm:block" title="Look up" aria-label={`Look up ${m.name}`}><Search className="size-4.5" /></Link>
                  <RowMenu m={m} onEdit={() => setForm({ edit: m })} onToggle={() => toggle(m)} onDelete={() => setDel(m)} />
                </li>
              ))}
            </ul>
          )}
      </Card>

      {form && (
        <MedicineFormModal open onClose={() => setForm(null)} onSaved={() => mutate()} editId={form.edit?.id}
          initial={form.edit ? { ...form.edit } : undefined} />
      )}
      <ConfirmDialog open={!!del} onClose={() => setDel(null)} onConfirm={remove} loading={busy} title={`Delete ${del?.name}?`}>
        This removes it permanently, including from your history. To keep a record, choose &ldquo;Move to previous&rdquo; instead.
      </ConfirmDialog>
    </>
  );
}
