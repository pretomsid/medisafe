import { cn } from "@/lib/utils";

export function Eyebrow({ icon: Icon, children, className }: { icon?: React.ComponentType<{ className?: string }>; children: React.ReactNode; className?: string }) {
  return (
    <p className={cn("inline-flex items-center gap-2 text-sm font-semibold text-brand-600", className)}>
      {Icon && <Icon className="size-4" />}
      {children}
    </p>
  );
}

export function SectionHeading({ eyebrow, icon, title, text, center, className }: {
  eyebrow?: string; icon?: React.ComponentType<{ className?: string }>; title: React.ReactNode; text?: React.ReactNode; center?: boolean; className?: string;
}) {
  return (
    <div className={cn("max-w-2xl", center && "mx-auto text-center", className)}>
      {eyebrow && <Eyebrow icon={icon}>{eyebrow}</Eyebrow>}
      <h2 className="mt-3 text-3xl font-bold leading-[1.15] text-ink sm:text-4xl">{title}</h2>
      {text && <p className="mt-4 text-[17px] leading-relaxed text-slate-500">{text}</p>}
    </div>
  );
}

export function Container({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("mx-auto max-w-7xl px-5 lg:px-8", className)}>{children}</div>;
}
