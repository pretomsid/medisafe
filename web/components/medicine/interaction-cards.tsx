"use client";

import { useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Alert, Badge, SEVERITY, SeverityBadge } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem, InteractionPair, InteractionReport } from "@/lib/types";
import { cn } from "@/lib/utils";

// Shared by the interaction checker (several prescriptions) and the two-medicine check.
export const BASIS: Record<string, { label: string; tone: "teal" | "violet" | "amber" | "neutral" }> = {
  verified: { label: "Verified database", tone: "teal" },
  rule: { label: "MediSafe rule (same ingredient or class)", tone: "teal" },
  documented: { label: "Mentioned in monograph", tone: "violet" },
  predicted: { label: "Model estimate (not verified)", tone: "amber" },
  none: { label: "No record", tone: "neutral" },
};

export const PRECAUTION: Record<string, string> = {
  high: "Don't stop either medicine on your own. Contact your doctor or pharmacist soon and tell them you take both.",
  duplicate: "Check with your pharmacist whether you should take both. Together they may exceed the safe total amount of the shared ingredient.",
  class_duplicate: "Ask your pharmacist whether both are meant to be taken together. Medicines of the same class can add to each other's effects and side effects.",
  moderate: "Ask your doctor or pharmacist whether you need monitoring or a different timing.",
  ungraded: "An interaction is recorded but its severity isn't graded. Ask your pharmacist whether it matters for you.",
  low: "Usually minor. Mention it at your next visit or ask your pharmacist.",
  documented: "The monograph mentions this combination. Ask your pharmacist what it means for you.",
};

