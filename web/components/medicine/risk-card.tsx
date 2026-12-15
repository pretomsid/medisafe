"use client";

import { useState } from "react";
import { AlertOctagon, AlertTriangle, CheckCircle2, ChevronDown, HelpCircle, Lightbulb, Stethoscope } from "lucide-react";
import { Card } from "@/components/ui/card";
import { PairDetails } from "@/components/medicine/interaction-cards";
import type { InteractionPair, RiskAssessment, RiskLevel } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Colours and words per risk level. Red / amber / green / grey, as agreed for the interaction page. */
export const RISK: Record<RiskLevel, { label: string; icon: React.ComponentType<{ className?: string }>; card: string; badge: string; bar: string }> = {
  high: { label: "High risk", icon: AlertOctagon, card: "border-l-rose-500", badge: "bg-rose-600 text-white", bar: "bg-rose-500" },
  medium: { label: "Medium risk", icon: AlertTriangle, card: "border-l-amber-400", badge: "bg-amber-400 text-amber-950", bar: "bg-amber-400" },
  low: { label: "Low risk", icon: CheckCircle2, card: "border-l-emerald-500", badge: "bg-emerald-100 text-emerald-800", bar: "bg-emerald-500" },
  unknown: { label: "Not enough data", icon: HelpCircle, card: "border-l-slate-300", badge: "bg-slate-100 text-slate-700", bar: "bg-slate-300" },
};

/** Three-step severity meter (Low / Medium / High). Grey when unknown. Never a percentage. */
export function RiskMeter({ a }: { a: RiskAssessment }) {
  const steps = 3;
  return (
    <div className="flex items-center gap-1" role="img" aria-label={`${RISK[a.risk].label}: based on the recorded severity, not a probability`}>
      {Array.from({ length: steps }, (_, i) => (
        <span key={i} className={cn("h-1.5 w-6 rounded-full", a.risk !== "unknown" && i < a.level ? RISK[a.risk].bar : "bg-slate-200")} />
      ))}
    </div>
  );
}

export function RiskBadge({ risk }: { risk: RiskLevel }) {
  const r = RISK[risk];
  const Icon = r.icon;
  return <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold", r.badge)}><Icon className="size-3.5" />{r.label}</span>;
}

/** One pair: the important parts first; what is recorded under "More details", sources one step deeper. */
export function RiskCard({ p }: { p: InteractionPair }) {
  const [open, setOpen] = useState(false);
  const a = p.assessment;
  if (!a) return null;
  return (
    <Card className={cn("overflow-hidden border-l-4", RISK[a.risk].card)}>
      <div className="space-y-3 px-5 py-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <p className="text-base font-bold text-ink">{p.a} <span className="font-normal text-slate-400">+</span> {p.b}</p>
          <div className="flex items-center gap-3"><RiskMeter a={a} /><RiskBadge risk={a.risk} /></div>
        </div>
        <p className="text-sm text-slate-800">{a.reason}</p>
        {a.why && a.why.length > 0 && (
          <div className="rounded-xl bg-slate-50 px-3 py-2">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-500"><Lightbulb className="size-3.5" /> Why this happens</p>
            {a.why.map((w) => <p key={w} className="mt-1 text-sm text-slate-700">{w}</p>)}
          </div>
        )}
        {a.risks.length > 0 && (
          <div>
            <p className="text-xs font-semibold text-slate-500">Possible health risks</p>
            <ul className="mt-1.5 flex flex-wrap gap-1.5">
              {a.risks.map((r) => <li key={r} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">{r}</li>)}
            </ul>
          </div>
        )}
        {a.class_note && <p className="text-xs text-slate-500">{a.class_note}</p>}
        {(a.risk === "high" || a.risk === "medium") ? (
          <p className="flex gap-2 rounded-xl bg-brand-50/70 px-3 py-2 text-sm font-medium text-brand-900"><Stethoscope className="mt-0.5 size-4 shrink-0" /><span>{a.next_step}</span></p>
        ) : <p className="text-xs text-slate-500">{a.next_step}</p>}
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
          className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:text-brand-700">
          {open ? "Hide details" : "More details"}
          <ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} />
        </button>
      </div>
      {open && (
        <>
          {a.class_evidence && <p className="border-t border-slate-100 px-5 pt-3 text-xs italic text-slate-600">{a.class_evidence}</p>}
          {a.enzyme_evidence && a.enzyme_evidence.length > 0 && (
            <div className="border-t border-slate-100 px-5 pt-3 text-xs text-slate-600">
              {a.enzyme_evidence.map((e) => <p key={e}>{e}</p>)}
            </div>
          )}
          <PairDetails p={p} extra={<>
            <p>{`Grade based on: ${a.basis}. This is a severity grade, not a probability.`}</p>
            {a.enzyme_evidence && a.enzyme_evidence.length > 0 && (
              <a href="https://www.fda.gov/drugs/drug-interactions-labeling/healthcare-professionals-fdas-examples-drugs-interact-cyp-enzymes-and-transporter-systems"
                target="_blank" rel="noopener noreferrer" className="inline-block font-semibold text-brand-600 hover:underline">U.S. FDA table of CYP enzyme interactions</a>
            )}
          </>} />
        </>
      )}
    </Card>
  );
}

/** Shown under every interaction result. */
export function MedicalDisclaimer() {
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs leading-relaxed text-slate-600">
      <b className="text-slate-800">Medical Disclaimer:</b>{" "}
      <span>MEDISAFE provides AI-assisted medicine interaction information for educational and informational purposes only. The results may not be 100% accurate and should not replace professional medical advice. Always consult a qualified doctor or pharmacist before making decisions about your medication. Professional consultation is especially important when a High or Medium Risk interaction is detected.</span>
    </div>
  );
}
