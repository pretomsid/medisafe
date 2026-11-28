"use client";

import { useState } from "react";
import { Check, ClipboardCheck, X } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { Alert, Badge, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { Modal } from "@/components/ui/modal";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { Pager, SearchBox, Table, Td, type Page } from "@/components/admin/kit";
import { VerificationBadge } from "@/components/medicine/provenance";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem, VerificationStatus } from "@/lib/types";
import { fmtDate, taka } from "@/lib/utils";

type TabId = "sources" | "imports" | "ingredients" | "duplicates" | "prices" | "verification";

type Sources = {
  bddrugbank: { name: string; products: number; license: string };
  hf: { name: string; products: number; license: string; active: number };
  ddinter: { name: string; license: string; records: number; mapped_ingredients: number; ingredients: number };
  oushodh: { configured: boolean; ok: boolean | null; message: string | null; products: number; medicines?: number };
  dgda: { available: boolean | null; message: string | null; checked_at?: string; entries: number };
  verification: Record<string, number>;
};
type Run = { id: number; source: string; kind: string; file: string; sha256: string; revision: string; started: string;
  finished: string; status: string; counts: Record<string, number>; errors: string[]; triggered_by: string };
type IngRow = { id: number; name: string; products: number; status: string; target: string; method: string; reviewed: boolean };
type DupGroup = { brand: string; strength: string; form: string; maker: string; products: { id: number; source: string; record_id: string }[] };
type PriceRow = { product_id: number; brand: string; prices: { source: string; unit_price: number; unit: string | null; date: string; kind: string }[] };

function SourcesTab() {
  const { data, error, mutate } = useApi<Sources>("/admin/sources");
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!data) return <SkeletonRows rows={4} />;
  const rows: [string, React.ReactNode, React.ReactNode][] = [
    [data.bddrugbank.name, <Badge key="s" tone={data.bddrugbank.products ? "teal" : "neutral"}>{data.bddrugbank.products ? "Imported" : "Not imported"}</Badge>,
      `Primary catalogue · ${data.bddrugbank.products.toLocaleString()} products · licence ${data.bddrugbank.license}`],
    [data.hf.name, <Badge key="s" tone={data.hf.products ? "teal" : "neutral"}>{data.hf.products ? "Imported" : "Not imported"}</Badge>,
      `Supplementary · ${data.hf.products.toLocaleString()} products, ${data.hf.active.toLocaleString()} not in BDDrugBank and shown · licence ${data.hf.license}`],
    [data.ddinter.name, <Badge key="s" tone={data.ddinter.records ? "teal" : "neutral"}>{data.ddinter.records ? "Imported" : "Not imported"}</Badge>,
      `${data.ddinter.records.toLocaleString()} interaction records · ${data.ddinter.mapped_ingredients.toLocaleString()} of ${data.ddinter.ingredients.toLocaleString()} ingredients matched · licence ${data.ddinter.license} (non-commercial)`],
    ["Oushodh API (optional, paid)", <Badge key="s" tone={!data.oushodh.configured ? "neutral" : data.oushodh.ok === false ? "rose" : "teal"}>
      {!data.oushodh.configured ? "Disabled" : data.oushodh.ok === false ? "Error" : "Enabled"}</Badge>,
      data.oushodh.message || `${data.oushodh.products.toLocaleString()} products synced`],
    ["DGDA registry (DGHS FHIR / OCL)", <Badge key="s" tone={data.dgda.available ? "teal" : data.dgda.available === false ? "rose" : "neutral"}>
      {data.dgda.available ? "Reachable" : data.dgda.available === false ? "Unavailable" : "Not checked"}</Badge>,
      `${data.dgda.message || "Answering"} · ${data.dgda.entries.toLocaleString()} registry entries stored`],
  ];
  return (
    <div className="space-y-4">
      <Table head={["Source", "Status", "Details"]} minWidth={720}>
        {rows.map(([n, s, d]) => <tr key={n}><Td className="font-medium text-ink">{n}</Td><Td>{s}</Td><Td className="text-slate-600">{d}</Td></tr>)}
      </Table>
      <div className="flex flex-wrap gap-2 px-1">
        {Object.entries(data.verification).map(([k, v]) => (
          <span key={k} className="inline-flex items-center gap-1.5 text-sm"><VerificationBadge status={k as VerificationStatus} /> {v.toLocaleString()}</span>
        ))}
      </div>
      <p className="px-1 text-xs text-slate-500">Imports run from the command line (<code>flask --app run import-bddrugbank</code>, <code>import-hf-catalog</code>, <code>import-ddinter</code>, <code>import-dgda-valueset</code>) so large files don&apos;t time out.</p>
    </div>
  );
}

