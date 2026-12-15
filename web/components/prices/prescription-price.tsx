"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle, ArrowRight, Calculator, ChevronDown, FileText, Keyboard, ListPlus, Loader2, PiggyBank, Plus, RotateCcw, Search,
  Trash2, UploadCloud,
} from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Alert, DemoBadge, DemoBanner, Disclaimer, EmptyState, SkeletonRows } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { MedicineListInput } from "@/components/prescription/medicine-list-input";
import { CatalogPicker } from "@/components/prescription/catalog-picker";
import { ScheduleEditor } from "@/components/prescription/schedule-chips";
import { UNIT_LABEL } from "@/components/medicine/medicine-row";
import { api, uploadWithProgress } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem, DraftItem, PriceEstimate, PriceLine, PriceRequestItem, PrescriptionList } from "@/lib/types";
import { cn, fmtDate, taka, todayISO } from "@/lib/utils";

type Source = "upload" | "type" | "saved";
const MAX = 10 * 1024 * 1024;
const MAX_ROWS = 30;              // the price API accepts up to 30 lines
const DISCLAIMER = "Estimated medicine cost based on available listed prices. Actual pharmacy prices may vary.";

/** One editable line. qty = the quantity the patient typed ("" = use the one worked out from schedule x duration). */
type Row = DraftItem & { key: string; qty: string; open: boolean };

/** Only the prescription fields (a saved prescription also carries ids, cost, dates). Missing = not specified. */
const clean = (i: Partial<DraftItem>): DraftItem => ({
  raw_text: i.raw_text ?? "", name: i.name ?? "", product_id: i.product_id ?? null, generic: i.generic ?? "",
  strength: i.strength ?? "", form: i.form ?? "", dose: i.dose ?? "", frequency: i.frequency ?? "", pattern: i.pattern ?? null,
  duration_text: i.duration_text ?? "", duration_days: i.duration_days ?? null, meal: i.meal ?? "",
  instructions: i.instructions ?? "", uncertain: !!i.uncertain, suggestion: i.suggestion ?? null,
});

let seq = 0;
const toRow = (i: Partial<DraftItem>, open = false): Row => ({ ...clean(i), key: `p${seq++}`, qty: "", open });

/** A typed quantity is used only when it is a number from 1 to 10,000. */
const typedQty = (s: string) => {
  const n = Number(s);
  return s.trim() !== "" && Number.isFinite(n) && n >= 1 && n <= 10000 ? n : null;
};

const toRequest = (r: Row): PriceRequestItem => ({
  name: r.name.trim(), strength: r.strength, product_id: r.product_id, pattern: r.pattern, duration_days: r.duration_days,
  form: r.form, dose: r.dose, generic: r.generic, quantity: typedQty(r.qty),
});

const UNIT_PLURAL: Record<string, string> = { "tablet/capsule": "tablets/capsules", pack: "packs" };

