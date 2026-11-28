import { Compass } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { ButtonLink } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center bg-canvas px-6 text-center">
      <Logo />
      <div className="mt-12 grid size-16 place-items-center rounded-3xl bg-white text-brand-600 shadow-soft"><Compass className="size-7" /></div>
      <h1 className="mt-6 text-3xl font-bold text-ink">Page not found</h1>
      <p className="mt-2 max-w-sm text-slate-500">The page you&apos;re looking for doesn&apos;t exist or has moved.</p>
      <div className="mt-8 flex gap-3">
        <ButtonLink href="/">Go home</ButtonLink>
        <ButtonLink href="/app/" variant="outline">Open dashboard</ButtonLink>
      </div>
    </div>
  );
}
