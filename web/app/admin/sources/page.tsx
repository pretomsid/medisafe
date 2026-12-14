"use client";

import Link from "next/link";
import { Cpu, Database, Globe, ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Badge, Skeleton } from "@/components/ui/feedback";
import { MedexSyncCard } from "@/components/admin/medex-sync";
import { useApi } from "@/lib/hooks";
import type { ModelInfoResponse } from "@/lib/types";

export default function SourcesPage() {
  const { data } = useApi<ModelInfoResponse>("/model-info");
  return (
    <>
      <PageHeader icon={ShieldCheck} eyebrow="Quality" title="Data sources & AI"
        description="What MediSafe's medical information comes from right now, and what's connected." />
      {data && <Alert tone="info" className="mb-5">{data.note}</Alert>}
      <div className="grid gap-5 lg:grid-cols-3">
        <Card>
          <CardHeader icon={<Database className="size-4.5" />} title="Database" description="Imported data and admin entries" />
          <CardBody className="space-y-2 text-sm">
            {!data ? <Skeleton className="h-24" /> : ([
              ["Products", data.database.products], ["Demo products (fictional)", data.database.demo_products],
              ["Monographs", data.database.generics], ["Verified interaction records", data.database.interaction_records],
            ] as const).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3"><span className="text-slate-600">{k}</span><span className="font-semibold text-ink">{v.toLocaleString()}</span></div>
            ))}
            <Link href="/admin/import/" className="inline-block pt-2 text-sm font-semibold text-brand-600">Import the new dataset</Link>
          </CardBody>
        </Card>
        <Card>
          <CardHeader icon={<Globe className="size-4.5" />} title="Live APIs" description="Connected services (unchanged)" />
          <CardBody className="space-y-2.5">
            {!data ? <Skeleton className="h-24" /> : Object.values(data.live_apis).map((a) => (
              <div key={a.name} className="flex items-start justify-between gap-3 text-sm">
                <span><span className="font-medium text-ink">{a.name}</span><span className="block text-xs text-slate-400">{a.provider}</span></span>
                <Badge tone={a.connected ? "teal" : "neutral"}>{a.connected ? "Enabled" : "Off"}</Badge>
              </div>
            ))}
            <p className="pt-1 text-xs text-slate-500">Plus the prescription reader: OCRia-nano-1 on the server, and OCRia-1 (LlamaParse) for handwriting when LLAMA_CLOUD_API_KEY is set.</p>
          </CardBody>
        </Card>
        <Card>
          <CardHeader icon={<Cpu className="size-4.5" />} title="AI models" description="Awaiting MediSafe's new models" />
          <CardBody className="space-y-2.5">
            {!data ? <Skeleton className="h-24" /> : Object.entries(data.models).map(([k, m]) => (
              <div key={k} className="text-sm">
                <div className="flex items-center justify-between gap-3">
                  <span className="font-medium capitalize text-ink">{k.replace(/_/g, " ")}</span>
                  <Badge tone={m.connected ? "teal" : "neutral"}>{m.connected ? "Connected" : "Not connected"}</Badge>
                </div>
                <p className="text-xs text-slate-400">{m.note}</p>
              </div>
            ))}
          </CardBody>
        </Card>
      </div>
      <MedexSyncCard />
    </>
  );
}
