"use client";

import { useState } from "react";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { api, type Warning } from "@/lib/api";
import type { Medication } from "@/lib/types";
import { todayISO } from "@/lib/utils";

export type MedDraft = Partial<Omit<Medication, "id">>;

/** Add or edit one of the patient's medicines. Dose and frequency come only from what the user types. */
export function MedicineFormModal({ open, onClose, initial, editId, onSaved }: {
  open: boolean; onClose: () => void; initial?: MedDraft; editId?: number; onSaved?: () => void;
}) {
  const toast = useToast();
  const [f, setF] = useState<MedDraft>({ status: "Current", start: todayISO(), ...initial });
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);
  const [warnings, setWarnings] = useState<Warning[] | null>(null);
  const set = (k: keyof MedDraft) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });

  async function save() {
    if (!f.name?.trim()) return setErr("Enter the medicine name");
    setSaving(true);
    setErr("");
    try {
      const r = editId ? await api.updateMed(editId, f) : await api.addMed(f);
      onSaved?.();
      if (r.warnings?.length) setWarnings(r.warnings);
      else {
        toast.success(editId ? "Medicine updated" : `${r.name} added to your medicines`);
        onClose();
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  if (warnings) {
    return (
      <Modal open={open} onClose={onClose} title="Saved, with something to check" size="md"
        footer={<Button onClick={onClose}>Got it</Button>}>
        <p className="mb-3 text-sm text-slate-600">We saved the medicine. The automatic check found the following. Please discuss it with your doctor or pharmacist; don&apos;t stop or change a medicine on your own.</p>
        <div className="space-y-2">
          {warnings.map((w, i) => <Alert key={i} tone="warning" title={w.title}>{w.text}</Alert>)}
        </div>
      </Modal>
    );
  }

  return (
    <Modal open={open} onClose={onClose} title={editId ? "Edit medicine" : "Add to my medicines"}
      description="Copy dose and frequency exactly as written on your prescription. Leave blank if unsure."
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={save} loading={saving}>Save</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {err && <Alert tone="danger" className="sm:col-span-2">{err}</Alert>}
        <Input label="Medicine name" value={f.name || ""} onChange={set("name")} className="sm:col-span-2" />
        <Input label="Active ingredient" optional value={f.ingredient || ""} onChange={set("ingredient")} />
        <Input label="Strength" optional value={f.strength || ""} onChange={set("strength")} placeholder="e.g. 500 mg" />
        <Input label="Dose" optional value={f.dose || ""} onChange={set("dose")} placeholder="e.g. 1 tablet" />
        <Input label="Frequency" optional value={f.freq || ""} onChange={set("freq")} placeholder="e.g. 1+0+1" hint="Morning + noon + night" />
        <Input label="Start date" optional type="date" value={f.start || ""} onChange={set("start")} />
        <Input label="End date" optional type="date" value={f.end || ""} onChange={set("end")} />
        <Select label="Status" value={f.status || "Current"} onChange={set("status")}>
          <option value="Current">Currently taking</option>
          <option value="Previous">Previously taken</option>
        </Select>
      </div>
    </Modal>
  );
}
