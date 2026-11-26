"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Bell, ChevronDown, LogOut, Menu, Settings, ShieldCheck, UserRound, X, ArrowLeftRight } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Skeleton } from "@/components/ui/feedback";
import { api, ApiError } from "@/lib/api";
import { useNotifications, useUser } from "@/lib/hooks";
import { cn, fmtDate, initials } from "@/lib/utils";
import { ADMIN_NAV, PATIENT_NAV, type NavGroup } from "./nav-items";
import type { User } from "@/lib/types";

function isActive(path: string, href: string) {
  const root = href === "/app/" || href === "/admin/";
  return root ? path === href || path === href.slice(0, -1) : path.startsWith(href.replace(/\/$/, ""));
}

function SideNav({ groups, onNavigate, user }: { groups: NavGroup[]; onNavigate?: () => void; user?: User }) {
  const path = usePathname();
  const inAdmin = path.startsWith("/admin");
  return (
    <nav className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 pb-6" aria-label="App">
      {groups.map((g) => (
        <div key={g.label}>
          <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">{g.label}</p>
          <ul className="space-y-0.5">
            {g.items.map((it) => {
              const active = isActive(path, it.href);
              return (
                <li key={it.href}>
                  <Link href={it.href} onClick={onNavigate} aria-current={active ? "page" : undefined}
                    className={cn("flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
                      active ? "bg-brand-600 text-white shadow-[0_6px_16px_-8px_rgb(79_91_213/0.8)]" : "text-slate-600 hover:bg-slate-100 hover:text-ink")}>
                    <it.icon className="size-4.5 shrink-0" />
                    {it.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
      {user?.role === "admin" && (
        <Link href={inAdmin ? "/app/" : "/admin/"} onClick={onNavigate}
          className="mx-1 mt-auto flex items-center gap-2 rounded-xl border border-dashed border-brand-300 px-3 py-2.5 text-sm font-semibold text-brand-700 hover:bg-brand-50">
          <ArrowLeftRight className="size-4" /> {inAdmin ? "Patient view" : "Admin panel"}
        </Link>
      )}
    </nav>
  );
}

function UserMenu({ user }: { user: User }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const router = useRouter();
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  async function logout() {
    await api.logout().catch(() => {});
    router.replace("/login/");
  }
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-haspopup="menu"
        className="flex items-center gap-2 rounded-full py-1 pl-1 pr-2.5 hover:bg-slate-100">
        <span className="grid size-8 place-items-center rounded-full bg-brand-100 text-xs font-bold text-brand-700">{initials(user.name)}</span>
        <span className="hidden max-w-32 truncate text-sm font-medium text-ink sm:block">{user.name}</span>
        <ChevronDown className="size-4 text-slate-400" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-50 mt-2 w-56 animate-fade-in rounded-2xl border border-slate-200 bg-white p-1.5 shadow-lift">
          <div className="px-3 py-2">
            <p className="truncate text-sm font-semibold text-ink">{user.name}</p>
            <p className="truncate text-xs text-slate-500">{user.email}</p>
          </div>
          <div className="my-1 h-px bg-slate-100" />
          {[{ href: "/app/profile/", icon: UserRound, label: "Profile" }, { href: "/app/settings/", icon: Settings, label: "Settings" },
            ...(user.role === "admin" ? [{ href: "/admin/", icon: ShieldCheck, label: "Admin panel" }] : [])].map((l) => (
            <Link key={l.href} href={l.href} role="menuitem" onClick={() => setOpen(false)}
              className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-slate-700 hover:bg-slate-100">
              <l.icon className="size-4 text-slate-400" /> {l.label}
            </Link>
          ))}
          <button role="menuitem" onClick={logout} className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-rose-600 hover:bg-rose-50">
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
  const ref = useRef<HTMLDivElement>(null);
  const unread = data?.filter((n) => !n.read).length ?? 0;
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  async function markAll() {
    await api.readAllNotifications();
    mutate();
  }
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="relative grid size-10 place-items-center rounded-full text-slate-500 hover:bg-slate-100 hover:text-ink"
        aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}>
        <Bell className="size-5" />
        {unread > 0 && <span className="absolute right-2 top-2 size-2 rounded-full bg-rose-500 ring-2 ring-white" />}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-[min(22rem,calc(100vw-2rem))] animate-fade-in rounded-2xl border border-slate-200 bg-white shadow-lift">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <p className="text-sm font-semibold">Notifications</p>
            {unread > 0 && <button onClick={markAll} className="text-xs font-semibold text-brand-600 hover:text-brand-700">Mark all read</button>}
          </div>
          <ul className="max-h-96 overflow-y-auto">
            {!data?.length && <li className="px-4 py-8 text-center text-sm text-slate-500">You&apos;re all caught up.</li>}
            {data?.slice(0, 20).map((n) => (
              <li key={n.id} className={cn("border-b border-slate-50 px-4 py-3 last:border-0", !n.read && "bg-brand-50/40")}>
                <p className="text-sm font-medium text-ink">{n.title}</p>
                <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{n.text}</p>
                <p className="mt-1 text-[11px] text-slate-400">{fmtDate(n.date)}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function AppShell({ variant, children }: { variant: "patient" | "admin"; children: React.ReactNode }) {
  const groups = variant === "admin" ? ADMIN_NAV : PATIENT_NAV;
  const requireAdmin = variant === "admin";
  const { data: user, error } = useUser();
  const router = useRouter();
  const path = usePathname();
  const [drawer, setDrawer] = useState(false);

  useEffect(() => {
    if (error instanceof ApiError && error.status === 401) router.replace(`/login/?next=${encodeURIComponent(path)}`);
  }, [error, path, router]);

  const forbidden = requireAdmin && user && user.role !== "admin";
  const blocking = !user && (!error || (error instanceof ApiError && error.status === 401));

  return (
    <div className="min-h-dvh bg-canvas print:bg-white">
      {/* desktop sidebar */}
      <aside className="no-print fixed inset-y-0 left-0 z-30 hidden w-68 flex-col border-r border-slate-200/70 bg-white lg:flex">
        <div className="flex h-16 items-center px-6"><Logo href="/app/" /></div>
        <SideNav groups={groups} user={user} />
      </aside>

      {/* mobile drawer */}
      {drawer && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setDrawer(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-[82%] max-w-xs animate-fade-in flex-col bg-white">
            <div className="flex h-16 items-center justify-between px-5">
              <Logo href="/app/" />
              <button onClick={() => setDrawer(false)} className="rounded-full p-2 text-slate-500 hover:bg-slate-100" aria-label="Close menu"><X className="size-5" /></button>
            </div>
            <SideNav groups={groups} user={user} onNavigate={() => setDrawer(false)} />
          </aside>
        </div>
      )}

      <div className="lg:pl-68 print:pl-0">
        <header className="no-print sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200/70 bg-white/85 px-4 backdrop-blur-md sm:px-6">
          <button className="rounded-full p-2 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setDrawer(true)} aria-label="Open menu">
            <Menu className="size-5" />
          </button>
          <div className="lg:hidden"><Logo href="/app/" /></div>
          <div className="flex-1" />
          {user ? (<><NotificationBell /><UserMenu user={user} /></>) : <Skeleton className="h-9 w-36 rounded-full" />}
        </header>
        <main className="mx-auto max-w-[1240px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {error && !(error instanceof ApiError && error.status === 401) ? (
            <div className="rounded-3xl bg-white p-8 text-center shadow-soft">
              <p className="font-semibold text-ink">Couldn&apos;t reach MediSafe</p>
              <p className="mt-1 text-sm text-slate-500">{error.message}</p>
            </div>
          ) : blocking ? (
            <div className="space-y-4" aria-busy="true"><Skeleton className="h-10 w-64" /><Skeleton className="h-40" /><Skeleton className="h-64" /></div>
          ) : forbidden ? (
            <div className="rounded-3xl bg-white p-10 text-center shadow-soft">
              <ShieldCheck className="mx-auto size-8 text-slate-400" />
              <p className="mt-3 font-semibold text-ink">Admins only</p>
              <p className="mt-1 text-sm text-slate-500">Your account doesn&apos;t have access to the admin panel.</p>
              <Link href="/app/" className="mt-4 inline-block text-sm font-semibold text-brand-600">Back to dashboard</Link>
            </div>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}

export function PageHeader({ title, description, actions, eyebrow }: {
  title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; eyebrow?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1.5 text-sm font-medium text-brand-600">{eyebrow}</div>}
        <h1 className="text-2xl font-bold text-ink sm:text-[28px]">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-[15px] text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
