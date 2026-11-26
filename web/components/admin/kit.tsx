"use client";

import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type Page<T> = { items: T[]; page: number; pages: number; total: number; per_page: number };

export function SearchBox({ value, onChange, placeholder, className }: { value: string; onChange: (v: string) => void; placeholder: string; className?: string }) {
  return (
    <div className={cn("relative", className)}>
      <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder}
        className="h-10 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100" />
    </div>
  );
}

export function Pager({ data, onPage }: { data?: Page<unknown>; onPage: (p: number) => void }) {
  if (!data || data.pages <= 1) return data ? <p className="px-5 py-3 text-xs text-slate-400">{data.total} total</p> : null;
  return (
    <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-sm">
      <span className="text-slate-500">Page {data.page} of {data.pages} · {data.total.toLocaleString()} total</span>
      <div className="flex gap-1">
        <Button size="sm" variant="ghost" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)} aria-label="Previous page"><ChevronLeft className="size-4" /></Button>
        <Button size="sm" variant="ghost" disabled={data.page >= data.pages} onClick={() => onPage(data.page + 1)} aria-label="Next page"><ChevronRight className="size-4" /></Button>
      </div>
    </div>
  );
}

export function Table({ head, children, minWidth = 720 }: { head: React.ReactNode[]; children: React.ReactNode; minWidth?: number }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" style={{ minWidth }}>
        <thead className="bg-canvas text-left text-xs font-semibold uppercase tracking-wider text-slate-400">
          <tr>{head.map((h, i) => <th key={i} className="px-5 py-3 first:pl-5">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  );
}

export const Td = ({ children, className }: { children?: React.ReactNode; className?: string }) => <td className={cn("px-5 py-3 align-middle", className)}>{children}</td>;
