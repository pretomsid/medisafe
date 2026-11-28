"use client";

import { Languages } from "lucide-react";
import { useLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** English / বাংলা switch for the top bars. The choice is saved in this browser. */
export function LanguageToggle({ className }: { className?: string }) {
  const [lang, setLang] = useLang();
  const next = lang === "bn" ? "en" : "bn";
  return (
    <button type="button" translate="no" onClick={() => setLang(next)}
      aria-label={lang === "bn" ? "Switch to English" : "বাংলায় দেখুন (Switch to Bangla)"}
      className={cn("inline-flex h-9 items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-700 hover:border-brand-300 hover:bg-brand-50", className)}>
      <Languages className="size-4 text-brand-600" aria-hidden />
      <span lang={next}>{lang === "bn" ? "English" : "বাংলা"}</span>
    </button>
  );
}
