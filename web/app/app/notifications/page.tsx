"use client";

import { useState } from "react";
import { Bell, BellRing, CheckCheck, Info, ShieldAlert, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, EmptyState, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useNotifications } from "@/lib/hooks";
import { cn, fmtDate } from "@/lib/utils";

const ICON: Record<string, React.ComponentType<{ className?: string }>> = { Interaction: ShieldAlert, Reminder: BellRing, System: Info };
type F = "all" | "unread" | "Interaction" | "Reminder";

export default function NotificationsPage() {
  const toast = useToast();
  const { data, error, mutate } = useNotifications();
  const [f, setF] = useState<F>("all");
  const list = (data ?? []).filter((n) => f === "all" ? true : f === "unread" ? !n.read : n.type === f);
  const unread = data?.filter((n) => !n.read).length ?? 0;

  async function act(fn: () => Promise<unknown>) {
    try { await fn(); mutate(); } catch (e) { toast.error(e); }
  }

  return (
    <>
      <PageHeader icon={Bell} eyebrow="Notifications" title="Notifications"
        description="Safety warnings from your medicine checks, dose reminders and account messages."
        actions={unread > 0 && <Button variant="outline" onClick={() => act(api.readAllNotifications)}><CheckCheck className="size-4" /> Mark all read</Button>} />
      <Tabs value={f} onChange={setF} className="mb-4 w-fit" tabs={[
        { id: "all", label: "All", count: data?.length }, { id: "unread", label: "Unread", count: unread },
        { id: "Interaction", label: "Safety" }, { id: "Reminder", label: "Reminders" },
      ]} />
      <Card>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={4} /></div> : !list.length ? (
          <EmptyState icon={Bell} title="Nothing here">You&apos;re all caught up.</EmptyState>
        ) : (
          <ul className="divide-y divide-slate-100">
            {list.map((n) => {
              const Icon = ICON[n.type] ?? Info;
              return (
                <li key={n.id} className={cn("flex items-start gap-4 px-5 py-4", !n.read && "bg-brand-50/40")}>
                  <div className={cn("grid size-10 shrink-0 place-items-center rounded-2xl",
                    n.type === "Interaction" ? "bg-amber-100 text-amber-700" : n.type === "Reminder" ? "bg-brand-100 text-brand-700" : "bg-slate-100 text-slate-600")}>
                    <Icon className="size-4.5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-semibold text-ink">{n.title}</p>
                      {!n.read && <Badge tone="brand">New</Badge>}
                    </div>
                    <p className="mt-0.5 text-sm text-slate-600">{n.text}</p>
                    <p className="mt-1 text-xs text-slate-400">{fmtDate(n.date)}</p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    {!n.read && <Button size="sm" variant="ghost" onClick={() => act(() => api.readNotification(n.id))}>Mark read</Button>}
                    <button onClick={() => act(() => api.deleteNotification(n.id))} className="rounded-full p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label={`Delete ${n.title}`}>
                      <Trash2 className="size-4" />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </>
  );
}
