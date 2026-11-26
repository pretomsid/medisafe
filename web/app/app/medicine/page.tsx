"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  ArrowLeft, BookOpenText, Building2, Flag, FlaskConical, Info, Pill, Plus, Scale, ShieldAlert, ThermometerSnowflake,
} from "lucide-react";
import { ReportIssueModal } from "@/components/medicine/report-issue-modal";
import { Card } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, Disclaimer, EmptyState, ErrorState, Skeleton, SourceTag } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { LongText, Missing } from "@/components/medicine/long-text";
import { MedicineFormModal } from "@/components/medicine/add-medicine-modal";
import { UNIT_LABEL } from "@/components/medicine/medicine-row";
import { useApi } from "@/lib/hooks";
import type { CatalogDetail, GenericMonograph } from "@/lib/types";
import { fmtDate, taka } from "@/lib/utils";

type Tab = "overview" | "uses" | "ingredients" | "side" | "precautions" | "interactions";
type Gen = GenericMonograph;

function Section({ title, icon: Icon, children, source = "MedEx generic monograph" }: {
  title: string; icon: React.ComponentType<{ className?: string }>; children: React.ReactNode; source?: string;
}) {
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-ink"><Icon className="size-4.5 text-brand-600" />{title}</h3>
        <SourceTag>{source}</SourceTag>
      </div>
      {children}
    </section>
  );
}

function PerGeneric({ gens, field, title, icon }: { gens: Gen[]; field: keyof Gen; title: string; icon: React.ComponentType<{ className?: string }> }) {
  return (
    <Section title={title} icon={icon}>
      {gens.map((g) => (
        <div key={g.id}>
          {gens.length > 1 && <p className="mb-1.5 text-sm font-semibold text-brand-700">{g.name}</p>}
          {g[field] ? <LongText text={String(g[field])} /> : <Missing what={`${title} for ${g.name}`} />}
        </div>
      ))}
    </Section>
  );
}

