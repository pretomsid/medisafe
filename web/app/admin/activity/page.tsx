"use client";

import { useState } from "react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/field";
import { Badge, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Pager, Table, Td, type Page } from "@/components/admin/kit";
import { useApi } from "@/lib/hooks";

type A = { id: number; admin: string; action: string; entity: string; entity_id: number | null; detail: Record<string, unknown>; created: string };

export default function AuditPage() {
  const [entity, setEntity] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, mutate } = useApi<Page<A>>(`/admin/audit?${new URLSearchParams({ entity, page: String(page) })}`);
  return (
    <>
      <PageHeader eyebrow="Quality" title="Audit log" description="Every change made in the admin panel." />
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 p-4">
          <Select value={entity} onChange={(e) => { setEntity(e.target.value); setPage(1); }} aria-label="Type" className="w-56">
            <option value="">All changes</option>
            {["product", "generic", "interaction", "manufacturer", "user", "report"].map((x) => <option key={x} value={x}>{x}</option>)}
          </Select>
        </div>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : (
          <Table head={["When", "Admin", "Action", "Item", "Details"]} minWidth={860}>
            {data.items.map((a) => (
              <tr key={a.id}>
                <Td className="whitespace-nowrap text-xs text-slate-500">{new Date(a.created).toLocaleString("en-GB")}</Td>
                <Td>{a.admin}</Td>
                <Td><Badge tone={a.action === "delete" ? "rose" : a.action === "create" ? "teal" : "brand"}>{a.action}</Badge></Td>
                <Td>{a.entity}{a.entity_id ? ` #${a.entity_id}` : ""}</Td>
                <Td className="max-w-md truncate font-mono text-xs text-slate-500" >{JSON.stringify(a.detail)}</Td>
              </tr>
            ))}
          </Table>
        )}
        <Pager data={data} onPage={setPage} />
      </Card>
    </>
  );
}
