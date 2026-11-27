"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeftRight, Bell, ChevronDown, ChevronRight, ClipboardCheck, FileText, LogOut, Menu, Pill, Printer, Settings, ShieldAlert, ShieldCheck,
  UserRound, X, type LucideIcon,
} from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Skeleton } from "@/components/ui/feedback";
import { api, ApiError } from "@/lib/api";
import { useNotifications, useUser } from "@/lib/hooks";
import { cn, fmtDate, initials } from "@/lib/utils";
import { ADMIN_MENUS, PATIENT_MENUS, type NavMenu } from "./nav-items";
import type { User } from "@/lib/types";

/** Logged-in layout: left sidebar (drawer on mobile) + top bar, using the same design system as the public site. */

function isActive(path: string, href: string) {
  const root = href === "/app/" || href === "/admin/";
  return root ? path === href || path === href.slice(0, -1) : path.startsWith(href.replace(/\/$/, ""));
}

function useOutside(onOutside: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && onOutside();
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [onOutside]);
  return ref;
}

/** Pages that aren't in the sidebar: [path prefix, section, title, icon]. */
const EXTRA_PAGES: [string, string, string, LucideIcon][] = [
  ["/app/review", "Prescriptions", "Review prescription", ClipboardCheck],
  ["/app/prescriptions/view", "Prescriptions", "Prescription details", FileText],
  ["/app/report", "Prescriptions", "Prescription report", Printer],
  ["/app/medicine/", "Medicines", "Medicine details", Pill],
  ["/app/profile", "Account", "Profile", UserRound],
  ["/app/settings", "Account", "Settings", Settings],
];

/** Where clicking a section name in the breadcrumb goes. */
const SECTION_HOME: Record<string, string> = {
  Prescriptions: "/app/prescriptions/", Medicines: "/app/medicines/", Schedule: "/app/schedule/", Safety: "/app/interactions/",
  Catalogue: "/admin/medicines/", Quality: "/admin/reports/",
};

/** "Section › Page" for the top bar, worked out from the sidebar structure. */
function useCrumb(menus: NavMenu[]): { section?: string; title: string; icon: LucideIcon; sectionHref?: string } | null {
  const path = usePathname();
  const extra = EXTRA_PAGES.find(([prefix]) => path.startsWith(prefix));
  if (extra) {
    const [, section, title, icon] = extra;
    return { section, title, icon, sectionHref: SECTION_HOME[section] };
  }
  for (const m of menus) {
    if (m.href && isActive(path, m.href)) return { title: m.label, icon: m.icon };
    const it = m.items?.find((i) => isActive(path, i.href));
    if (it) return { section: m.label, title: it.label, icon: it.icon, sectionHref: SECTION_HOME[m.label] };
  }
  return null;
}

function Breadcrumb({ menus }: { menus: NavMenu[] }) {
  const c = useCrumb(menus);
  if (!c) return <div className="flex-1" />;
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 flex-1 items-center gap-3 lg:flex">
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-600"><c.icon className="size-4.5" /></span>
      <ol className="flex min-w-0 items-center gap-1.5 text-sm">
        {c.section && (
          <>
            <li className="shrink-0">
              {c.sectionHref
                ? <Link href={c.sectionHref} className="font-medium text-slate-500 hover:text-brand-700">{c.section}</Link>
                : <span className="font-medium text-slate-500">{c.section}</span>}
            </li>
            <li aria-hidden className="shrink-0 text-slate-300"><ChevronRight className="size-4" /></li>
          </>
        )}
        <li className="truncate font-display text-base font-bold text-ink" aria-current="page">{c.title}</li>
      </ol>
    </nav>
  );
}

