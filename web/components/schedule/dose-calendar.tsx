"use client";

import { useState } from "react";
import { CalendarDays, Check, ChevronLeft, ChevronRight, Flame, X } from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { useApi } from "@/lib/hooks";
import { useLang, useT } from "@/lib/i18n";
import type { DoseCalendar as Cal, DoseCalendarDay } from "@/lib/types";
import { cn, todayISO } from "@/lib/utils";

const pad = (n: number) => String(n).padStart(2, "0");
const monthOf = (iso: string) => iso.slice(0, 7);
const addMonths = (month: string, n: number) => {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(y, m - 1 + n, 1);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
};
const asDate = (iso: string) => new Date(iso + "T00:00:00");

/** Colour of a day: every recorded dose taken, some missed, or all missed. */
function tone(d?: DoseCalendarDay) {
  if (!d) return "";
  if (!d.missed) return "bg-teal-500 text-white hover:bg-teal-600";
  if (!d.taken) return "bg-rose-500 text-white hover:bg-rose-600";
  return "bg-amber-400 text-ink hover:bg-amber-500";
}

/**
 * Progress tracker: a month calendar of the doses the patient recorded (taken or missed), and, for the chosen day,
 * which medicine was taken at which time. Only what the patient marked is shown; nothing is assumed.
 */
export function DoseCalendar({ onOpenDay }: { onOpenDay: (iso: string) => void }) {
  const t = useT();
  const [lang] = useLang();
  const locale = lang === "bn" ? "bn-BD" : "en-GB";
  const today = todayISO();
  const [month, setMonth] = useState(monthOf(today));
  const [picked, setPicked] = useState(today);
  const { data, error, mutate } = useApi<Cal>(`/doses/calendar?month=${month}&today=${today}`);

  const oldest = addMonths(monthOf(today), -24);
  const [y, m] = month.split("-").map(Number);
  const first = new Date(y, m - 1, 1);
  const daysIn = new Date(y, m, 0).getDate();
  const cells: (string | null)[] = [...Array(first.getDay()).fill(null),
    ...Array.from({ length: daysIn }, (_, i) => `${month}-${pad(i + 1)}`)];
  const weekdays = Array.from({ length: 7 }, (_, i) => new Date(2023, 0, 1 + i).toLocaleDateString(locale, { weekday: "narrow" }));
  const num = (n: number) => n.toLocaleString(locale);
  const longDate = (iso: string) => asDate(iso).toLocaleDateString(locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const s = data?.summary;
  const day = data?.days[picked];

  const go = (n: number) => {
    const next = addMonths(month, n);
    setMonth(next);
    setPicked(next === monthOf(today) ? today : `${next}-01`);
  };

  return (
    <Card>
      <CardHeader icon={<CalendarDays className="size-4.5" />} title="Progress tracker"
        description="Every day you marked doses as taken or missed. Choose a day to see which medicines you took." />
      <CardBody>
        <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: "Day streak", value: data ? num(data.streak) : "—", icon: <Flame className="size-4 text-amber-500" /> },
            { label: "Doses taken this month", value: s ? num(s.taken) : "—" },
            { label: "Days with every dose taken", value: s ? num(s.days_all_taken) : "—" },
            { label: "Taken vs missed", value: s?.adherence == null ? "—" : `${num(s.adherence)}%` },
          ].map((x) => (
            <div key={x.label} className="rounded-2xl bg-slate-50 p-3">
              <p className="flex items-center gap-1.5 font-display text-xl font-bold text-ink">{x.icon}{x.value}</p>
              <p className="text-xs text-slate-500">{x.label}</p>
            </div>
          ))}
        </div>

        <div className="grid gap-5 md:grid-cols-[minmax(0,22rem)_1fr]">
          <div>
            <div className="mb-2 flex items-center justify-between">
              <Button variant="ghost" size="sm" onClick={() => go(-1)} disabled={month <= oldest} aria-label="Previous month"><ChevronLeft className="size-4" /></Button>
              <p className="font-semibold text-ink" aria-live="polite">{first.toLocaleDateString(locale, { month: "long", year: "numeric" })}</p>
              <Button variant="ghost" size="sm" onClick={() => go(1)} disabled={month >= monthOf(today)} aria-label="Next month"><ChevronRight className="size-4" /></Button>
            </div>
            {error ? <ErrorState error={error} onRetry={() => mutate()} /> : (
              <div className="grid grid-cols-7 gap-1 text-center" role="group" aria-label="Dose calendar">
                {weekdays.map((w, i) => <span key={i} className="pb-1 text-xs font-semibold text-slate-400" aria-hidden>{w}</span>)}
                {cells.map((iso, i) => {
                  if (!iso) return <span key={i} />;
                  const d = data?.days[iso];
                  const future = iso > today;
                  const label = `${longDate(iso)}: ` + (d ? (lang === "bn" ? `${num(d.taken)}টি খেয়েছি, ${num(d.missed)}টি বাদ` : `${d.taken} taken, ${d.missed} missed`)
                    : (lang === "bn" ? "কিছু রেকর্ড নেই" : "nothing recorded"));
                  return (
                    <button key={iso} type="button" disabled={future} onClick={() => setPicked(iso)} aria-label={label} aria-pressed={picked === iso}
                      data-day={iso}
                      className={cn("aspect-square rounded-xl text-sm font-medium transition-colors",
                        future ? "cursor-default text-slate-300" : d ? tone(d) : "text-slate-700 hover:bg-slate-100",
                        iso === today && !d && "font-bold text-brand-700 ring-1 ring-brand-300",
                        picked === iso && "ring-2 ring-brand-600 ring-offset-2")}>
                      {num(Number(iso.slice(8)))}
                    </button>
                  );
                })}
              </div>
            )}
            <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
              <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-teal-500" /> All taken</span>
              <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-amber-400" /> Some missed</span>
              <span className="flex items-center gap-1.5"><span className="size-3 rounded bg-rose-500" /> Missed</span>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-ink">{longDate(picked)}</p>
              {picked <= today && <Button size="sm" variant="outline" onClick={() => onOpenDay(picked)}>Open this day</Button>}
            </div>
            {!data ? <SkeletonRows rows={2} /> : !day ? (
              <p className="text-sm text-slate-500">
                {picked === today ? "Nothing recorded yet today. Tap Taken next to a dose above when you take it." : "Nothing recorded on this day."}
              </p>
            ) : (
              <ul className="divide-y divide-slate-100" aria-label="Doses recorded on this day">
                {day.items.map((it, i) => (
                  <li key={i} className="flex items-center gap-3 py-2.5">
                    <span className={cn("grid size-7 shrink-0 place-items-center rounded-full",
                      it.status === "taken" ? "bg-teal-50 text-teal-600" : "bg-rose-50 text-rose-600")}>
                      {it.status === "taken" ? <Check className="size-4" /> : <X className="size-4" />}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-ink">{it.name} <span className="font-normal text-slate-500">{it.strength}</span></p>
                      <p className="text-xs text-slate-500">{t(it.slot)}</p>
                    </div>
                    <Badge tone={it.status === "taken" ? "teal" : "rose"}>{t(it.status)}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </CardBody>
    </Card>
  );
}
