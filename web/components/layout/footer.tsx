import Link from "next/link";
import { Logo } from "@/components/brand/logo";

export function Footer() {
  const cols = [
    { title: "Product", links: [["Features", "/features/"], ["How it works", "/how-it-works/"], ["Create account", "/register/"], ["Log in", "/login/"]] },
    { title: "Company", links: [["About MediSafe", "/about/"], ["Data sources", "/about/#data"], ["Privacy", "/about/#privacy"]] },
  ];
  return (
    <footer className="border-t border-slate-200 bg-canvas">
      <div className="mx-auto grid max-w-7xl gap-10 px-5 py-14 lg:grid-cols-[1.4fr_1fr_1fr] lg:px-8">
        <div className="max-w-sm">
          <Logo />
          <p className="mt-4 text-sm leading-relaxed text-slate-500">
            Understand your medicines. Use them safely. MediSafe is an information tool and does not replace professional
            medical advice, diagnosis or treatment.
          </p>
        </div>
        {cols.map((c) => (
          <div key={c.title}>
            <h4 className="text-sm font-semibold text-ink">{c.title}</h4>
            <ul className="mt-4 space-y-2.5">
              {c.links.map(([label, href]) => (
                <li key={href}><Link href={href} className="text-sm text-slate-500 hover:text-brand-700">{label}</Link></li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-slate-200">
        <div className="mx-auto flex max-w-7xl flex-col gap-2 px-5 py-5 text-xs text-slate-400 sm:flex-row sm:justify-between lg:px-8">
          <span>© {new Date().getFullYear()} MediSafe. Built as an academic capstone project.</span>
          <span>In an emergency, contact a doctor or call 999.</span>
        </div>
      </div>
    </footer>
  );
}
