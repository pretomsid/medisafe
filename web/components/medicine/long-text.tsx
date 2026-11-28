"use client";

import { useState } from "react";

/** Published monograph text, shown verbatim with an optional expander for long sections. */
export function LongText({ text, limit = 700 }: { text: string; limit?: number }) {
  const [open, setOpen] = useState(false);
  const long = text.length > limit;
  const shown = !long || open ? text : text.slice(0, text.lastIndexOf(" ", limit)) + "…";
  return (
    <div>
      <p translate="no" className="whitespace-pre-line text-[15px] leading-relaxed text-slate-700">{shown}</p>
      {long && (
        <button onClick={() => setOpen((o) => !o)} className="mt-2 text-sm font-semibold text-brand-600 hover:text-brand-700">
          {open ? "Show less" : "Read more"}
        </button>
      )}
    </div>
  );
}

export function Missing({ what = "This section" }: { what?: string }) {
  return (
    <p className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-500">
      {what} is not available in our data source. We don&apos;t fill gaps with generated text; ask your pharmacist.
    </p>
  );
}
