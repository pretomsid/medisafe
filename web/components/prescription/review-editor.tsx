"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Check, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Alert, Badge, Disclaimer } from "@/components/ui/feedback";
import { CatalogPicker } from "./catalog-picker";
import { ScheduleEditor } from "./schedule-chips";
import { api } from "@/lib/api";
import { useDebounced } from "@/lib/use-debounce";
import type { DraftItem, InteractionReport } from "@/lib/types";
import { cn, todayISO } from "@/lib/utils";

export type Header = { title: string; doctor: string; patient_name: string; rx_date: string };
type Row = DraftItem & { key: string; checked: boolean };

const blank = (): DraftItem => ({
  raw_text: "", name: "", product_id: null, generic: "", strength: "", form: "", dose: "", frequency: "", pattern: null,
  duration_text: "", duration_days: null, meal: "", instructions: "", uncertain: false,
});

let seq = 0;
const toRow = (i: DraftItem): Row => ({ ...i, key: `r${seq++}`, checked: !i.uncertain });

function ItemCard({ row, index, onChange, onRemove }: { row: Row; index: number; onChange: (r: Partial<Row>) => void; onRemove: () => void }) {
  const flagged = row.uncertain && !row.checked;
  return (
    <div className={cn("rounded-3xl border p-5 transition-colors", flagged ? "border-amber-300 bg-amber-50/40" : "border-slate-200 bg-white")}>
      <div className="flex items-start gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-50 text-sm font-bold text-brand-700">{index + 1}</span>
        <div className="min-w-0 flex-1 space-y-4">
          {row.raw_text && (
            <div className="rounded-xl bg-slate-100/80 px-3 py-2">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">As read from the prescription</p>
              <p className="mt-0.5 break-words font-mono text-sm text-slate-700">{row.raw_text}</p>
            </div>
          )}
          {row.uncertain && (
            <Alert tone="warning" className="py-3" title="Please check this line against the paper"
              action={
                <label className="flex shrink-0 cursor-pointer items-center gap-2 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-amber-900 ring-1 ring-amber-300">
                  <input type="checkbox" checked={row.checked} onChange={(e) => onChange({ checked: e.target.checked })} className="size-4 accent-teal-600" />
                  I&apos;ve checked it
                </label>
              }>
              The reader wasn&apos;t sure, or the name isn&apos;t in our catalogue. MediSafe never replaces it with a different medicine.
            </Alert>
          )}
          {row.suggestion && row.name !== row.suggestion.name && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl bg-brand-50/70 px-3 py-2 text-sm text-slate-700">
              <span>{`Did you mean ${row.suggestion.name}?`}</span>
              <span className="text-xs text-slate-500">{[row.suggestion.generic, row.suggestion.strength, row.suggestion.form].filter(Boolean).join(" · ")}</span>
              <button type="button" className="ml-auto rounded-full bg-white px-3 py-1 text-xs font-semibold text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50"
                onClick={() => onChange({ name: row.suggestion!.name, product_id: row.suggestion!.product_id, generic: row.suggestion!.generic,
                  form: row.suggestion!.form, strength: row.strength || row.suggestion!.strength })}>
                {`Use ${row.suggestion.name}`}
              </button>
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-[1.4fr_1fr_1fr]">
            <Input label="Medicine name" value={row.name} onChange={(e) => onChange({ name: e.target.value })} maxLength={120} />
            <Input label="Strength" optional value={row.strength} onChange={(e) => onChange({ strength: e.target.value })} placeholder="500 mg" maxLength={60} />
            <Input label="Dose per time" optional value={row.dose} onChange={(e) => onChange({ dose: e.target.value })} placeholder="1 tablet" maxLength={60} />
          </div>
          <CatalogPicker initialQuery={row.name} linked={{ id: row.product_id, label: [row.generic, row.form].filter(Boolean).join(" · ") || row.name }}
            onPick={(p) => onChange(p ? { product_id: p.id, generic: p.generic, form: p.form, strength: row.strength || p.strength }
              : { product_id: null, generic: "", form: "" })} />
          <div className="grid gap-3 lg:grid-cols-[1fr_1fr]">
            <div>
              <p className="mb-1.5 text-sm font-medium text-slate-700">Daily schedule <span className="text-xs font-normal text-slate-400">(units per time)</span></p>
              <ScheduleEditor value={row.pattern} onChange={(p) => onChange({ pattern: p })} />
              <Input className="mt-2" value={row.frequency} onChange={(e) => onChange({ frequency: e.target.value })} placeholder="As written, e.g. 1+0+1" aria-label="Frequency as written" maxLength={60} />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Input label="Duration (days)" type="number" min={1} max={366} value={row.duration_days ?? ""}
                onChange={(e) => onChange({ duration_days: e.target.value ? Math.max(1, Math.min(366, Number(e.target.value))) : null })}
                hint={row.duration_days == null ? (row.duration_text ? `Written: "${row.duration_text}"` : "Duration not specified in prescription.") : undefined} />
              <Select label="Meal" value={row.meal} onChange={(e) => onChange({ meal: e.target.value as Row["meal"] })}>
                <option value="">Not specified</option><option value="before">Before meal</option><option value="after">After meal</option>
              </Select>
              <Input label="Special instructions" optional className="sm:col-span-2" value={row.instructions} onChange={(e) => onChange({ instructions: e.target.value })} maxLength={255} />
            </div>
          </div>
        </div>
        <button type="button" onClick={onRemove} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Remove ${row.name || "medicine"}`}>
          <Trash2 className="size-4.5" />
        </button>
      </div>
    </div>
  );
}

function SafetyPreview({ rows }: { rows: Row[] }) {
  const names = useDebounced(rows.filter((r) => r.name.trim()).map((r) => ({ name: r.name.trim(), ingredient: r.generic })), 900);
  const [rep, setRep] = useState<InteractionReport | null>(null);
  const [err, setErr] = useState(false);
  const key = JSON.stringify(names);
  useEffect(() => {
    if (!names.length) return;
    let live = true;
    api.report(names).then((r) => live && (setRep(r), setErr(false))).catch(() => live && setErr(true));
    return () => { live = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!names.length) return null;
  if (err) return <Alert tone="neutral">The safety preview couldn&apos;t run right now. You can still confirm and use the interaction checker later.</Alert>;
  if (!rep) return <Alert tone="neutral">Checking these medicines against your current medicines, allergies and conditions…</Alert>;
  const serious = rep.counts.high + rep.counts.duplicate;
  const moderate = rep.counts.moderate + rep.safety.length;
  return (
    <Alert tone={serious ? "danger" : moderate ? "warning" : "neutral"} title="Safety preview (with your current medicines)">
      {serious || moderate ? (
        <>
          {serious > 0 && <span className="font-semibold">{serious} serious finding{serious > 1 ? "s" : ""}. </span>}
          {moderate > 0 && <span>{moderate} to review. </span>}
          Full details are on the Interaction checker after you confirm. Don&apos;t change any medicine before talking to your doctor or pharmacist.
        </>
      ) : (
        <>No known interaction was identified in the available database. This does not guarantee that the combination is completely safe.</>
      )}
      {rep.unmatched.length > 0 && <p className="mt-1">Not checked (unknown ingredient): {rep.unmatched.join(", ")}.</p>}
    </Alert>
  );
}

export function ReviewEditor({ initialHeader, initialItems, submitLabel, showAddToMeds, onSubmit, image }: {
  initialHeader: Header; initialItems: DraftItem[]; submitLabel: string; showAddToMeds?: boolean;
  onSubmit: (h: Header, items: DraftItem[], addToMeds: boolean) => Promise<void>;
  image?: React.ReactNode;
}) {
  const [h, setH] = useState<Header>(initialHeader);
  const [rows, setRows] = useState<Row[]>(() => (initialItems.length ? initialItems : [blank()]).map(toRow));
  const [addToMeds, setAddToMeds] = useState(true);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  const unchecked = rows.filter((r) => r.uncertain && !r.checked).length;
  const unnamed = rows.some((r) => !r.name.trim());
  const futureDate = h.rx_date > todayISO();
  const stats = useMemo(() => ({
    matched: rows.filter((r) => r.product_id).length,
    noDuration: rows.filter((r) => r.duration_days == null).length,
  }), [rows]);

  async function submit() {
    if (unnamed) return setErr("Every row needs a medicine name, or remove the empty row.");
    if (unchecked) return setErr(`Check the ${unchecked} highlighted line${unchecked > 1 ? "s" : ""} against the prescription first.`);
    if (futureDate) return setErr("The prescription date can't be in the future.");
    setErr("");
    setSaving(true);
    try {
      // checked rows are saved as confirmed by the user; still keep the flag if they didn't match the catalogue
      await onSubmit(h, rows.map((row) => {
        const { checked, ...r } = row;
        delete (r as Partial<Row>).key;
        return { ...r, uncertain: r.uncertain && !checked };
      }), addToMeds);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save");
      setSaving(false);
    }
  }

  return (
    <div className={cn("grid gap-5", image && "xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]")}>
      {image && <div className="xl:sticky xl:top-22 xl:self-start">{image}</div>}
      <div className="space-y-5">
        <Card>
          <CardHeader title="Prescription details" description="Fill in only what is written." />
          <CardBody className="grid gap-4 sm:grid-cols-2">
            <Input label="Title" value={h.title} onChange={(e) => setH({ ...h, title: e.target.value })} maxLength={200} />
            <Input label="Prescription date" type="date" max={todayISO()} value={h.rx_date} onChange={(e) => setH({ ...h, rx_date: e.target.value })} error={futureDate ? "Can't be in the future" : undefined} />
            <Input label="Doctor" optional value={h.doctor} onChange={(e) => setH({ ...h, doctor: e.target.value })} maxLength={120} />
            <Input label="Patient name on prescription" optional value={h.patient_name} onChange={(e) => setH({ ...h, patient_name: e.target.value })} maxLength={120} />
          </CardBody>
        </Card>

        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-lg font-semibold text-ink">Medicines ({rows.length})</h2>
          <Badge tone="teal"><Check className="size-3" /> {stats.matched} matched</Badge>
          {unchecked > 0 && <Badge tone="amber"><AlertTriangle className="size-3" /> {unchecked} to check</Badge>}
          {stats.noDuration > 0 && <Badge>{stats.noDuration} without duration</Badge>}
        </div>

        <div className="space-y-4">
          {rows.map((r, i) => (
            <ItemCard key={r.key} row={r} index={i}
              onChange={(p) => setRows(rows.map((x) => (x.key === r.key ? { ...x, ...p } : x)))}
              onRemove={() => setRows(rows.filter((x) => x.key !== r.key))} />
          ))}
          {rows.length < 30 && (
            <button type="button" onClick={() => setRows([...rows, toRow(blank())])}
              className="flex w-full items-center justify-center gap-2 rounded-3xl border-2 border-dashed border-slate-200 py-4 text-sm font-semibold text-slate-500 hover:border-brand-300 hover:text-brand-700">
              <Plus className="size-4" /> Add a medicine that was missed
            </button>
          )}
        </div>

        <SafetyPreview rows={rows} />

        <Card className="p-5">
          {err && <Alert tone="danger" className="mb-4">{err}</Alert>}
          {showAddToMeds && (
            <label className="mb-4 flex cursor-pointer items-start gap-3 text-sm text-slate-700">
              <input type="checkbox" checked={addToMeds} onChange={(e) => setAddToMeds(e.target.checked)} className="mt-0.5 size-4 accent-brand-600" />
              <span><span className="font-semibold text-ink">Add these to My medicines and my daily schedule.</span> Medicines you already take are skipped, not duplicated.</span>
            </label>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button size="lg" onClick={submit} loading={saving} disabled={!rows.length}>
              <ShieldAlert className="size-4" /> {submitLabel}
            </Button>
            <Disclaimer className="flex-1">Confirming saves what you entered. MediSafe doesn&apos;t change doses or durations.</Disclaimer>
          </div>
        </Card>
      </div>
    </div>
  );
}
