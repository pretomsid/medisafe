"use client";

import { Moon, Sun, Sunrise, Sunset } from "lucide-react";
import { useT } from "@/lib/i18n";
import type { Pattern, Slot } from "@/lib/types";
import { cn } from "@/lib/utils";

export const SLOTS: { id: Slot; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "morning", icon: Sunrise }, { id: "noon", icon: Sun }, { id: "evening", icon: Sunset }, { id: "night", icon: Moon },
];

const fmt = (n: number) => (n === 0.5 ? "½" : n === 0.25 ? "¼" : n === 0.75 ? "¾" : String(n));

/** Read-only display of a confirmed schedule. */
export function ScheduleChips({ pattern, compact }: { pattern: Pattern | null; compact?: boolean }) {
  const t = useT();
  if (!pattern) return <span className="text-sm text-amber-700">Schedule not specified</span>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {SLOTS.filter((s) => !compact || pattern[s.id] > 0).map(({ id, icon: Icon }) => {
        const v = pattern[id] ?? 0;
        return (
          <span key={id} className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
            v > 0 ? "bg-brand-50 text-brand-700 ring-brand-200" : "bg-slate-50 text-slate-400 ring-slate-200")}>
            <Icon className="size-3.5" /> {t(id)} · {fmt(v)}
          </span>
        );
      })}
    </div>
  );
}

/** Editable morning / noon / evening / night counts. null = schedule not specified on the prescription. */
export function ScheduleEditor({ value, onChange }: { value: Pattern | null; onChange: (p: Pattern | null) => void }) {
  const t = useT();
  if (!value) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-amber-700">Not specified</span>
        <button type="button" onClick={() => onChange({ morning: 0, noon: 0, evening: 0, night: 0 })} className="text-sm font-semibold text-brand-600 hover:underline">
          Set from the prescription
        </button>
      </div>
    );
  }
  return (
    <div>
      <div className="grid grid-cols-4 gap-2">
        {SLOTS.map(({ id, icon: Icon }) => (
          <label key={id} className="rounded-xl border border-slate-200 px-2 py-1.5 text-center focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-100">
            <span className="flex items-center justify-center gap-1 text-[11px] font-medium text-slate-500"><Icon className="size-3.5" />{t(id)}</span>
            <input type="number" min={0} max={10} step={0.25} value={value[id]} aria-label={`${id} units`}
              onChange={(e) => onChange({ ...value, [id]: Math.max(0, Math.min(10, Number(e.target.value) || 0)) })}
              className="w-full bg-transparent text-center text-base font-semibold text-ink focus:outline-none" />
          </label>
        ))}
      </div>
      <button type="button" onClick={() => onChange(null)} className="mt-1.5 text-xs text-slate-500 hover:text-ink">Clear: schedule not on the prescription</button>
    </div>
  );
}
