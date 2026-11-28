"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowLeftRight, Bell, ChevronDown, LogOut, Menu, Settings, ShieldAlert, ShieldCheck, UserRound, X } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Skeleton } from "@/components/ui/feedback";
import { api, ApiError } from "@/lib/api";
import { useNotifications, useUser } from "@/lib/hooks";
import { cn, fmtDate, initials } from "@/lib/utils";
import { ADMIN_MENUS, PATIENT_MENUS, type NavMenu } from "./nav-items";
import type { User } from "@/lib/types";
import { LanguageToggle } from "@/components/i18n/language-toggle";

/** Same look as the public site: sticky white top bar, logo, pill-style menus. No sidebar. */

function isActive(path: string, href: string) {
  const root = href === "/app/" || href === "/admin/";
  return root ? path === href || path === href.slice(0, -1) : path.startsWith(href.replace(/\/$/, ""));
}
const menuActive = (path: string, m: NavMenu) => (m.href ? isActive(path, m.href) : !!m.items?.some((i) => isActive(path, i.href)));

function useOutside(onOutside: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && onOutside();
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [onOutside]);
  return ref;
}

function DesktopMenu({ menu }: { menu: NavMenu }) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const ref = useOutside(() => setOpen(false));
  const active = menuActive(path, menu);
  const pill = cn("relative flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-medium transition-colors",
    active ? "text-ink" : "text-slate-500 hover:text-ink");
  const underline = active && <span className="absolute inset-x-3.5 -bottom-0.5 mx-auto block h-0.5 w-4 rounded-full bg-brand-600" />;
  if (menu.href) {
    return <Link href={menu.href} className={pill} aria-current={active ? "page" : undefined}>{menu.label}{underline}</Link>;
  }
  return (
    <div className="relative" ref={ref} onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <button className={pill} onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-haspopup="true">
        {menu.label} <ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} />{underline}
      </button>
      {open && (
        <div className="absolute left-1/2 z-50 mt-2 w-80 -translate-x-1/2 animate-fade-in rounded-3xl border border-slate-200/80 bg-white p-2 shadow-lift">
          {menu.items!.map((it) => {
            const a = isActive(path, it.href);
            return (
              <Link key={it.href} href={it.href} onClick={() => setOpen(false)} aria-current={a ? "page" : undefined}
                className={cn("flex items-start gap-3 rounded-2xl px-3 py-2.5 transition-colors", a ? "bg-brand-50" : "hover:bg-slate-50")}>
                <span className={cn("grid size-9 shrink-0 place-items-center rounded-xl", a ? "bg-brand-600 text-white" : "bg-brand-50 text-brand-600")}>
                  <it.icon className="size-4.5" />
                </span>
                <span className="min-w-0">
                  <span className="block text-sm font-semibold text-ink">{it.label}</span>
                  {it.description && <span className="block text-xs text-slate-500">{it.description}</span>}
                </span>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}

function MobilePanel({ menus, user, onClose }: { menus: NavMenu[]; user?: User; onClose: () => void }) {
  const path = usePathname();
  const inAdmin = path.startsWith("/admin");
  return (
    <div className="fixed inset-x-0 bottom-0 top-16 z-40 overflow-y-auto border-t border-slate-100 bg-white px-5 pb-10 pt-4 lg:hidden">
      <nav className="space-y-5" aria-label="Mobile">
        {menus.map((m) => m.href ? (
          <Link key={m.label} href={m.href} onClick={onClose}
            className={cn("flex items-center gap-3 rounded-2xl px-3 py-3 text-[15px] font-semibold", isActive(path, m.href) ? "bg-brand-50 text-brand-700" : "text-ink")}>
            <m.icon className="size-5 text-brand-600" /> {m.label}
          </Link>
        ) : (
          <div key={m.label}>
            <p className="px-3 pb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">{m.label}</p>
            <div className="grid gap-1 sm:grid-cols-2">
              {m.items!.map((it) => (
                <Link key={it.href} href={it.href} onClick={onClose}
                  className={cn("flex items-center gap-3 rounded-2xl px-3 py-2.5 text-[15px] font-medium",
                    isActive(path, it.href) ? "bg-brand-50 text-brand-700" : "text-slate-700 hover:bg-slate-50")}>
                  <it.icon className="size-4.5 text-brand-600" /> {it.label}
                </Link>
              ))}
            </div>
          </div>
        ))}
        {user?.role === "admin" && (
          <Link href={inAdmin ? "/app/" : "/admin/"} onClick={onClose}
            className="flex items-center gap-2 rounded-2xl border border-dashed border-brand-300 px-3 py-3 text-sm font-semibold text-brand-700">
            <ArrowLeftRight className="size-4" /> {inAdmin ? "Patient view" : "Admin panel"}
          </Link>
        )}
      </nav>
    </div>
  );
}

function UserMenu({ user }: { user: User }) {
  const [open, setOpen] = useState(false);
  const ref = useOutside(() => setOpen(false));
  const router = useRouter();
  const path = usePathname();
  async function logout() {
    await api.logout().catch(() => {});
    router.replace("/login/");
  }
  const links = [
    { href: "/app/profile/", icon: UserRound, label: "Profile" },
    { href: "/app/settings/", icon: Settings, label: "Settings" },
    ...(user.role === "admin" ? [path.startsWith("/admin")
      ? { href: "/app/", icon: ArrowLeftRight, label: "Patient view" }
      : { href: "/admin/", icon: ShieldCheck, label: "Admin panel" }] : []),
  ];
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-haspopup="menu"
        className="flex items-center gap-2 rounded-full border border-slate-200 py-1 pl-1 pr-2.5 hover:border-brand-300">
        {user.hasPhoto
          // eslint-disable-next-line @next/next/no-img-element
          ? <img src="/api/user/photo" alt="" className="size-8 rounded-full object-cover" />
          : <span className="grid size-8 place-items-center rounded-full bg-brand-100 text-xs font-bold text-brand-700">{initials(user.name)}</span>}
        <span className="hidden max-w-28 truncate text-sm font-medium text-ink xl:block">{user.name.split(" ")[0]}</span>
        <ChevronDown className="size-4 text-slate-400" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-50 mt-2 w-60 animate-fade-in rounded-3xl border border-slate-200 bg-white p-2 shadow-lift">
          <div className="px-3 py-2">
            <p className="truncate text-sm font-semibold text-ink">{user.name}</p>
            <p className="truncate text-xs text-slate-500">{user.email}</p>
          </div>
          <div className="my-1 h-px bg-slate-100" />
          {links.map((l) => (
            <Link key={l.href} href={l.href} role="menuitem" onClick={() => setOpen(false)}
              className="flex items-center gap-2.5 rounded-2xl px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
              <l.icon className="size-4 text-brand-600" /> {l.label}
            </Link>
          ))}
          <button role="menuitem" onClick={logout} className="flex w-full items-center gap-2.5 rounded-2xl px-3 py-2 text-sm text-rose-600 hover:bg-rose-50">
            <LogOut className="size-4" /> Log out
          </button>
        </div>
      )}
    </div>
  );
}

function NotificationBell() {
  const { data, mutate } = useNotifications();
  const [open, setOpen] = useState(false);
  const ref = useOutside(() => setOpen(false));
  const unread = data?.filter((n) => !n.read).length ?? 0;
  async function markAll() {
    await api.readAllNotifications();
    mutate();
  }
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="relative grid size-10 place-items-center rounded-full text-slate-500 hover:bg-brand-50 hover:text-brand-700"
        aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}>
        <Bell className="size-5" />
        {unread > 0 && <span className="absolute right-1.5 top-1.5 grid min-w-4 place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white ring-2 ring-white">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[min(23rem,calc(100vw-2rem))] animate-fade-in rounded-3xl border border-slate-200 bg-white shadow-lift">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
            <p className="text-sm font-semibold">Notifications</p>
            {unread > 0 && <button onClick={markAll} className="text-xs font-semibold text-brand-600 hover:text-brand-700">Mark all read</button>}
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {!data?.length && <li className="px-5 py-8 text-center text-sm text-slate-500">You&apos;re all caught up.</li>}
            {data?.slice(0, 8).map((n) => (
              <li key={n.id} className={cn("border-b border-slate-50 px-5 py-3 last:border-0", !n.read && "bg-brand-50/50")}>
                <p className="text-sm font-medium text-ink">{n.title}</p>
                <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{n.text}</p>
                <p className="mt-1 text-[11px] text-slate-400">{fmtDate(n.date)}</p>
              </li>
            ))}
          </ul>
          <Link href="/app/notifications/" onClick={() => setOpen(false)} className="block border-t border-slate-100 px-5 py-3 text-center text-sm font-semibold text-brand-600 hover:bg-brand-50/50">
            See all notifications
          </Link>
        </div>
      )}
    </div>
  );
}

