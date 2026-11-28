"use client";

import { useState } from "react";
import { Link2, Link2Off, Search } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem } from "@/lib/types";

/** Link a prescription line to a catalogue product (or unlink it). Never changes the name the user confirmed. */
export function CatalogPicker({ linked, onPick, initialQuery }: {
  linked: { id: number | null; label: string }; onPick: (p: CatalogItem | null) => void; initialQuery: string;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState(initialQuery);
  const dq = useDebounced(q.trim(), 250);
  const { data, isLoading } = useApi<CatalogItem[]>(open && dq.length >= 2 ? `/catalog?${new URLSearchParams({ q: dq, limit: "8" })}` : null);

  return (
    <div className="relative">
      {linked.id ? (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2.5 py-1 font-medium text-teal-700 ring-1 ring-teal-200">
            <Link2 className="size-3.5" /> Matched: {linked.label}
          </span>
          <button type="button" onClick={() => setOpen(true)} className="font-semibold text-brand-600 hover:underline">Change</button>
          <button type="button" onClick={() => onPick(null)} className="inline-flex items-center gap-1 text-slate-500 hover:text-rose-600"><Link2Off className="size-3.5" /> Unlink</button>
        </div>
      ) : (
        <button type="button" onClick={() => setOpen(true)} className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200 hover:bg-amber-100">
          <Search className="size-3.5" /> Not matched to the catalogue. Find it
        </button>
      )}
      {open && (
        <div className="absolute left-0 z-20 mt-2 w-[min(28rem,calc(100vw-4rem))] animate-fade-in rounded-2xl border border-slate-200 bg-white p-2 shadow-lift">
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search brand or generic"
            aria-label="Search the catalogue"
            onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
            className="h-10 w-full rounded-xl border border-slate-200 px-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100" />
          <ul className="mt-1 max-h-64 overflow-y-auto">
            {dq.length < 2 ? <li className="px-3 py-3 text-xs text-slate-400">Type at least 2 letters</li>
              : isLoading ? <li className="px-3 py-3 text-xs text-slate-400">Searching…</li>
              : !data?.length ? <li className="px-3 py-3 text-xs text-slate-500">No match. You can keep the name as written.</li>
              : data.map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => { onPick(p); setOpen(false); }} className="w-full rounded-xl px-3 py-2 text-left hover:bg-brand-50">
                    <p className="text-sm font-semibold text-ink">{p.brand} <span className="font-normal text-slate-500">{p.strength} · {p.form}</span></p>
                    <p className="text-xs text-slate-500">{p.generic} · {p.maker}</p>
                  </button>
                </li>
              ))}
          </ul>
          <div className="flex justify-end border-t border-slate-100 pt-2">
            <button type="button" onClick={() => setOpen(false)} className="px-2 py-1 text-xs font-semibold text-slate-500 hover:text-ink">Close</button>
          </div>
        </div>
      )}
    </div>
  );
}
