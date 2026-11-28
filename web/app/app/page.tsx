"use client";

import Link from "next/link";
import {
  HeartPulse, AlertTriangle, ArrowRight, BellRing, CalendarClock, Check, FileClock, FileText, GitCompareArrows, History, Pill, Scale,
  Search, ShieldAlert, Upload, Wallet, ClipboardList, Bot,
} from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ButtonLink } from "@/components/ui/button";
import { Alert, Badge, EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { useApi, useUser } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { Notification, PrescriptionSummary, ScheduleResponse, ScheduledDose } from "@/lib/types";
import { cn, fmtDate, initials, taka } from "@/lib/utils";

type Dashboard = {
  prescriptions: number;
  pending_review: number;
  active_medicines: number;
  today: ScheduleResponse;
  next_dose: ScheduledDose | null;
  recent: PrescriptionSummary[];
  warnings: Notification[];
  expense: { total: number | null; priced: number; items: number; since: string };
  profile_complete: boolean;
};

const QUICK = [
  { href: "/app/upload/", label: "Upload prescription", icon: Upload },
  { href: "/app/medicine-info/", label: "Check a medicine", icon: Search },
  { href: "/app/prices/", label: "Compare prices", icon: Scale },
  { href: "/app/interactions/", label: "Check interactions", icon: ShieldAlert },
  { href: "/app/compare-prescriptions/", label: "Compare prescriptions", icon: GitCompareArrows },
  { href: "/app/reminders/", label: "Reminders", icon: BellRing },
  { href: "/app/safety-report/", label: "Safety report", icon: ClipboardList },
  { href: "/app/history/", label: "Medical history", icon: History },
  { href: "/app/assistant/", label: "Ask the assistant", icon: Bot },
];

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export default function DashboardPage() {
  const t = useT();
  const { data: user } = useUser();
  const { data, error, mutate } = useApi<Dashboard>("/dashboard", { refreshInterval: 120_000 });

  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;

  const today = data?.today;
  const pct = today?.summary.total ? Math.round((today.summary.taken / today.summary.total) * 100) : 0;

  return (
    <div className="space-y-6">
      <PageHeader icon={HeartPulse} eyebrow={`${greeting()}${user ? "," : ""}`}
        title={<span className="flex items-center gap-3">
          {user?.hasPhoto
            // eslint-disable-next-line @next/next/no-img-element
            ? <img src="/api/user/photo" alt="" className="size-12 rounded-2xl object-cover" />
            : <span className="grid size-12 place-items-center rounded-2xl bg-white font-display text-lg font-bold text-brand-700 shadow-soft">{user ? initials(user.name) : ""}</span>}
          {user?.name.split(" ")[0] ?? "…"}
        </span>}
        description={user && <>
          {user.allergies.length ? `Allergies: ${user.allergies.join(", ")}` : "No allergies recorded"}
          {[...user.conditions, ...(user.chronicConditions ?? [])].length ? ` · Conditions: ${[...user.conditions, ...(user.chronicConditions ?? [])].join(", ")}` : ""}
        </>}
        actions={<ButtonLink href="/app/upload/" size="lg"><Upload className="size-4" /> Upload prescription</ButtonLink>}>
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        {[
          { icon: FileText, label: "Prescriptions", value: data?.prescriptions, href: "/app/prescriptions/" },
          { icon: Pill, label: "Active medicines", value: data?.active_medicines, href: "/app/medicines/" },
          { icon: CalendarClock, label: "Doses today", value: today ? `${today.summary.taken}/${today.summary.total}` : undefined, href: "/app/schedule/" },
          { icon: Wallet, label: "Est. spend, last 30 days", value: data ? (data.expense.total != null ? taka(data.expense.total, 0) : "—") : undefined, href: "/app/prescriptions/",
            note: data && data.expense.items > data.expense.priced ? `${data.expense.priced}/${data.expense.items} priced` : undefined },
        ].map((s) => (
          <Link key={s.label} href={s.href} className="group">
            <Card className="h-full border-white/80 p-5 transition-shadow group-hover:shadow-lift">
              <div className="flex items-center justify-between">
                <div className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-600"><s.icon className="size-5" /></div>
                <ArrowRight className="size-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-brand-500" />
              </div>
              {s.value === undefined ? <Skeleton className="mt-4 h-8 w-16" /> : <p className="mt-4 font-display text-2xl font-bold text-ink sm:text-3xl">{s.value}</p>}
              <p className="mt-0.5 text-sm text-slate-500">{s.label}</p>
              {s.note && <p className="text-[11px] text-slate-400">{s.note}</p>}
            </Card>
          </Link>
        ))}
      </div>

      </PageHeader>

      {data && !data.profile_complete && (
        <Alert tone="info" title="Add your allergies and conditions" action={<ButtonLink size="sm" variant="secondary" href="/app/profile/">Complete profile</ButtonLink>}>
          MediSafe uses them to flag medicines that might not suit you.
        </Alert>
      )}
      {data && data.pending_review > 0 && (
        <Alert tone="warning" title={`${data.pending_review} uploaded prescription${data.pending_review > 1 ? "s" : ""} waiting for review`}
          action={<ButtonLink size="sm" variant="outline" href="/app/prescriptions/">Review</ButtonLink>}>
          Detected medicines aren&apos;t saved until you confirm them.
        </Alert>
      )}

      <div className="grid gap-5 lg:grid-cols-[1.1fr_1fr]">
        {/* today's schedule (dark card) */}
        <Card className="overflow-hidden border-0 bg-brand-950 text-white">
          <div className="flex items-start justify-between gap-4 px-6 pt-6">
            <div>
              <p className="text-sm text-brand-200">Today&apos;s medicine schedule</p>
              <p className="mt-1 font-display text-2xl font-bold">{today ? `${today.summary.taken} of ${today.summary.total} taken` : "…"}</p>
            </div>
            <div className="relative size-16 shrink-0">
              <svg viewBox="0 0 36 36" className="size-16 -rotate-90"><circle cx="18" cy="18" r="15.9" fill="none" stroke="rgb(255 255 255 / .15)" strokeWidth="3.5" />
                <circle cx="18" cy="18" r="15.9" fill="none" stroke="#5eead4" strokeWidth="3.5" strokeDasharray={`${pct} 100`} strokeLinecap="round" /></svg>
              <span className="absolute inset-0 grid place-items-center text-sm font-bold">{pct}%</span>
            </div>
          </div>
          {data?.next_dose && (
            <div className="mx-6 mt-5 flex items-center gap-3 rounded-2xl bg-white/10 px-4 py-3">
              <BellRing className="size-5 text-teal-300" />
              <div className="min-w-0 flex-1">
                <p className="text-xs text-brand-200">Next dose</p>
                <p className="truncate font-semibold">{data.next_dose.name} · {data.next_dose.qty} at {data.next_dose.snooze_until || data.next_dose.time}</p>
              </div>
            </div>
          )}
          <ul className="mt-4 divide-y divide-white/10 px-6">
            {!today ? <li className="py-4"><Skeleton className="h-6 bg-white/10" /></li> : !today.doses.length ? (
              <li className="py-6 text-sm text-brand-200">No scheduled doses today. Confirm a prescription with a schedule to see it here.</li>
            ) : today.doses.slice(0, 6).map((d) => (
              <li key={`${d.medication_id}-${d.slot}`} className="flex items-center gap-3 py-3 text-sm">
                <span className="w-12 font-semibold">{d.time}</span>
                <span className="w-16 text-brand-200">{t(d.slot)}</span>
                <span className={cn("flex-1 truncate", d.status === "taken" && "text-brand-300 line-through")}>{d.name}</span>
                {d.status === "taken" ? <Check className="size-4 text-teal-300" /> : d.status === "missed" ? <span className="text-xs text-rose-300">{t("missed")}</span> : null}
              </li>
            ))}
          </ul>
          <div className="px-6 pb-6 pt-3"><Link href="/app/schedule/" className="inline-flex items-center gap-1.5 text-sm font-semibold text-teal-300 hover:text-teal-200">Open schedule <ArrowRight className="size-4" /></Link></div>
        </Card>

        <div className="space-y-5">
          {/* warnings */}
          <Card>
            <CardHeader icon={<ShieldAlert className="size-4.5" />} title="Interaction warnings" description="From your latest medicine checks"
              action={<Link href="/app/interactions/" className="text-sm font-semibold text-brand-600">Check now</Link>} />
            <CardBody>
              {!data ? <Skeleton className="h-16" /> : !data.warnings.length ? (
                <p className="text-sm text-slate-500">No unread warnings. Run a check after adding new medicines. A clean result isn&apos;t a guarantee of safety.</p>
              ) : (
                <ul className="space-y-2">
                  {data.warnings.map((w) => (
                    <li key={w.id} className="flex gap-3 rounded-2xl bg-amber-50 p-3 text-sm">
                      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-600" />
                      <div className="min-w-0"><p className="font-semibold text-amber-900">{w.title}</p><p className="line-clamp-2 text-amber-800">{w.text}</p></div>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>

          {/* quick actions */}
          <Card className="p-5">
            <p className="mb-3 text-sm font-semibold text-ink">Quick actions</p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {QUICK.map((q) => (
                <Link key={q.href} href={q.href} className="flex flex-col items-start gap-2 rounded-2xl border border-slate-200 p-3 text-sm font-medium text-slate-700 transition-colors hover:border-brand-300 hover:bg-brand-50/50 hover:text-brand-800">
                  <q.icon className="size-4.5 text-brand-600" /> {q.label}
                </Link>
              ))}
            </div>
          </Card>
        </div>
      </div>

      {/* recent prescriptions */}
      <Card>
        <CardHeader icon={<FileClock className="size-4.5" />} title="Recent prescriptions" action={<Link href="/app/prescriptions/" className="text-sm font-semibold text-brand-600">View all</Link>} />
        <CardBody>
          {!data ? <Skeleton className="h-24" /> : !data.recent.length ? (
            <EmptyState icon={FileText} title="No prescriptions yet" className="py-6" action={<ButtonLink href="/app/upload/">Upload your first prescription</ButtonLink>} />
          ) : (
            <div className="grid gap-3 md:grid-cols-3">
              {data.recent.map((p) => (
                <Link key={p.id} href={`/app/prescriptions/view/?id=${p.id}`} className="rounded-2xl border border-slate-200 p-4 transition-colors hover:border-brand-300 hover:bg-brand-50/40">
                  <p className="text-xs font-semibold text-brand-600">{fmtDate(p.rx_date)}</p>
                  <p className="mt-1 truncate font-semibold text-ink">{p.title}</p>
                  <p className="mt-1 line-clamp-2 text-sm text-slate-500">{p.medicines?.join(", ")}</p>
                  <Badge tone="brand" className="mt-3">{p.item_count} medicines</Badge>
                </Link>
              ))}
            </div>
          )}
        </CardBody>
      </Card>


    </div>
  );
}
