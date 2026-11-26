"use client";

import { Database, Globe, Cpu } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, Skeleton } from "@/components/ui/feedback";
import { useApi } from "@/lib/hooks";

type Info = {
  database: { products: number; generics: number };
  alternatives?: { model_type?: string; available?: boolean };
  interaction?: { connected?: boolean; model_type?: string };
  live_apis?: Record<string, { name: string; provider: string; connected: boolean; tier?: string }>;
};

const LOCAL = [
  { name: "MedEx / DGDA catalogue", file: "model2/medicine.csv", use: "Brands, generics, strengths, forms, manufacturers, listed prices", license: "Dataset snapshot; collection date not recorded (imported 2026-11-20)" },
  { name: "MedEx generic monographs", file: "model2/generic.csv", use: "Uses, how it works, side effects, precautions, interactions, storage", license: "English only" },
  { name: "DDInter 2.0", file: "model1/data/ddinter/", use: "Verified drug–drug interaction severities", license: "CC BY-NC-SA 4.0, downloaded 2026-11-19" },
];

export default function SourcesPage() {
  const { data } = useApi<Info>("/model-info");
  return (
    <>
      <PageHeader title="Data sources" description="Where MediSafe's medical data comes from. Sources are configured in the backend; this page shows what's connected." />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader icon={<Database className="size-4.5" />} title="Bundled datasets" description="Loaded into the database with flask import-data" />
          <CardBody className="space-y-3">
            {LOCAL.map((s) => (
              <div key={s.name} className="rounded-2xl border border-slate-200 p-4">
                <p className="font-semibold text-ink">{s.name} <span className="font-mono text-xs font-normal text-slate-400">{s.file}</span></p>
                <p className="mt-1 text-sm text-slate-600">{s.use}</p>
                <p className="mt-1 text-xs text-slate-400">{s.license}</p>
              </div>
            ))}
            {data ? <p className="text-sm text-slate-500">In the database now: {data.database.products.toLocaleString()} products, {data.database.generics.toLocaleString()} generics.</p> : <Skeleton className="h-5" />}
          </CardBody>
        </Card>
        <div className="space-y-5">
          <Card>
            <CardHeader icon={<Globe className="size-4.5" />} title="Live APIs" description="Queried only when a patient asks for a live check" />
            <CardBody className="space-y-2">
              {!data?.live_apis ? <Skeleton className="h-20" /> : Object.values(data.live_apis).map((a) => (
                <div key={a.name} className="flex items-center gap-3 text-sm">
                  <span className="flex-1 font-medium text-ink">{a.name} <span className="font-normal text-slate-400">· {a.provider}</span></span>
                  <Badge tone={a.connected ? "teal" : "neutral"}>{a.connected ? "Enabled" : "Off"}</Badge>
                </div>
              ))}
            </CardBody>
          </Card>
          <Card>
            <CardHeader icon={<Cpu className="size-4.5" />} title="Models" />
            <CardBody className="space-y-2 text-sm">
              <div className="flex items-center gap-3"><span className="flex-1">Model 1: interaction risk (estimates only)</span><Badge tone={data?.interaction?.connected ? "teal" : "neutral"}>{data?.interaction?.connected ? "Loaded" : "Not loaded"}</Badge></div>
              <div className="flex items-center gap-3"><span className="flex-1">Model 2: equivalent brands</span><Badge tone={data?.alternatives?.available !== false ? "teal" : "neutral"}>{data?.alternatives?.model_type || "—"}</Badge></div>
              <p className="pt-2 text-xs text-slate-500">Model estimates are always labelled as such and never override a verified severity.</p>
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}
