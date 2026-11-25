import type { Metadata } from "next";
import { ArrowRight, Check, Sparkles } from "lucide-react";
import { ButtonLink } from "@/components/ui/button";
import { PageHero } from "@/components/marketing/page-hero";
import { Container } from "@/components/marketing/section";
import { FEATURES } from "@/lib/content";

export const metadata: Metadata = { title: "Features" };

export default function FeaturesPage() {
  return (
    <>
      <PageHero eyebrow="Features" icon={Sparkles} title="Tools that make a prescription easy to follow"
        text="Each feature is built to explain, not to prescribe. Where data is missing, MediSafe tells you instead of filling the gap." />
      <Container className="space-y-6 py-20">
        {FEATURES.map((f, i) => (
          <article key={f.title} className="grid gap-8 rounded-[2rem] border border-slate-200/80 p-8 md:grid-cols-[auto_1fr_1fr] md:items-center lg:p-10">
            <div className="grid size-16 place-items-center rounded-3xl bg-brand-50 text-brand-600">
              <f.icon className="size-7" />
            </div>
            <div>
              <p className="font-mono text-xs font-semibold text-brand-500">0{i + 1}</p>
              <h2 className="mt-1 text-2xl font-bold text-ink">{f.title}</h2>
              <p className="mt-3 leading-relaxed text-slate-500">{f.text}</p>
            </div>
            <ul className="space-y-3 rounded-2xl bg-canvas p-5">
              {f.points.map((p) => (
                <li key={p} className="flex items-start gap-2.5 text-[15px] text-slate-700">
                  <Check className="mt-0.5 size-4.5 shrink-0 text-teal-600" strokeWidth={2.5} /> {p}
                </li>
              ))}
            </ul>
          </article>
        ))}
        <div className="pt-6 text-center">
          <ButtonLink href="/register/" size="lg">Try it with your prescription <ArrowRight className="size-4" /></ButtonLink>
        </div>
      </Container>
    </>
  );
}
