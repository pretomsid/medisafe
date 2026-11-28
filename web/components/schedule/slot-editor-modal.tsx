"use client";

import { useState } from "react";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { SLOTS } from "@/components/prescription/schedule-chips";
import { api } from "@/lib/api";
import { useT } from "@/lib/i18n";
import type { Medication, Slot } from "@/lib/types";
import { cn } from "@/lib/utils";

const DEFAULT_TIME: Record<Slot, string> = { morning: "08:00", noon: "13:00", evening: "18:00", night: "21:00" };

type S = { on: boolean; time: string; qty: number };

/** Set which times a medicine is taken and when to be reminded. Quantities come from the user's prescription. */
export function SlotEditorModal({ med, onClose, onSaved }: { med: Medication; onClose: () => void; onSaved: () => void }) {
  const t = useT();
  const toast = useToast();
  const init = Object.fromEntries(SLOTS.map(({ id }) => {
    const s = med.slots?.find((x) => x.slot === id);
    return [id, { on: !!s, time: s?.time || DEFAULT_TIME[id], qty: s?.qty || 1 }];
  })) as Record<Slot, S>;
  const [v, setV] = useState(init);
  const [reminders, setReminders] = useState(!!med.reminders);
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      await api.setSchedule(med.id, SLOTS.filter(({ id }) => v[id].on).map(({ id }) => ({ slot: id, time: v[id].time, qty: v[id].qty })), reminders);
      toast.success(`Schedule saved for ${med.name}`);
      onSaved();
      onClose();
    } catch (e) { toast.error(e); } finally { setSaving(false); }
  }

  return (
    <Modal open onClose={onClose} title={`Schedule: ${med.name}`} description={med.freq ? `Prescription says: ${med.freq}` : "Set this from your prescription."}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={save} loading={saving}>Save</Button></>}>
      <div className="space-y-3">
        {SLOTS.map(({ id, icon: Icon }) => (
          <div key={id} className={cn("flex flex-wrap items-center gap-3 rounded-2xl border p-3", v[id].on ? "border-brand-200 bg-brand-50/40" : "border-slate-200")}>
            <label className="flex w-32 cursor-pointer items-center gap-2 font-medium text-ink">
              <input type="checkbox" checked={v[id].on} onChange={(e) => setV({ ...v, [id]: { ...v[id], on: e.target.checked } })} className="size-4 accent-brand-600" />
              <Icon className="size-4 text-brand-600" /> {t(id)}
            </label>
            <input type="time" value={v[id].time} disabled={!v[id].on} aria-label={`${id} time`}
              onChange={(e) => setV({ ...v, [id]: { ...v[id], time: e.target.value } })}
              className="h-9 rounded-lg border border-slate-200 px-2 text-sm disabled:opacity-40" />
            <label className="flex items-center gap-2 text-sm text-slate-600">
              Units
              <input type="number" min={0.25} max={10} step={0.25} value={v[id].qty} disabled={!v[id].on}
                onChange={(e) => setV({ ...v, [id]: { ...v[id], qty: Number(e.target.value) || 1 } })}
                className="h-9 w-20 rounded-lg border border-slate-200 px-2 text-sm disabled:opacity-40" />
            </label>
          </div>
        ))}
        <label className="flex cursor-pointer items-start gap-3 rounded-2xl bg-canvas p-3 text-sm">
          <input type="checkbox" checked={reminders} onChange={(e) => setReminders(e.target.checked)} className="mt-0.5 size-4 accent-brand-600" />
          <span><span className="font-semibold text-ink">Remind me at these times.</span> Browser reminders appear while MediSafe is open in a tab.</span>
        </label>
        <Alert tone="neutral">Use the times and quantities on your prescription. MediSafe doesn&apos;t suggest doses.</Alert>
      </div>
    </Modal>
  );
}
