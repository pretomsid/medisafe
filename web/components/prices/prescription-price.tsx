"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Calculator, FileText, Keyboard, Loader2, PiggyBank, RotateCcw, UploadCloud } from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/field";
import { Alert, DemoBadge, DemoBanner, Disclaimer } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { MedicineListInput } from "@/components/prescription/medicine-list-input";
import { UNIT_LABEL } from "@/components/medicine/medicine-row";
import { api, uploadWithProgress } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { DraftItem, PriceEstimate, PriceRequestItem, PrescriptionList } from "@/lib/types";
import { cn, fmtDate, taka, todayISO } from "@/lib/utils";

type Source = "upload" | "type" | "saved";
const MAX = 10 * 1024 * 1024;

const toRequest = (i: DraftItem): PriceRequestItem => ({
  name: i.name, strength: i.strength, product_id: i.product_id, pattern: i.pattern, duration_days: i.duration_days,
  form: i.form, dose: i.dose,
});

const DISCLAIMER = "Estimated medicine cost based on available listed prices. Actual pharmacy prices may vary.";

/** Price a whole prescription: read it (upload / typed / saved), then cost every line for the full course. */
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
  const [items, setItems] = useState<PriceRequestItem[] | null>(null);
  const [qty, setQty] = useState<Record<number, string>>({});      // quantities the patient typed, by line
  const [est, setEst] = useState<PriceEstimate | null>(null);

  // (re)calculate whenever the lines or typed quantities change
  useEffect(() => {
    if (!items?.length) return;
    let live = true;
    const t = setTimeout(() => {
      const req = items.map((it, i) => ({ ...it, quantity: qty[i] ? Number(qty[i]) : null }));
      api.estimatePrices(req).then((r) => live && setEst(r)).catch((e) => live && toast.error(e));
    }, 350);
    return () => { live = false; clearTimeout(t); };
  }, [items, qty]); // eslint-disable-line react-hooks/exhaustive-deps

  function load(list: DraftItem[], name: string, rid: number | null) {
    if (!list.length) {
      toast.error("No medicines were found in this prescription. Try a clearer photo, or type the medicines.");
      return;
    }
    setTitle(name); setRecordId(rid); setQty({}); setEst(null);
    setItems(list.map(toRequest));
  }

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
        toast.error("No medicines could be read from this file. Type them instead.");
        setSource("type");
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

  function reset() { setItems(null); setEst(null); setQty({}); setRecordId(null); setTyped(""); }

  if (!items) {
    return (
      <Card>
        <CardHeader icon={<Calculator className="size-4.5" />} title="Price a whole prescription"
          description="Upload or type a prescription and MediSafe works out the cost of the full course, line by line." />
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
          <Disclaimer>{DISCLAIMER} Quantities come only from the prescription or what you enter.</Disclaimer>
        </CardBody>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      {est?.demo && <DemoBanner />}
      <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
        <Card className="overflow-hidden">
          <CardHeader icon={<FileText className="size-4.5" />} title={title} description="Change any quantity to match what you'll actually buy."
            action={<Button size="sm" variant="ghost" onClick={reset}><RotateCcw className="size-4" /> New calculation</Button>} />
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="bg-canvas text-left text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr><th className="px-5 py-3">Medicine</th><th className="px-3 py-3">How much</th><th className="px-3 py-3 text-right">Unit price</th><th className="px-5 py-3 text-right">Cost</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(est?.items ?? items.map((i) => ({ name: i.name } as Partial<PriceEstimate["items"][number]>))).map((l, i) => (
                  <tr key={i} className="align-top">
                    <td className="px-5 py-3.5">
                      <p className="font-semibold text-ink">{l.name} <span className="font-normal text-slate-500">{l.strength}</span></p>
                      {l.product ? (
                        <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
                          <Link href={`/app/medicine/?id=${l.product.id}`} className="hover:text-brand-700">{l.product.brand} {l.product.strength} · {l.product.maker}</Link>
                          {l.product.is_demo && <DemoBadge />}
                        </p>
                      ) : null}
                      {l.cheapest && (
                        <p className="mt-1.5 inline-flex flex-wrap items-center gap-1 rounded-xl bg-teal-50 px-2.5 py-1 text-xs text-teal-800">
                          <PiggyBank className="size-3.5" /> Same medicine, lower price: <b>{l.cheapest.product.brand}</b> ({l.cheapest.product.maker}) at {taka(l.cheapest.unit_price)}
                          {l.cheapest.saving != null && <> · save <b>{taka(l.cheapest.saving)}</b></>}
                        </p>
                      )}
                      {l.reason && <p className="mt-1 text-xs text-amber-700">{l.reason}</p>}
                      {l.candidates?.length ? (
                        <Select aria-label={`Choose which ${l.name}`} className="mt-1.5 h-9 max-w-xs text-xs" value=""
                          onChange={(e) => e.target.value && setItems((items ?? []).map((it, j) => j === i ? { ...it, product_id: Number(e.target.value) } : it))}>
                          <option value="">Choose the product on the prescription…</option>
                          {l.candidates.map((p) => <option key={p.id} value={p.id}>{p.brand} {p.strength} · {p.form} · {p.maker}</option>)}
                        </Select>
                      ) : null}
                      {l.quote && l.unit_price != null && (
                        <p className="mt-1 text-[11px] text-slate-400">
                          Listed price · {l.quote.source}{l.quote.last_updated ? ` · ${fmtDate(l.quote.last_updated)}` : " · date not stated"}
                          {l.data_status === "stale" && <span className="text-amber-600"> · may be out of date</span>}
                        </p>
                      )}
                    </td>
                    <td className="px-3 py-3.5">
                      <input type="number" min={1} max={10000} inputMode="numeric" aria-label={`Quantity of ${l.name}`}
                        value={qty[i] ?? (l.quantity_source === "prescription" && l.quantity != null ? String(l.quantity) : "")}
                        placeholder="Qty" onChange={(e) => setQty({ ...qty, [i]: e.target.value })}
                        className={cn("h-9 w-24 rounded-lg border px-2.5 text-right focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100",
                          l.estimate == null && l.unit_price != null ? "border-amber-300 bg-amber-50/40" : "border-slate-200")} />
                      <p className="mt-1 text-[11px] text-slate-400">
                        {l.quantity_source === "prescription" && l.per_day && l.duration_days ? `${l.per_day}/day × ${l.duration_days} days`
                          : l.quantity_source === "entered" ? "entered by you" : ""}
                        {l.quantity_unit && l.quantity_unit !== "tablet/capsule" ? ` · ${l.quantity_unit}` : ""}
                      </p>
                    </td>
                    <td className="px-3 py-3.5 text-right">{l.unit_price != null ? <>{taka(l.unit_price)}<span className="block text-[11px] text-slate-400">{UNIT_LABEL[l.unit || ""] ?? ""}</span></> : "—"}</td>
                    <td className="px-5 py-3.5 text-right font-semibold text-ink">{l.estimate != null ? taka(l.estimate) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <div className="space-y-5">
          <Card className="border-0 bg-brand-950 p-6 text-white">
            <p className="text-sm text-brand-200">Estimated total for the prescription</p>
            <p className="mt-1 font-display text-4xl font-bold">{est ? taka(est.total) : <Loader2 className="size-7 animate-spin" />}</p>
            {est && <p className="mt-1 text-sm text-brand-200">{est.priced} of {est.count} medicines priced</p>}
            {est?.saving ? (
              <div className="mt-5 rounded-2xl bg-white/10 p-4">
                <p className="text-sm text-brand-200">With the lowest-priced equivalent brands</p>
                <p className="font-display text-2xl font-bold text-teal-300">{taka(est.cheapest_total)}</p>
                <p className="text-sm">You could save <b>{taka(est.saving)}</b></p>
              </div>
            ) : null}
          </Card>
          {est && est.priced < est.count && (
            <Alert tone="warning" title="Price unavailable for some medicines">
              {est.unpriced?.length ? <b>{est.unpriced.join(", ")}. </b> : null}Not included in the total: enter the quantity, or check the note under each medicine.
            </Alert>
          )}
          {recordId && (
            <Link href={`/app/review/?record=${recordId}`} className="flex items-center justify-between rounded-3xl border border-slate-200 bg-white p-4 text-sm font-semibold text-brand-700 hover:border-brand-300">
              Review & save to My prescriptions <ArrowRight className="size-4" />
            </Link>
          )}
          <Disclaimer>{est?.note ?? DISCLAIMER} Switching brands is only safe when your doctor or pharmacist agrees.</Disclaimer>
        </div>
      </div>
    </div>
  );
}
