"use client";

import { useState } from "react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/field";
import { Badge, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { ConfirmDialog } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { Pager, SearchBox, Table, Td, type Page } from "@/components/admin/kit";
import { request } from "@/lib/api";
import { useApi, useUser } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import { fmtDate } from "@/lib/utils";

type U = { id: number; name: string; email: string; role: "patient" | "admin"; disabled: boolean; created: string; prescriptions: number };

export default function UsersPage() {
  const toast = useToast();
  const { data: me } = useUser();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<Page<U>>(`/admin/users?${new URLSearchParams({ q: dq, role, page: String(page) })}`);
  const [confirm, setConfirm] = useState<{ u: U; change: Partial<U>; label: string; title: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function apply() {
    if (!confirm) return;
    setBusy(true);
    try {
      await request("PUT", `/admin/users/${confirm.u.id}`, confirm.change);
      toast.success(`${confirm.u.email}: ${confirm.label.toLowerCase()}`);
      setConfirm(null);
      mutate();
    } catch (e) { toast.error(e); } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader eyebrow="Accounts" title="Users" description="Accounts and roles. Health records are private to each patient and are not shown here." />
      <Card className="overflow-hidden">
        <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-[1fr_200px]">
          <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1); }} placeholder="Search name or email" />
          <Select value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} aria-label="Role">
            <option value="">All roles</option><option value="patient">Patients</option><option value="admin">Admins</option>
          </Select>
        </div>
        {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={5} /></div> : (
          <Table head={["Name", "Email", "Role", "Joined", "Prescriptions", ""]}>
            {data.items.map((u) => {
              const self = u.email === me?.email;
              return (
                <tr key={u.id} className={u.disabled ? "bg-slate-50 text-slate-400" : ""}>
                  <Td className="font-semibold text-ink">{u.name} {self && <span className="text-xs font-normal text-slate-400">(you)</span>}</Td>
                  <Td>{u.email}</Td>
                  <Td>{u.role === "admin" ? <Badge tone="brand">Admin</Badge> : <Badge>Patient</Badge>} {u.disabled && <Badge tone="rose">Disabled</Badge>}</Td>
                  <Td>{fmtDate(u.created)}</Td>
                  <Td>{u.prescriptions}</Td>
                  <Td className="text-right">
                    {!self && (
                      <div className="flex justify-end gap-1.5">
                        <Button size="sm" variant="ghost" onClick={() => setConfirm({ u, change: { role: u.role === "admin" ? "patient" : "admin" }, label: u.role === "admin" ? "Removed admin role" : "Made admin", title: u.role === "admin" ? "Remove admin role" : "Make admin" })}>
                          {u.role === "admin" ? "Remove admin" : "Make admin"}
                        </Button>
                        <Button size="sm" variant={u.disabled ? "secondary" : "outline"} onClick={() => setConfirm({ u, change: { disabled: !u.disabled }, label: u.disabled ? "Enabled" : "Disabled", title: u.disabled ? "Enable account" : "Disable account" })}>
                          {u.disabled ? "Enable" : "Disable"}
                        </Button>
                      </div>
                    )}
                  </Td>
                </tr>
              );
            })}
          </Table>
        )}
        <Pager data={data} onPage={setPage} />
      </Card>
      <ConfirmDialog open={!!confirm} onClose={() => setConfirm(null)} onConfirm={apply} loading={busy} confirmLabel="Confirm"
        title={`${confirm?.title} for ${confirm?.u.email}?`}>
        {confirm?.change.role === "admin" ? "Admins can edit the medicine catalogue, prices and interaction records, and manage accounts."
          : confirm?.change.disabled ? "The user is signed out and can't log in until the account is enabled again. Their data is kept."
          : "This change is recorded in the audit log."}
      </ConfirmDialog>
    </>
  );
}