function ImportsTab() {
  const [page, setPage] = useState(1);
  const { data, error, mutate } = useApi<Page<Run>>(`/admin/import-runs?page=${page}`);
  const [open, setOpen] = useState<Run | null>(null);
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!data) return <SkeletonRows rows={5} />;
  return (
    <>
      <Table head={["When", "Source", "Status", "Result", ""]} minWidth={760}>
        {data.items.map((r) => (
          <tr key={r.id}>
            <Td className="whitespace-nowrap">{fmtDate(r.started)}</Td>
            <Td><p className="font-medium text-ink">{r.source}</p><p className="text-xs text-slate-500">{r.file}</p></Td>
            <Td><Badge tone={r.status === "ok" ? "teal" : r.status === "failed" ? "rose" : "neutral"}>{r.status}</Badge></Td>
            <Td className="text-sm text-slate-600">
              {["products_new", "products_updated", "records_new", "records_updated", "rows_skipped"].filter((k) => r.counts[k] != null)
                .map((k) => `${k.replace(/_/g, " ")}: ${r.counts[k].toLocaleString()}`).join(" · ") || "—"}
            </Td>
            <Td className="text-right"><Button size="sm" variant="ghost" onClick={() => setOpen(r)}>Details</Button></Td>
          </tr>
        ))}
      </Table>
      {data.items.length === 0 && <p className="p-5 text-sm text-slate-500">No imports yet.</p>}
      <Pager data={data} onPage={setPage} />
      {open && (
        <Modal open onClose={() => setOpen(null)} title={`Import run ${open.id}`}>
          <dl className="grid gap-2 text-sm">
            {[["Source", open.source], ["File", open.file], ["SHA-256", open.sha256 || "—"], ["Revision", open.revision || "—"],
              ["Started", open.started], ["Finished", open.finished || "—"], ["By", open.triggered_by]].map(([k, v]) => (
              <div key={k} className="grid grid-cols-[110px_1fr] gap-2"><dt className="text-slate-500">{k}</dt><dd className="break-all text-ink">{v}</dd></div>
            ))}
          </dl>
          <p className="mt-4 text-sm font-semibold text-ink">Counts</p>
          <ul className="mt-1 grid gap-x-4 text-sm sm:grid-cols-2">{Object.entries(open.counts).map(([k, v]) => <li key={k}>{k.replace(/_/g, " ")}: {v.toLocaleString()}</li>)}</ul>
          {open.errors.length > 0 && (<><p className="mt-4 text-sm font-semibold text-ink">Skipped rows / errors</p>
            <ul className="mt-1 max-h-48 list-disc overflow-auto pl-5 text-xs text-slate-600">{open.errors.map((e, i) => <li key={i}>{e}</li>)}</ul></>)}
        </Modal>
      )}
    </>
  );
}

