"use client";

import Link from "next/link";
import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, Award, Scale, SearchX } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { ButtonLink } from "@/components/ui/button";
import { Select } from "@/components/ui/field";
import { Alert, Badge, Disclaimer, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { UNIT_LABEL } from "@/components/medicine/medicine-row";
import { useApi } from "@/lib/hooks";
import { substitutionCautions } from "@/lib/clinical";
import type { AlternativesResponse } from "@/lib/types";
import { cn, taka } from "@/lib/utils";

type Sort = "low" | "high" | "brand" | "maker";

function Compare() {
  const id = Number(useSearchParams().get("id"));
  const { data, error, mutate } = useApi<AlternativesResponse>(id ? `/alternatives/${id}` : null);
  const [sort, setSort] = useState<Sort>("low");

  const rows = useMemo(() => {
    if (!data) return [];
    const sel = { ...data.selected, comparable: true, price_diff: 0, prescribed: true, rank: 0, reason: "" };
    const all = [sel, ...data.alternatives.map((a) => ({ ...a, prescribed: false }))];
    const cmp = all.filter((r) => r.comparable && r.unit_price != null);
    const other = all.filter((r) => !(r.comparable && r.unit_price != null));
    const by: Record<Sort, (a: typeof all[number], b: typeof all[number]) => number> = {
      low: (a, b) => (a.unit_price ?? 0) - (b.unit_price ?? 0),
      high: (a, b) => (b.unit_price ?? 0) - (a.unit_price ?? 0),
      brand: (a, b) => a.brand.localeCompare(b.brand),
      maker: (a, b) => a.maker.localeCompare(b.maker),
    };
    return [...cmp.sort(by[sort]), ...other.sort(by.brand)];
  }, [data, sort]);

  if (!id) return <EmptyState icon={Scale} title="Pick a medicine to compare" action={<ButtonLink href="/app/search/">Search medicines</ButtonLink>}>Open any medicine and choose &ldquo;Compare brands&rdquo;.</EmptyState>;
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!data) return <div className="space-y-4"><Skeleton className="h-28" /><Skeleton className="h-80" /></div>;

  const s = data.selected;
  const base = s.unit_price;
  const lowest = Math.min(...rows.filter((r) => r.comparable && r.unit_price != null).map((r) => r.unit_price as number));
  const cautions = substitutionCautions(s.form, s.generic);
  const unit = s.unit ? UNIT_LABEL[s.unit] ?? s.unit : "";

  return (
    <>
      <Link href={`/app/medicine/?id=${s.id}`} className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-ink">
        <ArrowLeft className="size-4" /> {s.brand}
      </Link>
      <PageHeader title="Brand comparison"
        description={<>Products with the same generic (<b className="text-ink">{s.generic}</b>), strength (<b className="text-ink">{s.strength}</b>) and dosage form (<b className="text-ink">{s.form}</b>).</>} />

      <div className="grid gap-4 sm:grid-cols-3">
        {[
          ["Your brand", `${s.brand}`, `${taka(base)} ${unit}`],
          ["Matching brands", String(data.alternatives.length), "same generic, strength & form"],
          ["Lowest listed", Number.isFinite(lowest) ? taka(lowest) : "—", base && Number.isFinite(lowest) && lowest < base ? `${Math.round((1 - lowest / base) * 100)}% below ${s.brand}` : unit],
        ].map(([k, v, sub]) => (
          <Card key={k} className="p-5">
            <p className="text-sm text-slate-500">{k}</p>
            <p className="mt-1 truncate font-display text-2xl font-bold text-ink">{v}</p>
            <p className="mt-0.5 text-xs text-slate-400">{sub}</p>
          </Card>
        ))}
      </div>

      {cautions.map((c) => <Alert key={c} tone="warning" className="mt-4" title="Take extra care with switching">{c}</Alert>)}

      <Card className="mt-5 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <p className="text-sm text-slate-500">Prices compared {unit} so different pack sizes are fair.</p>
          <Select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort" className="w-48">
            <option value="low">Lowest price first</option>
            <option value="high">Highest price first</option>
            <option value="brand">Brand name</option>
            <option value="maker">Manufacturer</option>
          </Select>
        </div>
        {rows.length <= 1 ? (
          <EmptyState icon={SearchX} title="No matching brands found">No other product in the catalogue has the same generic, strength and dosage form.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="bg-canvas text-left text-xs font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-5 py-3">Brand</th><th className="px-3 py-3">Manufacturer</th><th className="px-3 py-3">Pack</th>
                  <th className="px-3 py-3 text-right">Unit price</th><th className="px-3 py-3 text-right">Difference</th><th className="px-5 py-3 text-right">Saving</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => {
                  const comparable = r.comparable && r.unit_price != null && base != null;
                  const diff = comparable ? (r.unit_price as number) - (base as number) : null;
                  const pct = comparable && base ? Math.round((-(diff as number) / base) * 100) : null;
                  const isLowest = comparable && r.unit_price === lowest && !r.prescribed;
                  return (
                    <tr key={r.id} className={cn(r.prescribed && "bg-brand-50/60", isLowest && "bg-teal-50/50")}>
                      <td className="px-5 py-3.5">
                        <Link href={`/app/medicine/?id=${r.id}`} className="font-semibold text-ink hover:text-brand-700">{r.brand}</Link>
                        <div className="mt-1 flex gap-1.5">
                          {r.prescribed && <Badge tone="brand">Your brand</Badge>}
                          {isLowest && <Badge tone="teal"><Award className="size-3" /> Lowest listed</Badge>}
                          {!comparable && <Badge>Different pack unit</Badge>}
                        </div>
                      </td>
                      <td className="px-3 py-3.5 text-slate-600">{r.maker}</td>
                      <td className="max-w-56 px-3 py-3.5 text-xs text-slate-500">{r.package || "—"}</td>
                      <td className="px-3 py-3.5 text-right font-semibold text-ink">{taka(r.unit_price ?? r.price)}</td>
                      <td className={cn("px-3 py-3.5 text-right", diff == null ? "text-slate-400" : diff < 0 ? "text-teal-700" : diff > 0 ? "text-rose-600" : "text-slate-500")}>
                        {diff == null ? "—" : r.prescribed ? "—" : `${diff > 0 ? "+" : ""}${taka(diff)}`}
                      </td>
                      <td className="px-5 py-3.5 text-right font-medium">{pct == null || r.prescribed ? "—" : pct > 0 ? <span className="text-teal-700">{pct}%</span> : <span className="text-slate-400">{pct === 0 ? "0%" : `${pct}%`}</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="space-y-2 border-t border-slate-100 px-5 py-4">
          <Disclaimer>Brand comparison is informational. Confirm any brand substitution with your pharmacist or prescribing clinician.</Disclaimer>
          <p className="text-xs text-slate-400">Listed prices from the MedEx dataset snapshot, not live pharmacy prices. Matching: same generic, strength, dosage form and product type ({data.model}).</p>
        </div>
      </Card>
    </>
  );
}

export default function CompareBrandsPage() {
  return <Suspense fallback={<Skeleton className="h-28" />}><Compare /></Suspense>;
}
