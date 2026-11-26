"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { FileText, Keyboard, RefreshCw, ScanSearch } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Alert, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Modal } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { ReviewEditor, type Header } from "@/components/prescription/review-editor";
import { api, type Warning } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { ocrImage } from "@/lib/ocr";
import type { Draft, DraftItem, PrescriptionDetail, RecordItem } from "@/lib/types";
import { todayISO } from "@/lib/utils";

type Rec = RecordItem & { has_file: boolean; prescription_id: number | null };

function OriginalFile({ rec }: { rec: Rec }) {
  const isPdf = /\.pdf$/i.test(rec.file);
  return (
    <Card className="overflow-hidden">
      <CardHeader icon={<FileText className="size-4.5" />} title="Original prescription" description={rec.file} />
      <CardBody>
        {isPdf ? (
          <div className="rounded-2xl bg-canvas p-6 text-center">
            <p className="text-sm text-slate-600">PDF files open in a new tab.</p>
            <a href={api.recordInlineUrl(rec.id)} target="_blank" rel="noopener noreferrer" className="mt-3 inline-block text-sm font-semibold text-brand-600 hover:underline">Open the PDF</a>
          </div>
        ) : (
          <a href={api.recordInlineUrl(rec.id)} target="_blank" rel="noopener noreferrer" title="Open full size">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={api.recordInlineUrl(rec.id)} alt="Uploaded prescription" className="max-h-[70vh] w-full rounded-2xl bg-slate-100 object-contain" />
          </a>
        )}
      </CardBody>
    </Card>
  );
}

function NothingFound({ rec, draft, onUpdated }: { rec: Rec; draft: Draft; onUpdated: () => void }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState("");
  async function typed() {
    if (!text.trim()) return toast.error("Type at least one medicine");
    setBusy("Saving…");
    try { await api.readText(rec.id, text, true); onUpdated(); } catch (e) { toast.error(e); } finally { setBusy(""); }
  }
  async function retry() {
    setBusy("Trying the AI reader…");
    try {
      const r = await api.readRecord(rec.id).catch(() => null);
      if (r?.extracted?.status === "ok" && r.extracted.medicines?.length) return onUpdated();
      if (/\.pdf$/i.test(rec.file)) throw new Error("No AI reader is available for PDFs on this server. Type the medicines instead.");
      setBusy("Reading the photo in your browser…");
      const blob = await fetch(api.recordInlineUrl(rec.id), { credentials: "include" }).then((r) => r.blob());
      const t = await ocrImage(blob, (m) => setBusy(m));
      const r2 = await api.readText(rec.id, t || " ");
      if (r2.extracted?.status === "ok") onUpdated();
      else throw new Error(r2.extracted?.message || "No medicine names were recognised.");
    } catch (e) { toast.error(e); } finally { setBusy(""); }
  }
  return (
    <Card>
      <CardHeader icon={<ScanSearch className="size-4.5" />} title="We couldn't read the medicines automatically"
        description={draft.message || "This often happens with handwriting or unclear photos. Nothing was guessed."} />
      <CardBody className="space-y-4">
        <Textarea label="Type the medicines from the prescription, one per line" rows={6} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={"Napa 500 mg 1+0+1 7 days\nSeclo 20 mg 1+0+0"} maxLength={5000} />
        <div className="flex flex-wrap gap-2">
          <Button onClick={typed} loading={busy === "Saving…"}><Keyboard className="size-4" /> Continue with typed list</Button>
          {rec.has_file && <Button variant="outline" onClick={retry} loading={!!busy && busy !== "Saving…"}><RefreshCw className="size-4" /> Try reading again</Button>}
        </div>
        {busy && busy !== "Saving…" && <p className="text-sm text-slate-500">{busy}</p>}
      </CardBody>
    </Card>
  );
}

function Done({ warnings, skipped, onClose }: { warnings: Warning[]; skipped: string[]; onClose: () => void }) {
  return (
    <Modal open onClose={onClose} title="Prescription saved" footer={<Button onClick={onClose}>View prescription</Button>}>
      <div className="space-y-3 text-sm text-slate-600">
        {skipped.length > 0 && <Alert tone="neutral">Already in your medicines, so not added again: {skipped.join(", ")}.</Alert>}
        {warnings.length > 0 ? (
          <>
            <p>The automatic check found the following. Please discuss them with your doctor or pharmacist. Don&apos;t stop or change a medicine on your own.</p>
            {warnings.map((w, i) => <Alert key={i} tone="warning" title={w.title}>{w.text}</Alert>)}
          </>
        ) : <p>No warnings were raised by the automatic check. This doesn&apos;t guarantee that the combination is completely safe.</p>}
      </div>
    </Modal>
  );
}

