import Link from "next/link";
import { ArrowLeft, BellRing, Check, ShieldCheck } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { LanguageToggle } from "@/components/i18n/language-toggle";

function AuthArt() {
  return (
    <div className="relative mt-10 h-64" aria-hidden>
      {/* platform */}
      <div className="absolute bottom-0 left-1/2 h-24 w-72 -translate-x-1/2 rounded-[50%] bg-brand-400/50" />
      <div className="absolute bottom-5 left-1/2 h-24 w-72 -translate-x-1/2 rounded-[50%] bg-brand-100/70 ring-1 ring-white/50" />
      {/* capsule */}
      <div className="absolute bottom-20 left-1/2 flex h-16 w-40 -translate-x-1/2 rotate-[-28deg] overflow-hidden rounded-full shadow-lift">
        <div className="w-1/2 bg-white" />
        <div className="w-1/2 bg-brand-700" />
      </div>
      <div className="absolute bottom-44 left-6 flex items-center gap-2 rounded-2xl bg-white/95 px-3 py-2 text-xs shadow-lift">
        <BellRing className="size-4 text-brand-600" /> <span className="font-semibold text-ink">Next dose 8:00 PM</span>
      </div>
      <div className="absolute bottom-32 right-4 flex items-center gap-2 rounded-2xl bg-white/95 px-3 py-2 text-xs shadow-lift">
        <span className="grid size-5 place-items-center rounded-full bg-teal-100 text-teal-700"><Check className="size-3" strokeWidth={3} /></span>
        <span className="font-semibold text-ink">3 medicines confirmed</span>
      </div>
    </div>
  );
}

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col bg-[#b9bdd3]/40 px-4 py-6 sm:py-10">
      <div className="mx-auto mb-4 flex w-full max-w-5xl items-center justify-between">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-ink">
          <ArrowLeft className="size-4" /> Back to home
        </Link>
        <LanguageToggle />
      </div>
      <div className="mx-auto grid w-full max-w-5xl flex-1 overflow-hidden rounded-[2rem] bg-white shadow-lift lg:grid-cols-[0.9fr_1.1fr]">
        <aside className="relative hidden flex-col overflow-hidden bg-brand-200/80 p-10 lg:flex">
          <div className="grid size-14 place-items-center rounded-full bg-white/90 shadow-soft">
            <svg viewBox="0 0 32 32" className="size-7"><g transform="rotate(-45 16 16)"><rect x="8" y="12" width="16" height="8" rx="4" className="fill-brand-600" /><path d="M16 12h4a4 4 0 0 1 0 8h-4z" className="fill-teal-400" /></g></svg>
          </div>
          <p className="mt-6 max-w-xs font-display text-2xl font-semibold leading-snug text-brand-950">
            We at MediSafe help you understand every medicine you&apos;re prescribed.
          </p>
          <div className="flex-1"><AuthArt /></div>
          <p className="flex items-center gap-2 text-sm font-medium text-brand-900/80">
            <ShieldCheck className="size-4" /> Your records are private to your account.
          </p>
        </aside>
        <main className="flex flex-col px-6 py-10 sm:px-14">
          <div className="lg:hidden"><Logo /></div>
          <div className="mx-auto my-auto w-full max-w-md py-8">{children}</div>
        </main>
      </div>
    </div>
  );
}
