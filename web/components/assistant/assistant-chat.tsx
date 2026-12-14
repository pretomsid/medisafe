"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bot, Database, ExternalLink, Maximize2, Mic, MicOff, Minimize2, RotateCcw, Send, Sparkles, Square, Trash2, Volume2, X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Alert, Badge, Skeleton } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import type { AssistantAnswer } from "@/lib/types";
import { cn } from "@/lib/utils";

export const SUGGESTIONS = [
  "What is each of my medicines used for?",
  "What does 1+0+1 mean on my prescription?",
  "How do I upload a prescription?",
  "What are the common side effects of omeprazole?",
  "What is high blood pressure?",
  "How do reminders work?",
];

type Lang = "en" | "bn";
type Turn = { q: string; a: AssistantAnswer | null; lang: Lang };
type Chat = {
  turns: Turn[]; busy: boolean; lang: Lang; setLang: (l: Lang) => void;
  ask: (question: string, again?: boolean, askLang?: Lang) => Promise<void>; clear: () => void;
};

const ChatContext = createContext<Chat | null>(null);

/** One conversation for the whole app: the corner bubble and the Assistant page show the same turns, and it stays
 *  while the patient moves between pages (it lives in the app layout). Reloading the page starts a new one. */
export function AssistantProvider({ children }: { children: React.ReactNode }) {
  const toast = useToast();
  const [siteLang] = useLang();
  const [chosen, setLang] = useState<Lang | null>(null);    // the answer language follows the site's until changed here
  const lang = chosen ?? siteLang;
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);

  const ask = useCallback(async (question: string, again = false, askLang: Lang = lang) => {
    const text = question.trim();
    if (text.length < 3) return;
    setBusy(true);
    setTurns((t) => (again ? t.map((x, i) => (i === t.length - 1 ? { ...x, a: null } : x)) : [...t, { q: text, a: null, lang: askLang }]));
    try {
      const a = await api.ask(text, askLang);
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e) {
      toast.error(e);
      setTurns((t) => t.slice(0, -1));
    } finally { setBusy(false); }
  }, [lang, toast]);

  const clear = useCallback(() => setTurns([]), []);
  return <ChatContext.Provider value={{ turns, busy, lang, setLang, ask, clear }}>{children}</ChatContext.Provider>;
}

export function useAssistant() {
  const c = useContext(ChatContext);
  if (!c) throw new Error("useAssistant needs AssistantProvider");
  return c;
}

/* ---------- voice: the browser's own speech recognition and speech (free, no key) ---------- */

type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null; onerror: ((e: { error: string }) => void) | null;
  start: () => void; stop: () => void;
};
const noop = () => () => {};
const speechApi = (): (new () => Recognition) | null => {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, new () => Recognition>;
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
};

function useDictation(lang: Lang, onText: (text: string) => void) {
  const supported = useSyncExternalStore(noop, () => !!speechApi(), () => false);
  const [listening, setListening] = useState(false);
  const rec = useRef<Recognition | null>(null);
  const toast = useToast();

  const toggle = () => {
    if (listening) { rec.current?.stop(); return; }
    const Api = speechApi();
    if (!Api) return;
    const r = new Api();
    r.lang = lang === "bn" ? "bn-BD" : "en-US";
    r.interimResults = true;
    r.continuous = false;
    r.onresult = (e) => onText(Array.from(e.results).map((x) => x[0].transcript).join(" "));
    r.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") toast.error("Allow the microphone for this site to ask by voice.");
      else if (e.error !== "no-speech" && e.error !== "aborted") toast.error("Couldn't hear that. Please try again or type your question.");
    };
    r.onend = () => setListening(false);
    rec.current = r;
    setListening(true);
    r.start();
  };
  useEffect(() => () => rec.current?.stop(), []);
  return { supported, listening, toggle };
}

function SpeakButton({ text, lang }: { text: string; lang: Lang }) {
  const [speaking, setSpeaking] = useState(false);
  const findVoice = () => typeof speechSynthesis === "undefined" ? undefined
    : speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith(lang === "bn" ? "bn" : "en"));
  // the voices load late in some browsers: listen for them; the name is the snapshot because it is stable
  const voiceName = useSyncExternalStore((cb) => {
    if (typeof speechSynthesis === "undefined") return () => {};
    speechSynthesis.addEventListener("voiceschanged", cb);
    return () => speechSynthesis.removeEventListener("voiceschanged", cb);
  }, () => findVoice()?.name ?? "", () => "");
  const voice = voiceName ? findVoice() : undefined;
  useEffect(() => () => { if (speaking) speechSynthesis.cancel(); }, [speaking]);
  if (!voice) return null;    // no voice for this language on this device (common for Bangla): no button
  const toggle = () => {
    speechSynthesis.cancel();
    if (speaking) { setSpeaking(false); return; }
    const u = new SpeechSynthesisUtterance(text.replace(/•/g, ""));
    u.voice = voice;
    u.lang = voice.lang;
    u.onend = u.onerror = () => setSpeaking(false);
    setSpeaking(true);
    speechSynthesis.speak(u);
  };
  return (
    <button onClick={toggle} className="inline-flex items-center gap-1 rounded-full px-2 py-1 text-xs font-medium text-brand-700 hover:bg-brand-50"
      aria-label={speaking ? "Stop reading" : "Read aloud"}>
      {speaking ? <Square className="size-3.5" /> : <Volume2 className="size-3.5" />} {speaking ? "Stop" : "Listen"}
    </button>
  );
}