function FromRecord({ id }: { id: number }) {
  const router = useRouter();
  const toast = useToast();
  const rec = useApi<Rec>(`/records/${id}`);
  const draft = useApi<Draft>(`/records/${id}/draft`);
  const [done, setDone] = useState<{ id: number; warnings: Warning[]; skipped: string[] } | null>(null);
  const [editorKey, setEditorKey] = useState(0);
  const [manual, setManual] = useState(false);

  // once confirmed, keep showing the result dialog even though the record now reads as "already confirmed"
  if (done) return <Done warnings={done.warnings} skipped={done.skipped} onClose={() => router.push(`/app/prescriptions/view/?id=${done.id}`)} />;
  if (rec.error || draft.error) return <ErrorState error={rec.error || draft.error} onRetry={() => { rec.mutate(); draft.mutate(); }} />;
  if (!rec.data || !draft.data) return <div className="grid gap-5 xl:grid-cols-2"><Skeleton className="h-96" /><Skeleton className="h-96" /></div>;
  const r = rec.data, d = draft.data;
  if (r.prescription_id) {
    return <EmptyState icon={FileText} title="This prescription is already confirmed" action={<ButtonLink href={`/app/prescriptions/view/?id=${r.prescription_id}`}>Open it</ButtonLink>} />;
  }
  const header: Header = { title: d.title, doctor: d.doctor, patient_name: d.patient_name, rx_date: (d.rx_date && d.rx_date <= todayISO() ? d.rx_date : "") || todayISO() };
  const image = r.has_file ? <OriginalFile rec={r} /> : undefined;

  return (
    <>
      <PageHeader eyebrow={d.engine ? `Read by: ${d.engine === "browser-ocr" ? "in-browser reader" : d.engine === "manual" ? "typed list" : d.engine}` : undefined}
        title="Review your prescription"
        description="Compare each line with the paper and correct anything that's wrong. Only what you confirm is saved." />
      {!d.items.length && !manual ? (
        <div className="grid gap-5 xl:grid-cols-2">
          {image}
          <div className="space-y-3">
            <NothingFound rec={r} draft={d} onUpdated={() => { draft.mutate(); rec.mutate(); setEditorKey((k) => k + 1); }} />
            <button onClick={() => setManual(true)} className="px-1 text-sm font-semibold text-brand-600 hover:underline">Or fill in the form row by row</button>
          </div>
        </div>
      ) : (
        <ReviewEditor key={editorKey} image={image} initialHeader={header} initialItems={d.items} showAddToMeds submitLabel="Confirm prescription"
          onSubmit={async (h, items, add) => {
            const res = await api.confirmPrescription({ ...h, record_id: id, items, add_to_medicines: add });
            toast.success("Prescription confirmed");
            setDone({ id: res.prescription.id, warnings: res.warnings, skipped: res.skipped });
          }} />
      )}
    </>
  );
}

function EditExisting({ id }: { id: number }) {
  const router = useRouter();
  const toast = useToast();
  const { data, error, mutate } = useApi<PrescriptionDetail>(`/prescriptions/${id}`);
  const rec = useApi<Rec>(data?.record_id ? `/records/${data.record_id}` : null);
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!data) return <Skeleton className="h-96" />;
  const items: DraftItem[] = data.items.map((i) => ({ ...i, uncertain: false }));
  return (
    <>
      <PageHeader eyebrow="Prescriptions" title="Correct prescription" description="Changes replace the saved lines. Medicines already in My medicines keep their own details." />
      <ReviewEditor initialHeader={{ title: data.title, doctor: data.doctor, patient_name: data.patient_name, rx_date: data.rx_date }}
        initialItems={items} submitLabel="Save corrections" image={rec.data?.has_file ? <OriginalFile rec={rec.data} /> : undefined}
        onSubmit={async (h, its) => {
          await api.updatePrescription(id, { ...h, items: its });
          toast.success("Corrections saved");
          router.push(`/app/prescriptions/view/?id=${id}`);
        }} />
    </>
  );
}

function ReviewInner() {
  const p = useSearchParams();
  const record = Number(p.get("record"));
  const rx = Number(p.get("prescription"));
  if (record) return <FromRecord id={record} />;
  if (rx) return <EditExisting id={rx} />;
  return <EmptyState icon={FileText} title="Nothing to review" action={<ButtonLink href="/app/upload/">Upload a prescription</ButtonLink>} />;
}

export default function ReviewPage() {
  return <Suspense fallback={<Skeleton className="h-96" />}><ReviewInner /></Suspense>;
}
