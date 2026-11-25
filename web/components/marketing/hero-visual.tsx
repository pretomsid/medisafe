import { AlertTriangle, BellRing, Check, FileText, Scale, ShieldAlert } from "lucide-react";

/** Illustrative product composition for the hero (not real patient data). */
export function HeroVisual() {
  const rows = [
    { brand: "Napa", strength: "500 mg", generic: "Paracetamol", freq: "1 + 0 + 1", note: "After meal · 5 days", ok: true },
    { brand: "Seclo", strength: "20 mg", generic: "Omeprazole", freq: "1 + 0 + 0", note: "Before meal · 14 days", ok: true },
    { brand: "Monas?", strength: "10 mg", generic: "Unclear line", freq: "0 + 0 + 1", note: "Duration not specified", ok: false },
  ];
  return (
    <div className="relative mx-auto w-full max-w-[520px] select-none" aria-hidden>
      {/* concentric rings */}
      <div className="absolute left-1/2 top-1/2 size-[480px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-brand-200/70" />
      <div className="absolute left-1/2 top-1/2 size-[360px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-brand-200/80 bg-brand-100/40" />

      {/* prescription card */}
      <div className="relative mx-6 rotate-[-1.5deg] rounded-3xl bg-white p-5 shadow-lift ring-1 ring-slate-200/70 sm:mx-10">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="grid size-9 place-items-center rounded-xl bg-brand-50 text-brand-600"><FileText className="size-4.5" /></div>
            <div>
              <p className="text-sm font-semibold text-ink">Prescription</p>
              <p className="text-xs text-slate-400">Read just now · 3 medicines</p>
            </div>
          </div>
          <span className="rounded-full bg-amber-50 px-2.5 py-1 text-[11px] font-semibold text-amber-700 ring-1 ring-amber-200">Review 1 line</span>
        </div>
        <div className="mt-4 space-y-2">
          {rows.map((r) => (
            <div key={r.brand} className={`flex items-center gap-3 rounded-2xl border px-3 py-2.5 ${r.ok ? "border-slate-100 bg-slate-50/60" : "border-amber-200 bg-amber-50/60"}`}>
              <div className={`grid size-7 shrink-0 place-items-center rounded-full ${r.ok ? "bg-teal-100 text-teal-700" : "bg-amber-100 text-amber-700"}`}>
                {r.ok ? <Check className="size-3.5" strokeWidth={3} /> : <AlertTriangle className="size-3.5" />}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-[13px] font-semibold text-ink">{r.brand} <span className="font-normal text-slate-500">{r.strength}</span></p>
                <p className="truncate text-[11px] text-slate-500">{r.generic} · {r.note}</p>
              </div>
              <span className="font-mono text-[12px] font-semibold text-brand-700">{r.freq}</span>
            </div>
          ))}
        </div>
      </div>

      {/* floating chips */}
      <div className="absolute -left-1 top-6 hidden rounded-2xl bg-white px-3.5 py-2.5 shadow-lift ring-1 ring-slate-200/70 sm:flex sm:items-center sm:gap-2.5">
        <div className="grid size-8 place-items-center rounded-full bg-brand-600 text-white"><BellRing className="size-4" /></div>
        <div><p className="text-[11px] text-slate-400">Next dose</p><p className="text-[13px] font-semibold text-ink">Napa 500 · 8:00 PM</p></div>
      </div>
      <div className="relative -mt-4 ml-auto mr-0 flex w-fit items-center gap-2.5 rounded-2xl bg-brand-950 px-4 py-3 text-white shadow-lift sm:-mt-6 sm:mr-2">
        <ShieldAlert className="size-4.5 text-amber-300" />
        <div><p className="text-[11px] text-brand-200">Interaction check</p><p className="text-[13px] font-semibold">1 moderate · 0 high</p></div>
      </div>
      <div className="absolute -bottom-3 left-2 flex items-center gap-2.5 rounded-2xl bg-white px-3.5 py-2.5 shadow-lift ring-1 ring-slate-200/70">
        <div className="grid size-8 place-items-center rounded-full bg-teal-50 text-teal-600"><Scale className="size-4" /></div>
        <div><p className="text-[11px] text-slate-400">Same generic & strength</p><p className="text-[13px] font-semibold text-ink">12 brands to compare</p></div>
      </div>
    </div>
  );
}
