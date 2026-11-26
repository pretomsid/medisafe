"use client";

import { useState } from "react";
import { X } from "lucide-react";

export function TagInput({ label, value, onChange, placeholder, suggestions = [] }: {
  label: string; value: string[]; onChange: (v: string[]) => void; placeholder?: string; suggestions?: string[];
}) {
  const [text, setText] = useState("");
  const add = (t: string) => {
    const v = t.trim();
    if (v && v.length <= 100 && !value.some((x) => x.toLowerCase() === v.toLowerCase()) && value.length < 50) onChange([...value, v]);
    setText("");
  };
  const unused = suggestions.filter((s) => !value.some((v) => v.toLowerCase() === s.toLowerCase()));
  return (
    <div>
      <p className="mb-1.5 text-sm font-medium text-slate-700">{label}</p>
      <div className="flex min-h-11 flex-wrap items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-2 py-1.5 focus-within:border-brand-500 focus-within:ring-4 focus-within:ring-brand-100">
        {value.map((v) => (
          <span key={v} className="inline-flex items-center gap-1 rounded-full bg-brand-50 py-1 pl-2.5 pr-1 text-sm font-medium text-brand-700">
            {v}
            <button type="button" onClick={() => onChange(value.filter((x) => x !== v))} className="rounded-full p-0.5 hover:bg-brand-100" aria-label={`Remove ${v}`}><X className="size-3.5" /></button>
          </span>
        ))}
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder={value.length ? "" : placeholder} aria-label={label}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(text); }
            if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
          }}
          onBlur={() => text && add(text)}
          className="h-8 min-w-32 flex-1 bg-transparent px-1.5 text-[15px] focus:outline-none" />
      </div>
      {unused.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {unused.slice(0, 8).map((s) => (
            <button type="button" key={s} onClick={() => add(s)} className="rounded-full border border-dashed border-slate-300 px-2.5 py-0.5 text-xs text-slate-500 hover:border-brand-400 hover:text-brand-700">+ {s}</button>
          ))}
        </div>
      )}
    </div>
  );
}