function IngredientsTab() {
  const toast = useToast();
  const [status, setStatus] = useState("candidate");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<Page<IngRow> & { counts: Record<string, number> }>(
    `/admin/review/ingredients?${new URLSearchParams({ status, q: dq, page: String(page) })}`);
  const [accepting, setAccepting] = useState<IngRow | null>(null);
  const [target, setTarget] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function act(row: IngRow, action: "accept" | "reject" | "clear", t?: string) {
    setBusy(true);
    setErr("");
    try {
      await request("PUT", `/admin/review/ingredients/${row.id}`, { action, target: t });
      toast.success(action === "accept" ? "Match accepted" : action === "reject" ? "Match rejected" : "Back to automatic matching");
      setAccepting(null);
      mutate();
    } catch (e) { if (action === "accept") setErr(e instanceof Error ? e.message : "Could not save"); else toast.error(e); }
    finally { setBusy(false); }
  }
  return (
    <>
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-4">
        <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1); }} placeholder="Search ingredient" />
        <Select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="candidate">Potential matches ({data?.counts.candidate ?? "…"})</option>
          <option value="unmatched">No match ({data?.counts.unmatched ?? "…"})</option>
          <option value="reviewed">Reviewed by an admin</option>
        </Select>
      </div>
      <p className="px-4 pt-3 text-sm text-slate-500">An ingredient is used for interaction checks only when it matches a DDInter drug exactly, after spelling/salt normalisation, through a verified synonym, or after an admin accepts it here. Accept only when both names are the same substance.</p>
      {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : (
        <Table head={["Ingredient (as on labels)", "Products", "Suggested DDInter drug", "How", ""]} minWidth={860}>
          {data.items.map((r) => (
            <tr key={r.id}>
              <Td className="font-medium text-ink">{r.name}</Td>
              <Td>{r.products.toLocaleString()}</Td>
              <Td>{r.target || <span className="text-slate-400">—</span>}</Td>
              <Td className="text-xs text-slate-500">{r.method || r.status}</Td>
              <Td className="text-right">
                <div className="flex justify-end gap-1">
                  {status === "reviewed" ? <Button size="sm" variant="ghost" loading={busy} onClick={() => act(r, "clear")}>Undo review</Button> : <>
                    <Button size="sm" variant="secondary" onClick={() => { setAccepting(r); setTarget(r.target); setErr(""); }}><Check className="size-4" /> Accept…</Button>
                    {r.target && <Button size="sm" variant="ghost" loading={busy} onClick={() => act(r, "reject")}><X className="size-4" /> Reject</Button>}
                  </>}
                </div>
              </Td>
            </tr>
          ))}
        </Table>
      )}
      {data && data.items.length === 0 && <p className="p-5 text-sm text-slate-500">Nothing to review here.</p>}
      <Pager data={data} onPage={setPage} />
      {accepting && (
        <Modal open onClose={() => setAccepting(null)} title={`Match “${accepting.name}”`}
          footer={<><Button variant="ghost" onClick={() => setAccepting(null)}>Cancel</Button><Button loading={busy} onClick={() => act(accepting, "accept", target)}>Accept match</Button></>}>
          <div className="space-y-3">
            {err && <Alert tone="danger">{err}</Alert>}
            <Input label="DDInter drug name" value={target} onChange={(e) => setTarget(e.target.value)} placeholder="e.g. Acetaminophen" />
            <p className="text-sm text-slate-500">The name must exist in the imported DDInter 2.0 data. Interaction records for that drug will then be shown for every product containing “{accepting.name}”. The decision is recorded in the audit log.</p>
          </div>
        </Modal>
      )}
    </>
  );
}

function DuplicatesTab() {
  const [page, setPage] = useState(1);
  const { data, error, mutate } = useApi<Page<DupGroup>>(`/admin/review/duplicates?page=${page}`);
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!data) return <SkeletonRows rows={5} />;
  return (
    <>
      <p className="p-4 text-sm text-slate-500">{data.total.toLocaleString()} groups of products share brand, strength, dosage form and manufacturer. They are kept as separate records (they may differ in pack or price); edit or delete them under Medicines &amp; prices if they are true duplicates.</p>
      <Table head={["Brand", "Strength / form", "Manufacturer", "Records"]} minWidth={760}>
        {data.items.map((d, i) => (
          <tr key={i}>
            <Td className="font-medium text-ink">{d.brand}</Td>
            <Td>{d.strength} · {d.form}</Td>
            <Td>{d.maker}</Td>
            <Td className="text-xs text-slate-600">{d.products.map((p) => `#${p.id} (${p.source} ${p.record_id})`).join(", ")}</Td>
          </tr>
        ))}
      </Table>
      <Pager data={data} onPage={setPage} />
    </>
  );
}

function PricesTab() {
  const { data, error, mutate } = useApi<{ items: PriceRow[]; total: number }>("/admin/review/prices");
  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;
  if (!data) return <SkeletonRows rows={4} />;
  return (
    <>
      <p className="p-4 text-sm text-slate-500">{data.total.toLocaleString()} products have different latest prices from different sources. Patients see the price history with each source; nothing is merged automatically.</p>
      <Table head={["Product", "Prices by source"]} minWidth={700}>
        {data.items.map((r) => (
          <tr key={r.product_id}>
            <Td className="font-medium text-ink">{r.brand}</Td>
            <Td className="text-sm">{r.prices.map((p, i) => <p key={i}>{taka(p.unit_price)}{p.unit ? ` per ${p.unit}` : ""} · {p.source}{p.date ? ` · ${fmtDate(p.date)}` : " · date unknown"}</p>)}</Td>
          </tr>
        ))}
      </Table>
      {data.items.length === 0 && <p className="p-5 text-sm text-slate-500">No conflicting prices.</p>}
    </>
  );
}

