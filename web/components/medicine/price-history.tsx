"use client";

import { History } from "lucide-react";
import { ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { UNIT_LABEL } from "@/components/medicine/medicine-row";
import { useApi } from "@/lib/hooks";
import { fmtDate, taka } from "@/lib/utils";

type PriceRecord = { id: number; price: number | null; package: string; unit_price: number | null; unit: string | null; source: string; date: string; recorded: string };
type History = { product_id: number; is_demo: boolean; items: PriceRecord[]; note: string };

/** Every listed price of a product, newest first, with source and date. */
export function PriceHistory({ productId }: { productId: number }) {
  const { data, error, mutate } = useApi<History>(`/prices/history/${productId}`);
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!data) return <SkeletonRows rows={3} />;
  return (
    <section className="space-y-3">
      <h3 className="flex items-center gap-2 font-semibold text-ink"><History className="size-4.5 text-brand-600" />Price history</h3>
      {data.items.length === 0 ? (
        <p className="text-sm text-slate-500">No price has been listed for this medicine yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-sm">
            <caption className="sr-only">Listed prices for this medicine, newest first</caption>
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase tracking-wider text-slate-500">
                <th scope="col" className="py-2 pr-3 font-semibold">Price date</th>
                <th scope="col" className="py-2 pr-3 font-semibold">Price</th>
                <th scope="col" className="py-2 pr-3 font-semibold">Pack</th>
                <th scope="col" className="py-2 font-semibold">Source</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((r, i) => (
                <tr key={r.id} className="border-b border-slate-100 align-top">
                  <td className="py-2 pr-3 whitespace-nowrap">{r.date ? fmtDate(r.date) : "Not dated"}{i === 0 && <span className="ml-2 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-semibold text-brand-700">Current</span>}</td>
                  <td className="py-2 pr-3 whitespace-nowrap font-medium text-ink">
                    {r.unit_price != null ? `${taka(r.unit_price)} ${r.unit ? UNIT_LABEL[r.unit] ?? `per ${r.unit}` : ""}` : taka(r.price)}
                  </td>
                  <td className="py-2 pr-3 text-slate-600">{r.package || "—"}</td>
                  <td className="py-2 text-xs text-slate-500">{r.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-slate-500">{data.note}{data.is_demo ? " DEMO prices are made up." : ""}</p>
    </section>
  );
}
