"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Menu, X } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { ButtonLink } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { LanguageToggle } from "@/components/i18n/language-toggle";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/features/", label: "Features" },
  { href: "/how-it-works/", label: "How it works" },
  { href: "/about/", label: "About" },
];

export function PublicNav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, "")));
  return (
    <header className="sticky top-0 z-40 border-b border-transparent bg-white/80 backdrop-blur-md supports-[backdrop-filter]:bg-white/70">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 lg:px-8">
        <Logo />
        <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
          {LINKS.map((l) => (
            <Link key={l.href} href={l.href}
              className={cn("rounded-full px-4 py-2 text-sm font-medium transition-colors",
                active(l.href) ? "text-ink" : "text-slate-500 hover:text-ink")}>
              {l.label}
              {active(l.href) && <span className="mx-auto mt-0.5 block h-0.5 w-4 rounded-full bg-brand-600" />}
            </Link>
          ))}
        </nav>
        <LanguageToggle className="ml-auto md:ml-0" />
        <div className="hidden items-center gap-2 md:flex">
          <ButtonLink href="/login/" variant="ghost">Log in</ButtonLink>
          <ButtonLink href="/register/">Get started</ButtonLink>
        </div>
        <button className="rounded-full p-2 text-slate-600 hover:bg-slate-100 md:hidden" onClick={() => setOpen((o) => !o)}
          aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open}>
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </div>
      {open && (
        <div className="border-t border-slate-100 bg-white px-5 pb-5 pt-2 md:hidden">
          <nav className="flex flex-col" aria-label="Mobile">
            {LINKS.map((l) => (
              <Link key={l.href} href={l.href} onClick={() => setOpen(false)}
                className={cn("rounded-xl px-3 py-3 text-[15px] font-medium", active(l.href) ? "bg-brand-50 text-brand-700" : "text-slate-600")}>
                {l.label}
              </Link>
            ))}
          </nav>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <ButtonLink href="/login/" variant="outline">Log in</ButtonLink>
            <ButtonLink href="/register/">Get started</ButtonLink>
          </div>
        </div>
      )}
    </header>
  );
}
