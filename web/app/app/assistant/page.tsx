"use client";

import { useEffect, useState } from "react";
import { Bot, Database, ExternalLink, RotateCcw, Send, ShieldAlert, Sparkles } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Badge, Disclaimer, Skeleton } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { AssistantAnswer } from "@/lib/types";
import { cn } from "@/lib/utils";

const SUGGESTIONS = [
  "What is each of my medicines used for?",
  "What does 1+0+1 mean on my prescription?",
  "How do I upload a prescription?",
  "What are the common side effects of omeprazole?",
  "What is high blood pressure?",
  "How do reminders work?",
];

type Turn = { q: string; a: AssistantAnswer | null; lang: "en" | "bn" };

/** Shown while Gemini works on an answer: the free service often needs 10 to 30 seconds. */
function Waiting() {
  const [s, setS] = useState(0);
  useEffect(() => { const t = setInterval(() => setS((x) => x + 1), 1000); return () => clearInterval(t); }, []);
  return (
    <div className="max-w-[85%] space-y-2" role="status" aria-live="polite">
      <Skeleton className="h-16" />
      <p className="text-xs text-slate-500">Searching your records, the MediSafe guide and the health library, then asking Gemini… {s}s. The free service can take up to 30 seconds.</p>
    </div>
  );
}

export default function AssistantPage() {
  const toast = useToast();
  const { data: status } = useApi<{ configured: boolean; message: string | null }>("/assistant/status");
  const [q, setQ] = useState("");
  const [lang, setLang] = useState<"en" | "bn">("en");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);

  async function ask(question: string, again = false, askLang: "en" | "bn" = lang) {
    const text = question.trim();
    if (text.length < 3) return;
    if (!again) setQ("");
    setBusy(true);
    setTurns((t) => (again ? t.map((x, i) => (i === t.length - 1 ? { ...x, a: null } : x)) : [...t, { q: text, a: null, lang: askLang }]));
    try {
      const a = await api.ask(text, askLang);
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e) {
      toast.error(e);
      setTurns((t) => t.slice(0, -1));
    } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader icon={Bot} eyebrow="Assistant" title="Ask about MediSafe, your medicines or your health"
        description="Answers in plain language from your own records, the MediSafe guide, published drug labels and the MedlinePlus health library. It never diagnoses or changes your treatment."
        actions={
          <div className="inline-flex rounded-full bg-white p-1 shadow-soft" role="radiogroup" aria-label="Answer language">
            {([["en", "English"], ["bn", "বাংলা"]] as const).map(([k, l]) => (
              <button key={k} role="radio" aria-checked={lang === k} onClick={() => setLang(k)}
                className={cn("rounded-full px-4 py-1.5 text-sm font-medium", lang === k ? "bg-brand-600 text-white" : "text-slate-500")}>{l}</button>
            ))}
          </div>
        } />

      {status && !status.configured && (
        <Alert tone="info" className="mb-5" title="AI explanations are switched off on this server">
          {status.message} You&apos;ll still see the passages MediSafe finds for each question.
        </Alert>
      )}

      <div className="grid gap-5 lg:grid-cols-[1fr_300px]">
        <Card className="flex min-h-[28rem] flex-col">
          <div className="flex-1 space-y-6 p-6">
            {!turns.length && (
              <div className="py-6 text-center">
                <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-brand-50 text-brand-600"><Sparkles className="size-6" /></div>
                <p className="mt-4 font-semibold text-ink">Try asking</p>
                <div className="mt-3 flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} onClick={() => ask(s)} disabled={busy}
                      className="rounded-full border border-slate-200 px-3.5 py-2 text-sm text-slate-600 hover:border-brand-300 hover:bg-brand-50 hover:text-brand-800">{s}</button>
                  ))}
                </div>
              </div>
            )}
            {turns.map((t, i) => (
              <div key={i} className="space-y-3">
                <div className="ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-md bg-brand-600 px-4 py-2.5 text-[15px] text-white">{t.q}</div>
                {!t.a ? <Waiting /> : (
                  <div className="max-w-[92%] space-y-3">
                    {t.a.explanation ? (
                      <div className="rounded-3xl rounded-bl-md bg-canvas px-5 py-4 ring-1 ring-slate-200/70">
                        <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-amber-700"><Sparkles className="size-3.5" /> {t.a.label}</p>
                        <p translate="no" className="whitespace-pre-line text-[15px] leading-relaxed text-slate-700">{t.a.explanation}</p>
                      </div>
                    ) : t.a.message && (
                      <Alert tone={t.a.retry ? "warning" : "neutral"}>
                        {t.a.message}
                        {t.a.retry && i === turns.length - 1 && (
                          <Button size="sm" variant="outline" className="mt-3" loading={busy} onClick={() => ask(t.q, true, t.lang)}>
                            <RotateCcw className="size-4" /> Try again
                          </Button>
                        )}
                      </Alert>
                    )}
                    {t.a.records.length > 0 && (
                      <details className="rounded-2xl border border-slate-200 bg-white px-4 py-3" open={!t.a.explanation}>
                        <summary className="cursor-pointer text-sm font-semibold text-ink"><Database className="mr-1.5 inline size-4 text-brand-600" />Sources used ({t.a.records.length})</summary>
                        <ul className="mt-3 space-y-2">
                          {t.a.records.map((f, k) => (
                            <li key={k} className="text-sm">
                              <span className="font-semibold text-ink">{f.title}</span> <Badge>{f.kind}</Badge>
                              <p className="mt-0.5 text-slate-600">{f.text}</p>
                              <p className="text-[11px] text-slate-400">
                                Source: {f.url ? (
                                  <a href={f.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-0.5 text-brand-700 underline underline-offset-2 hover:text-brand-800">
                                    {f.source} <ExternalLink className="size-3" aria-hidden />
                                  </a>
                                ) : f.source}
                              </p>
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
          <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="flex gap-2 border-t border-slate-100 p-4">
            <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={600} placeholder="Ask about MediSafe, a medicine or a health topic…" aria-label="Your question"
              className="h-12 flex-1 rounded-full border border-slate-200 px-5 text-[15px] focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100" />
            <Button type="submit" size="lg" loading={busy} disabled={q.trim().length < 3} aria-label="Send"><Send className="size-4" /></Button>
          </form>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<ShieldAlert className="size-4.5" />} title="What it won't do" />
            <CardBody>
              <ul className="space-y-2 text-sm text-slate-600">
                {["Diagnose an illness", "Tell you to start, stop or change a medicine", "Invent a dose or duration", "Replace your doctor or pharmacist"].map((x) => (
                  <li key={x} className="flex gap-2"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-rose-400" />{x}</li>
                ))}
              </ul>
            </CardBody>
          </Card>
          <Alert tone="danger" title="Feeling very unwell?">For chest pain, trouble breathing, fainting or a severe allergic reaction, get medical help now or call 999.</Alert>
          <Disclaimer />
        </div>
      </div>
    </>
  );
}
