"use client";

import { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import { ABOUT_PURPOSE, FAQ } from "@/lib/content";

export type FaqItem = { q: string; a: string };

/** Site text saved earlier (through the removed admin panel), or the built-in text when nothing was edited or the server can't be reached. */
export function useSiteText<T>(key: "faq" | "about", fallback: T): T {
  const [value, setValue] = useState<T>(fallback);
  useEffect(() => {
    let live = true;
    fetch(`/api/content/${key}`, { credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { value: T | null } | null) => { if (live && d?.value) setValue(d.value); })
      .catch(() => { /* keep the built-in text */ });
    return () => { live = false; };
  }, [key]);
  return value;
}

export function FaqList() {
  const faq = useSiteText<FaqItem[]>("faq", FAQ);
  return (
    <div className="divide-y divide-slate-200 rounded-3xl bg-white px-6 ring-1 ring-slate-200/70">
      {faq.map((f) => (
        <details key={f.q} className="group py-5">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-4 rounded-lg font-semibold text-ink [&::-webkit-details-marker]:hidden">
            {f.q}
            <ChevronDown className="size-5 shrink-0 text-slate-400 transition-transform group-open:rotate-180" aria-hidden />
          </summary>
          <p className="mt-3 whitespace-pre-line text-[15px] leading-relaxed text-slate-600">{f.a}</p>
        </details>
      ))}
    </div>
  );
}

export function AboutPurpose() {
  const paras = useSiteText<string[]>("about", ABOUT_PURPOSE);
  return (
    <div className="mt-6 space-y-4 text-[17px] leading-relaxed text-slate-600">
      {paras.map((p, i) => <p key={i}>{p}</p>)}
    </div>
  );
}