/* ---------- the conversation and the question box, used by the page and the bubble ---------- */

/** Shown while Gemini works on an answer: the free service often needs 10 to 30 seconds. */
function Waiting({ compact }: { compact?: boolean }) {
  const [s, setS] = useState(0);
  useEffect(() => { const t = setInterval(() => setS((x) => x + 1), 1000); return () => clearInterval(t); }, []);
  return (
    <div className="max-w-[85%] space-y-2" role="status" aria-live="polite">
      <Skeleton className={compact ? "h-12" : "h-16"} />
      <p className="text-xs text-slate-500">
        {compact ? <>Finding the answer… {s}s</> : <>Searching your records, the MediSafe guide and the health library, then asking Gemini… {s}s. The free service can take up to 30 seconds.</>}
      </p>
    </div>
  );
}

export function Conversation({ compact }: { compact?: boolean }) {
  const { turns, busy, ask } = useAssistant();
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [turns]);

  return (
    <div className={cn(compact ? "space-y-4 p-4" : "space-y-6 p-6")}>
      {!turns.length && (
        <div className={cn("text-center", compact ? "py-2" : "py-6")}>
          <div className={cn("mx-auto grid place-items-center rounded-2xl bg-brand-50 text-brand-600", compact ? "size-11" : "size-14")}><Sparkles className="size-6" /></div>
          {compact && <p className="mt-3 text-sm text-slate-600">Ask about MediSafe, your medicines or your health.</p>}
          <p className={cn("font-semibold text-ink", compact ? "mt-2 text-sm" : "mt-4")}>Try asking</p>
          <div className={cn("mt-3 flex flex-wrap justify-center gap-2", compact && "flex-col items-stretch")}>
            {(compact ? SUGGESTIONS.slice(0, 4) : SUGGESTIONS).map((s) => (
              <button key={s} onClick={() => ask(s)} disabled={busy}
                className={cn("rounded-full border border-slate-200 text-slate-600 hover:border-brand-300 hover:bg-brand-50 hover:text-brand-800",
                  compact ? "px-3 py-1.5 text-left text-[13px]" : "px-3.5 py-2 text-sm")}>{s}</button>
            ))}
          </div>
        </div>
      )}
      {turns.map((t, i) => (
        <div key={i} className="space-y-3">
          <div className={cn("ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-md bg-brand-600 px-4 py-2.5 text-white", compact ? "text-sm" : "text-[15px]")}>{t.q}</div>
          {!t.a ? <Waiting compact={compact} /> : (
            <div className={cn("space-y-3", compact ? "max-w-full" : "max-w-[92%]")}>
              {t.a.explanation ? (
                <div className={cn("rounded-3xl rounded-bl-md bg-canvas ring-1 ring-slate-200/70", compact ? "px-4 py-3" : "px-5 py-4")}>
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-1">
                    <p className="flex items-center gap-1.5 text-xs font-semibold text-amber-700"><Sparkles className="size-3.5" /> {t.a.label}</p>
                    <SpeakButton text={t.a.explanation} lang={t.lang} />
                  </div>
                  <p translate="no" className={cn("whitespace-pre-line leading-relaxed text-slate-700", compact ? "text-sm" : "text-[15px]")}>{t.a.explanation}</p>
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
                <details className="rounded-2xl border border-slate-200 bg-white px-4 py-3" open={!t.a.explanation && !compact}>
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
      <div ref={end} />
    </div>
  );
}

export function Composer({ compact, autoFocus }: { compact?: boolean; autoFocus?: boolean }) {
  const { busy, ask, lang } = useAssistant();
  const [q, setQ] = useState("");
  const voice = useDictation(lang, setQ);
  const submit = () => { if (q.trim().length >= 3 && !busy) { ask(q); setQ(""); } };
  return (
    <form onSubmit={(e) => { e.preventDefault(); submit(); }} className={cn("flex gap-2 border-t border-slate-100", compact ? "p-3" : "p-4")}>
      <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={600} autoFocus={autoFocus}
        placeholder={voice.listening ? "Listening… speak now" : compact ? "Type or speak your question…" : "Ask about MediSafe, a medicine or a health topic…"}
        aria-label="Your question"
        className={cn("min-w-0 flex-1 rounded-full border border-slate-200 px-4 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100",
          compact ? "h-11 text-sm" : "h-12 px-5 text-[15px]")} />
      {voice.supported && (
        <button type="button" onClick={voice.toggle}
          className={cn("grid shrink-0 place-items-center rounded-full border transition", compact ? "size-11" : "size-12",
            voice.listening ? "animate-pulse border-rose-300 bg-rose-50 text-rose-600" : "border-slate-200 text-slate-500 hover:border-brand-300 hover:text-brand-700")}
          aria-label={voice.listening ? "Stop listening" : lang === "bn" ? "Ask by voice in Bangla" : "Ask by voice"} aria-pressed={voice.listening}>
          {voice.listening ? <MicOff className="size-4.5" /> : <Mic className="size-4.5" />}
        </button>
      )}
      <Button type="submit" size={compact ? "md" : "lg"} className={compact ? "size-11 shrink-0 p-0" : undefined} loading={busy}
        disabled={q.trim().length < 3} aria-label="Send"><Send className="size-4" /></Button>
    </form>
  );
}

export function LangSwitch({ small }: { small?: boolean }) {
  const { lang, setLang } = useAssistant();
  return (
    <div className={cn("inline-flex rounded-full bg-white p-1 shadow-soft", small && "p-0.5 ring-1 ring-slate-200 shadow-none")} role="radiogroup" aria-label="Answer language">
      {([["en", "English"], ["bn", "বাংলা"]] as const).map(([k, l]) => (
        <button key={k} role="radio" aria-checked={lang === k} onClick={() => setLang(k)}
          className={cn("rounded-full font-medium", small ? "px-2.5 py-1 text-xs" : "px-4 py-1.5 text-sm",
            lang === k ? "bg-brand-600 text-white" : "text-slate-500")}>{l}</button>
      ))}
    </div>
  );
}

/* ---------- the round bubble in the corner of every page ---------- */

export function AssistantBubble() {
  const path = usePathname();
  const { turns, busy, clear } = useAssistant();
  const [open, setOpen] = useState(false);
  const [big, setBig] = useState(false);
  const answered = turns.filter((t) => t.a).length;
  const [seen, setSeen] = useState(0);     // answers already seen when the bubble was last closed
  const toggle = (next: boolean) => { setOpen(next); setSeen(answered); };

  if (path?.startsWith("/app/assistant")) return null;     // the page itself is the big version
  const unread = !open && answered > seen;

  return (
    <div className="no-print">
      {open && (
        <section role="dialog" aria-label="MediSafe assistant" onKeyDown={(e) => { if (e.key === "Escape") toggle(false); }}
          className={cn("fixed z-50 flex flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl",
            "inset-x-2 bottom-24 top-20 sm:inset-x-auto sm:right-5 sm:top-auto",
            big ? "sm:h-[min(48rem,calc(100dvh-10.5rem))] sm:w-[min(48rem,calc(100vw-2.5rem))]" : "sm:h-[min(34rem,calc(100dvh-10.5rem))] sm:w-[24rem]")}>
          <header className="flex items-center gap-2 bg-brand-600 px-4 py-3 text-white">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-white/15"><Bot className="size-5" /></span>
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold leading-tight">MediSafe assistant</p>
              <p className="truncate text-xs text-white/75">{busy ? "Typing…" : "Answers from verified sources"}</p>
            </div>
            {turns.length > 0 && (
              <button onClick={clear} disabled={busy} className="rounded-full p-2 hover:bg-white/15 disabled:opacity-50" aria-label="Start a new conversation" title="New conversation">
                <Trash2 className="size-4" />
              </button>
            )}
            <button onClick={() => setBig((b) => !b)} className="hidden rounded-full p-2 hover:bg-white/15 sm:block"
              aria-label={big ? "Make smaller" : "Make bigger"} title={big ? "Make smaller" : "Make bigger"}>
              {big ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
            </button>
            <button onClick={() => toggle(false)} className="rounded-full p-2 hover:bg-white/15" aria-label="Close assistant" title="Close">
              <X className="size-4.5" />
            </button>
          </header>
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-2">
            <LangSwitch small />
            <Link href="/app/assistant/" onClick={() => toggle(false)} className="text-xs font-medium text-brand-700 hover:underline">Open full page</Link>
          </div>
          <div className="flex-1 overflow-y-auto overscroll-contain"><Conversation compact /></div>
          <p className="px-4 pb-1 text-[11px] leading-snug text-slate-400">Not medical advice. In an emergency, call 999.</p>
          <Composer compact autoFocus />
        </section>
      )}
      <button onClick={() => toggle(!open)}
        className="fixed bottom-5 right-5 z-50 grid size-14 place-items-center rounded-full bg-brand-600 text-white shadow-xl ring-4 ring-white transition hover:scale-105 hover:bg-brand-700 focus-visible:outline-offset-4"
        aria-label={open ? "Close assistant" : "Open the MediSafe assistant"} aria-expanded={open}>
        {open ? <X className="size-6" /> : <Bot className="size-6" />}
        {unread && <span className="absolute right-0.5 top-0.5 size-3.5 rounded-full bg-rose-500 ring-2 ring-white" aria-hidden />}
        {busy && !open && <span className="absolute inset-0 animate-ping rounded-full bg-brand-400/40" aria-hidden />}
      </button>
    </div>
  );
}
