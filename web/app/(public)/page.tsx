import {
  ArrowRight, ArrowUpRight, Ban, Check, ChevronDown, Database, Eye, FileCheck2, Fingerprint, HeartPulse,
  KeyRound, Lock, ScanText, Search, ShieldCheck, Sparkles, Trash2, UserCheck,
} from "lucide-react";
import { ButtonLink } from "@/components/ui/button";
import { HeroVisual } from "@/components/marketing/hero-visual";
import { Container, Eyebrow, SectionHeading } from "@/components/marketing/section";
import { DATA_SOURCES, DATA_STATS, FAQ, FEATURES, STEPS } from "@/lib/content";

export default function Landing() {
  return (
    <>
      {/* ---------- Hero ---------- */}
      <section className="px-3 pt-2 sm:px-5">
        <div className="relative mx-auto max-w-[1400px] overflow-hidden rounded-[2rem] bg-gradient-to-b from-brand-50 via-brand-50/60 to-white">
          <div className="pointer-events-none absolute -left-24 -top-24 size-72 rounded-full bg-brand-100/70" />
          <div className="pointer-events-none absolute -bottom-32 -right-20 size-80 rounded-full bg-brand-100/50" />
          <Container className="relative grid items-center gap-12 py-14 lg:grid-cols-[1.05fr_1fr] lg:py-20">
            <div>
              <Eyebrow icon={HeartPulse}>Understand your medicines. Use them safely.</Eyebrow>
              <h1 className="mt-5 text-[2.6rem] font-extrabold leading-[1.05] text-ink sm:text-6xl">
                Your prescription,<br />
                <span className="text-brand-600">simplified.</span>
              </h1>
              <p className="mt-6 max-w-xl text-lg leading-relaxed text-slate-600">
                Understand your medicines, explore their ingredients, compare prices, and stay informed about potential
                medicine interactions, all in one place.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <ButtonLink href="/register/" size="lg">
                  Analyze your prescription <ArrowRight className="size-4" />
                </ButtonLink>
                <ButtonLink href="/features/" size="lg" variant="outline">Explore features</ButtonLink>
              </div>
              <dl className="mt-12 grid max-w-xl grid-cols-3 divide-x divide-brand-200/70">
                {DATA_STATS.map((s) => (
                  <div key={s.label} className="px-4 first:pl-0">
                    <dt className="sr-only">{s.label}</dt>
                    <dd className="font-display text-2xl font-bold text-brand-700 sm:text-3xl">{s.value}</dd>
                    <dd className="mt-1 text-xs leading-snug text-slate-500 sm:text-sm">{s.label}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <HeroVisual />
          </Container>
        </div>
      </section>

      {/* ---------- Data strip ---------- */}
      <section className="border-b border-slate-100 py-8">
        <Container className="flex flex-col items-center gap-5 lg:flex-row lg:justify-between">
          <p className="text-sm font-medium text-slate-500">Connected to published medical data services</p>
          <ul className="flex flex-wrap items-center justify-center gap-x-9 gap-y-3">
            {DATA_SOURCES.map((s) => (
              <li key={s.name} className="flex items-center gap-2 font-display text-[15px] font-bold text-slate-400" title={s.what}>
                <Database className="size-4" /> {s.name}
              </li>
            ))}
          </ul>
        </Container>
      </section>

      {/* ---------- Features ---------- */}
      <section className="py-24" id="features">
        <Container>
          <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
            <SectionHeading eyebrow="What you can do" icon={Sparkles}
              title="Everything about your medicines, in one calm place" />
            <ButtonLink href="/features/" variant="secondary">All features <ArrowUpRight className="size-4" /></ButtonLink>
          </div>
          <div className="mt-12 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f, i) => {
              const big = i === 0;
              const wide = i === FEATURES.length - 1;   // fills the last row next to the tall first card
              return (
                <article key={f.title}
                  className={(wide ? "lg:col-span-2 " : "") + (big
                    ? "relative overflow-hidden rounded-3xl bg-brand-600 p-7 text-white md:row-span-2"
                    : "group rounded-3xl border border-slate-200/80 bg-white p-7 transition-shadow hover:shadow-lift")}>
                  <div className={big ? "grid size-12 place-items-center rounded-2xl bg-white/15" : "grid size-12 place-items-center rounded-2xl bg-brand-50 text-brand-600"}>
                    <f.icon className="size-5.5" />
                  </div>
                  <h3 className={big ? "mt-6 text-2xl font-bold" : "mt-5 text-lg font-semibold text-ink"}>{f.title}</h3>
                  <p className={big ? "mt-3 leading-relaxed text-brand-100" : "mt-2 text-[15px] leading-relaxed text-slate-500"}>{f.text}</p>
                  <ul className="mt-5 space-y-2">
                    {f.points.map((p) => (
                      <li key={p} className={`flex items-center gap-2 text-sm ${big ? "text-white" : "text-slate-600"}`}>
                        <Check className={`size-4 ${big ? "text-teal-300" : "text-teal-600"}`} strokeWidth={2.5} /> {p}
                      </li>
                    ))}
                  </ul>
                  {big && (
                    <div className="mt-8 rounded-2xl bg-white/10 p-4 ring-1 ring-white/15">
                      <p className="text-xs font-semibold uppercase tracking-wider text-brand-200">Detected line</p>
                      <p className="mt-2 font-mono text-sm">Tab. Napa 500mg  1+0+1  x 5 days  (p.c.)</p>
                      <div className="mt-3 flex flex-wrap gap-1.5 text-xs">
                        {["Paracetamol", "500 mg", "Morning + night", "5 days", "After meal"].map((t) => (
                          <span key={t} className="rounded-full bg-white/15 px-2.5 py-1">{t}</span>
                        ))}
                      </div>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </Container>
      </section>

      {/* ---------- How it works ---------- */}
      <section className="bg-canvas py-24" id="how">
        <Container>
          <SectionHeading center eyebrow="How it works" icon={ScanText}
            title="From paper to a clear plan in four steps"
            text="You stay in control at every step: nothing is saved until you have checked it." />
          <ol className="relative mt-14 grid gap-6 md:grid-cols-4">
            <div className="absolute left-0 right-0 top-7 hidden h-px bg-gradient-to-r from-transparent via-brand-200 to-transparent md:block" />
            {STEPS.map((s, i) => (
              <li key={s.title} className="relative text-center">
                <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-white font-display text-lg font-bold text-brand-600 shadow-soft ring-1 ring-brand-100">
                  {String(i + 1).padStart(2, "0")}
                </div>
                <h3 className="mt-5 text-base font-semibold text-ink">{s.title}</h3>
                <p className="mx-auto mt-2 max-w-60 text-sm leading-relaxed text-slate-500">{s.text}</p>
              </li>
            ))}
          </ol>
        </Container>
      </section>

      {/* ---------- Why MediSafe ---------- */}
      <section className="py-24">
        <Container className="grid gap-14 lg:grid-cols-2 lg:items-center">
          <div>
            <SectionHeading eyebrow="Why MediSafe" icon={ShieldCheck}
              title="Clear answers, honest about what we don't know" />
            <div className="mt-10 space-y-7">
              {[
                { icon: UserCheck, t: "You confirm, then we save", d: "Detected medicines are suggestions. Uncertain lines are flagged and shown with the original text." },
                { icon: Search, t: "Every fact has a source", d: "Medicine details, prices and interactions show where they come from and when that data was last updated." },
                { icon: FileCheck2, t: "Made for Bangladesh", d: "Bangla safety labels, Taka prices and the 1+0+1 schedule notation used on local prescriptions." },
              ].map((b) => (
                <div key={b.t} className="flex gap-4">
                  <div className="grid size-12 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-600"><b.icon className="size-5" /></div>
                  <div>
                    <h3 className="font-semibold text-ink">{b.t}</h3>
                    <p className="mt-1 text-[15px] leading-relaxed text-slate-500">{b.d}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
          <div className="relative">
            <div className="rounded-[2rem] bg-brand-950 p-8 text-white sm:p-10">
              <p className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-brand-200">
                <Ban className="size-3.5" /> Our safety rules
              </p>
              <h3 className="mt-5 text-2xl font-bold">What MediSafe will never do</h3>
              <ul className="mt-6 space-y-4">
                {[
                  "Invent a dose, frequency or duration that isn't on your prescription",
                  "Call a combination “safe” because no interaction was found",
                  "Swap an unclear medicine name for a different medicine",
                  "Tell you to stop, start or switch a medicine",
                  "Show a listed price as a live pharmacy price",
                ].map((r) => (
                  <li key={r} className="flex gap-3 text-[15px] text-brand-100">
                    <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-teal-300" /> {r}
                  </li>
                ))}
              </ul>
            </div>
            <div className="absolute -bottom-5 -right-2 hidden rounded-2xl bg-white px-4 py-3 shadow-lift ring-1 ring-slate-200 sm:block">
              <p className="text-xs text-slate-400">If no interaction is found</p>
              <p className="text-sm font-semibold text-ink">&ldquo;No data&rdquo;, never &ldquo;safe&rdquo;</p>
            </div>
          </div>
        </Container>
      </section>

      {/* ---------- How analysis works ---------- */}
      <section className="bg-canvas py-24">
        <Container>
          <SectionHeading eyebrow="Under the hood" icon={Database} title="How the medicine analysis works"
            text="A layered check that always prefers verified data, and tells you which layer an answer came from." />
          <div className="mt-12 grid gap-4 lg:grid-cols-5">
            {[
              ["Read", "Text is read from your photo, in your browser or by an AI reader if one is configured."],
              ["Match", "Each name is matched to the medicine catalogue; anything unclear is flagged for you to check."],
              ["Confirm", "You review and correct the list. Unmatched names are kept as you typed them."],
              ["Check", "Pairs are checked against DDInter, monographs and duplicate-ingredient rules."],
              ["Explain", "Results are grouped by severity with the source and a suggested question for your doctor."],
            ].map(([t, d], i) => (
              <div key={t} className="rounded-3xl bg-white p-6 ring-1 ring-slate-200/70">
                <span className="font-mono text-xs font-semibold text-brand-500">0{i + 1}</span>
                <h3 className="mt-2 text-lg font-semibold text-ink">{t}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-500">{d}</p>
              </div>
            ))}
          </div>
        </Container>
      </section>

      {/* ---------- Privacy ---------- */}
      <section className="py-24" id="privacy">
        <Container>
          <SectionHeading center eyebrow="Privacy & security" icon={Lock} title="Your health data stays yours" />
          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { icon: KeyRound, t: "Hashed passwords", d: "Passwords are stored with scrypt and never readable, even by admins." },
              { icon: Eye, t: "Private files", d: "Prescriptions are served only to your signed-in account. No public links." },
              { icon: Fingerprint, t: "Verified uploads", d: "Files are checked by their content, not just their name, and capped at 10 MB." },
              { icon: Trash2, t: "Delete anytime", d: "Remove a single prescription, or your whole account and data, from Settings." },
            ].map((p) => (
              <div key={p.t} className="rounded-3xl border border-slate-200/80 p-6">
                <p.icon className="size-5 text-brand-600" />
                <h3 className="mt-4 font-semibold text-ink">{p.t}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-500">{p.d}</p>
              </div>
            ))}
          </div>
        </Container>
      </section>

      {/* ---------- FAQ ---------- */}
      <section className="bg-canvas py-24" id="faq">
        <Container className="grid gap-12 lg:grid-cols-[1fr_1.5fr]">
          <SectionHeading eyebrow="FAQ" title="Questions people ask"
            text="Something else on your mind? Your pharmacist is the best person to ask about your own medicines." />
          <div className="divide-y divide-slate-200 rounded-3xl bg-white px-6 ring-1 ring-slate-200/70">
            {FAQ.map((f) => (
              <details key={f.q} className="group py-5">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold text-ink [&::-webkit-details-marker]:hidden">
                  {f.q}
                  <ChevronDown className="size-5 shrink-0 text-slate-400 transition-transform group-open:rotate-180" />
                </summary>
                <p className="mt-3 text-[15px] leading-relaxed text-slate-500">{f.a}</p>
              </details>
            ))}
          </div>
        </Container>
      </section>

      {/* ---------- CTA ---------- */}
      <section className="px-3 py-20 sm:px-5">
        <div className="mx-auto max-w-5xl rounded-[2rem] bg-brand-600 px-8 py-14 text-center text-white sm:px-14">
          <h2 className="text-3xl font-bold sm:text-4xl">Make sense of your next prescription</h2>
          <p className="mx-auto mt-4 max-w-xl text-brand-100">Free to use. Upload a photo or type your medicines in. You review everything before it is saved.</p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <ButtonLink href="/register/" size="lg" variant="dark" className="bg-white text-brand-700 hover:bg-brand-50">
              Create free account <ArrowRight className="size-4" />
            </ButtonLink>
            <ButtonLink href="/login/" size="lg" className="bg-brand-700 shadow-none hover:bg-brand-800">I already have an account</ButtonLink>
          </div>
        </div>
      </section>
    </>
  );
}
