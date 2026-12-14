"use client";

import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert, Badge, ErrorState, Skeleton } from "@/components/ui/feedback";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { SyncRun, SyncStatus } from "@/lib/types";

const STATUS_TEXT: Record<string, string> = {
  done: "Finished", stopped_blocked: "Stopped: MedEx asked for a security check", not_authorized: "Not authorized",
  stopped_failures: "Stopped: MedEx could not be reached",
};

const ORDER = ["original", "scraped_update", "scraped_new"] as const;

const mode = (r: SyncRun) => (r.status === "not_authorized" ? "nothing requested" : r.dry_run ? "dry run" : "applied");

function Counts({ run }: { run: SyncRun }) {
  const c = run.counts;
  const rows: [string, number][] = [
    ["Original records", c.total_original], ["Looked up", c.attempted], ["Matched", c.matched],
    ["Updated", c.updated], ["Unmatched (left as is)", c.unmatched], ["Held for review", c.held_for_review],
    ["New medicines added", c.new_added], ["Failed", c.failed],
  ];
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-4">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-2"><dt className="text-slate-500">{k}</dt><dd className="font-semibold text-ink">{(v ?? 0).toLocaleString()}</dd></div>
      ))}
    </dl>
  );
}

/** Hybrid catalogue: the original dataset stays; only verified MedEx pages update it. */
export function MedexSyncCard() {
  const { data, error, mutate } = useApi<SyncStatus>("/admin/medex-sync");
  const [limit, setLimit] = useState("10");
  const [ids, setIds] = useState("");
  const [busy, setBusy] = useState<"" | "dry" | "apply">("");
  const [last, setLast] = useState<SyncRun | null>(null);
  const [fail, setFail] = useState("");

  async function start(dry: boolean) {
    setBusy(dry ? "dry" : "apply"); setFail("");
    try {
      setLast(await api.adminMedexSync({ limit: Math.max(0, Math.min(25, Number(limit) || 0)), dry_run: dry, new_ids: ids }));
      void mutate();
    } catch (e) {
      setFail(e instanceof Error ? e.message : "The sync could not run");
    } finally {
      setBusy("");
    }
  }

  return (
    <Card className="mt-5">
      <CardHeader icon={<RefreshCw className="size-4.5" />} title="MedEx catalogue sync"
        description="The original dataset is kept. A record is updated only when its MedEx page matches brand, strength, dosage form and manufacturer." />
      <CardBody className="space-y-4 text-sm">
        {error ? <ErrorState error={error} onRetry={() => mutate()} /> : !data ? <Skeleton className="h-24" /> : (
          <>
            <div className="flex flex-wrap gap-2">
              <Badge tone={data.schedule.authorized ? "teal" : "neutral"}>{data.schedule.authorized ? "MedEx consent recorded" : "No MedEx consent recorded"}</Badge>
              <Badge tone={data.schedule.enabled ? "teal" : "neutral"}>{data.schedule.enabled ? `Daily sync on, ${data.schedule.batch} per run` : "Daily sync off"}</Badge>
              {ORDER.map((k) => (
                <Badge key={k}>{`${data.status_labels[k]}: ${(data.records[k] ?? 0).toLocaleString()}`}</Badge>
              ))}
            </div>
            <div className="grid gap-3 sm:grid-cols-[8rem_1fr_auto_auto] sm:items-end">
              <Input label="Medicines" type="number" min={0} max={25} value={limit} onChange={(e) => setLimit(e.target.value)} />
              <Input label="New MedEx brand ids" optional value={ids} onChange={(e) => setIds(e.target.value)} placeholder="e.g. 31015, 31016" />
              <Button variant="ghost" loading={busy === "dry"} disabled={!!busy || !data.schedule.authorized} onClick={() => start(true)}>Dry run</Button>
              <Button loading={busy === "apply"} disabled={!!busy || !data.schedule.authorized} onClick={() => start(false)}>Sync now</Button>
            </div>
            {fail && <Alert tone="danger">{fail}</Alert>}
            {last && (
              <div className="rounded-2xl bg-slate-50 p-3">
                <p className="mb-2 text-xs font-semibold text-ink">{`${last.status === "not_authorized" ? "Nothing requested" : last.dry_run ? "Dry run, nothing written" : "Applied"}: ${STATUS_TEXT[last.status] ?? last.status}`}</p>
                <Counts run={last} />
                {!!last.details?.length && (
                  <ul className="mt-2 max-h-48 space-y-0.5 overflow-auto text-xs text-slate-600">
                    {last.details.map((d, i) => <li key={i}>{`${d.brand}: ${d.outcome}${d.note ? ` (${d.note})` : ""}`}</li>)}
                  </ul>
                )}
              </div>
            )}
            {data.runs.length > 0 && (
              <div className="space-y-3">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Recent runs</p>
                {data.runs.slice(0, 5).map((r) => (
                  <div key={r.id} className="border-t border-slate-100 pt-2">
                    <p className="mb-1 text-xs text-slate-500">{`${r.started.replace("T", " ")} · ${r.trigger} · ${mode(r)} · ${STATUS_TEXT[r.status] ?? r.status}`}</p>
                    <Counts run={r} />
                  </div>
                ))}
              </div>
            )}
            <p className="text-xs text-slate-500">Medicines MedEx does not list are left unchanged, never marked unavailable. A security check (CAPTCHA) stops the run; it is never bypassed.</p>
          </>
        )}
      </CardBody>
    </Card>
  );
}
