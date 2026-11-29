"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { BookOpenText, Info, Search as SearchIcon, SearchX, Sparkles } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Select } from "@/components/ui/field";
import { Tabs } from "@/components/ui/tabs";
import { InfoSections, type InfoTab } from "@/components/medicine/info-sections";
import { FoodSection } from "@/components/medicine/extra-findings";
import { DemoBanner, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { MedicineRow } from "@/components/medicine/medicine-row";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem, MedicineInfo } from "@/lib/types";

const EXAMPLES = ["Napa", "Paracetamol", "Seclo", "Omeprazole", "Metformin"];

/** Uses, side effects and warnings for what was typed (a generic, or a brand resolved to its generic). */
function AboutMedicine({ q, onPick }: { q: string; onPick: (name: string) => void }) {
  const [tab, setTab] = useState<InfoTab>("uses");
  const { data, isLoading } = useApi<MedicineInfo>(q.length >= 3 ? `/medicine-info?name=${encodeURIComponent(q)}` : null);
  if (q.length < 3) return null;
  if (isLoading) return <Card className="mt-5 p-5"><SkeletonRows rows={2} /></Card>;
  const brand = data?.brand;
  const ingredients = data?.ingredients ?? [];
  if (!data || (!data.monograph && !data.label?.found && !brand)) return null;
  const resolved = brand && brand.generics.length === 1 ? brand.generics[0] : null;
  const has = data.monograph || data.label?.found;
  return (
    <Card className="mt-5">
      <CardHeader icon={<BookOpenText className="size-4.5" />} title={`About ${resolved ? `${brand!.brand} (${resolved})` : data.name}`}
        description="Uses, side effects and warnings, shown as published with their source" />
      <CardBody className="space-y-4">
        {brand && (
          <p className="flex gap-2 rounded-2xl bg-brand-50/70 p-3 text-sm text-slate-700">
            <Info className="mt-0.5 size-4 shrink-0 text-brand-600" aria-hidden />
            <span>{resolved
              ? `“${brand.brand}” is a brand name. Its generic (active ingredient) is ${resolved}. The information below is for this ingredient.`
              : `“${brand.brand}” is a brand name sold with different ingredients. Open a product below for its own label text.`}</span>
          </p>
        )}
        {ingredients.length > 1 && (
          <p className="text-sm text-slate-700"><span>Look up each ingredient:</span>{" "}
            {ingredients.map((x, i) => (
              <span key={x}><button type="button" onClick={() => onPick(x)} className="font-medium text-brand-600 hover:underline">{x}</button>{i < ingredients.length - 1 ? ", " : ""}</span>
            ))}
          </p>
        )}
        {has && (
          <>
            <Tabs value={tab} onChange={setTab} tabs={[
              { id: "uses", label: "Uses" }, { id: "side", label: "Side effects" }, { id: "precautions", label: "Warnings" },
              { id: "interactions", label: "Interactions" },
            ]} />
            <InfoSections tab={tab} monographs={data.monograph ? [data.monograph] : []} label={data.label} />
            <FoodSection food={data.food ?? []} labelFood={data.label_food ?? []} />
            <p className="text-xs text-slate-500">General information about the ingredient, not about your prescription. Don&apos;t start, stop or change a medicine without asking your doctor or pharmacist.</p>
          </>
        )}
      </CardBody>
    </Card>
  );
}

function SearchInner() {
  const params = useSearchParams();
  const router = useRouter();
  const [q, setQ] = useState(params.get("q") || "");
  const [form, setForm] = useState("");
  const [maker, setMaker] = useState("");
  const dq = useDebounced(q.trim(), 300);
  const infoQ = useDebounced(q.trim(), 700);
  const active = dq.length >= 2 || !!maker;
  const path = active ? "/catalog?" + new URLSearchParams({ q: dq, form, maker, maker_exact: "1", limit: "50" }) : null;
  const { data, error, isLoading, mutate } = useApi<CatalogItem[]>(path);
  const { data: forms } = useApi<string[]>("/catalog/forms");
  const { data: makers } = useApi<{ name: string; products: number }[]>("/catalog/makers");

  function update(v: string) {
    setQ(v);
    router.replace(v ? `/app/search/?q=${encodeURIComponent(v)}` : "/app/search/", { scroll: false });
  }

  return (
    <>
      <PageHeader title="Medicine search" icon={SearchIcon} eyebrow="Medicines" description="Search by brand name, generic name or manufacturer. Uses, side effects and warnings are shown with the results." />
      <Card className="p-4 sm:p-5">
        <div className="relative">
          <SearchIcon className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-slate-400" />
          <input value={q} onChange={(e) => update(e.target.value)} autoFocus placeholder="e.g. Napa, paracetamol, Square Pharmaceuticals"
            aria-label="Search medicines"
            className="h-13 w-full rounded-2xl border border-slate-200 bg-canvas pl-12 pr-4 text-base focus:border-brand-500 focus:bg-white focus:outline-none focus:ring-4 focus:ring-brand-100" />
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Select value={form} onChange={(e) => setForm(e.target.value)} aria-label="Dosage form">
            <option value="">All dosage forms</option>
            {forms?.map((f) => <option key={f} value={f}>{f}</option>)}
          </Select>
          <Select value={maker} onChange={(e) => setMaker(e.target.value)} aria-label="Manufacturer">
            <option value="">All manufacturers</option>
            {makers?.map((m) => <option key={m.name} value={m.name}>{`${m.name} (${m.products})`}</option>)}
          </Select>
        </div>
      </Card>

      {!maker && <AboutMedicine q={infoQ} onPick={update} />}
      {data?.some((p) => p.is_demo) && <DemoBanner className="mt-5" />}
      <Card className="mt-5 p-2">
        {!active ? (
          <EmptyState icon={Sparkles} title="Start typing to search">
            Try one of these:{" "}
            {EXAMPLES.map((e, i) => (
              <span key={e}>
                <button onClick={() => update(e)} className="font-medium text-brand-600 hover:underline">{e}</button>
                {i < EXAMPLES.length - 1 ? ", " : ""}
              </span>
            ))}
          </EmptyState>
        ) : error ? (
          <div className="p-4"><ErrorState error={error} onRetry={() => mutate()} /></div>
        ) : isLoading || !data ? (
          <div className="p-3"><SkeletonRows rows={5} /></div>
        ) : data.length === 0 ? (
          <EmptyState icon={SearchX} title="No medicines found">
            Check the spelling, or search by the generic name printed under the brand on the strip.
          </EmptyState>
        ) : (
          <>
            <p className="px-4 pb-1 pt-3 text-xs font-medium text-slate-400">
              {data.length === 50 ? "Showing the first 50 matches. Refine your search to narrow it down." : `${data.length} matches`}
            </p>
            <div className="divide-y divide-slate-100">
              {data.map((m) => <MedicineRow key={m.id} m={m} href={`/app/medicine/?id=${m.id}`} />)}
            </div>
          </>
        )}
      </Card>
    </>
  );
}

export default function SearchPage() {
  return <Suspense fallback={<SkeletonRows rows={4} />}><SearchInner /></Suspense>;
}