export function ManualAdd({ onAdd }: { onAdd: (name: string, generic: string) => void }) {
  const [q, setQ] = useState("");
  const dq = useDebounced(q.trim(), 250);
  const { data } = useApi<CatalogItem[]>(dq.length >= 2 ? `/catalog?${new URLSearchParams({ q: dq, limit: "6" })}` : null);
  return (
    <div className="relative">
      <Search className="pointer-events-none absolute left-3 top-3 size-4 text-slate-400" />
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Add a medicine by name" aria-label="Add a medicine"
        onKeyDown={(e) => { if (e.key === "Enter" && q.trim()) { onAdd(q.trim(), ""); setQ(""); } }}
        className="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
      {dq.length >= 2 && !!data?.length && (
        <ul className="absolute z-10 mt-1 w-full rounded-2xl border border-slate-200 bg-white p-1 shadow-lift">
          {data.map((p) => (
            <li key={p.id}><button onClick={() => { onAdd(p.brand, p.generic); setQ(""); }} className="w-full rounded-xl px-3 py-2 text-left hover:bg-brand-50">
              <p className="text-sm font-semibold">{p.brand} <span className="font-normal text-slate-500">{p.strength}</span></p>
              <p className="text-xs text-slate-500">{p.generic}</p>
            </button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function PairCard({ p, expanded }: { p: InteractionPair; expanded?: boolean }) {
  const [open, setOpen] = useState(expanded ?? (p.category === "high" || p.category === "duplicate"));
  const basis = BASIS[p.basis || "none"]!;
  const border = { high: "border-l-rose-500", duplicate: "border-l-rose-500", class_duplicate: "border-l-amber-400", moderate: "border-l-amber-400", ungraded: "border-l-amber-400", low: "border-l-sky-400", documented: "border-l-violet-400", unknown: "border-l-slate-300" }[p.category];
  return (
    <Card className={cn("overflow-hidden border-l-4", border)}>
      <button onClick={() => setOpen((o) => !o)} className="flex w-full flex-wrap items-center gap-3 px-5 py-4 text-left" aria-expanded={open}>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-ink">{p.a} <span className="text-slate-400">+</span> {p.b}</p>
          {(p.a_origin || p.b_origin) && <p className="mt-0.5 truncate text-xs text-slate-500">{p.a_origin} · {p.b_origin}</p>}
        </div>
        <SeverityBadge severity={p.category} />
        <Badge tone={basis.tone}>{basis.label}</Badge>
        <ChevronDown className={cn("size-4 text-slate-400 transition-transform", open && "rotate-180")} />
      </button>
      {open && <PairDetails p={p} />}
    </Card>
  );
}

/** Everything recorded for one pair: sources, severity records, precautions and references. */
export function PairDetails({ p }: { p: InteractionPair }) {
  const sev = SEVERITY[p.category];
  // the raw records and citations are for whoever wants to check them; patients see them only on request
  const [showSources, setShowSources] = useState(false);
  const hasSources = !!p.records?.length || p.references.length > 0;
  return (
    <div className="space-y-4 border-t border-slate-100 px-5 py-4 text-sm">
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">What is recorded</p>
          <ul className="mt-1.5 space-y-1.5 text-slate-700">
            {p.verified.length ? p.verified.slice(0, 4).map((v, i) => <li key={i}>{v}</li>) : <li>{p.predicted}</li>}
          </ul>
          {p.predicted && p.verified.length > 0 && <p className="mt-2 text-xs text-amber-700">Model estimate: {p.predicted}</p>}
        </div>
        <div className="space-y-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Why it matters</p>
            <p className="mt-1.5 text-slate-700">{sev.help}</p>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Recommended precaution</p>
            <p className="mt-1.5 text-slate-700">{(p.management && /[a-z]{3}/i.test(p.management) ? p.management : "") || PRECAUTION[p.category]}</p>
          </div>
        </div>
      </div>
      {showSources && !!p.records?.length && (
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Records found ({p.records.length})</p>
          <ul className="mt-1.5 divide-y divide-slate-100 rounded-xl border border-slate-200">
            {p.records.slice(0, 8).map((r, i) => (
              <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-xs">
                <span className="font-semibold text-ink">{r.pair}</span>
                <span className="text-slate-700">{r.severity === "ungraded" ? "Severity not graded" : r.level_raw}</span>
                <span className="text-slate-500">{r.source}{r.license && ` · ${r.license}`}</span>
                {r.source_url && <a href={r.source_url} target="_blank" rel="noopener noreferrer" className="text-brand-600 hover:underline">Source</a>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {p.conflict && <Alert tone="warning">The sources grade this combination differently. Ask your pharmacist which applies to you.</Alert>}
      {!!p.mapping_uncertain?.length && (
        <Alert tone="info">Potential match — review required: {p.mapping_uncertain.join(", ")}. These ingredients aren&apos;t reliably matched to the interaction database yet, so interactions involving them may be missing.</Alert>
      )}
      {!!p.sources_unavailable?.length && (
        <Alert tone="warning">External source unavailable: {p.sources_unavailable.join(", ")}. The result uses the data stored in MediSafe only.</Alert>
      )}
      {showSources && p.references.length > 0 && (
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Sources</p>
          <ul className="mt-1.5 space-y-1 text-xs text-slate-500">
            {p.references.slice(0, 4).map((r, i) => (
              <li key={i}>{r.link ? <a href={r.link} target="_blank" rel="noopener noreferrer" className="text-brand-600 hover:underline">{r.citation}</a> : r.citation}{r.source && ` (${r.source})`}</li>
            ))}
          </ul>
        </div>
      )}
      {hasSources && (
        <button type="button" onClick={() => setShowSources((v) => !v)} aria-expanded={showSources}
          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-brand-600">
          <ChevronDown className={cn("size-3.5 transition-transform", showSources && "rotate-180")} /> {showSources ? "Hide sources" : "Show sources"}
        </button>
      )}
      {p.basis === "predicted" && <Alert tone="warning">This grade is a statistical estimate from a model trained on DDInter, not a verified record. Treat it as a prompt to ask your pharmacist.</Alert>}
    </div>
  );
}

/** "3 medicines · 1 checked · 0 pairs checked": counts every medicine sent, not only the ones that could be checked. */
export function reportCounts(r: InteractionReport) {
  const total = r.total ?? r.medicines.length + r.unmatched.length;
  return total > r.medicines.length
    ? `${total} medicines · ${r.medicines.length} checked · ${r.pairs.length} pairs checked`
    : `${r.medicines.length} medicines · ${r.pairs.length} pairs checked`;
}

/** Medicines whose active ingredient isn't known: the patient can type it and run the check again. */
export function UnmatchedPanel({ report, onIngredient, busy }: {
  report: InteractionReport; onIngredient: (name: string, ingredient: string) => void; busy?: boolean;
}) {
  const [typed, setTyped] = useState<Record<string, string>>({});
  if (!report.unmatched.length) return null;
  const few = report.medicines.length < 2;
  return (
    <Alert tone={few ? "warning" : "neutral"} title={few ? "Not enough medicines could be checked" : "Interaction information unavailable for these medicines"}>
      <p>
        {`${report.unmatched.join(", ")}: not found in the medicine catalogue and no active ingredient was given, so they couldn't be checked.`}
        {" "}Type the generic name (from the box or strip) and check again.
      </p>
      <ul className="mt-3 space-y-2">
        {report.unmatched.map((name) => (
          <li key={name}>
            <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); const v = (typed[name] || "").trim(); if (v) onIngredient(name, v); }}>
              <span className="min-w-24 text-sm font-semibold text-ink" translate="no">{name}</span>
              <input value={typed[name] ?? ""} onChange={(e) => setTyped({ ...typed, [name]: e.target.value })} maxLength={120}
                placeholder="Active ingredient, e.g. Flunarizine" aria-label={`Active ingredient of ${name}`}
                className="h-9 min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
              <Button size="sm" type="submit" loading={busy} disabled={!(typed[name] || "").trim()}>Check again</Button>
            </form>
          </li>
        ))}
      </ul>
    </Alert>
  );
}
