"use client";

import { useState } from "react";
import { ArrowDown, ArrowUp, PenLine, Plus, RotateCcw, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/field";
import { Alert, ErrorState, SkeletonRows } from "@/components/ui/feedback";
import { ConfirmDialog } from "@/components/ui/modal";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { ABOUT_PURPOSE, FAQ } from "@/lib/content";
import { fmtDate } from "@/lib/utils";

type Key = "faq" | "about";
type Faq = { q: string; a: string };
type Stored<T> = { key: Key; value: T | null; updated: string };

function move<T>(list: T[], i: number, by: number): T[] {
  const j = i + by;
  if (j < 0 || j >= list.length) return list;
  const out = [...list];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}

function RowTools({ i, n, onMove, onRemove, what }: { i: number; n: number; onMove: (by: number) => void; onRemove: () => void; what: string }) {
  const cls = "rounded-full p-2 text-slate-500 hover:bg-slate-100 hover:text-ink disabled:opacity-30";
  return (
    <div className="flex gap-1">
      <button type="button" className={cls} disabled={i === 0} onClick={() => onMove(-1)} aria-label={`Move ${what} ${i + 1} up`}><ArrowUp className="size-4" /></button>
      <button type="button" className={cls} disabled={i === n - 1} onClick={() => onMove(1)} aria-label={`Move ${what} ${i + 1} down`}><ArrowDown className="size-4" /></button>
      <button type="button" className="rounded-full p-2 text-slate-500 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-30" disabled={n === 1}
        onClick={onRemove} aria-label={`Remove ${what} ${i + 1}`}><Trash2 className="size-4" /></button>
    </div>
  );
}

export default function SiteTextAdmin() {
  const [key, setKey] = useState<Key>("faq");
  const { data, error, mutate } = useApi<Stored<Faq[] | string[]>>(`/content/${key}`);
  return (
    <>
      <PageHeader icon={PenLine} eyebrow="Quality" title="Site text"
        description="Edit the FAQ on the home page and the “Our purpose” text on the About page. Changes show on the website straight away and are recorded in the audit log." />
      <Tabs className="mb-4" value={key} onChange={(k) => setKey(k)} tabs={[{ id: "faq", label: "FAQ" }, { id: "about", label: "About page" }]} />
      <Card className="p-5 sm:p-6">
        {error ? <ErrorState error={error} onRetry={() => mutate()} /> : !data || data.key !== key ? <SkeletonRows rows={5} /> : (
          // keyed so the form starts again from the saved text after each save / reset / tab change
          <Editor key={`${key}-${data.updated}`} k={key} stored={data} onSaved={() => mutate()} />
        )}
      </Card>
    </>
  );
}

function Editor({ k: key, stored, onSaved }: { k: Key; stored: Stored<Faq[] | string[]>; onSaved: () => void }) {
  const toast = useToast();
  const [faq, setFaq] = useState<Faq[]>(() => (key === "faq" ? (stored.value as Faq[] | null) ?? FAQ : []));
  const [about, setAbout] = useState<string[]>(() => (key === "about" ? (stored.value as string[] | null) ?? ABOUT_PURPOSE : []));
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [resetting, setResetting] = useState(false);

  async function save() {
    setBusy(true);
    setErr("");
    try {
      await request("PUT", `/admin/content/${key}`, { value: key === "faq" ? faq : about });
      toast.success("Saved. The website shows the new text now.");
      onSaved();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not save"); } finally { setBusy(false); }
  }
  async function reset() {
    setBusy(true);
    try { await request("DELETE", `/admin/content/${key}`); toast.success("Back to the built-in text"); setResetting(false); onSaved(); }
    catch (e) { toast.error(e); } finally { setBusy(false); }
  }

  const edited = !!stored.value;
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-500">
        {edited ? <>Edited text, last saved {fmtDate(stored.updated)}.</> : "Showing the built-in text. Saving replaces it."}
      </p>
      {err && <Alert tone="danger">{err}</Alert>}
      {key === "faq" ? (
        <ol className="space-y-4">
          {faq.map((f, i) => (
            <li key={i} className="rounded-2xl border border-slate-200 p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <p className="text-sm font-semibold text-ink">Question {i + 1}</p>
                <RowTools i={i} n={faq.length} what="question" onMove={(by) => setFaq(move(faq, i, by))} onRemove={() => setFaq(faq.filter((_, k) => k !== i))} />
              </div>
              <div className="grid gap-3">
                <Input label="Question" value={f.q} maxLength={200} onChange={(e) => setFaq(faq.map((x, k) => k === i ? { ...x, q: e.target.value } : x))} />
                <Textarea label="Answer" rows={3} value={f.a} maxLength={1500} onChange={(e) => setFaq(faq.map((x, k) => k === i ? { ...x, a: e.target.value } : x))} />
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <ol className="space-y-4">
          {about.map((p, i) => (
            <li key={i} className="rounded-2xl border border-slate-200 p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <p className="text-sm font-semibold text-ink">Paragraph {i + 1}</p>
                <RowTools i={i} n={about.length} what="paragraph" onMove={(by) => setAbout(move(about, i, by))} onRemove={() => setAbout(about.filter((_, k) => k !== i))} />
              </div>
              <Textarea label={`Paragraph ${i + 1} text`} rows={3} value={p} maxLength={1500} onChange={(e) => setAbout(about.map((x, k) => k === i ? e.target.value : x))} />
            </li>
          ))}
        </ol>
      )}
      <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
        {key === "faq"
          ? <Button variant="outline" disabled={faq.length >= 30} onClick={() => setFaq([...faq, { q: "", a: "" }])}><Plus className="size-4" /> Add question</Button>
          : <Button variant="outline" disabled={about.length >= 8} onClick={() => setAbout([...about, ""])}><Plus className="size-4" /> Add paragraph</Button>}
        <div className="ml-auto flex gap-2">
          {edited && <Button variant="ghost" onClick={() => setResetting(true)}><RotateCcw className="size-4" /> Use built-in text</Button>}
          <Button onClick={save} loading={busy}>Save</Button>
        </div>
      </div>
      <p className="text-xs text-slate-500">Keep the safety wording: MediSafe never says a medicine or combination is safe, and never replaces a doctor or pharmacist.</p>
      <ConfirmDialog open={resetting} onClose={() => setResetting(false)} onConfirm={reset} loading={busy}
        title="Use the built-in text?" confirmLabel="Use built-in text">
        The edited {key === "faq" ? "FAQ" : "About text"} will be removed and the website will show the original text again.
      </ConfirmDialog>
    </div>
  );
}
