"use client";

import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import { BellOff, BellRing, CalendarClock, Clock, Pencil, Pill, Send } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Alert, Badge, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { SlotEditorModal } from "@/components/schedule/slot-editor-modal";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { Medication } from "@/lib/types";
import { cn } from "@/lib/utils";

type R = Medication & { has_times: boolean };

function usePermission() {
  return useSyncExternalStore(
    (cb) => { const id = setInterval(cb, 1000); return () => clearInterval(id); },
    () => (typeof Notification === "undefined" ? "unsupported" : Notification.permission),
    () => "default",
  );
}

export default function RemindersPage() {
  const t = useT();
  const toast = useToast();
  const perm = usePermission();
  const { data, error, mutate } = useApi<R[]>("/reminders");
  const [edit, setEdit] = useState<R | null>(null);

  async function toggle(m: R) {
    try {
      await api.setReminders(m.id, !m.reminders);
      toast.success(m.reminders ? `Reminders off for ${m.name}` : `Reminders on for ${m.name}`);
      mutate();
    } catch (e) { toast.error(e); }
  }
  async function allow() {
    if (typeof Notification === "undefined") return toast.error("This browser doesn't support notifications");
    const p = await Notification.requestPermission();
    toast.info(p === "granted" ? "Browser notifications allowed" : "Notifications weren't allowed. You'll still see reminders in the bell.");
  }
  function test() {
    if (perm !== "granted") return toast.info("Allow browser notifications first");
    new Notification("MediSafe test reminder", { body: "This is how your medicine reminders will look." });
  }

  const on = data?.filter((m) => m.reminders).length ?? 0;

  return (
    <>
      <PageHeader icon={BellRing} eyebrow="Reminders" title="Medicine reminders"
        description="Choose which medicines remind you, and when. Reminders appear in the bell and, if you allow it, as browser notifications. A reminder never marks a dose as taken."
        actions={<ButtonLink href="/app/schedule/" variant="outline"><CalendarClock className="size-4" /> Today&apos;s schedule</ButtonLink>}>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-3xl bg-white p-5 shadow-soft">
            <p className="text-sm text-slate-500">Reminders on</p>
            <p className="mt-1 font-display text-3xl font-bold text-ink">{data ? `${on}/${data.length}` : "—"}</p>
          </div>
          <div className="rounded-3xl bg-white p-5 shadow-soft">
            <p className="text-sm text-slate-500">Browser notifications</p>
            <p className="mt-1 font-semibold text-ink">
              {perm === "granted" ? "Allowed" : perm === "denied" ? "Blocked in browser settings" : perm === "unsupported" ? "Not supported" : "Not allowed yet"}
            </p>
            <div className="mt-2 flex gap-2">
              {perm !== "granted" && perm !== "unsupported" && perm !== "denied" && <Button size="sm" onClick={allow}><BellRing className="size-4" /> Allow</Button>}
              {perm === "granted" && <Button size="sm" variant="outline" onClick={test}><Send className="size-4" /> Send a test</Button>}
            </div>
          </div>
          <div className="rounded-3xl bg-brand-950 p-5 text-white">
            <p className="text-sm text-brand-200">How it works</p>
            <p className="mt-1 text-sm leading-relaxed">At each time you set, MediSafe adds a reminder to the bell and shows a notification while MediSafe is open in a tab.</p>
          </div>
        </div>
      </PageHeader>

      <Card>
        <CardHeader icon={<Pill className="size-4.5" />} title="Your current medicines" description="Times come from your prescription; change them if needed." />
        <CardBody>
          {error ? <ErrorState error={error} onRetry={() => mutate()} /> : !data ? <SkeletonRows rows={3} /> : !data.length ? (
            <EmptyState icon={BellOff} title="No current medicines" action={<ButtonLink href="/app/upload/">Upload a prescription</ButtonLink>}>
              Confirm a prescription or add a medicine to set reminders.
            </EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.map((m) => (
                <li key={m.id} className="flex flex-wrap items-center gap-4 py-4">
                  <div className={cn("grid size-11 shrink-0 place-items-center rounded-2xl", m.reminders ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-400")}>
                    {m.reminders ? <BellRing className="size-5" /> : <BellOff className="size-5" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-ink">{m.name} <span className="font-normal text-slate-500">{m.strength}</span></p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {m.slots?.length ? m.slots.map((s) => (
                        <Badge key={s.slot} tone="brand"><Clock className="size-3" /> {t(s.slot as never)} · {s.time} · {s.qty}</Badge>
                      )) : <Badge tone="amber">Times not set</Badge>}
                    </div>
                  </div>
                  <Button size="sm" variant="ghost" onClick={() => setEdit(m)}><Pencil className="size-4" /> Times</Button>
                  <button role="switch" aria-checked={m.reminders} aria-label={`Reminders for ${m.name}`} onClick={() => m.has_times ? toggle(m) : setEdit(m)}
                    className={cn("relative h-7 w-12 rounded-full transition-colors", m.reminders ? "bg-brand-600" : "bg-slate-200")}>
                    <span className={cn("absolute top-1 size-5 rounded-full bg-white shadow transition-all", m.reminders ? "left-6" : "left-1")} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
      {perm === "denied" && <Alert tone="warning" className="mt-5">Notifications are blocked for this site in your browser settings. Reminders still appear in the <Link href="/app/notifications/" className="font-semibold underline">notifications</Link> list.</Alert>}
      {edit && <SlotEditorModal med={edit} onClose={() => setEdit(null)} onSaved={() => mutate()} />}
    </>
  );
}
