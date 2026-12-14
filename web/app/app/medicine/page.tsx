"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Building2, Flag, FlaskConical, Pill, Plus, Scale, ShieldAlert } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { ReportIssueModal } from "@/components/medicine/report-issue-modal";
import { Card } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { DemoBadge, DemoBanner, Disclaimer, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { InfoSections, type InfoTab } from "@/components/medicine/info-sections";
import { MedicineFormModal } from "@/components/medicine/add-medicine-modal";
import { PriceHistory } from "@/components/medicine/price-history";
import { IngredientList, PriceFreshness, SourceNote, VerificationBadge } from "@/components/medicine/provenance";
import { UNIT_LABEL } from "@/components/medicine/medicine-row";
import { useApi } from "@/lib/hooks";
import type { CatalogDetail, MedicineInfo } from "@/lib/types";
import { fmtDate, taka } from "@/lib/utils";

const DATA_STATUS_LABEL = {
  original: "Original dataset",
  scraped_update: "Original dataset, price updated from MedEx",
  scraped_new: "Added from MedEx",
} as const;

type Tab = InfoTab | "ingredients" | "prices";

function Detail() {
  const id = Number(useSearchParams().get("id"));
  const { data: m, error, mutate } = useApi<CatalogDetail>(id ? `/catalog/${id}?live=0` : null);
  const first = m?.generic.split("+")[0]?.trim();
  const needLabel = m && m.generics.length === 0;
  const info = useApi<MedicineInfo>(needLabel && first ? `/medicine-info?name=${encodeURIComponent(first)}` : null);
  const [tab, setTab] = useState<Tab>("overview");
  const [adding, setAdding] = useState(false);
  const [reporting, setReporting] = useState(false);

  if (!id) return <EmptyState icon={Pill} title="No medicine selected" action={<ButtonLink href="/app/search/">Search medicines</ButtonLink>} />;
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!m) return <div className="space-y-4"><Skeleton className="h-52 rounded-[2rem]" /><Skeleton className="h-12" /><Skeleton className="h-72" /></div>;

  const gens = m.generics;
  const label = needLabel ? (info.data ? info.data.label : info.error ? null : undefined) : null;

  return (
    <>
      <Link href="/app/search/" className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-ink">
        <ArrowLeft className="size-4" /> Medicine search
      </Link>

      <PageHeader icon={Pill} eyebrow={m.form}
        title={<span className="inline-flex flex-wrap items-center gap-2">{m.brand} {m.is_demo && <DemoBadge className="text-xs" />}</span>}
        description={<>{m.generic} · {m.strength} · <span className="inline-flex items-center gap-1"><Building2 className="size-4" /> {m.maker}</span>
          {!m.is_demo && <span className="ml-2 inline-flex align-middle"><VerificationBadge status={m.dgda_status} refNo={m.dgda_ref} /></span>}</>}
        actions={<>
          <ButtonLink href={`/app/compare-brands/?id=${m.id}`} variant="secondary"><Scale className="size-4" /> Alternative medicine</ButtonLink>
          <Button variant="outline" onClick={() => setAdding(true)}><Plus className="size-4" /> Add to my medicines</Button>
        </>}>
        <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto]">
          <div className="rounded-3xl bg-white p-5 shadow-soft">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Listed price</p>
            <p className="mt-1 font-display text-3xl font-bold text-ink">{taka(m.unit_price ?? m.price)}</p>
            <p className="text-sm text-slate-500">{m.unit_price != null && m.unit ? UNIT_LABEL[m.unit] ?? m.unit : "per pack"}</p>
          </div>
          <div className="rounded-3xl bg-white p-5 shadow-soft">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Pack</p>
            <p className="mt-1 line-clamp-2 text-sm text-ink">{m.package || "Not listed"}</p>
            <p className="mt-2 text-[11px] leading-snug text-slate-400">{m.price_source}{m.price_updated && ` · ${fmtDate(m.price_updated)}`}</p>
            {m.data_status && m.data_status !== "original" && (
              <p className="mt-1 text-[11px] leading-snug text-slate-500">{DATA_STATUS_LABEL[m.data_status]}</p>
            )}
            <div className="mt-2"><PriceFreshness item={m} /></div>
          </div>
          <div className="flex flex-col justify-center gap-2">
            <ButtonLink href={`/app/interactions/?add=${encodeURIComponent(m.brand)}`} variant="ghost" size="sm"><ShieldAlert className="size-4" /> Check interactions</ButtonLink>
            <Button variant="ghost" size="sm" className="text-slate-500" onClick={() => setReporting(true)}><Flag className="size-4" /> Report an issue</Button>
          </div>
        </div>
      </PageHeader>

      {m.is_demo && <DemoBanner className="mb-5" />}

      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "overview", label: "Overview" }, { id: "uses", label: "Uses" }, { id: "ingredients", label: "Ingredients", count: m.generic.split("+").length },
        { id: "side", label: "Side effects" }, { id: "precautions", label: "Precautions" }, { id: "interactions", label: "Interactions" },
        { id: "prices", label: "Price history" },
      ]} />

      <Card className="mt-4 space-y-8 p-6 lg:p-8">
        {tab === "prices" ? <PriceHistory productId={m.id} /> : tab === "ingredients" ? (
          <section className="space-y-3">
            <h3 className="flex items-center gap-2 font-semibold text-ink"><FlaskConical className="size-4.5 text-brand-600" />Active ingredients</h3>
            {!!m.ingredients?.length && <IngredientList ingredients={m.ingredients} />}
            <ul className="grid gap-3 sm:grid-cols-2">
              {m.generic.split("+").map((name) => {
                const g = gens.find((x) => x.name.toLowerCase() === name.trim().toLowerCase());
                return (
                  <li key={name} className="rounded-2xl border border-slate-200 p-4">
                    <p className="font-semibold text-ink">{name.trim()}</p>
                    <p className="mt-1 text-sm text-slate-500">{g?.drug_class || "Drug class not in our data yet"}</p>
                    <Link href={`/app/search/?q=${encodeURIComponent(name.trim())}`} className="mt-2 inline-block text-sm font-semibold text-brand-600 hover:underline">
                      About {name.trim()}
                    </Link>
                  </li>
                );
              })}
            </ul>
            <p className="text-sm text-slate-500">Strength listed for this product: <span className="font-medium text-ink">{m.strength}</span></p>
          </section>
        ) : (
          <>
            {tab === "overview" && (
              <dl className="grid gap-4 sm:grid-cols-2">
                {[
                  ["Generic name", m.generic], ["Strength", m.strength], ["Dosage form", m.form], ["Manufacturer", m.maker],
                  ["Drug class", gens.map((g) => g.drug_class).filter(Boolean).join(", ") || "Not in our data yet"],
                  ["Therapeutic class", gens.map((g) => g.therapeutic_class).filter(Boolean).join(", ") || "Not in our data yet"],
                ].map(([k, v]) => (
                  <div key={k} className="rounded-2xl bg-canvas px-4 py-3">
                    <dt className="text-xs font-medium text-slate-400">{k}</dt>
                    <dd className="mt-0.5 text-[15px] font-medium text-ink">{v}</dd>
                  </div>
                ))}
              </dl>
            )}
            <InfoSections tab={tab} monographs={gens} label={label} />
            {tab === "interactions" && (
              <div className="rounded-2xl bg-brand-50 p-5">
                <p className="font-semibold text-brand-900">Check this medicine against your own medicines</p>
                <p className="mt-1 text-sm text-brand-800">The checker looks for duplicate ingredients, your allergies and conditions, recorded interactions and the live DDInter and FDA sources.</p>
                <ButtonLink href={`/app/interactions/?add=${encodeURIComponent(m.brand)}`} size="sm" className="mt-3">Open interaction checker</ButtonLink>
              </div>
            )}
          </>
        )}
        {tab === "overview" && m.provenance && !m.is_demo && <SourceNote p={m.provenance} />}
        <div className="border-t border-slate-100 pt-5">
          <Disclaimer>This information describes the medicine in general, not your prescription. Follow the dose your doctor wrote and ask your pharmacist if anything is unclear.</Disclaimer>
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
  return <Suspense fallback={<Skeleton className="h-52 rounded-[2rem]" />}><Detail /></Suspense>;
}
