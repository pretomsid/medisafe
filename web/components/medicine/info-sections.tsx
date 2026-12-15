"use client";

import { BookOpenText, ExternalLink, FlaskConical, Info, ShieldAlert, ThermometerSnowflake, TriangleAlert } from "lucide-react";
import { Skeleton } from "@/components/ui/feedback";
import { SourceDetails } from "@/components/ui/source-details";
import { LongText, Missing } from "./long-text";
import type { GenericMonograph, OpenFdaLabel } from "@/lib/types";

export type InfoTab = "overview" | "uses" | "side" | "precautions" | "interactions";

type Part = { label: string; icon: React.ComponentType<{ className?: string }>; mono: (keyof GenericMonograph)[]; fda: string[] };

/** Which monograph fields / FDA label sections feed each tab. The FDA "dosage" section is deliberately not shown:
 *  patients must follow their own prescription, not a label's general dosing. */
const PARTS: Record<InfoTab, Part[]> = {
  overview: [{ label: "How it works", icon: FlaskConical, mono: ["pharmacology"], fda: ["how_it_works"] }],
  uses: [{ label: "Common uses (indications)", icon: BookOpenText, mono: ["indication_text"], fda: ["indications"] }],
  side: [{ label: "Side effects", icon: Info, mono: ["side_effects"], fda: ["side_effects"] }],
  precautions: [
    { label: "Boxed warning", icon: TriangleAlert, mono: [], fda: ["boxed_warning"] },
    { label: "Do not use if (contraindications)", icon: ShieldAlert, mono: ["contraindications"], fda: ["contraindications"] },
    { label: "Warnings & precautions", icon: Info, mono: ["precautions"], fda: ["warnings", "warnings_otc"] },
    { label: "Pregnancy & breastfeeding", icon: Info, mono: ["pregnancy"], fda: ["pregnancy"] },
    { label: "Storage", icon: ThermometerSnowflake, mono: ["storage"], fda: ["storage"] },
  ],
  interactions: [{ label: "Interactions listed", icon: ShieldAlert, mono: ["interactions"], fda: ["interactions"] }],
};

function entriesFor(part: Part, monographs: GenericMonograph[], label?: OpenFdaLabel | null) {
  const fromMono = monographs.flatMap((g) => part.mono.filter((f) => g[f]).map((f) => ({ who: g.name, text: String(g[f]), source: g.source })));
  const fromFda = label?.found ? label.sections.filter((s) => part.fda.includes(s.key)).map((s) => ({ who: "", text: s.text, source: label.source })) : [];
  return { fromMono, entries: fromMono.length ? fromMono : fromFda };
}

function PartView({ part, monographs, label }: { part: Part; monographs: GenericMonograph[]; label?: OpenFdaLabel | null }) {
  const { fromMono, entries } = entriesFor(part, monographs, label);
  if (!entries.length && part.label === "Boxed warning") return null;          // most medicines have none
  return (
    <section className="space-y-3">
      <h3 className="flex items-center gap-2 font-semibold text-ink"><part.icon className="size-4.5 text-brand-600" />{part.label}</h3>
      {entries.length ? entries.map((e, i) => (
        <div key={i}>
          {fromMono.length > 1 && <p className="mb-1.5 text-sm font-semibold text-brand-700">{e.who}</p>}
          <LongText text={e.text} />
        </div>
      )) : label === undefined ? <Skeleton className="h-16" /> : <Missing what={part.label} />}
    </section>
  );
}

export function InfoSections({ tab, monographs, label }: { tab: InfoTab; monographs: GenericMonograph[]; label?: OpenFdaLabel | null }) {
  const shown = [...new Set(PARTS[tab].flatMap((p) => entriesFor(p, monographs, label).entries.map((e) => e.source)).filter(Boolean))];
  return (
    <div className="space-y-8">
      {PARTS[tab].map((p) => <PartView key={p.label} part={p} monographs={monographs} label={label} />)}
      {(shown.length > 0 || (label?.found && !monographs.length)) && (
        <SourceDetails>
          {shown.length > 0 && <p>The text above is published by: {shown.join("; ")}.</p>}
          {label?.found && !monographs.length && (
            <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
              This text is from the U.S. FDA label for the same ingredient{label.brand_names?.length ? ` (e.g. ${label.brand_names.slice(0, 2).join(", ")})` : ""}.
              Products in Bangladesh can differ, and it isn&apos;t about your prescription.
              {label.dailymed_link && (
                <a href={label.dailymed_link} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-brand-600 hover:underline">
                  Full label on DailyMed <ExternalLink className="size-3" />
                </a>
              )}
            </p>
          )}
        </SourceDetails>
      )}
    </div>
  );
}