function VerificationTab() {
  const toast = useToast();
  const [status, setStatus] = useState<VerificationStatus>("unverified");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounced(q, 300);
  const { data, error, mutate } = useApi<Page<CatalogItem> & { counts: Record<string, number> }>(
    `/admin/review/verification?${new URLSearchParams({ status, q: dq, page: String(page) })}`);
  const [edit, setEdit] = useState<CatalogItem | null>(null);
  const [form, setForm] = useState<{ status: VerificationStatus; ref: string }>({ status: "verified_registry", ref: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  async function save() {
    if (!edit) return;
    setBusy(true);
    setErr("");
    try { await request("PUT", `/admin/products/${edit.id}/verification`, form); toast.success("Verification saved"); setEdit(null); mutate(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not save"); } finally { setBusy(false); }
  }
  return (
    <>
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-4">
        <SearchBox value={q} onChange={(v) => { setQ(v); setPage(1); }} placeholder="Search brand or generic" />
        <Select aria-label="Verification status" value={status} onChange={(e) => { setStatus(e.target.value as VerificationStatus); setPage(1); }}>
          {(["unverified", "possible_match", "verified_registry", "not_matched"] as const).map((s) => (
            <option key={s} value={s}>{s.replace(/_/g, " ")} ({data?.counts[s] ?? 0})</option>
          ))}
        </Select>
      </div>
      <p className="px-4 pt-3 text-sm text-slate-500">Mark a product “verified” only after finding it in the DGDA registry yourself, and give the registry reference. Appearing in another database is not verification.</p>
      {error ? <div className="p-5"><ErrorState error={error} onRetry={() => mutate()} /></div> : !data ? <div className="p-5"><SkeletonRows rows={6} /></div> : (
        <Table head={["Brand", "Generic", "Manufacturer", "Status", ""]} minWidth={860}>
          {data.items.map((p) => (
            <tr key={p.id}>
              <Td className="font-medium text-ink">{p.brand} <span className="font-normal text-slate-500">{p.strength}</span></Td>
              <Td className="max-w-56 truncate">{p.generic}</Td>
              <Td>{p.maker}</Td>
              <Td><VerificationBadge status={p.dgda_status} refNo={p.dgda_ref} /></Td>
              <Td className="text-right"><Button size="sm" variant="ghost" onClick={() => { setEdit(p); setForm({ status: "verified_registry", ref: p.dgda_ref || "" }); setErr(""); }}>Set status</Button></Td>
            </tr>
          ))}
        </Table>
      )}
      <Pager data={data} onPage={setPage} />
      {edit && (
        <Modal open onClose={() => setEdit(null)} title={`Registry status: ${edit.brand}`}
          footer={<><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button loading={busy} onClick={save}>Save</Button></>}>
          <div className="grid gap-3">
            {err && <Alert tone="danger">{err}</Alert>}
            <Select label="Status" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as VerificationStatus })}>
              <option value="verified_registry">Verified registered (I checked the DGDA registry)</option>
              <option value="not_matched">Not matched (does not mean unregistered)</option>
              <option value="unverified">Verification unavailable</option>
            </Select>
            <Input label="DGDA registry code (needed for verified)" value={form.ref} maxLength={120} onChange={(e) => setForm({ ...form, ref: e.target.value })} placeholder="DGDA registration number or registry code" />
          </div>
        </Modal>
      )}
    </>
  );
}

export default function DataReview() {
  const [tab, setTab] = useState<TabId>("sources");
  return (
    <>
      <PageHeader icon={ClipboardCheck} eyebrow="Catalogue" title="Data sources & review"
        description="Where the medicine data comes from, every import, and the records that need a person to check them: uncertain ingredient matches, duplicates, conflicting prices and registry verification." />
      <Tabs className="mb-4" value={tab} onChange={setTab} tabs={[
        { id: "sources", label: "Sources" }, { id: "imports", label: "Import history" }, { id: "ingredients", label: "Ingredient matches" },
        { id: "duplicates", label: "Duplicates" }, { id: "prices", label: "Prices" }, { id: "verification", label: "Verification" },
      ]} />
      <Card className="overflow-hidden">
        {tab === "sources" ? <div className="p-4"><SourcesTab /></div> : tab === "imports" ? <ImportsTab /> : tab === "ingredients" ? <IngredientsTab />
          : tab === "duplicates" ? <DuplicatesTab /> : tab === "prices" ? <PricesTab /> : <VerificationTab />}
      </Card>
    </>
  );
}
