"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Search as SearchIcon, SearchX, Sparkles } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/field";
import { DemoBanner, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { MedicineRow } from "@/components/medicine/medicine-row";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem } from "@/lib/types";

const EXAMPLES = ["Paracetamol", "Omeprazole", "Amlodipine", "Metformin", "Demo Pharma"];

function SearchInner() {
  const params = useSearchParams();
  const router = useRouter();
  const [q, setQ] = useState(params.get("q") || "");
  const [form, setForm] = useState("");
  const [maker, setMaker] = useState("");
  const dq = useDebounced(q.trim(), 300);
  const dMaker = useDebounced(maker.trim(), 300);
  const active = dq.length >= 2 || dMaker.length >= 2;
  const path = active ? "/catalog?" + new URLSearchParams({ q: dq, form, maker: dMaker, limit: "50" }) : null;
  const { data, error, isLoading, mutate } = useApi<CatalogItem[]>(path);
  const { data: forms } = useApi<string[]>("/catalog/forms");

  function update(v: string) {
    setQ(v);
    router.replace(v ? `/app/search/?q=${encodeURIComponent(v)}` : "/app/search/", { scroll: false });
  }

  return (
    <>
      <PageHeader title="Medicine search" icon={SearchIcon} eyebrow="Medicines" description="Search the medicine catalogue by brand name, generic name, active ingredient or manufacturer." />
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
          <Input value={maker} onChange={(e) => setMaker(e.target.value)} placeholder="Filter by manufacturer" aria-label="Manufacturer" />
        </div>
      </Card>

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
