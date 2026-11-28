"use client";

import { useState } from "react";
import { Database, FileUp, FlaskConical, Trash2, Upload } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert, Badge, Skeleton } from "@/components/ui/feedback";
import { ConfirmDialog } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";

type Status = {
  products: number; demo_products: number; generics: number; interactions: number; limits?: number; food?: number;
  models: Record<string, { connected: boolean; note: string }>;
  schemas: Record<string, { required: string[]; optional: string[] }>;
};
const KINDS = ["products", "generics", "interactions", "limits", "food"] as const;

export default function ImportPage() {
  const toast = useToast();
  const { data: s, mutate } = useApi<Status>("/admin/data-status");
  const [files, setFiles] = useState<Partial<Record<(typeof KINDS)[number], File>>>({});
  const [source, setSource] = useState("");
  const [replace, setReplace] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ imported: Record<string, number>; skipped: string[] } | null>(null);
  const [demoConfirm, setDemoConfirm] = useState<"load" | "remove" | null>(null);

  async function upload() {
    if (!source.trim()) return toast.error("Describe the source of this data");
    if (!Object.keys(files).length) return toast.error("Choose at least one CSV file");
    const fd = new FormData();
    fd.append("source", source.trim());
    if (replace) fd.append("replace", "1");
    for (const [k, f] of Object.entries(files)) if (f) fd.append(k, f);
    setBusy(true);
    try {
      const r = await api.adminImport(fd);
      setResult(r);
      toast.success("Import finished");
      mutate();
    } catch (e) { toast.error(e); } finally { setBusy(false); }
  }
  async function demo(action: "load" | "remove") {
    try {
      const r = await api.adminDemo(action);
      toast.success(action === "load" ? `Loaded ${r.products} demo products` : `Removed ${r.products} demo products`);
      setDemoConfirm(null);
      mutate();
    } catch (e) { toast.error(e); }
  }

  return (
    <>
      <PageHeader icon={FileUp} eyebrow="Catalogue" title="Data import"
        description="Load MediSafe's new medicine dataset from CSV files. The previous datasets and trained models were removed; nothing is imported automatically.">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[["Products", s?.products], ["of which demo", s?.demo_products], ["Monographs", s?.generics], ["Interaction records", s?.interactions], ["Max daily doses", s?.limits], ["Food records", s?.food]].map(([k, v]) => (
            <div key={k as string} className="rounded-3xl bg-white p-4 shadow-soft">
              <p className="text-xs text-slate-500">{k}</p>
              {v === undefined ? <Skeleton className="mt-1 h-7 w-14" /> : <p className="font-display text-2xl font-bold text-ink">{Number(v).toLocaleString()}</p>}
            </div>
          ))}
        </div>
      </PageHeader>

      <div className="grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <Card>
          <CardHeader icon={<Upload className="size-4.5" />} title="Upload CSV files" description="UTF-8, with a header row. Rows with problems are skipped and listed." />
          <CardBody className="space-y-4">
            {KINDS.map((k) => (
              <div key={k} className="rounded-2xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-mono text-sm font-semibold text-ink">{k}.csv</p>
                  <input type="file" accept=".csv,text/csv" aria-label={`${k} CSV file`}
                    onChange={(e) => setFiles({ ...files, [k]: e.target.files?.[0] })}
                    className="text-sm file:mr-3 file:rounded-full file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-sm file:font-semibold file:text-brand-700" />
                </div>
                {s && (
                  <p className="mt-2 text-xs text-slate-500">
                    Required: {s.schemas[k].required.map((c) => <code key={c} className="mr-1 rounded bg-slate-100 px-1">{c}</code>)}
                    {s.schemas[k].optional.length > 0 && <> · optional: {s.schemas[k].optional.join(", ")}</>}
                  </p>
                )}
              </div>
            ))}
            <Input label="Source of this data" value={source} onChange={(e) => setSource(e.target.value)} placeholder="e.g. MediSafe dataset v1 (Dec 2026)"
              hint="Stored with every row and shown to patients next to the data." />
            <label className="flex cursor-pointer items-start gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} className="mt-0.5 size-4 accent-brand-600" />
              Replace existing rows of each uploaded kind (demo products are kept)
            </label>
            <Button onClick={upload} loading={busy}><FileUp className="size-4" /> Import</Button>
            {result && (
              <Alert tone={result.skipped.length ? "warning" : "success"} title="Import result">
                {Object.entries(result.imported).map(([k, n]) => `${k}: ${n} imported`).join(" · ")}
                {result.skipped.length > 0 && (
                  <ul className="mt-2 max-h-40 list-disc overflow-y-auto pl-5 text-xs">{result.skipped.map((x) => <li key={x}>{x}</li>)}</ul>
                )}
              </Alert>
            )}
          </CardBody>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<Database className="size-4.5" />} title="Demo catalogue" description="12 fictional brands with fictional prices, badged DEMO everywhere" />
            <CardBody className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => setDemoConfirm("load")}>Load / reset demo data</Button>
              <Button variant="outline" onClick={() => setDemoConfirm("remove")} disabled={!s?.demo_products}><Trash2 className="size-4" /> Remove demo data</Button>
            </CardBody>
          </Card>
          <Card>
            <CardHeader icon={<FlaskConical className="size-4.5" />} title="AI models" description="Integration points for the new models" />
            <CardBody className="space-y-2">
              {s ? Object.entries(s.models).map(([k, m]) => (
                <div key={k} className="flex items-start justify-between gap-3 text-sm">
                  <span className="capitalize text-ink">{k.replace(/_/g, " ")}</span>
                  <Badge tone={m.connected ? "teal" : "neutral"}>{m.connected ? "Connected" : "Not connected"}</Badge>
                </div>
              )) : <Skeleton className="h-16" />}
              <p className="pt-1 text-xs text-slate-500">See docs/AI_INTEGRATION.md for how to plug in the new models.</p>
            </CardBody>
          </Card>
        </div>
      </div>

      <ConfirmDialog open={!!demoConfirm} onClose={() => setDemoConfirm(null)} onConfirm={() => demo(demoConfirm!)}
        confirmLabel={demoConfirm === "load" ? "Load demo data" : "Remove demo data"} title={demoConfirm === "load" ? "Load the demo catalogue?" : "Remove the demo catalogue?"}>
        {demoConfirm === "load"
          ? "Adds 12 fictional products (any existing demo products are replaced). Patients see them badged DEMO."
          : "Deletes the 12 demo products. Patients' prescriptions keep the medicine names but lose the catalogue link."}
      </ConfirmDialog>
    </>
  );
}
