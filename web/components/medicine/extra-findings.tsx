"use client";

import { Gauge, Layers, Utensils } from "lucide-react";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Badge } from "@/components/ui/feedback";
import { SourceDetails } from "@/components/ui/source-details";
import type { ComboFinding, DoseCheck, FoodRecord, InteractionReport } from "@/lib/types";

const FOOD_TONE = { high: "rose", moderate: "amber", low: "sky" } as const;
const mg = (n: number) => `${n.toLocaleString("en-US", { maximumFractionDigits: 2 })} mg`;

function DoseLine({ c }: { c: DoseCheck }) {
  return (
    <Alert tone={c.over ? "danger" : "neutral"}
      title={`${c.ingredient}: ${mg(c.total_mg)} a day ${c.over ? "is above" : "is within"} the published maximum of ${mg(c.limit_mg)}`}>
      <p>{c.parts.map((p) => `${p.name} (${p.origin}): ${mg(p.mg_per_day)}`).join(" · ")}</p>
      {c.over && <p className="mt-1 font-medium">Don&apos;t change your doses on your own. Show this to your doctor or pharmacist soon.</p>}
      <SourceDetails className="mt-2">
        <p>Source: {c.source}{c.note ? `. ${c.note}` : ""}. Worked out from the strength and the explicit schedule only.</p>
      </SourceDetails>
    </Alert>
  );
}

/** Report text (printable): totals with a sourced limit, plus ingredients that have no limit data. */
export function DoseSummary({ report }: { report: InteractionReport }) {
  const checks = report.dose_checks ?? [];
  const none = report.dose_no_limit ?? [];
  return (
    <div className="space-y-1">
      {checks.length ? (
        <ul className="space-y-1">
          {checks.map((c) => (
            <li key={c.ingredient} className="break-inside-avoid">
              <span className="font-semibold text-ink">{c.ingredient}: {mg(c.total_mg)} a day</span>{" "}
              {c.over ? <span className="font-semibold text-rose-700">above</span> : "within"} the published maximum of {mg(c.limit_mg)}{" "}
              ({c.parts.map((p) => `${p.name} ${mg(p.mg_per_day)}`).join(", ")}). <span className="text-slate-500">Source: {c.source}.</span>
            </li>
          ))}
        </ul>
      ) : <p>No total could be compared with a published maximum daily dose.</p>}
      {none.length > 0 && <p className="text-xs">No maximum-dose data for: {none.join(", ")}. This does not mean any amount is safe.</p>}
      <p className="text-xs text-slate-500">Totals use only explicit schedules (e.g. 1+0+1) and per-tablet strengths; others are left out.</p>
    </div>
  );
}

function FoodLine({ f }: { f: FoodRecord }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-semibold text-ink">{f.medicine} + {f.food}</p>
        <Badge tone={FOOD_TONE[f.severity]}>{f.severity}</Badge>
      </div>
      <p className="mt-1 text-sm text-slate-700">{f.advice}</p>
      <SourceDetails className="mt-2">
        <p>Source: {f.source}</p>
      </SourceDetails>
    </div>
  );
}

function ComboLine({ c }: { c: ComboFinding }) {
  return (
    <Alert tone={c.severity === "high" ? "danger" : "warning"} title={c.title}>
      <p className="font-semibold">Together: {c.medicines.join(" + ")}</p>
      <ul className="mt-1 space-y-0.5 text-sm">
        {c.members.map((m) => <li key={m.group}>{m.group}: {m.medicines.join(", ")}</li>)}
      </ul>
      <p className="mt-2">{c.risk}</p>
      <p className="mt-1 font-medium">{c.next_step}</p>
      <SourceDetails className="mt-2">
        <p>Source: <a href={c.url} target="_blank" rel="noreferrer" className="underline">{c.source}</a></p>
        {c.members.filter((m) => m.evidence?.length).map((m) => (
          <p key={m.group}>
            {m.group}:{" "}
            {m.evidence!.map((e, i) => (
              <span key={`${e.medicine}-${e.ingredient}`}>
                {i > 0 && ", "}{e.medicine}{" "}
                (<a href={e.url} target="_blank" rel="noreferrer" className="underline">label: {e.ingredient}</a>)
              </span>
            ))}
          </p>
        ))}
      </SourceDetails>
    </Alert>
  );
}

/** Interaction-checker cards: medicines that add up together, total daily dose and food/drink records.
 *  Hidden when there is nothing to say. */
export function ExtraFindings({ report }: { report: InteractionReport }) {
  const checks = report.dose_checks ?? [];
  const none = report.dose_no_limit ?? [];
  const food = report.food ?? [];
  const combos = report.combinations ?? [];
  return (
    <>
      {combos.length > 0 && (
        <Card>
          <CardHeader icon={<Layers className="size-4.5" />} title="Medicines that add up together"
            description="Risks that build up when several of these medicines are taken at the same time, not only in pairs" />
          <CardBody className="space-y-2">
            {combos.map((c) => <ComboLine key={c.id} c={c} />)}
            <p className="text-xs text-slate-500">Only a few known groups are checked this way (kidneys, breathing, serotonin, bleeding, potassium, heart rhythm/QT). No card here does not mean the combination is safe.</p>
          </CardBody>
        </Card>
      )}
      {(checks.length > 0 || none.length > 0) && (
        <Card>
          <CardHeader icon={<Gauge className="size-4.5" />} title="Total daily dose"
            description="Each ingredient added up across the medicines checked, compared with a published maximum" />
          <CardBody className="space-y-2">
            {checks.map((c) => <DoseLine key={c.ingredient} c={c} />)}
            {none.length > 0 && (
              <p className="text-sm text-slate-600">
                No maximum-dose data for {none.join(", ")}, so the total wasn&apos;t compared. This does not mean any amount is safe.
              </p>
            )}
            <p className="text-xs text-slate-500">Only explicit schedules (like 1+0+1) and per-tablet strengths are added up. Syrups and unclear schedules are left out.</p>
          </CardBody>
        </Card>
      )}
      {food.length > 0 && (
        <Card>
          <CardHeader icon={<Utensils className="size-4.5" />} title="Food and drink"
            description="Recorded food, drink and alcohol interactions for these medicines" />
          <CardBody className="grid gap-2 sm:grid-cols-2">
            {food.map((f) => <FoodLine key={`${f.medicine}-${f.id}`} f={f} />)}
          </CardBody>
        </Card>
      )}
    </>
  );
}

export function FoodSection({ food, labelFood }: { food: FoodRecord[]; labelFood: string[] }) {
  if (!food.length && !labelFood.length) return null;
  return (
    <Card>
      <CardHeader icon={<Utensils className="size-4.5" />} title="Food and drink" description="Recorded interactions and what the label says" />
      <CardBody className="space-y-3">
        {food.length > 0 && <div className="grid gap-2 sm:grid-cols-2">{food.map((f) => <FoodLine key={f.id} f={{ ...f, medicine: f.ingredient.replace(/\b\w/g, (m) => m.toUpperCase()) }} />)}</div>}
        {labelFood.length > 0 && (
          <div>
            <p className="text-sm font-semibold text-ink">From the U.S. FDA label (quoted)</p>
            <ul translate="no" className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">{labelFood.map((s) => <li key={s}>{s}</li>)}</ul>
          </div>
        )}
      </CardBody>
    </Card>
  );
}
