"use client";

import { useState } from "react";
import { BellPlus, Plus, X } from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { Modal } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { SLOTS } from "@/components/prescription/schedule-chips";
import { api, type Warning } from "@/lib/api";
import { useT } from "@/lib/i18n";
import type { Slot } from "@/lib/types";
import { cn, todayISO } from "@/lib/utils";

const DEFAULT_TIME: Record<Slot, string> = { morning: "08:00", noon: "13:00", evening: "18:00", night: "21:00" };
const MAX_ROWS = 20; // same limit as the API
type S = { on: boolean; time: string; qty: number };
type Row = { key: number; name: string; strength: string; v: Record<Slot, S> };

let nextKey = 1;
const emptyRow = (): Row => ({
  key: nextKey++, name: "", strength: "",
  v: Object.fromEntries(SLOTS.map(({ id }) => [id, { on: false, time: DEFAULT_TIME[id], qty: 1 }])) as Record<Slot, S>,
});

function MedicineRow({ row, n, total, onChange, onRemove }: {
  row: Row; n: number; total: number; onChange: (r: Row) => void; onRemove: () => void;
}) {
  const t = useT();
  const chosen = SLOTS.filter(({ id }) => row.v[id].on);
  const setSlot = (id: Slot, s: Partial<S>) => onChange({ ...row, v: { ...row.v, [id]: { ...row.v[id], ...s } } });
  const label = total > 1 ? `Medicine #${n}` : "Medicine";
  return (
    <fieldset aria-label={label} className="space-y-3 rounded-2xl border border-slate-200 p-4">
      {total > 1 && (
        <div className="flex items-center justify-between gap-2">
          <p className="text-sm font-semibold text-ink">{`Medicine #${n}`}</p>
          <button type="button" onClick={onRemove} aria-label={`Remove medicine #${n}`}
            className="rounded-full p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"><X className="size-4" /></button>
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-[1fr_10rem]">
        <Input label="Medicine name" value={row.name} onChange={(e) => onChange({ ...row, name: e.target.value })}
          placeholder="e.g. Napa 500" maxLength={120} autoComplete="off" />
        <Input label="Strength" optional value={row.strength} onChange={(e) => onChange({ ...row, strength: e.target.value })}
          placeholder="e.g. 500 mg" maxLength={40} />
      </div>
      <div>
        <p className="mb-2 text-sm font-medium text-ink">When</p>
        <div className="flex flex-wrap gap-2">
          {SLOTS.map(({ id, icon: Icon }) => (
            <button key={id} type="button" aria-pressed={row.v[id].on} onClick={() => setSlot(id, { on: !row.v[id].on })}
              className={cn("inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm font-medium transition-colors",
                row.v[id].on ? "border-brand-600 bg-brand-600 text-white" : "border-slate-200 text-slate-700 hover:border-brand-300")}>
              <Icon className="size-4" /> {t(id)}
            </button>
          ))}
        </div>
        {chosen.length > 0 && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {chosen.map(({ id, icon: Icon }) => (
              <div key={id} className="flex flex-wrap items-center gap-3 rounded-2xl border border-brand-200 bg-brand-50/40 p-3">
                <span className="flex w-24 items-center gap-2 font-medium text-ink"><Icon className="size-4 text-brand-600" /> {t(id)}</span>
                <input type="time" value={row.v[id].time} aria-label={`${id} time`} required
                  onChange={(e) => setSlot(id, { time: e.target.value })}
                  className="h-9 rounded-lg border border-slate-200 px-2 text-sm" />
                <label className="flex items-center gap-2 text-sm text-slate-600">
                  Units
                  <input type="number" min={0.25} max={10} step={0.25} value={row.v[id].qty} aria-label={`${id} units`}
                    onChange={(e) => setSlot(id, { qty: Number(e.target.value) || 1 })}
                    className="h-9 w-20 rounded-lg border border-slate-200 px-2 text-sm" />
                </label>
              </div>
            ))}
          </div>
        )}
      </div>
    </fieldset>
  );
}

/** Set reminders by typing medicine names, one or several at once: no prescription upload, no catalogue pick. */
export function QuickReminder({ onAdded }: { onAdded: () => void }) {
  const toast = useToast();
  const [rows, setRows] = useState<Row[]>(() => [emptyRow()]);
  const [days, setDays] = useState("");
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const [warnings, setWarnings] = useState<Warning[] | null>(null);

  const update = (key: number, r: Row) => setRows((rs) => rs.map((x) => (x.key === key ? r : x)));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const many = rows.length > 1;
    for (const [i, r] of rows.entries()) {
      if (!r.name.trim()) return setErr(many ? `Medicine ${i + 1}: Type the medicine name` : "Type the medicine name");
      if (!SLOTS.some(({ id }) => r.v[id].on)) return setErr(many ? `Medicine ${i + 1}: Choose at least one time` : "Choose at least one time");
    }
    const n = days.trim() ? Number(days) : null;
    if (n !== null && (!Number.isInteger(n) || n < 1 || n > 365)) return setErr("Days must be a whole number from 1 to 365");
    setErr("");
    setSaving(true);
    try {
      const r = await api.addReminders({
        today: todayISO(), ...(n ? { days: n } : {}),
        items: rows.map((row) => ({
          name: row.name.trim(), strength: row.strength.trim(),
          slots: SLOTS.filter(({ id }) => row.v[id].on).map(({ id }) => ({ slot: id, time: row.v[id].time, qty: row.v[id].qty })),
        })),
      });
      toast.success(r.items.length === 1 ? `Reminder set for ${r.items[0].name}` : `Reminders set for ${r.items.length} medicines`);
      setRows([emptyRow()]);
      setDays("");
      onAdded();
      if (r.warnings?.length) setWarnings(r.warnings);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Could not set the reminder");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="mb-5">
      <CardHeader icon={<BellPlus className="size-4.5" />} title="Add a reminder"
        description="Type the medicine name and choose when to be reminded. Add every medicine you take in a day. No prescription needed." />
      <CardBody>
        <form onSubmit={save} className="space-y-4" noValidate>
          {rows.map((row, i) => (
            <MedicineRow key={row.key} row={row} n={i + 1} total={rows.length} onChange={(r) => update(row.key, r)}
              onRemove={() => setRows((rs) => rs.filter((x) => x.key !== row.key))} />
          ))}
          <div className="flex flex-wrap items-end justify-between gap-3">
            <Button type="button" variant="outline" disabled={rows.length >= MAX_ROWS} onClick={() => setRows((rs) => [...rs, emptyRow()])}>
              <Plus className="size-4" /> Add another medicine
            </Button>
            <div className="w-full sm:w-56">
              <Input label="For how many days" optional type="number" min={1} max={365} inputMode="numeric" value={days}
                onChange={(e) => setDays(e.target.value)} placeholder="Every day" />
            </div>
          </div>
          {err && <Alert tone="danger">{err}</Alert>}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-slate-500">Use the times and amounts your doctor gave you. MediSafe doesn&apos;t suggest doses.</p>
            <Button type="submit" loading={saving}>
              <BellPlus className="size-4" /> {rows.length > 1 ? `Set ${rows.length} reminders` : "Set reminder"}
            </Button>
          </div>
        </form>
      </CardBody>
      {warnings && (
        <Modal open onClose={() => setWarnings(null)} title="Saved, with something to check" size="md"
          footer={<Button onClick={() => setWarnings(null)}>Got it</Button>}>
          <p className="mb-3 text-sm text-slate-600">We saved the reminder. The automatic check found the following. Please discuss it with your doctor or pharmacist; don&apos;t stop or change a medicine on your own.</p>
          <div className="space-y-2">
            {warnings.map((w, i) => <Alert key={i} tone="warning" title={w.title}>{w.text}</Alert>)}
          </div>
        </Modal>
      )}
    </Card>
  );
}
