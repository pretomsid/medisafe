import Link from "next/link";
import { cn } from "@/lib/utils";

/** Original mark: a capsule split diagonally inside a rounded shield tile. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8", className)} aria-hidden>
      <rect width="32" height="32" rx="10" className="fill-brand-600" />
      <g transform="rotate(-45 16 16)">
        <rect x="9" y="12" width="14" height="8" rx="4" fill="white" />
        <path d="M16 12h3a4 4 0 0 1 0 8h-3z" className="fill-teal-300" />
      </g>
    </svg>
  );
}

export function Logo({ href = "/", className, light }: { href?: string; className?: string; light?: boolean }) {
  return (
    <Link href={href} className={cn("inline-flex items-center gap-2.5", className)} aria-label="MediSafe home">
      <LogoMark />
      <span className={cn("font-display text-[19px] font-bold tracking-tight", light ? "text-white" : "text-ink")}>
        Medi<span className={light ? "text-brand-200" : "text-brand-600"}>Safe</span>
      </span>
    </Link>
  );
}
