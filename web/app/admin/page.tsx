"use client";

import Link from "next/link";
import { Building2, Database, FileText, Flag, ScanText, Search, ShieldAlert, Tags, Users } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Badge, ErrorState, Skeleton } from "@/components/ui/feedback";
import { useApi } from "@/lib/hooks";

type Stats = {
  users: number; admins: number; prescriptions: number; uploads: number; products: number; generics: number;
  interactions: number; manufacturers: number; interaction_checks: number; open_reports: number;
  top_searches: { term: string; count: number }[];
  ocr: { engine: string; status: string; count: number }[];
  series: { date: string; uploads: number; signups: number }[];
};

export default function AdminOverview() {
  const { data: s, error, mutate } = useApi<Stats>("/admin/stats");
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;

  const tiles = [
    { icon: Users, label: "Registered users", value: s?.users, sub: s && `${s.admins} admin${s.admins === 1 ? "" : "s"}`, href: "/admin/users/" },
    { icon: FileText, label: "Confirmed prescriptions", value: s?.prescriptions, sub: s && `${s.uploads} uploads`, href: "/admin/" },
    { icon: Database, label: "Medicines in catalogue", value: s?.products, sub: s && `${s.manufacturers} manufacturers`, href: "/admin/medicines/" },
    { icon: ShieldAlert, label: "Interaction records", value: s?.interactions, sub: s && `${s.interaction_checks} checks run`, href: "/admin/interactions/" },
    { icon: Tags, label: "Generic monographs", value: s?.generics, href: "/admin/generics/" },
    { icon: Flag, label: "Open reported issues", value: s?.open_reports, href: "/admin/reports/" },
  ];
  const max = Math.max(1, ...(s?.series.map((d) => Math.max(d.uploads, d.signups)) ?? [1]));

  return (
    <>
      <PageHeader eyebrow="Admin" title="Admin overview" description="Platform activity and data health. Patient health records are not visible here." />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
        {tiles.map((t) => (
          <Link key={t.label} href={t.href}>
            <Card className="h-full p-5 transition-shadow hover:shadow-lift">
              <div className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-600"><t.icon className="size-5" /></div>
              {t.value === undefined ? <Skeleton className="mt-4 h-8 w-20" /> : <p className="mt-4 font-display text-3xl font-bold text-ink">{t.value.toLocaleString()}</p>}
              <p className="text-sm text-slate-500">{t.label}</p>
              {t.sub && <p className="text-xs text-slate-400">{t.sub}</p>}
            </Card>
          </Link>
        ))}
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-[1.3fr_1fr]">
        <Card>
          <CardHeader title="Last 14 days" description="New prescription uploads and sign-ups per day" />
          <CardBody>
            {!s ? <Skeleton className="h-48" /> : (
              <>
                <div className="flex h-44 items-end gap-1.5" role="img" aria-label="Bar chart of uploads and sign-ups per day">
                  {s.series.map((d) => (
                    <div key={d.date} className="flex h-full flex-1 items-end justify-center gap-0.5" title={`${d.date}: ${d.uploads} uploads, ${d.signups} sign-ups`}>
                      <div className="w-1/2 rounded-t bg-brand-500" style={{ height: `${(d.uploads / max) * 100}%`, minHeight: d.uploads ? 3 : 0 }} />
                      <div className="w-1/2 rounded-t bg-teal-400" style={{ height: `${(d.signups / max) * 100}%`, minHeight: d.signups ? 3 : 0 }} />
                    </div>
                  ))}
                </div>
                <div className="mt-2 flex justify-between text-[11px] text-slate-400"><span>{s.series[0]?.date}</span><span>{s.series.at(-1)?.date}</span></div>
                <div className="mt-3 flex gap-4 text-xs text-slate-600">
                  <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-brand-500" /> Uploads</span>
                  <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-teal-400" /> Sign-ups</span>
                </div>
              </>
            )}
          </CardBody>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<Search className="size-4.5" />} title="Most searched (30 days)" />
            <CardBody>
              {!s ? <Skeleton className="h-24" /> : !s.top_searches.length ? <p className="text-sm text-slate-500">No searches yet.</p> : (
                <ol className="space-y-2">
                  {s.top_searches.map((t, i) => (
                    <li key={t.term} className="flex items-center gap-3 text-sm">
                      <span className="w-5 text-xs text-slate-400">{i + 1}</span>
                      <span className="flex-1 truncate font-medium text-ink">{t.term}</span>
                      <span className="text-slate-500">{t.count}</span>
                    </li>
                  ))}
                </ol>
              )}
            </CardBody>
          </Card>
          <Card>
            <CardHeader icon={<ScanText className="size-4.5" />} title="Prescription reading" description="By reader and result" />
            <CardBody>
              {!s ? <Skeleton className="h-20" /> : !s.ocr.length ? <p className="text-sm text-slate-500">No uploads yet.</p> : (
                <ul className="space-y-2">
                  {s.ocr.map((o) => (
                    <li key={o.engine + o.status} className="flex items-center gap-2 text-sm">
                      <span className="flex-1 text-slate-700">{o.engine}</span>
                      <Badge tone={o.status === "ok" ? "teal" : o.status === "error" ? "rose" : "neutral"}>{o.status}</Badge>
                      <span className="w-8 text-right text-slate-500">{o.count}</span>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
          <Link href="/admin/manufacturers/" className="flex items-center gap-2 px-1 text-sm font-semibold text-brand-600"><Building2 className="size-4" /> Manage manufacturers</Link>
        </div>
      </div>
    </>
  );
}