function Detail() {
  const id = Number(useSearchParams().get("id"));
  const { data: m, error, mutate } = useApi<CatalogDetail>(
    id ? `/catalog/${id}?live=0` : null);
  const [tab, setTab] = useState<Tab>("overview");
  const [adding, setAdding] = useState(false);
  const [reporting, setReporting] = useState(false);

  if (!id) return <EmptyState icon={Pill} title="No medicine selected" action={<ButtonLink href="/app/search/">Search medicines</ButtonLink>} />;
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!m) return <div className="space-y-4"><Skeleton className="h-44" /><Skeleton className="h-12" /><Skeleton className="h-72" /></div>;

  const gens = m.generics;
  const noData = gens.length === 0;

  return (
    <>
      <Link href="/app/search/" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-ink">
        <ArrowLeft className="size-4" /> Medicine search
      </Link>

      <Card className="overflow-hidden">
        <div className="grid gap-6 p-6 lg:grid-cols-[1fr_auto] lg:p-8">
          <div className="flex gap-5">
            <div className="grid size-16 shrink-0 place-items-center rounded-3xl bg-brand-50 text-brand-600"><Pill className="size-7" /></div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-2xl font-bold text-ink sm:text-3xl">{m.brand}</h1>
                <Badge tone="brand">{m.form}</Badge>
              </div>
              <p className="mt-1 text-lg text-slate-600">{m.generic} · {m.strength}</p>
              <p className="mt-2 flex items-center gap-1.5 text-sm text-slate-500"><Building2 className="size-4" /> {m.maker}</p>
              {gens[0]?.drug_class && <p className="mt-1 text-sm text-slate-500">Class: {gens.map((g) => g.drug_class).filter(Boolean).join(" · ")}</p>}
            </div>
          </div>
          <div className="rounded-3xl bg-canvas p-5 lg:min-w-64">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Listed price</p>
            <p className="mt-1 font-display text-3xl font-bold text-ink">{taka(m.unit_price ?? m.price)}</p>
            <p className="text-sm text-slate-500">{m.unit_price != null && m.unit ? UNIT_LABEL[m.unit] ?? m.unit : "per pack"}</p>
            {m.package && <p className="mt-2 line-clamp-2 text-xs text-slate-500">{m.package}</p>}
            <p className="mt-3 text-[11px] leading-snug text-slate-400">{m.price_source}. Imported {fmtDate(m.price_updated)}.</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 border-t border-slate-100 px-6 py-4 lg:px-8">
          <ButtonLink href={`/app/compare-brands/?id=${m.id}`} variant="secondary"><Scale className="size-4" /> Compare brands</ButtonLink>
          <Button variant="outline" onClick={() => setAdding(true)}><Plus className="size-4" /> Add to my medicines</Button>
          <ButtonLink href={`/app/interactions/?add=${encodeURIComponent(m.brand)}`} variant="ghost"><ShieldAlert className="size-4" /> Check interactions</ButtonLink>
          <Button variant="ghost" className="ml-auto text-slate-500" onClick={() => setReporting(true)}><Flag className="size-4" /> Report an issue</Button>
        </div>
      </Card>

      <Tabs className="mt-6" value={tab} onChange={setTab} tabs={[
        { id: "overview", label: "Overview" }, { id: "uses", label: "Uses" }, { id: "ingredients", label: "Ingredients", count: m.generic.split("+").length },
        { id: "side", label: "Side effects" }, { id: "precautions", label: "Precautions" }, { id: "interactions", label: "Interactions" },
      ]} />

      <Card className="mt-4 space-y-8 p-6 lg:p-8">
        {noData && tab !== "ingredients" ? (
          <Missing what={`Monograph information for ${m.generic}`} />
        ) : tab === "overview" ? (
          <>
            <Section title="What it is" icon={Info}>
              <dl className="grid gap-4 sm:grid-cols-2">
                {[
                  ["Generic name", m.generic], ["Strength", m.strength], ["Dosage form", m.form], ["Manufacturer", m.maker],
                  ["Drug class", gens.map((g) => g.drug_class).filter(Boolean).join(", ") || "Not listed"],
                  ["Therapeutic class", gens.map((g) => g.therapeutic_class).filter(Boolean).join(", ") || "Not listed"],
                ].map(([k, v]) => (
                  <div key={k} className="rounded-2xl bg-canvas px-4 py-3">
                    <dt className="text-xs font-medium text-slate-400">{k}</dt>
                    <dd className="mt-0.5 text-[15px] font-medium text-ink">{v}</dd>
                  </div>
                ))}
              </dl>
            </Section>
            <PerGeneric gens={gens} field="pharmacology" title="How it works" icon={FlaskConical} />
          </>
        ) : tab === "uses" ? (
          <PerGeneric gens={gens} field="indication_text" title="Common uses (indications)" icon={BookOpenText} />
        ) : tab === "ingredients" ? (
          <Section title="Active ingredients" icon={FlaskConical} source="MedEx catalogue">
            <ul className="grid gap-3 sm:grid-cols-2">
              {m.generic.split("+").map((name) => {
                const g = gens.find((x) => x.name.toLowerCase() === name.trim().toLowerCase());
                return (
                  <li key={name} className="rounded-2xl border border-slate-200 p-4">
                    <p className="font-semibold text-ink">{name.trim()}</p>
                    <p className="mt-1 text-sm text-slate-500">{g ? g.drug_class || "Class not listed" : "No monograph in our data source"}</p>
                  </li>
                );
              })}
            </ul>
            <p className="text-sm text-slate-500">Strength as listed for this product: <span className="font-medium text-ink">{m.strength}</span></p>
          </Section>
        ) : tab === "side" ? (
          <PerGeneric gens={gens} field="side_effects" title="Side effects" icon={Info} />
        ) : tab === "precautions" ? (
          <>
            <PerGeneric gens={gens} field="contraindications" title="Do not use if (contraindications)" icon={ShieldAlert} />
            <PerGeneric gens={gens} field="precautions" title="Precautions & warnings" icon={Info} />
            <PerGeneric gens={gens} field="pregnancy" title="Pregnancy & breastfeeding" icon={Info} />
            <PerGeneric gens={gens} field="storage" title="Storage" icon={ThermometerSnowflake} />
          </>
        ) : (
          <>
            <PerGeneric gens={gens} field="interactions" title="Interactions listed in the monograph" icon={ShieldAlert} />
            <div className="rounded-2xl bg-brand-50 p-5">
              <p className="font-semibold text-brand-900">Check this medicine against your own medicines</p>
              <p className="mt-1 text-sm text-brand-800">The interaction checker uses DDInter 2.0 severity grades plus these monographs.</p>
              <ButtonLink href={`/app/interactions/?add=${encodeURIComponent(m.brand)}`} size="sm" className="mt-3">Open interaction checker</ButtonLink>
            </div>
          </>
        )}
        <div className="border-t border-slate-100 pt-5">
          <Disclaimer>Monograph text is shown as published, in English only. It describes the medicine in general, not your prescription. Follow the dose your doctor wrote and ask your pharmacist if anything is unclear.</Disclaimer>
        </div>
      </Card>

      {reporting && <ReportIssueModal productId={m.id} name={m.brand} onClose={() => setReporting(false)} />}
      {adding && (
        <MedicineFormModal open onClose={() => setAdding(false)}
          initial={{ name: m.brand, ingredient: m.generic, strength: m.strength }} />
      )}
    </>
  );
}

export default function MedicinePage() {
  return <Suspense fallback={<Skeleton className="h-44" />}><Detail /></Suspense>;
}
