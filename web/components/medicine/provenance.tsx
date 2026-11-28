"use client";

import { BadgeCheck, CircleHelp, Clock, Database, ShieldQuestion } from "lucide-react";
import { Badge } from "@/components/ui/feedback";
import type { CatalogItem, ProductIngredient, Provenance, VerificationStatus } from "@/lib/types";
import { fmtDate } from "@/lib/utils";

const VERIFY: Record<VerificationStatus, { label: string; tone: "teal" | "sky" | "neutral" | "amber" }> = {
  verified_registry: { label: "Verified registered", tone: "teal" },
  possible_match: { label: "Possible match — manual review required", tone: "amber" },
  not_matched: { label: "Not matched (does not mean unregistered)", tone: "neutral" },
  unverified: { label: "Verification unavailable", tone: "neutral" },
  listed_oushodh: { label: "Listed as DGDA-registered (Oushodh)", tone: "sky" },
};

/** Registry status of a product. "Verified" appears only when a registry reference was checked. */
export function VerificationBadge({ status, refNo }: { status?: VerificationStatus; refNo?: string }) {
  const v = VERIFY[status || "unverified"];
  return (
    <Badge tone={v.tone} className="gap-1">
      {status === "verified_registry" ? <BadgeCheck className="size-3.5" aria-hidden /> : <ShieldQuestion className="size-3.5" aria-hidden />}
      {v.label}{refNo && status === "verified_registry" ? ` (${refNo})` : ""}
    </Badge>
  );
}

/** Price freshness: the dataset's listed prices have no date, so they are never shown as current. */
export function PriceFreshness({ item }: { item: Pick<CatalogItem, "price_status" | "price_updated" | "is_demo"> }) {
  if (item.is_demo) return null;
  if (item.price_status === "date_unknown") return <Badge tone="amber" className="gap-1"><Clock className="size-3.5" aria-hidden />Price date unknown, may be outdated</Badge>;
  if (item.price_status === "outdated") return <Badge tone="amber" className="gap-1"><Clock className="size-3.5" aria-hidden />Price outdated ({fmtDate(item.price_updated || "")})</Badge>;
  return null;
}

const MATCH: Record<string, { label: string; tone: "teal" | "amber" | "neutral" }> = {
  exact: { label: "Interaction data available", tone: "teal" },
  normalized: { label: "Interaction data available", tone: "teal" },
  synonym: { label: "Interaction data available", tone: "teal" },
  candidate: { label: "Potential match — review required", tone: "amber" },
  unmatched: { label: "No interaction data available", tone: "neutral" },
  not_mapped: { label: "No interaction data available", tone: "neutral" },
};

function strengthText(i: ProductIngredient) {
  if (i.strength_value == null) return "";
  return `${i.strength_value} ${i.strength_unit}${i.per ? ` / ${i.per}` : ""}`;
}

/** Each active ingredient with its own strength and whether the interaction checker can use it. */
export function IngredientList({ ingredients }: { ingredients: ProductIngredient[] }) {
  return (
    <ul className="divide-y divide-slate-100 rounded-2xl border border-slate-200">
      {ingredients.map((i) => {
        const m = MATCH[i.interaction_data.status] ?? MATCH.not_mapped;
        return (
          <li key={i.position} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="font-semibold text-ink">{i.name}</p>
              <p className="text-sm text-slate-500">
                {strengthText(i) || "Strength for this ingredient not stated separately"}
                {i.salt && <> · salt form: {i.salt}</>}
              </p>
            </div>
            <Badge tone={m.tone}>{m.label}</Badge>
            {i.interaction_data.accepted && i.interaction_data.ddinter_name.toLowerCase() !== i.name.toLowerCase() && (
              <span className="w-full text-xs text-slate-500">Matched in DDInter as “{i.interaction_data.ddinter_name}” ({i.interaction_data.status})</span>
            )}
            {i.interaction_data.status === "candidate" && (
              <span className="w-full text-xs text-amber-800">Possible match “{i.interaction_data.suggestion}” is waiting for an admin to check it, so it isn&apos;t used yet.</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** Where the product record comes from, with licence and dates. */
export function SourceNote({ p }: { p: Provenance }) {
  return (
    <div className="flex gap-3 rounded-2xl bg-canvas p-4 text-sm text-slate-600">
      <Database className="mt-0.5 size-4 shrink-0 text-brand-600" aria-hidden />
      <div className="space-y-0.5">
        <p><span className="font-semibold text-ink">Source:</span> {p.name}{p.license && ` (${p.license})`}</p>
        {p.note && <p>{p.note}</p>}
        <p className="text-xs text-slate-500">
          {p.record_id && <>Record {p.record_id} · </>}
          {p.retrieved_at && <>retrieved {fmtDate(p.retrieved_at)} · </>}
          {p.imported_at && <>imported {fmtDate(p.imported_at)}</>}
          {p.url && <> · <a href={p.url} target="_blank" rel="noopener noreferrer" className="text-brand-600 hover:underline">Source page</a></>}
        </p>
      </div>
    </div>
  );
}

export function NoDataNote({ children }: { children: React.ReactNode }) {
  return <p className="flex items-center gap-2 text-sm text-slate-500"><CircleHelp className="size-4" aria-hidden />{children}</p>;
}
