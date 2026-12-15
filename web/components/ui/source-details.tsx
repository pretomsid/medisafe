"use client";

import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

/** One small closed toggle holding where a finding came from: records, references, links and the grade.
 *  Native <details>, so it also works with the keyboard, without JavaScript and when the page is printed. */
export function SourceDetails({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <details className={cn("group", className)}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs font-semibold text-slate-500 hover:text-brand-600 [&::-webkit-details-marker]:hidden">
        <ChevronDown className="size-3.5 transition-transform group-open:rotate-180" aria-hidden />
        <span className="group-open:hidden">Show sources</span>
        <span className="hidden group-open:inline">Hide sources</span>
      </summary>
      <div className="mt-2 space-y-2 text-xs text-slate-500">{children}</div>
    </details>
  );
}
