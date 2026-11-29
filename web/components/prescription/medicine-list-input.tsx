"use client";

import { useId, useState } from "react";
import { Lightbulb } from "lucide-react";
import { Textarea } from "@/components/ui/field";
import { useApi } from "@/lib/hooks";
import { useDebounced } from "@/lib/use-debounce";
import type { CatalogItem } from "@/lib/types";

// "1. Tab. " / "Cap " / "Syp." at the start of a line: kept as typed
const PREFIX = /^\s*(?:\d+\s*[.)]\s*)?(?:(?:tab(?:let)?s?|cap(?:sule)?s?|syp|syr(?:up)?|susp|inj(?:ection)?|drops?)\b\.?\s*)?/i;
const NAME = /^[A-Za-z][A-Za-z\- ]*?(?=\s+\d|\s*$)/;
const STRENGTH = /\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu)\b/i;

/** The line the caret is on: its index, its prefix, the medicine name typed so far and the rest of the line. */
export function currentLine(text: string, caret: number) {
  const start = text.lastIndexOf("\n", Math.max(0, caret - 1)) + 1;
  const endAt = text.indexOf("\n", caret);
  const end = endAt === -1 ? text.length : endAt;
  const line = text.slice(start, end);
  const prefix = line.match(PREFIX)?.[0] ?? "";
  const rest = line.slice(prefix.length);
  const name = (rest.match(NAME)?.[0] ?? "").trimEnd();
  return { start, end, prefix, name, tail: rest.slice(name.length), index: text.slice(0, start).split("\n").length };
}

/** Put a catalogue brand in place of the typed name on that line. The schedule and anything else typed stay as
 *  they are; the strength is added only when the line has none. */
export function applySuggestion(text: string, caret: number, p: Pick<CatalogItem, "brand" | "strength">) {
  const c = currentLine(text, caret);
  const strength = !STRENGTH.test(c.tail) && p.strength ? ` ${p.strength}` : "";
  const line = `${c.prefix}${p.brand}${strength}${c.tail}`;
  return { text: text.slice(0, c.start) + line + text.slice(c.end), caret: c.start + line.length };
}

/** A typed medicine list (one per line) that suggests catalogue names for the line being typed. A suggestion is
 *  only used when the patient picks it; what they type is never changed on its own. */
export function MedicineListInput({ value, onChange, label, rows = 6, placeholder, hint }: {
  value: string; onChange: (v: string) => void; label: string; rows?: number; placeholder?: string; hint?: string;
}) {
  const id = useId();
  const [caret, setCaret] = useState(0);
  const line = currentLine(value, Math.min(caret, value.length));
  const q = useDebounced(line.name.trim(), 250);
  const { data } = useApi<CatalogItem[]>(q.length >= 2 ? `/catalog?${new URLSearchParams({ q, limit: "6" })}` : null);
  const exact = data?.length === 1 && data[0]!.brand.toLowerCase() === q.toLowerCase();
  const show = q.length >= 2 && !!data?.length && !exact && q === line.name.trim();

  function pick(p: CatalogItem) {
    const next = applySuggestion(value, Math.min(caret, value.length), p);
    onChange(next.text);
    setCaret(next.caret);
    const el = document.getElementById(id) as HTMLTextAreaElement | null;
    requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(next.caret, next.caret); });
  }
  const track = (e: React.SyntheticEvent<HTMLTextAreaElement>) => setCaret(e.currentTarget.selectionStart ?? 0);

  return (
    <div>
      <Textarea id={id} label={label} rows={rows} value={value} maxLength={5000} placeholder={placeholder} hint={hint}
        onChange={(e) => { onChange(e.target.value); track(e); }} onSelect={track} onKeyUp={track} onClick={track}
        aria-describedby={show ? `${id}-sug` : undefined} />
      {show && (
        <div id={`${id}-sug`} className="mt-2 rounded-2xl border border-slate-200 bg-white p-2" aria-live="polite">
          <p className="flex items-center gap-1.5 px-1 pb-1.5 text-xs text-slate-500">
            <Lightbulb className="size-3.5" /> Matching medicines for line {line.index}. Pick one only if it is what the prescription says.
          </p>
          <div className="flex flex-wrap gap-1.5">
            {data!.map((p) => (
              <button key={p.id} type="button" onClick={() => pick(p)}
                className="rounded-full bg-brand-50 px-3 py-1.5 text-left text-xs text-ink ring-1 ring-brand-100 hover:bg-brand-100">
                <span className="font-semibold">{p.brand}</span> <span className="text-slate-500">{p.strength} · {p.form} · {p.generic}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
