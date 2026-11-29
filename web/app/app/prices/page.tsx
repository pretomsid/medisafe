"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Calculator, FileText, Pill, Plus, Scale, Search, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { DemoBadge, DemoBanner, Disclaimer, EmptyState, SkeletonRows } from "@/components/ui/feedback";
import { UNIT_LABEL } from "@/components/medicine/medicine-row";
import { PrescriptionPrice } from "@/components/prices/prescription-price";
import { Tabs } from "@/components/ui/tabs";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem } from "@/lib/types";
import { taka } from "@/lib/utils";

type Line = { item: CatalogItem; qty: number };

function SingleMedicines() {
  const [q, setQ] = useState("");
  const dq = useDebounced(q.trim(), 300);
  const { data, isLoading } = useApi<CatalogItem[]>(dq.length >= 2 ? `/catalog?${new URLSearchParams({ q: dq, limit: "8" })}` : null);
  const [lines, setLines] = useState<Line[]>([]);

  const add = (item: CatalogItem) => {
    if (!lines.some((l) => l.item.id === item.id)) setLines([...lines, { item, qty: 0 }]);
    setQ("");
  };
  const priced = lines.filter((l) => l.item.unit_price != null && l.qty > 0);
  const total = priced.reduce((s, l) => s + (l.item.unit_price as number) * l.qty, 0);

  return (
    <>
      {(data?.some((p) => p.is_demo) || lines.some((l) => l.item.is_demo)) && <DemoBanner className="mb-5" />}
      <div className="grid gap-5 lg:grid-cols-[1fr_1.15fr]">
        <Card>
          <CardHeader icon={<Search className="size-4.5" />} title="Find a medicine" description="Brand or generic name" />
          <CardBody>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Seclo 20"
              aria-label="Search medicines"
              className="h-11 w-full rounded-xl border border-slate-200 px-3.5 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100" />
            <div className="mt-3">
              {dq.length < 2 ? (
                <p className="py-6 text-center text-sm text-slate-400">Type at least 2 letters</p>
              ) : isLoading ? <SkeletonRows rows={3} /> : !data?.length ? (
                <p className="py-6 text-center text-sm text-slate-500">No medicines match &ldquo;{dq}&rdquo;</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.map((m) => (
                    <li key={m.id} className="flex items-center gap-3 py-2.5">
                      <div className="min-w-0 flex-1">
                        <p className="flex items-center gap-1.5 truncate text-sm font-semibold text-ink"><span className="truncate">{m.brand} <span className="font-normal text-slate-500">{m.strength}</span></span>{m.is_demo && <DemoBadge />}</p>
                        <p className="truncate text-xs text-slate-500">{m.generic} · {m.form} · {m.maker}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-sm font-semibold">{taka(m.unit_price ?? m.price)}</p>
                        <p className="text-[11px] text-slate-400">{m.unit ? UNIT_LABEL[m.unit] ?? m.unit : "per pack"}</p>
                      </div>
                      <Button size="sm" variant="secondary" onClick={() => add(m)} aria-label={`Add ${m.brand}`}><Plus className="size-4" /></Button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader icon={<Calculator className="size-4.5" />} title="Cost estimate" description="Quantity = total tablets / capsules / units for the course" />
          <CardBody>
            {lines.length === 0 ? (
              <EmptyState icon={Calculator} title="No medicines added">Add medicines from the left. Example: 1+0+1 for 7 days = 14 tablets.</EmptyState>
            ) : (
              <>
                <ul className="space-y-3">
                  {lines.map((l, i) => (
                    <li key={l.item.id} className="rounded-2xl border border-slate-200 p-4">
                      <div className="flex items-start gap-3">
                        <div className="min-w-0 flex-1">
                          <Link href={`/app/medicine/?id=${l.item.id}`} className="font-semibold text-ink hover:text-brand-700">{l.item.brand} {l.item.strength}</Link>
                          <p className="text-xs text-slate-500">{l.item.generic} · {l.item.maker}</p>
                        </div>
                        <Link href={`/app/compare-brands/?id=${l.item.id}`} className="rounded-full p-2 text-slate-400 hover:bg-brand-50 hover:text-brand-600" title="Alternative medicine" aria-label="Alternative medicine"><Scale className="size-4" /></Link>
                        <button onClick={() => setLines(lines.filter((_, j) => j !== i))} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Remove ${l.item.brand}`}><Trash2 className="size-4" /></button>
                      </div>
                      <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
                        {l.item.unit_price == null ? (
                          <span className="text-amber-700">Per-unit price not available for this pack; listed pack price {taka(l.item.price)}.</span>
                        ) : (
                          <>
                            <span className="text-slate-500">{taka(l.item.unit_price)} {UNIT_LABEL[l.item.unit || ""] ?? ""} ×</span>
                            <input type="number" min={0} max={10000} value={l.qty || ""} placeholder="Qty"
                              onChange={(e) => setLines(lines.map((x, j) => j === i ? { ...x, qty: Math.max(0, Math.min(10000, Number(e.target.value) || 0)) } : x))}
                              className="h-9 w-24 rounded-lg border border-slate-200 px-2.5 text-right focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
                              aria-label={`Quantity of ${l.item.brand}`} />
                            <span className="ml-auto font-semibold text-ink">{l.qty ? taka((l.item.unit_price as number) * l.qty) : "—"}</span>
                          </>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
                <div className="mt-5 flex items-center justify-between rounded-2xl bg-brand-950 px-5 py-4 text-white">
                  <span className="text-sm text-brand-200">Estimated total ({priced.length} of {lines.length} priced)</span>
                  <span className="font-display text-2xl font-bold">{taka(total)}</span>
                </div>
              </>
            )}
            <Disclaimer className="mt-4">Estimates use listed catalogue prices (not live). Items marked DEMO have made-up prices. Pharmacy prices may differ.</Disclaimer>
          </CardBody>
        </Card>
      </div>
    </>
  );
}

type Mode = "prescription" | "single";

function PricesInner() {
  const params = useSearchParams();
  const router = useRouter();
  const mode: Mode = params.get("mode") === "single" ? "single" : "prescription";
  return (
    <>
      <PageHeader icon={Scale} eyebrow="Medicines" title="Medicine price checker"
        description="Work out what a whole prescription costs, or look up single medicines. Quantities come from your prescription or what you enter; MediSafe never guesses them.">
        <Tabs value={mode} onChange={(m) => router.replace(m === "single" ? "/app/prices/?mode=single" : "/app/prices/", { scroll: false })} className="w-fit bg-white/80" tabs={[
          { id: "prescription", label: <span className="flex items-center gap-1.5"><FileText className="size-4" /> Whole prescription</span> },
          { id: "single", label: <span className="flex items-center gap-1.5"><Pill className="size-4" /> Single medicines</span> },
        ]} />
      </PageHeader>
      {mode === "prescription" ? <PrescriptionPrice /> : <SingleMedicines />}
    </>
  );
}

export default function PricesPage() {
  return <Suspense fallback={<SkeletonRows rows={4} />}><PricesInner /></Suspense>;
}