function QuantityField({ row, line, onChange }: { row: Row; line?: PriceLine; onChange: (p: Partial<Row>) => void }) {
  const fromRx = line?.quantity_source === "prescription" && line.quantity != null ? line.quantity : null;
  const overridden = row.qty !== "";
  const invalid = overridden && typedQty(row.qty) == null;
  const unit = line?.quantity_unit ? UNIT_PLURAL[line.quantity_unit] ?? line.quantity_unit : "";
  const shownValue = overridden ? row.qty : fromRx != null ? String(fromRx) : "";
  // while the box has focus it shows exactly what is typed, so clearing it doesn't snap back to the calculated number
  const [draft, setDraft] = useState<string | null>(null);
  return (
    <div>
      <label className="mb-1.5 block text-sm font-medium text-slate-700" htmlFor={`qty-${row.key}`}>Quantity to buy</label>
      <input id={`qty-${row.key}`} type="number" min={1} max={10000} inputMode="decimal" aria-label={`Quantity of ${row.name || "medicine"}`}
        value={draft ?? shownValue} placeholder="Qty"
        onFocus={() => setDraft(shownValue)} onBlur={() => setDraft(null)}
        onChange={(e) => { setDraft(e.target.value); onChange({ qty: e.target.value }); }}
        className={cn("h-11 w-full rounded-xl border px-3.5 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100",
          invalid ? "border-rose-300 bg-rose-50/40" : overridden ? "border-brand-300 bg-brand-50/40" : "border-slate-200")} />
      <div className="mt-1.5 text-xs text-slate-500">
        {invalid ? <p className="text-rose-600">Enter a number from 1 to 10,000</p>
          : overridden ? (
            <p className="flex flex-wrap items-center gap-x-2">
              <span>Entered by you</span>{unit && <span>· <span>{unit}</span></span>}
              <button type="button" onClick={() => onChange({ qty: "" })} className="font-semibold text-brand-600 hover:underline">Use calculated quantity</button>
            </p>
          ) : fromRx != null && line?.per_day && line.duration_days ? (
            <p>{`Calculated: ${line.per_day}/day × ${line.duration_days} days`}{unit && <> · <span>{unit}</span></>}</p>
          ) : <p className="text-amber-700">Not calculated: needs the daily schedule and duration. You can type it.</p>}
        {!overridden && fromRx == null && line?.pack && (
          <button type="button" onClick={() => onChange({ qty: String(line.pack!.size) })}
            className="mt-1.5 rounded-full bg-brand-50 px-2.5 py-1 font-semibold text-brand-700 ring-1 ring-brand-200 hover:bg-brand-100">
            {line.pack.label === "strip" ? `Buy 1 strip (${line.pack.size}) · ${taka(line.pack.price)}` : `Buy 1 pack (${line.pack.size}) · ${taka(line.pack.price)}`}
          </button>
        )}
      </div>
    </div>
  );
}

function LineCost({ line, pending }: { line?: PriceLine; pending: boolean }) {
  if (!line) return <span className="inline-flex items-center gap-1.5 text-sm text-slate-400"><Loader2 className="size-4 animate-spin" /> Calculating…</span>;
  return (
    <div className={cn("text-right transition-opacity", pending && "opacity-50")}>
      {line.estimate != null ? (
        <>
          <p className="font-display text-lg font-bold text-ink">{taka(line.estimate)}</p>
          {line.unit_price != null && <p className="text-[11px] text-slate-400">{taka(line.unit_price)} {UNIT_LABEL[line.unit || ""] ?? ""}</p>}
        </>
      ) : line.unit_price != null ? (
        <>
          <p className="font-display text-base font-bold text-ink">{taka(line.unit_price)} <span className="text-xs font-normal text-slate-500">{UNIT_LABEL[line.unit || ""] ?? ""}</span></p>
          <span className="inline-flex rounded-full bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-800 ring-1 ring-sky-200">Quantity needed</span>
        </>
      ) : <span className="inline-flex rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800 ring-1 ring-amber-200">Price unavailable</span>}
    </div>
  );
}