export function AppShell({ variant, children }: { variant: "patient" | "admin"; children: React.ReactNode }) {
  const menus = variant === "admin" ? ADMIN_MENUS : PATIENT_MENUS;
  const requireAdmin = variant === "admin";
  const { data: user, error } = useUser();
  const router = useRouter();
  const path = usePathname();
  const [panel, setPanel] = useState(false);

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) router.replace(`/login/?next=${encodeURIComponent(path)}`);
  }, [error, path, router]);

  const forbidden = requireAdmin && user && user.role !== "admin";
  const blocking = !user && (!error || (error instanceof ApiError && error.status === 401));

  return (
    <div className="flex min-h-dvh flex-col bg-white print:bg-white">
      <header className="no-print sticky top-0 z-40 border-b border-slate-100 bg-white/85 backdrop-blur-md supports-[backdrop-filter]:bg-white/75">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-5 lg:px-8">
          <div className="flex items-center gap-2">
            <Logo href={variant === "admin" ? "/admin/" : "/app/"} />
            {variant === "admin" && <span className="rounded-full bg-ink px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">Admin</span>}
          </div>
          <nav className="hidden flex-1 items-center justify-center gap-0.5 lg:flex" aria-label="Main">
            {menus.map((m) => <DesktopMenu key={m.label} menu={m} />)}
          </nav>
          <div className="ml-auto flex items-center gap-2 lg:ml-0">
            <LanguageToggle />
            {user ? (<>{variant === "patient" && <NotificationBell />}<UserMenu user={user} /></>) : <Skeleton className="h-9 w-24 rounded-full" />}
            <button className="rounded-full p-2 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setPanel((p) => !p)}
              aria-label={panel ? "Close menu" : "Open menu"} aria-expanded={panel}>
              {panel ? <X className="size-5" /> : <Menu className="size-5" />}
            </button>
          </div>
        </div>
      </header>
      {panel && <MobilePanel menus={menus} user={user} onClose={() => setPanel(false)} />}

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 pb-14 pt-4 sm:px-5 lg:px-8">
        {error && !(error instanceof ApiError && error.status === 401) ? (
          <div className="mt-6 rounded-3xl border border-slate-200/70 bg-white p-8 text-center shadow-soft">
            <p className="font-semibold text-ink">Couldn&apos;t reach MediSafe</p>
            <p className="mt-1 text-sm text-slate-500">{error.message}</p>
          </div>
        ) : blocking ? (
          <div className="space-y-4" aria-busy="true"><Skeleton className="h-40 rounded-[2rem]" /><Skeleton className="h-64" /></div>
        ) : forbidden ? (
          <div className="mt-6 rounded-3xl border border-slate-200/70 bg-white p-10 text-center shadow-soft">
            <ShieldCheck className="mx-auto size-8 text-slate-400" />
            <p className="mt-3 font-semibold text-ink">Admins only</p>
            <p className="mt-1 text-sm text-slate-500">Your account doesn&apos;t have access to the admin panel.</p>
            <Link href="/app/" className="mt-4 inline-block text-sm font-semibold text-brand-600">Back to dashboard</Link>
          </div>
        ) : (
          children
        )}
      </main>

      <footer className="no-print border-t border-slate-100 bg-canvas">
        <div className="mx-auto flex max-w-7xl flex-col gap-2 px-5 py-5 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <span className="flex items-center gap-1.5"><ShieldAlert className="size-3.5" /> MediSafe is for information only and doesn&apos;t replace your doctor or pharmacist.</span>
          <span>In an emergency, contact a doctor or call 999.</span>
        </div>
      </footer>
    </div>
  );
}

/** The page header: the lavender rounded band used by the landing hero, so every page shares one look. */
export function PageHeader({ title, description, actions, eyebrow, icon: Icon, children }: {
  title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; eyebrow?: React.ReactNode;
  icon?: React.ComponentType<{ className?: string }>; children?: React.ReactNode;
}) {
  return (
    <section className="relative mb-6 overflow-hidden rounded-[2rem] bg-gradient-to-b from-brand-50 via-brand-50/70 to-white px-6 py-7 sm:px-9 sm:py-9">
      <div className="pointer-events-none absolute -right-16 -top-20 size-56 rounded-full bg-brand-100/60" aria-hidden />
      <div className="relative flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          {(eyebrow || Icon) && (
            <p className="mb-2 inline-flex items-center gap-2 text-sm font-semibold text-brand-600">
              {Icon && <Icon className="size-4" />}{eyebrow}
            </p>
          )}
          <h1 className="text-[1.75rem] font-extrabold leading-tight text-ink sm:text-[2.1rem]">{title}</h1>
          {description && <p className="mt-2 max-w-2xl text-[15px] leading-relaxed text-slate-600">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
      </div>
      {children && <div className="relative mt-6">{children}</div>}
    </section>
  );
}