function SideNav({ menus, user, onNavigate }: { menus: NavMenu[]; user?: User; onNavigate?: () => void }) {
  const path = usePathname();
  const inAdmin = path.startsWith("/admin");
  const link = (href: string, label: string, Icon: NavMenu["icon"]) => {
    const active = isActive(path, href);
    return (
      <Link key={href} href={href} onClick={onNavigate} aria-current={active ? "page" : undefined}
        className={cn("flex items-center gap-3 rounded-2xl px-3 py-2.5 text-sm font-medium transition-colors",
          active ? "bg-brand-600 text-white shadow-[0_6px_16px_-8px_rgb(79_91_213/0.8)]" : "text-slate-600 hover:bg-brand-50 hover:text-brand-800")}>
        <Icon className={cn("size-4.5 shrink-0", active ? "text-white" : "text-brand-600")} />
        {label}
      </Link>
    );
  };
  const singles = menus.filter((m) => m.href);
  const groups = menus.filter((m) => m.items);
  return (
    <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 pb-6" aria-label="App">
      <div className="space-y-0.5">{singles.map((m) => link(m.href!, m.label, m.icon))}</div>
      {groups.map((g) => (
        <div key={g.label}>
          <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">{g.label}</p>
          <div className="space-y-0.5">{g.items!.map((it) => link(it.href, it.label, it.icon))}</div>
        </div>
      ))}
      {user?.role === "admin" && (
        <Link href={inAdmin ? "/app/" : "/admin/"} onClick={onNavigate}
          className="mx-1 mt-auto flex items-center gap-2 rounded-2xl border border-dashed border-brand-300 px-3 py-2.5 text-sm font-semibold text-brand-700 hover:bg-brand-50">
          <ArrowLeftRight className="size-4" /> {inAdmin ? "Patient view" : "Admin panel"}
        </Link>
      )}
    </nav>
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
    <div className="min-h-dvh bg-canvas print:bg-white">
      {/* desktop sidebar */}
      <aside className="no-print fixed inset-y-0 left-0 z-30 hidden w-68 flex-col border-r border-slate-200/70 bg-white lg:flex">
        <div className="flex h-16 items-center gap-2 px-6">
          <Logo href={variant === "admin" ? "/admin/" : "/app/"} />
          {variant === "admin" && <span className="rounded-full bg-ink px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">Admin</span>}
        </div>
        <SideNav menus={menus} user={user} />
      </aside>

      {/* mobile drawer */}
      {panel && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setPanel(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-[84%] max-w-xs animate-fade-in flex-col bg-white">
            <div className="flex h-16 items-center justify-between px-5">
              <Logo href={variant === "admin" ? "/admin/" : "/app/"} />
              <button onClick={() => setPanel(false)} className="rounded-full p-2 text-slate-500 hover:bg-slate-100" aria-label="Close menu"><X className="size-5" /></button>
            </div>
            <SideNav menus={menus} user={user} onNavigate={() => setPanel(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-h-dvh flex-col lg:pl-68 print:pl-0">
        <header className="no-print sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200/70 bg-white/85 px-4 backdrop-blur-md sm:px-6">
          <button className="rounded-full p-2 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setPanel(true)} aria-label="Open menu">
            <Menu className="size-5" />
          </button>
          <div className="lg:hidden"><Logo href={variant === "admin" ? "/admin/" : "/app/"} /></div>
          <div className="flex-1 lg:hidden" />
          <Breadcrumb menus={menus} />
          {user ? (<>{variant === "patient" && <NotificationBell />}<UserMenu user={user} /></>) : <Skeleton className="h-9 w-24 rounded-full" />}
        </header>

        <main className="mx-auto w-full max-w-[1240px] flex-1 px-4 pb-12 pt-5 sm:px-6 lg:px-8">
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

        <footer className="no-print border-t border-slate-200/70 bg-white">
          <div className="mx-auto flex max-w-[1240px] flex-col gap-2 px-4 py-4 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
            <span className="flex items-center gap-1.5"><ShieldAlert className="size-3.5" /> MediSafe is for information only and doesn&apos;t replace your doctor or pharmacist.</span>
            <span>In an emergency, contact a doctor or call 999.</span>
          </div>
        </footer>
      </div>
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
