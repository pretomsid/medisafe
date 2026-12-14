"use client";

import { useState, useSyncExternalStore } from "react";
import { mutate as refresh } from "swr";
import { BellOff, BellRing, Check, ChevronLeft, ChevronRight, Clock, Pencil, Undo2, X } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Badge, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { SLOTS } from "@/components/prescription/schedule-chips";
import { SlotEditorModal } from "@/components/schedule/slot-editor-modal";
import { DoseCalendar } from "@/components/schedule/dose-calendar";
import { api } from "@/lib/api";
import { useApi, useMeds } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { Medication, ScheduleResponse, ScheduledDose } from "@/lib/types";
import { cn, fmtDate, todayISO } from "@/lib/utils";

const shift = (iso: string, days: number) => {
  const d = new Date(iso + "T00:00:00");
  d.setDate(d.getDate() + days);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

function usePermission() {
  return useSyncExternalStore(
    (cb) => { const id = setInterval(cb, 1000); return () => clearInterval(id); },
    () => (typeof Notification === "undefined" ? "unsupported" : Notification.permission),
    () => "default",
  );
}

function DoseRow({ d, editable, onChange }: { d: ScheduledDose; editable: boolean; onChange: (s: "taken" | "missed" | "snoozed" | "clear") => void }) {
  const t = useT();
  return (
    <li className={cn("flex flex-wrap items-center gap-3 px-5 py-4", d.status === "taken" && "bg-teal-50/40")}>
      <div className="w-14 shrink-0 text-center">
        <p className="font-display text-base font-bold text-ink">{d.time || "—"}</p>
      </div>
      <div className="min-w-0 flex-1 basis-[calc(100%-4.5rem)] sm:basis-0">
        <p className={cn("font-semibold text-ink", d.status === "taken" && "text-slate-500 line-through decoration-teal-500")}>
          {d.name} <span className="font-normal text-slate-500">{d.strength}</span>
        </p>
        <p className="text-sm text-slate-500">{d.qty} {d.dose ? `× ${d.dose}` : "unit(s)"}{d.course && ` · Day ${d.course.day} of ${d.course.total}`}</p>
      </div>
      <div className="ml-auto flex flex-wrap items-center justify-end gap-2 sm:ml-0">
      {d.status === "taken" && <Badge tone="teal"><Check className="size-3" /> {t("taken")}</Badge>}
      {d.status === "missed" && <Badge tone="rose">{t("missed")}</Badge>}
      {d.status === "snoozed" && <Badge tone="amber"><Clock className="size-3" /> Snoozed to {d.snooze_until}</Badge>}
      {editable && (
        <div className="flex gap-1.5">
          {d.status === "taken" || d.status === "missed" ? (
            <Button size="sm" variant="ghost" onClick={() => onChange("clear")}><Undo2 className="size-4" /> Undo</Button>
          ) : (
            <>
              <Button size="sm" onClick={() => onChange("taken")} className="bg-teal-600 shadow-none hover:bg-teal-700"><Check className="size-4" /> Taken</Button>
              <Button size="sm" variant="outline" onClick={() => onChange("snoozed")} aria-label="Snooze 10 minutes"><Clock className="size-4" /></Button>
              <Button size="sm" variant="outline" onClick={() => onChange("missed")} aria-label="Mark as missed"><X className="size-4" /></Button>
            </>
          )}
        </div>
      )}
      </div>
    </li>
  );
}

export default function SchedulePage() {
  const t = useT();
  const toast = useToast();
  const today = todayISO();
  const [day, setDay] = useState(today);
  const { data, error, mutate } = useApi<ScheduleResponse>(`/schedule?date=${day}`);
  const meds = useMeds();
  const [edit, setEdit] = useState<Medication | null>(null);
  const perm = usePermission();
  const editable = day <= today && day >= shift(today, -30);

  async function mark(d: ScheduledDose, status: "taken" | "missed" | "snoozed" | "clear") {
    try {
      await api.recordDose({ medication_id: d.medication_id, slot: d.slot, status, date: day, ...(status === "snoozed" ? { minutes: 10 } : {}) });
      mutate();
      refresh((k) => typeof k === "string" && k.startsWith("/doses/calendar"));
      if (status === "snoozed") toast.info(`Snoozed ${d.name} for 10 minutes`);
    } catch (e) { toast.error(e); }
  }

  async function enableNotifications() {
    if (typeof Notification === "undefined") return toast.error("This browser doesn't support notifications");
    const p = await Notification.requestPermission();
    if (p === "granted") toast.success("Browser reminders are on for medicines with reminders enabled");
    else toast.info("Notifications were not allowed. You can change this in your browser settings.");
  }

  const s = data?.summary;
  const pct = s && s.total ? Math.round((s.taken / s.total) * 100) : 0;
  const current = (meds.data ?? []).filter((m) => m.status !== "Previous");

  return (
    <>
      <PageHeader eyebrow="Schedule" title="Today's schedule" description="Your daily plan from confirmed prescriptions. Tick off each dose yourself; nothing is marked automatically. Manage reminder times on the Reminders page."
        actions={perm !== "granted" && perm !== "unsupported"
          ? <Button variant="outline" onClick={enableNotifications}><BellRing className="size-4" /> Enable browser reminders</Button>
          : perm === "granted" ? <Badge tone="teal"><BellRing className="size-3" /> Browser reminders on</Badge> : null} />

      <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
        <div className="space-y-5">
          <Card className="flex items-center justify-between gap-3 p-3">
            <Button variant="ghost" size="sm" onClick={() => setDay(shift(day, -1))} aria-label="Previous day"><ChevronLeft className="size-4" /></Button>
            <div className="text-center">
              <p className="font-semibold text-ink">{day === today ? "Today" : fmtDate(day)}</p>
              {day !== today && <button onClick={() => setDay(today)} className="text-xs font-semibold text-brand-600">Back to today</button>}
            </div>
            <Button variant="ghost" size="sm" onClick={() => setDay(shift(day, 1))} aria-label="Next day"><ChevronRight className="size-4" /></Button>
          </Card>

          {error ? <ErrorState error={error} onRetry={() => mutate()} /> : !data ? <SkeletonRows rows={4} /> : data.doses.length === 0 ? null : (
            SLOTS.map(({ id, icon: Icon }) => {
              const list = data.doses.filter((d) => d.slot === id);
              if (!list.length) return null;
              return (
                <Card key={id} className="overflow-hidden">
                  <div className="flex items-center gap-2 border-b border-slate-100 px-5 py-3">
                    <Icon className="size-4.5 text-brand-600" /><h2 className="font-semibold text-ink">{t(id)}</h2>
                    <span className="ml-auto text-xs text-slate-400">{list.filter((d) => d.status === "taken").length}/{list.length} taken</span>
                  </div>
                  <ul className="divide-y divide-slate-100">
                    {list.map((d) => <DoseRow key={`${d.medication_id}-${d.slot}`} d={d} editable={editable} onChange={(st) => mark(d, st)} />)}
                  </ul>
                </Card>
              );
            })
          )}
          {!editable && day > today && <Alert tone="neutral">Future days are view-only.</Alert>}
        </div>

        <div className="space-y-5">
          <Card className="bg-brand-950 p-6 text-white">
            <p className="text-sm text-brand-200">{day === today ? "Today's progress" : fmtDate(day)}</p>
            <div className="mt-4 flex items-center gap-5">
              <div className="relative size-24 shrink-0">
                <svg viewBox="0 0 36 36" className="size-24 -rotate-90"><circle cx="18" cy="18" r="15.9" fill="none" stroke="rgb(255 255 255 / 0.15)" strokeWidth="3.2" />
                  <circle cx="18" cy="18" r="15.9" fill="none" stroke="#5eead4" strokeWidth="3.2" strokeDasharray={`${pct} 100`} strokeLinecap="round" /></svg>
                <span className="absolute inset-0 grid place-items-center font-display text-xl font-bold">{pct}%</span>
              </div>
              <dl className="space-y-1 text-sm">
                <div className="flex gap-2"><dt className="text-brand-200">Taken</dt><dd className="font-semibold">{s?.taken ?? 0}</dd></div>
                <div className="flex gap-2"><dt className="text-brand-200">Missed</dt><dd className="font-semibold">{s?.missed ?? 0}</dd></div>
                <div className="flex gap-2"><dt className="text-brand-200">To do</dt><dd className="font-semibold">{s?.pending ?? 0}</dd></div>
              </dl>
            </div>
          </Card>

          <Card>
            <CardHeader icon={<Pencil className="size-4.5" />} title="Times & reminders" description="Per medicine" />
            <CardBody>
              {!current.length ? <p className="text-sm text-slate-500">No current medicines.</p> : (
                <ul className="space-y-2">
                  {current.map((m) => (
                    <li key={m.id}>
                      <button onClick={() => setEdit(m)} className="flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left hover:bg-slate-50">
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold text-ink">{m.name}</p>
                          <p className="truncate text-xs text-slate-500">{m.slots?.length ? m.slots.map((x) => `${t(x.slot as never)} ${x.time}`).join(" · ") : <span className="text-amber-700">Times not set</span>}</p>
                        </div>
                        {m.reminders ? <BellRing className="size-4 text-brand-600" /> : <BellOff className="size-4 text-slate-300" />}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {perm === "denied" && <p className="mt-3 text-xs text-amber-700">Notifications are blocked in your browser settings.</p>}
              <p className="mt-3 text-xs text-slate-400">Browser reminders only appear while MediSafe is open in a tab.</p>
            </CardBody>
          </Card>
        </div>
      </div>

      <div className="mt-5">
        <DoseCalendar onOpenDay={(iso) => { setDay(iso); window.scrollTo({ top: 0, behavior: "smooth" }); }} />
      </div>

      {edit && <SlotEditorModal med={edit} onClose={() => setEdit(null)} onSaved={() => { meds.mutate(); mutate(); }} />}
    </>
  );
}
