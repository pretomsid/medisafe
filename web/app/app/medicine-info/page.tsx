"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { BookOpenText, Info, Search, SearchX } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { DemoBanner, Disclaimer, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { InfoSections, type InfoTab } from "@/components/medicine/info-sections";
import { MedicineRow } from "@/components/medicine/medicine-row";
import { FoodSection } from "@/components/medicine/extra-findings";
import { useApi } from "@/lib/hooks";
import type { MedicineInfo } from "@/lib/types";

const EXAMPLES = ["Paracetamol", "Napa", "Omeprazole", "Seclo", "Metformin"];

function InfoInner() {
  const params = useSearchParams();
  const router = useRouter();
  const name = (params.get("name") || "").trim();
  const [q, setQ] = useState(name);
  const [tab, setTab] = useState<InfoTab>("uses");
  const { data, error, isLoading, mutate } = useApi<MedicineInfo>(name.length >= 3 ? `/medicine-info?name=${encodeURIComponent(name)}` : null);

  const go = (v: string) => { const t = v.trim(); if (t.length >= 3) router.push(`/app/medicine-info/?name=${encodeURIComponent(t)}`); };
  const has = data && (data.monograph || data.label?.found);
  const brand = data?.brand;
  const resolved = brand && brand.generics.length === 1 ? brand.generics[0] : null;
  const ingredients = data?.ingredients ?? [];
  const brandProduct = brand?.products[0];
  const ingredientLinks = ingredients.length > 1 && (
    <p className="mt-2 text-sm text-slate-700">
      <span>Look up each ingredient:</span>{" "}
      {ingredients.map((x, i) => (
        <span key={x}><button type="button" onClick={() => go(x)} className="font-medium text-brand-600 hover:underline">{x}</button>{i < ingredients.length - 1 ? ", " : ""}</span>
      ))}
    </p>
  );
  const brandNote = brand && (
    <Card className="mb-5 border-brand-100 bg-brand-50/60">
      <CardBody className="flex gap-3">
        <Info className="mt-0.5 size-5 shrink-0 text-brand-600" aria-hidden />
        <div className="text-sm text-slate-700">
          {resolved ? (
            <p>{`“${brand.brand}” is a brand name. Its generic (active ingredient) is ${resolved}. The information below is for this ingredient.`}</p>
          ) : (
            <>
              <p>{`“${brand.brand}” is a brand name sold with different ingredients. Choose one:`}</p>
              <p className="mt-2">{brand.generics.map((x, i) => (
                <span key={x}><button type="button" onClick={() => go(x)} className="font-medium text-brand-600 hover:underline">{x}</button>{i < brand.generics.length - 1 ? ", " : ""}</span>
              ))}</p>
            </>
          )}
          {ingredientLinks}
          {brandProduct && (
            <p className="mt-2"><Link href={`/app/medicine/?id=${brandProduct.id}`} className="font-medium text-brand-600 hover:underline">{`See the ${brand.brand} product page (its own label text, price and registration)`}</Link></p>
          )}
        </div>
      </CardBody>
    </Card>
  );

  return (
    <>
      <PageHeader icon={BookOpenText} eyebrow="Medicine information" title={resolved ? `${brand!.brand} (${resolved})` : name ? name : "Look up a medicine"}
        description="Uses, side effects, precautions and interactions for a medicine. Type the generic name or the brand name (e.g. Napa). Text is shown as published, with its source.">
        <form onSubmit={(e) => { e.preventDefault(); go(q); }} className="flex max-w-xl gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-slate-400" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Generic or brand name, e.g. Napa or Omeprazole" aria-label="Generic or brand name"
              className="h-12 w-full rounded-full border border-slate-200 bg-white pl-12 pr-4 text-base shadow-soft focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100" />
          </div>
          <Button type="submit" size="lg">Look up</Button>
        </form>
        {!name && (
          <p className="mt-3 text-sm text-slate-500">Try: {EXAMPLES.map((e, i) => (
            <span key={e}><button type="button" onClick={() => go(e)} className="font-medium text-brand-600 hover:underline">{e}</button>{i < EXAMPLES.length - 1 ? ", " : ""}</span>
          ))}</p>
        )}
      </PageHeader>

      {!name ? (
        <Card><EmptyState icon={BookOpenText} title="Search by generic or brand name">Type the brand name from the strip (e.g. Napa) or the generic name printed under it (e.g. Paracetamol).</EmptyState></Card>
      ) : error ? <ErrorState error={error} onRetry={() => mutate()} /> : isLoading || !data ? (
        <div className="space-y-4"><Skeleton className="h-12" /><Skeleton className="h-72" /></div>
      ) : !has ? (
        <>
          {brandNote}
          <Card><EmptyState icon={SearchX} title={`No published information found for “${data.name}”`}>
            {brand ? "Use the links above to look up each ingredient or open the product page." : "Check the spelling of the brand or generic name. Your pharmacist can also help."}
          </EmptyState></Card>
        </>
      ) : (
        <>
        {brandNote}
        {!brand && ingredientLinks}
        <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
          <div>
            <Tabs value={tab} onChange={setTab} tabs={[
              { id: "uses", label: "Uses" }, { id: "overview", label: "How it works" }, { id: "side", label: "Side effects" },
              { id: "precautions", label: "Precautions" }, { id: "interactions", label: "Interactions" },
            ]} />
            <Card className="mt-4 p-6 lg:p-8">
              <InfoSections tab={tab} monographs={data.monograph ? [data.monograph] : []} label={data.label} />
            </Card>
            <div className="mt-4"><FoodSection food={data.food ?? []} labelFood={data.label_food ?? []} /></div>
          </div>
          <div className="space-y-5">
            <Card>
              <CardHeader title="Brands in the catalogue" description={`Products containing ${data.name}`} />
              <CardBody className="px-2">
                {data.products.length ? (
                  <>
                    {data.products.some((p) => p.is_demo) && <DemoBanner className="mx-4 mb-3" />}
                    <div className="divide-y divide-slate-100">
                      {data.products.map((p) => <MedicineRow key={p.id} m={p} href={`/app/medicine/?id=${p.id}`} />)}
                    </div>
                  </>
                ) : <p className="px-4 text-sm text-slate-500">No brands with this ingredient in the catalogue yet.</p>}
              </CardBody>
            </Card>
            <Disclaimer>General information about the ingredient, not about your prescription. Don&apos;t start, stop or change a medicine without asking your doctor or pharmacist.</Disclaimer>
          </div>
        </div>
        </>
      )}
    </>
  );
}

export default function MedicineInfoPage() {
  return <Suspense fallback={<Skeleton className="h-52 rounded-[2rem]" />}><InfoInner /></Suspense>;
}
