import type { Metadata } from "next";
import { ArrowRight, Camera, ListChecks, BookOpenText, ShieldAlert, ScanText } from "lucide-react";
import { ButtonLink } from "@/components/ui/button";
import { PageHero } from "@/components/marketing/page-hero";
import { Container } from "@/components/marketing/section";
import { STEPS } from "@/lib/content";

export const metadata: Metadata = { title: "How it works" };

const DETAILS = [
  { icon: Camera, tips: ["Lay the paper flat in good light", "Fill the frame; avoid shadows and glare", "PDF works too, or type the medicines in"] },
  { icon: ListChecks, tips: ["Compare each row with the original", "Amber rows are uncertain: check them carefully", "Untick anything that isn't a medicine"] },
  { icon: BookOpenText, tips: ["Generic name, class and uses", "Side effects, precautions and storage", "Each section shows where it came from"] },
  { icon: ShieldAlert, tips: ["Compare equivalent brands by unit price", "Combine several prescriptions in one check", "Bring questions to your pharmacist"] },
];

export default function HowItWorks() {
  return (
    <>
      <PageHero eyebrow="How it works" icon={ScanText} title="Four steps, and you're in control of each one"
        text="MediSafe reads, matches and checks. You confirm. Nothing about your treatment is changed or suggested." />
      <Container className="py-20">
        <ol className="space-y-5">
          {STEPS.map((s, i) => {
            const D = DETAILS[i]!;
            return (
              <li key={s.title} className="grid gap-6 rounded-[2rem] bg-canvas p-8 md:grid-cols-[auto_1fr_1fr] md:items-center lg:p-10">
                <div className="relative">
                  <div className="grid size-16 place-items-center rounded-3xl bg-white text-brand-600 shadow-soft"><D.icon className="size-7" /></div>
                  <span className="absolute -right-2 -top-2 grid size-7 place-items-center rounded-full bg-brand-600 text-xs font-bold text-white">{i + 1}</span>
                </div>
                <div>
                  <h2 className="text-2xl font-bold text-ink">{s.title}</h2>
                  <p className="mt-2 leading-relaxed text-slate-500">{s.text}</p>
                </div>
                <ul className="space-y-2.5">
                  {D.tips.map((t) => (
                    <li key={t} className="flex gap-2.5 text-[15px] text-slate-700"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-brand-400" />{t}</li>
                  ))}
                </ul>
              </li>
            );
          })}
        </ol>
        <div className="mt-12 text-center">
          <ButtonLink href="/register/" size="lg">Get started <ArrowRight className="size-4" /></ButtonLink>
        </div>
      </Container>
    </>
  );
}
