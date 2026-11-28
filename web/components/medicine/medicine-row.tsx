import Link from "next/link";
import { ChevronRight, Pill } from "lucide-react";
import type { CatalogItem } from "@/lib/types";
import { DemoBadge } from "@/components/ui/feedback";
import { taka } from "@/lib/utils";

export const UNIT_LABEL: Record<string, string> = { unit: "per unit", ml: "per ml", gm: "per gm", dose: "per dose" };

export function MedicineRow({ m, href, right }: { m: CatalogItem & { unit_price?: number | null; unit?: string | null }; href?: string; right?: React.ReactNode }) {
  const body = (
    <>
      <div className="grid size-11 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-600"><Pill className="size-5" /></div>
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-1.5 truncate font-semibold text-ink">
          <span className="truncate">{m.brand} <span className="font-normal text-slate-500">{m.strength}</span></span>
          {m.is_demo && <DemoBadge />}
        </p>
        <p className="truncate text-sm text-slate-500">{m.generic} · {m.form} · {m.maker}</p>
      </div>
      {right ?? (
        <div className="hidden text-right sm:block">
          <p className="text-sm font-semibold text-ink">{m.unit_price != null ? taka(m.unit_price) : taka(m.price)}</p>
          <p className="text-xs text-slate-400">{m.unit_price != null && m.unit ? UNIT_LABEL[m.unit] ?? m.unit : "listed price"}</p>
          {m.price_status === "date_unknown" && !m.is_demo && <p className="text-[11px] text-amber-800">price date unknown</p>}
          {m.price_status === "outdated" && !m.is_demo && <p className="text-[11px] text-amber-800">price outdated</p>}
        </div>
      )}
      {href && <ChevronRight className="size-4 shrink-0 text-slate-300 group-hover:text-brand-500" />}
    </>
  );
  const cls = "group flex items-center gap-4 rounded-2xl px-4 py-3.5 transition-colors";
  return href ? <Link href={href} className={cls + " hover:bg-brand-50/50"}>{body}</Link> : <div className={cls}>{body}</div>;
}
