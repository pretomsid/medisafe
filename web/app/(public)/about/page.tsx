import type { Metadata } from "next";
import { Database, HeartPulse, Lock, Stethoscope } from "lucide-react";
import { PageHero } from "@/components/marketing/page-hero";
import { Container, SectionHeading } from "@/components/marketing/section";
import { DATA_SOURCES } from "@/lib/content";
import { AboutPurpose } from "@/components/marketing/site-text";

export const metadata: Metadata = { title: "About" };

export default function About() {
  return (
    <>
      <PageHero eyebrow="About MediSafe" icon={HeartPulse} title="Helping patients understand what they've been prescribed"
        text="Prescriptions are often hard to read and harder to understand. MediSafe turns them into a clear list you can check, learn from and follow." />

      <Container className="grid gap-12 py-20 lg:grid-cols-2">
        <div>
          <SectionHeading eyebrow="Our purpose" icon={Stethoscope} title="An informed patient, not a replacement doctor" />
          <AboutPurpose />
        </div>
        <div id="data" className="scroll-mt-24 rounded-[2rem] bg-canvas p-8 lg:p-10">
          <h2 className="flex items-center gap-2 text-xl font-bold text-ink"><Database className="size-5 text-brand-600" /> Data sources</h2>
          <ul className="mt-6 space-y-5">
            {DATA_SOURCES.map((s) => (
              <li key={s.name} className="rounded-2xl bg-white p-5 ring-1 ring-slate-200/70">
                <p className="font-semibold text-ink">{s.name}</p>
                <p className="mt-1 text-sm text-slate-500">{s.what}</p>
              </li>
            ))}
          </ul>
          <p className="mt-6 text-sm leading-relaxed text-slate-500">
            MediSafe&apos;s Bangladeshi medicine catalogue is being rebuilt from a new dataset; until then a small, clearly
            labelled demo catalogue is shown. Prices are never shown as live pharmacy prices. Interaction data covers
            recorded interactions only; a combination with no record is shown as &ldquo;no data&rdquo;, never as safe.
          </p>
        </div>
      </Container>

      <section id="privacy" className="scroll-mt-24 bg-canvas py-20">
        <Container className="max-w-4xl">
          <SectionHeading eyebrow="Privacy" icon={Lock} title="How we handle your data" />
          <ul className="mt-8 grid gap-4 sm:grid-cols-2">
            {[
              "Only you can see your profile, prescriptions and medicine list.",
              "MediSafe has no admin screen: your health records are not shown to anyone else on the website.",
              "Uploaded files are checked by content and stored privately, never at a public URL.",
              "Health details in your profile are optional. Leave out anything you don't want to share.",
              "Prescriptions are read on MediSafe's own server (OCRia-nano-1). Only if that fails and the handwriting reader is turned on, the image is sent to LlamaIndex (OCRia-1) to be read; they delete it after 48 hours.",
              "Delete any prescription, or your entire account and data, from Settings.",
            ].map((t) => (
              <li key={t} className="rounded-2xl bg-white p-5 text-[15px] leading-relaxed text-slate-600 ring-1 ring-slate-200/70">{t}</li>
            ))}
          </ul>
        </Container>
      </section>
    </>
  );
}
