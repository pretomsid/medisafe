"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle, CheckCircle2, FileImage, FileText, Keyboard, Loader2, ScanText, ShieldCheck, Trash2, UploadCloud, X,
} from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert, Disclaimer } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { MedicineListInput } from "@/components/prescription/medicine-list-input";
import { api, uploadWithProgress } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { cn, todayISO } from "@/lib/utils";

const MAX = 10 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "application/pdf"];

type Stage = "ready" | "uploading" | "reading" | "done" | "manual" | "failed";
type Job = { key: string; file: File; preview: string | null; stage: Stage; progress: number; message: string; recordId?: number; found?: number };

function validate(f: File) {
  if (!TYPES.includes(f.type) && !/\.(jpe?g|png|pdf)$/i.test(f.name)) return "Only JPG, PNG or PDF files";
  if (f.size > MAX) return "Larger than 10 MB";
  if (f.size === 0) return "The file is empty";
  return "";
}

export default function UploadPage() {
  const router = useRouter();
  const toast = useToast();
  const { data: readers } = useApi<{ printed: boolean; handwriting: "gemini" | "ocria-1" | null }>("/records/readers");
  const input = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<"file" | "type">("file");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [drag, setDrag] = useState(false);
  const [date, setDate] = useState(todayISO());
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [typed, setTyped] = useState("");
  const [typing, setTyping] = useState(false);

  const patch = (key: string, p: Partial<Job>) => setJobs((js) => js.map((j) => (j.key === key ? { ...j, ...p } : j)));

  function addFiles(list: FileList | File[]) {
    const next: Job[] = [];
    for (const f of Array.from(list)) {
      const err = validate(f);
      if (err) { toast.error(`${f.name}: ${err}`); continue; }
      next.push({ key: `${f.name}-${f.size}-${Math.random()}`, file: f, preview: f.type.startsWith("image/") ? URL.createObjectURL(f) : null,
        stage: "ready", progress: 0, message: "" });
    }
    setJobs((js) => [...js, ...next].slice(0, 5));
  }

  async function processJob(j: Job, index: number) {
    const fd = new FormData();
    fd.append("file", j.file);
    fd.append("cat", "Prescription");
    fd.append("title", (title.trim() || "Prescription") + (jobs.length > 1 ? ` (${index + 1})` : ""));
    fd.append("date", date);
    patch(j.key, { stage: "uploading", progress: 0, message: "Uploading…" });
    let rec;
    try {
      rec = await uploadWithProgress(fd, (p) => patch(j.key, { progress: p }));
    } catch (e) {
      patch(j.key, { stage: "failed", message: e instanceof Error ? e.message : "Upload failed" });
      return null;
    }
    const ex = rec.extracted;
    if (ex?.status === "ok" && ex.medicines?.length) {
      patch(j.key, { stage: "done", recordId: rec.id, found: ex.medicines.length, message: ex.engine === "gemini-vision"
        ? `Read by the handwriting reader (Gemini): ${ex.medicines.length} medicines found. Check every line.`
        : ex.engine === "ocria-1"
        ? `Read by the handwriting reader (OCRia-1): ${ex.medicines.length} medicines found. Check every line.`
        : `Read on the server (OCRia-nano-1): ${ex.medicines.length} medicines found` });
      return rec.id;
    }
    patch(j.key, { stage: "manual", recordId: rec.id,
      message: "Saved, but no medicines could be recognised. You can type them on the next screen." });
    return rec.id;
  }

  async function start() {
    if (!jobs.length) return;
    setBusy(true);
    const ids: (number | null)[] = [];
    for (const [i, j] of jobs.entries()) if (j.stage === "ready" || j.stage === "failed") ids.push(await processJob(j, i));
    setBusy(false);
    const ok = ids.filter(Boolean) as number[];
    if (jobs.length === 1 && ok.length === 1) router.push(`/app/review/?record=${ok[0]}`);
  }

  async function submitTyped() {
    if (!typed.trim()) return toast.error("Type at least one medicine");
    setTyping(true);
    try {
      const r = await api.typedRx({ text: typed, title: title.trim() || "Typed prescription", date });
      router.push(`/app/review/?record=${r.id}`);
    } catch (e) { toast.error(e); setTyping(false); }
  }

  const allDone = jobs.length > 0 && jobs.every((j) => ["done", "manual", "failed"].includes(j.stage));

  return (
    <>
      <PageHeader eyebrow="Prescriptions" title="Upload a prescription" description="MediSafe reads the medicines for you to review. Nothing is saved to your medicine list until you confirm it." />

      <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
        <Card>
          <div className="px-6 pt-5"><Tabs value={mode} onChange={setMode} className="w-fit" tabs={[
            { id: "file", label: <span className="flex items-center gap-1.5"><UploadCloud className="size-4" /> Upload file</span> },
            { id: "type", label: <span className="flex items-center gap-1.5"><Keyboard className="size-4" /> Type medicines</span> },
          ]} /></div>
          <CardBody className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Title" optional value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Dr. Karim, follow-up" maxLength={180} />
              <Input label="Prescription date" type="date" value={date} max={todayISO()} onChange={(e) => setDate(e.target.value)} />
            </div>

            {mode === "file" ? (
              <>
                <div
                  onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
                  onDragLeave={() => setDrag(false)}
                  onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}
                  className={cn("flex flex-col items-center rounded-3xl border-2 border-dashed px-6 py-12 text-center transition-colors",
                    drag ? "border-brand-500 bg-brand-50" : "border-slate-200 bg-canvas")}>
                  <div className="grid size-14 place-items-center rounded-2xl bg-white text-brand-600 shadow-soft"><UploadCloud className="size-6" /></div>
                  <p className="mt-4 font-semibold text-ink">Drag and drop your prescription here</p>
                  <p className="mt-1 text-sm text-slate-500">JPG, PNG or PDF, up to 10 MB each. Up to 5 files.</p>
                  <Button variant="outline" className="mt-5" onClick={() => input.current?.click()} disabled={busy}>Browse files</Button>
                  <input ref={input} type="file" accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf" multiple hidden
                    onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ""; }} />
                </div>

                {jobs.length > 0 && (
                  <ul className="space-y-3">
                    {jobs.map((j) => (
                      <li key={j.key} className="flex items-center gap-4 rounded-2xl border border-slate-200 p-3">
                        <div className="grid size-16 shrink-0 place-items-center overflow-hidden rounded-xl bg-slate-100">
                          {j.preview
                            // eslint-disable-next-line @next/next/no-img-element
                            ? <img src={j.preview} alt="" className="size-full object-cover" />
                            : <FileText className="size-6 text-slate-400" />}
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold text-ink">{j.file.name}</p>
                          <p className="text-xs text-slate-500">{(j.file.size / 1024 / 1024).toFixed(2)} MB</p>
                          {j.stage === "uploading" && (
                            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuenow={j.progress} aria-valuemin={0} aria-valuemax={100}>
                              <div className="h-full rounded-full bg-brand-500 transition-all" style={{ width: `${j.progress}%` }} />
                            </div>
                          )}
                          {j.message && (
                            <p className={cn("mt-1.5 flex items-center gap-1.5 text-xs",
                              j.stage === "failed" ? "text-rose-600" : j.stage === "manual" ? "text-amber-700" : j.stage === "done" ? "text-teal-700" : "text-slate-500")}>
                              {(j.stage === "uploading" || j.stage === "reading") && <Loader2 className="size-3.5 animate-spin" />}
                              {j.stage === "done" && <CheckCircle2 className="size-3.5" />}
                              {(j.stage === "manual" || j.stage === "failed") && <AlertTriangle className="size-3.5" />}
                              {j.message}
                            </p>
                          )}
                        </div>
                        {j.recordId && (j.stage === "done" || j.stage === "manual") ? (
                          <ButtonLink size="sm" href={`/app/review/?record=${j.recordId}`}>Review</ButtonLink>
                        ) : j.stage === "ready" || j.stage === "failed" ? (
                          <button onClick={() => setJobs(jobs.filter((x) => x.key !== j.key))} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Remove ${j.file.name}`}>
                            {j.stage === "failed" ? <X className="size-4" /> : <Trash2 className="size-4" />}
                          </button>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                )}
                <div className="flex flex-wrap items-center gap-3">
                  <Button size="lg" onClick={start} loading={busy} disabled={!jobs.some((j) => j.stage === "ready" || j.stage === "failed")}>
                    <ScanText className="size-4" /> Upload & read
                  </Button>
                  {allDone && jobs.length > 1 && <Link href="/app/prescriptions/" className="text-sm font-semibold text-brand-600">Go to My prescriptions</Link>}
                </div>
              </>
            ) : (
              <>
                <MedicineListInput label="Medicines, one per line" rows={7} value={typed} onChange={setTyped}
                  placeholder={"Napa 500 mg 1+0+1 7 days\nSeclo 20 mg 1+0+0 before meal 14 days\nMontelukast 10 mg 0+0+1"}
                  hint="Brand or generic name, then strength, schedule (morning+noon+night) and duration if written. Unknown names are kept as typed." />
                <Button size="lg" onClick={submitTyped} loading={typing}>Continue to review</Button>
              </>
            )}
          </CardBody>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<FileImage className="size-4.5" />} title="For the best results" />
            <CardBody>
              <ul className="space-y-2.5 text-sm text-slate-600">
                {["Lay the paper flat in good light", "Fill the frame; avoid shadows and glare", "Printed prescriptions read best", "Handwriting may need correcting"].map((t) => (
                  <li key={t} className="flex gap-2"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-brand-400" />{t}</li>
                ))}
              </ul>
            </CardBody>
          </Card>
          <Alert tone="info" title="How reading works">
            {readers?.handwriting === "gemini"
              ? "Printed prescriptions are read on the server. Handwriting, or anything the server can't read fully, is read by Google Gemini, which looks at the whole photo. Every name is checked against the catalogue and you check every line next."
              : "The server reads the file with OCRia-nano-1, and handwriting with OCRia-1 if it is turned on. The medicines are matched to the catalogue and you check every line next."}
          </Alert>
          {readers?.handwriting === "gemini" && (
            <p className="flex gap-2 px-1 text-xs text-slate-500"><ShieldCheck className="size-4 shrink-0" />
              <span>If the server can&apos;t read your prescription, the photo is sent to Google Gemini to be read. On Gemini&apos;s free service Google may use it to improve its products. Choose &quot;Type medicines&quot; instead if you prefer.</span>
            </p>
          )}
          <p className="flex gap-2 px-1 text-xs text-slate-500"><ShieldCheck className="size-4 shrink-0" /> Files are private to your account and never shared at a public link.</p>
          <Disclaimer className="px-1" />
        </div>
      </div>
    </>
  );
}