function RowCard({ row, index, line, pending, onChange, onRemove }: {
  row: Row; index: number; line?: PriceLine; pending: boolean; onChange: (p: Partial<Row>) => void; onRemove: () => void;
}) {
  return (
    <div className={cn("rounded-3xl border bg-white p-4 sm:p-5", row.uncertain ? "border-amber-300" : "border-slate-200")}>
      <div className="flex items-start gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-50 text-sm font-bold text-brand-700">{index + 1}</span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-ink" translate="no">{row.name.trim() || <span className="text-slate-400">New medicine</span>} <span className="font-normal text-slate-500">{row.strength}</span></p>
          {line?.product && (
            <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
              <span>Priced as</span>
              <Link href={`/app/medicine/?id=${line.product.id}`} className="font-medium hover:text-brand-700" translate="no">{line.product.brand} {line.product.strength} · {line.product.maker}</Link>
              {line.product.is_demo && <DemoBadge />}
            </p>
          )}
        </div>
        <LineCost line={line} pending={pending} />
        <button type="button" onClick={onRemove} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Remove ${row.name || "medicine"}`}>
          <Trash2 className="size-4.5" />
        </button>
      </div>

      <div className="mt-4 space-y-4 sm:pl-11">
        {row.raw_text && (
          <div className="rounded-xl bg-slate-100/80 px-3 py-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">As read from the prescription</p>
            <p className="mt-0.5 break-words font-mono text-sm text-slate-700" translate="no">{row.raw_text}</p>
          </div>
        )}
        {row.uncertain && (
          <p className="flex items-start gap-2 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" /> The reader wasn&apos;t sure about this line. Check it against the prescription and correct it below.
          </p>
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

        <div className="grid gap-3 sm:grid-cols-[1.4fr_1fr]">
          {/* a new name or strength is matched to the catalogue again, so the price always belongs to what is written */}
          <Input label="Medicine name (brand)" value={row.name} maxLength={120} placeholder="e.g. Napa"
            onChange={(e) => onChange({ name: e.target.value, product_id: null, generic: "", form: "" })} />
          <Input label="Strength" optional value={row.strength} maxLength={60} placeholder="500 mg"
            onChange={(e) => onChange({ strength: e.target.value, product_id: null })} />
        </div>
        <CatalogPicker initialQuery={row.name}
          linked={{ id: row.product_id, label: [line?.product?.brand, row.generic, row.form].filter(Boolean).join(" · ") || row.name }}
          onPick={(p) => onChange(p ? { product_id: p.id, generic: p.generic, form: p.form, strength: p.strength, name: row.name.trim() ? row.name : p.brand }
            : { product_id: null })} />

        <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
          <div>
            <p className="mb-1.5 text-sm font-medium text-slate-700">Daily schedule <span className="text-xs font-normal text-slate-400">(units per time)</span></p>
            <ScheduleEditor value={row.pattern} onChange={(p) => onChange({ pattern: p })} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Duration (days)" type="number" min={1} max={366} value={row.duration_days ?? ""}
              onChange={(e) => onChange({ duration_days: e.target.value ? Math.max(1, Math.min(366, Math.round(Number(e.target.value)) || 1)) : null })}
              hint={row.duration_days == null ? (row.duration_text ? `Written: "${row.duration_text}"` : "Duration not specified in prescription.") : undefined} />
            <QuantityField row={row} line={line} onChange={onChange} />
          </div>
        </div>

        <button type="button" onClick={() => onChange({ open: !row.open })} aria-expanded={row.open}
          className="inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:underline">
          <ChevronDown className={cn("size-4 transition-transform", row.open && "rotate-180")} /> {row.open ? "Fewer details" : "More details"}
        </button>
        {row.open && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Generic name" optional value={row.generic} maxLength={120} placeholder="e.g. Paracetamol"
              onChange={(e) => onChange({ generic: e.target.value })} />
            <Input label="Dosage form" optional value={row.form} maxLength={60} placeholder="Tablet, syrup…"
              onChange={(e) => onChange({ form: e.target.value })} />
            <Input label="Dose per time" optional value={row.dose} maxLength={60} placeholder="1 tablet or 5 ml"
              onChange={(e) => onChange({ dose: e.target.value })} hint="For syrups, the dose in ml is needed to work out the bottles." />
            <Input label="Frequency as written" optional value={row.frequency} maxLength={60} placeholder="e.g. 1+0+1"
              onChange={(e) => onChange({ frequency: e.target.value })} />
            <Select label="Meal" value={row.meal} onChange={(e) => onChange({ meal: e.target.value as Row["meal"] })}>
              <option value="">Not specified</option><option value="before">Before meal</option><option value="after">After meal</option>
            </Select>
            <Input label="Special instructions" optional value={row.instructions} maxLength={255}
              onChange={(e) => onChange({ instructions: e.target.value })} />
          </div>
        )}

        {line && (
          <div className="space-y-1.5">
            {line.reason && <p className="text-xs text-amber-700">{line.reason}</p>}
            {line.candidates?.length ? (
              <Select aria-label={`Choose which ${line.name}`} className="h-9 max-w-md text-xs" value=""
                onChange={(e) => {
                  const c = line.candidates?.find((x) => String(x.id) === e.target.value);
                  if (c) onChange({ product_id: c.id, generic: c.generic, form: c.form, strength: c.strength });
                }}>
                <option value="">Choose the product on the prescription…</option>
                {line.candidates.map((p) => <option key={p.id} value={p.id}>{p.brand} {p.strength} · {p.form} · {p.maker}</option>)}
              </Select>
            ) : null}
            {line.cheapest && (
              <p className="inline-flex flex-wrap items-center gap-1 rounded-xl bg-teal-50 px-2.5 py-1 text-xs text-teal-800">
                <PiggyBank className="size-3.5" /> Same medicine, lower price: <b translate="no">{line.cheapest.product.brand}</b> ({line.cheapest.product.maker}) at {taka(line.cheapest.unit_price)}
                {line.cheapest.saving != null && <> · save <b>{taka(line.cheapest.saving)}</b></>}
              </p>
            )}
            {line.quote && line.unit_price != null && (
              <p className="text-[11px] text-slate-400">
                Listed price · {line.quote.source}{line.quote.last_updated ? ` · ${fmtDate(line.quote.last_updated)}` : " · date not stated"}
                {line.data_status === "stale" && <span className="text-amber-600"> · may be out of date</span>}
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/** Search the MediSafe catalogue and add a medicine, or add one as written when it isn't listed. */
function AddMedicine({ onAdd, full }: { onAdd: (i: Partial<DraftItem>) => void; full: boolean }) {
  const [q, setQ] = useState("");
  const dq = useDebounced(q.trim(), 250);
  const { data, isLoading } = useApi<CatalogItem[]>(!full && dq.length >= 2 ? `/catalog?${new URLSearchParams({ q: dq, limit: "6" })}` : null);
  const add = (i: Partial<DraftItem>) => { onAdd(i); setQ(""); };

  if (full) return <Alert tone="neutral">{`The list is full (${MAX_ROWS} medicines). Remove one to add another.`}</Alert>;
  return (
    <Card>
      <CardHeader icon={<ListPlus className="size-4.5" />} title="Add a medicine" description="Missed or misread by the reader? Search the MediSafe database, or add it as written." />
      <CardBody className="space-y-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Brand or generic, e.g. Seclo 20" aria-label="Search medicines to add"
            className="h-11 w-full rounded-xl border border-slate-200 pl-10 pr-3.5 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100" />
        </div>
        {dq.length >= 2 && (
          isLoading ? <SkeletonRows rows={2} /> : !data?.length ? (
            <p className="text-sm text-slate-500">Not in the MediSafe database. You can still add it as written; its price will show as unavailable.</p>
          ) : (
            <ul className="divide-y divide-slate-100 rounded-2xl border border-slate-100">
              {data.map((m) => (
                <li key={m.id} className="flex items-center gap-3 px-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-1.5 truncate text-sm font-semibold text-ink"><span className="truncate" translate="no">{m.brand} <span className="font-normal text-slate-500">{m.strength}</span></span>{m.is_demo && <DemoBadge />}</p>
                    <p className="truncate text-xs text-slate-500" translate="no">{m.generic} · {m.form} · {m.maker}</p>
                  </div>
                  <Button size="sm" variant="secondary" aria-label={`Add ${m.brand}`}
                    onClick={() => add({ name: m.brand, product_id: m.id, generic: m.generic, strength: m.strength, form: m.form })}>
                    <Plus className="size-4" /> Add
                  </Button>
                </li>
              ))}
            </ul>
          )
        )}
        <Button variant="outline" size="sm" onClick={() => add({ name: q.trim() })}>
          <Plus className="size-4" /> {q.trim() ? "Add as written" : "Add an empty line"}
        </Button>
      </CardBody>
    </Card>
  );
}

/** Price a whole prescription: read it (upload / typed / saved), correct every line, then cost the full course. */
export function PrescriptionPrice() {
  const toast = useToast();
  const fileInput = useRef<HTMLInputElement>(null);
  const [source, setSource] = useState<Source>("upload");
  const [busy, setBusy] = useState("");
  const [typed, setTyped] = useState("");
  const [savedId, setSavedId] = useState("");
  const saved = useApi<PrescriptionList>("/prescriptions");

  const [title, setTitle] = useState("");
  const [recordId, setRecordId] = useState<number | null>(null);
  const [rows, setRows] = useState<Row[] | null>(null);           // null = still choosing the prescription
  // the last answer and the request it answered: lines are matched to rows by key, so edits never mix them up
  const [est, setEst] = useState<{ req: string; keys: string[]; data: PriceEstimate } | null>(null);

  const reqKey = rows ? JSON.stringify(rows.map(toRequest)) : "";
  const pending = !!rows?.length && est?.req !== reqKey;

  // recalculate whenever a line is edited, added or removed
  useEffect(() => {
    if (!rows?.length) return;            // an empty list shows no total; old results are ignored
    let live = true;
    const keys = rows.map((r) => r.key);
    const req = rows.map(toRequest);
    const t = setTimeout(() => {
      api.estimatePrices(req).then((r) => live && setEst({ req: reqKey, keys, data: r })).catch((e) => live && toast.error(e));
    }, 400);
    return () => { live = false; clearTimeout(t); };
  }, [reqKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const lineFor = (key: string) => {
    const i = est ? est.keys.indexOf(key) : -1;
    return i >= 0 ? est!.data.items[i] : undefined;
  };
  const update = (key: string, p: Partial<Row>) => setRows((rs) => rs && rs.map((r) => (r.key === key ? { ...r, ...p } : r)));
  const remove = (key: string) => setRows((rs) => rs && rs.filter((r) => r.key !== key));
  const add = (i: Partial<DraftItem>) => setRows((rs) => [...(rs ?? []), toRow(i, true)].slice(0, MAX_ROWS));

  function load(list: Partial<DraftItem>[], name: string, rid: number | null) {
    if (!list.length) {
      toast.error("No medicines were found in this prescription. Try a clearer photo, type the medicines, or add them one by one.");
      return;
    }
    setTitle(name); setRecordId(rid); setEst(null);
    setRows(list.slice(0, MAX_ROWS).map((i) => toRow(i)));
  }

  function startEmpty() { setTitle("My prescription"); setRecordId(null); setEst(null); setRows([]); }

  async function fromFile(f: File) {
    if (!/\.(jpe?g|png|pdf)$/i.test(f.name)) return toast.error("Use a JPG, PNG or PDF file");
    if (f.size > MAX) return toast.error("The file is larger than 10 MB");
    const fd = new FormData();
    fd.append("file", f); fd.append("cat", "Prescription"); fd.append("title", `Price check: ${f.name}`.slice(0, 180)); fd.append("date", todayISO());
    try {
      setBusy("Uploading…");
      const rec = await uploadWithProgress(fd, (p) => setBusy(`Uploading… ${p}%`));
      const ok = rec.extracted?.status === "ok" && !!rec.extracted.medicines?.length;
      if (!ok) {
        // nothing readable: open an empty list so the patient can add the medicines by hand
        toast.error("No medicines could be read from this file. Add them below by searching or typing.");
        setTitle(`Price check: ${f.name}`); setRecordId(rec.id); setEst(null); setRows([]);
        return;
      }
      const d = await api.draft(rec.id);
      load(d.items, d.title || f.name, rec.id);
    } catch (e) { toast.error(e); } finally { setBusy(""); }
  }

  async function fromTyped() {
    if (!typed.trim()) return toast.error("Type at least one medicine");
    try {
      setBusy("Reading your list…");
      const rec = await api.typedRx({ text: typed, title: "Price check (typed)" });
      const d = await api.draft(rec.id);
      load(d.items, "Typed list", rec.id);
    } catch (e) { toast.error(e); } finally { setBusy(""); }
  }

  async function fromSaved() {
    if (!savedId) return toast.error("Choose a prescription");
    try {
      setBusy("Loading…");
      const rx = await api.prescription(Number(savedId));
      load(rx.items, rx.title, null);
    } catch (e) { toast.error(e); } finally { setBusy(""); }
  }

  function reset() { setRows(null); setEst(null); setRecordId(null); setTyped(""); }

  if (!rows) {
    return (
      <Card>
        <CardHeader icon={<Calculator className="size-4.5" />} title="Price a whole prescription"
          description="Upload or type a prescription, check every medicine MediSafe read, and see the cost of the full course." />
        <CardBody className="space-y-5">
          <Tabs value={source} onChange={setSource} className="w-fit" tabs={[
            { id: "upload", label: <span className="flex items-center gap-1.5"><UploadCloud className="size-4" /> Upload</span> },
            { id: "type", label: <span className="flex items-center gap-1.5"><Keyboard className="size-4" /> Type</span> },
            { id: "saved", label: <span className="flex items-center gap-1.5"><FileText className="size-4" /> Saved prescription</span> },
          ]} />
          {busy ? (
            <div className="flex items-center gap-3 rounded-3xl bg-canvas p-8 text-sm text-slate-600"><Loader2 className="size-5 animate-spin text-brand-600" /> {busy}</div>
          ) : source === "upload" ? (
            <div onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) fromFile(f); }}
              className="flex flex-col items-center rounded-3xl border-2 border-dashed border-slate-200 bg-canvas px-6 py-10 text-center">
              <div className="grid size-14 place-items-center rounded-2xl bg-white text-brand-600 shadow-soft"><UploadCloud className="size-6" /></div>
              <p className="mt-4 font-semibold text-ink">Drop a prescription photo or PDF here</p>
              <p className="mt-1 text-sm text-slate-500">JPG, PNG or PDF, up to 10 MB</p>
              <Button className="mt-5" onClick={() => fileInput.current?.click()}>Choose file</Button>
              <input ref={fileInput} type="file" hidden accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf" aria-label="Prescription file"
                onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) fromFile(f); }} />
            </div>
          ) : source === "type" ? (
            <div className="space-y-3">
              <MedicineListInput label="Medicines, one per line" rows={6} value={typed} onChange={setTyped}
                placeholder={"Napa 500 mg 1+0+1 7 days\nSeclo 20 mg 1+0+0 14 days"} hint="Include the schedule (1+0+1) and duration (7 days) so the quantity can be worked out." />
              <Button onClick={fromTyped}><Calculator className="size-4" /> Calculate price</Button>
            </div>
          ) : (
            <div className="flex flex-wrap items-end gap-3">
              <Select label="Your confirmed prescriptions" value={savedId} onChange={(e) => setSavedId(e.target.value)} className="min-w-72 flex-1">
                <option value="">Choose…</option>
                {saved.data?.prescriptions.map((p) => <option key={p.id} value={p.id}>{p.title} · {fmtDate(p.rx_date)} · {p.item_count} medicines</option>)}
              </Select>
              <Button onClick={fromSaved} disabled={!savedId}><Calculator className="size-4" /> Calculate price</Button>
              {saved.data && !saved.data.prescriptions.length && <p className="w-full text-sm text-slate-500">No confirmed prescriptions yet. Upload one instead.</p>}
            </div>
          )}
          {!busy && (
            <button type="button" onClick={startEmpty} className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand-600 hover:underline">
              <ListPlus className="size-4" /> Or add medicines one by one
            </button>
          )}
          <Disclaimer>{DISCLAIMER} Quantities come only from the prescription or what you enter.</Disclaimer>
        </CardBody>
      </Card>
    );
  }

  const data = est?.data;
  return (
    <div className="space-y-5">
      {data?.demo && rows.length > 0 && <DemoBanner />}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-4">
          <Card>
            <CardHeader icon={<FileText className="size-4.5" />} title={title}
              description="Check each medicine against the prescription. Edit anything that was misread, remove what isn't on it, and add what was missed. The total updates as you go."
              action={<Button size="sm" variant="ghost" onClick={reset}><RotateCcw className="size-4" /> New calculation</Button>} />
          </Card>
          {rows.length === 0 && (
            <Card><EmptyState icon={Calculator} title="No medicines in the list">Add the medicines from the prescription below.</EmptyState></Card>
          )}
          {rows.map((r, i) => (
            <RowCard key={r.key} row={r} index={i} line={lineFor(r.key)} pending={pending}
              onChange={(p) => update(r.key, p)} onRemove={() => remove(r.key)} />
          ))}
          <AddMedicine onAdd={add} full={rows.length >= MAX_ROWS} />
        </div>

        <div className="space-y-5 lg:sticky lg:top-22 lg:self-start">
          <Card className="border-0 bg-brand-950 p-6 text-white">
            <p className="flex items-center justify-between text-sm text-brand-200">
              Estimated total for the prescription
              {pending && <Loader2 className="size-4 animate-spin" aria-label="Updating" />}
            </p>
            <p className={cn("mt-1 font-display text-4xl font-bold transition-opacity", pending && "opacity-60")}>
              {!rows.length ? "—" : data ? taka(data.total) : <Loader2 className="size-7 animate-spin" />}
            </p>
            {data && rows.length > 0 && <p className="mt-1 text-sm text-brand-200">{`${data.priced} of ${data.count} medicines priced`}</p>}
            {data && rows.length > 0 && data.total == null && <p className="mt-1 text-sm text-brand-200">
              {data.needs_quantity?.length ? "Add how many you will buy to see the total." : "No medicine could be priced yet."}
            </p>}
            {data?.saving ? (
              <div className="mt-5 rounded-2xl bg-white/10 p-4">
                <p className="text-sm text-brand-200">With the lowest-priced equivalent brands</p>
                <p className="font-display text-2xl font-bold text-teal-300">{taka(data.cheapest_total)}</p>
                <p className="text-sm">You could save <b>{taka(data.saving)}</b></p>
              </div>
            ) : null}
          </Card>
          {data && rows.length > 0 && !!data.needs_quantity?.length && (
            <Alert tone="info" title="Quantity needed">
              <b translate="no">{data.needs_quantity.map((n) => n || "Unnamed").join(", ")}. </b>
              The listed price is known, but not how many to buy. Set the daily schedule and duration, type the quantity, or use the &quot;Buy 1 strip&quot; button.
            </Alert>
          )}
          {data && rows.length > 0 && (data.no_price ?? (data.priced < data.count ? data.unpriced : [])).length > 0 && (
            <Alert tone="warning" title="Price unavailable for some medicines">
              <b translate="no">{(data.no_price ?? data.unpriced).map((n) => n || "Unnamed").join(", ")}. </b>
              These are left out of the total, not counted as ৳0. Check the note under each medicine.
            </Alert>
          )}
          {recordId && (
            <Link href={`/app/review/?record=${recordId}`} className="block rounded-3xl border border-slate-200 bg-white p-4 text-sm hover:border-brand-300">
              <span className="flex items-center justify-between font-semibold text-brand-700">Save to My prescriptions <ArrowRight className="size-4" /></span>
              <span className="mt-1 block text-xs text-slate-500">Opens the review page with the lines as read. Changes made here are not carried over.</span>
            </Link>
          )}
          <Disclaimer>{data?.note ?? DISCLAIMER} Switching brands is only safe when your doctor or pharmacist agrees.</Disclaimer>
        </div>
      </div>
    </div>
  );
}
