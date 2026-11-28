import { AlertTriangle, CheckCircle2, Info, OctagonAlert, ShieldAlert } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Severity } from "@/lib/types";

type Tone = "neutral" | "brand" | "teal" | "amber" | "rose" | "sky" | "violet";

const tones: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-700 ring-slate-200",
  brand: "bg-brand-50 text-brand-700 ring-brand-200",
  teal: "bg-teal-50 text-teal-700 ring-teal-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  rose: "bg-rose-50 text-rose-700 ring-rose-200",
  sky: "bg-sky-50 text-sky-700 ring-sky-200",
  violet: "bg-violet-50 text-violet-700 ring-violet-200",
};

export function Badge({ tone = "neutral", className, children }: { tone?: Tone; className?: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset", tones[tone], className)}>
      {children}
    </span>
  );
}

export const SEVERITY: Record<Severity, { label: string; tone: Tone; rank: number; help: string }> = {
  high: { label: "High risk", tone: "rose", rank: 5, help: "A serious interaction is recorded. Talk to your doctor or pharmacist." },
  duplicate: { label: "Duplicate ingredient", tone: "rose", rank: 4, help: "Both medicines contain the same active ingredient, which can add up to too much." },
  class_duplicate: { label: "Same drug class", tone: "amber", rank: 3, help: "Both medicines belong to the same drug class. Taking two of the same class is often unintended: check with your pharmacist." },
  moderate: { label: "Moderate", tone: "amber", rank: 3, help: "An interaction is recorded that may need monitoring or a change in timing." },
  low: { label: "Low", tone: "sky", rank: 2, help: "A minor interaction is recorded." },
  ungraded: { label: "Interaction recorded, severity not graded", tone: "amber", rank: 2, help: "An interaction between these ingredients is recorded, but its severity is not graded. Ask your pharmacist." },
  documented: { label: "Mentioned in monograph", tone: "violet", rank: 1, help: "The medicine's monograph mentions the other medicine or its class. Severity is not graded." },
  unknown: { label: "No data", tone: "neutral", rank: 0, help: "No interaction record was found. This does not mean the combination is safe." },
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  const s = SEVERITY[severity] ?? SEVERITY.unknown;
  return <Badge tone={s.tone}>{s.label}</Badge>;
}

type AlertTone = "info" | "success" | "warning" | "danger" | "neutral";
const alertStyle: Record<AlertTone, { box: string; icon: React.ComponentType<{ className?: string }> }> = {
  info: { box: "bg-brand-50 border-brand-200 text-brand-900", icon: Info },
  success: { box: "bg-teal-50 border-teal-200 text-teal-900", icon: CheckCircle2 },
  warning: { box: "bg-amber-50 border-amber-200 text-amber-900", icon: AlertTriangle },
  danger: { box: "bg-rose-50 border-rose-200 text-rose-900", icon: OctagonAlert },
  neutral: { box: "bg-slate-50 border-slate-200 text-slate-700", icon: ShieldAlert },
};

export function Alert({ tone = "info", title, children, className, action }: {
  tone?: AlertTone; title?: React.ReactNode; children?: React.ReactNode; className?: string; action?: React.ReactNode;
}) {
  const { box, icon: Icon } = alertStyle[tone];
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={cn("flex flex-wrap items-start gap-3 rounded-2xl border p-4 text-sm", box, className)}>
      <Icon className="mt-0.5 size-4.5 shrink-0" />
      <div className="min-w-0 flex-1 basis-48">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cn(title && "mt-0.5", "leading-relaxed opacity-90")}>{children}</div>}
      </div>
      {action}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-xl bg-slate-200/70", className)} aria-hidden />;
}

export function SkeletonRows({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-14" />)}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, children, action, className }: {
  icon: React.ComponentType<{ className?: string }>; title: string; children?: React.ReactNode; action?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center px-6 py-12 text-center", className)}>
      <div className="relative mb-4">
        <div className="absolute inset-0 -m-3 rounded-full bg-brand-50" />
        <div className="relative grid size-14 place-items-center rounded-2xl bg-white text-brand-600 shadow-soft ring-1 ring-brand-100">
          <Icon className="size-6" />
        </div>
      </div>
      <h3 className="text-base font-semibold text-ink">{title}</h3>
      {children && <p className="mt-1 max-w-sm text-sm text-slate-500">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <Alert tone="danger" title="Couldn't load this"
      action={onRetry && <button onClick={onRetry} className="shrink-0 text-sm font-semibold underline underline-offset-2">Retry</button>}>
      {msg}
    </Alert>
  );
}

export function SourceTag({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-500", className)}>
      Source: {children}
    </span>
  );
}

export function Disclaimer({ children, className }: { children?: React.ReactNode; className?: string }) {
  return (
    <p className={cn("flex gap-2 text-xs leading-relaxed text-slate-500", className)}>
      <ShieldAlert className="mt-0.5 size-3.5 shrink-0" />
      <span>
        {children ??
          "MediSafe is for information only and does not replace your doctor or pharmacist. Do not start, stop or change a medicine without asking them."}
      </span>
    </p>
  );
}

/** Marks fictional demo catalogue data. Shown on every demo product, wherever it appears. */
export function DemoBadge({ className }: { className?: string }) {
  return (
    <span title="Fictional demo data, not a real medicine or price"
      className={cn("inline-flex items-center rounded-md bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-amber-800 ring-1 ring-inset ring-amber-300", className)}>
      Demo
    </span>
  );
}

export function DemoBanner({ className }: { className?: string }) {
  return (
    <Alert tone="warning" className={className} title="Demo catalogue: fictional brands and prices">
      MediSafe&apos;s new medicine dataset hasn&apos;t been loaded yet. Items marked <DemoBadge /> are made-up examples for trying out the
      features. Don&apos;t use them for real decisions. Medicine information comes from the live U.S. FDA label.
    </Alert>
  );
}
