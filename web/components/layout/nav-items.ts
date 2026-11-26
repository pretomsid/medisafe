import {
  LayoutDashboard, Upload, FileText, GitCompareArrows, Pill, Search, Scale, ShieldAlert, CalendarClock,
  History, UserRound, Settings, ShieldCheck, Users, Database, Building2, Tags, Activity, Flag, BarChart3,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };
export type NavGroup = { label: string; items: NavItem[] };

export const PATIENT_NAV: NavGroup[] = [
  { label: "Overview", items: [{ href: "/app/", label: "Dashboard", icon: LayoutDashboard }] },
  {
    label: "Prescriptions",
    items: [
      { href: "/app/upload/", label: "Upload prescription", icon: Upload },
      { href: "/app/prescriptions/", label: "My prescriptions", icon: FileText },
      { href: "/app/compare-prescriptions/", label: "Compare prescriptions", icon: GitCompareArrows },
    ],
  },
  {
    label: "Medicines",
    items: [
      { href: "/app/medicines/", label: "My medicines", icon: Pill },
      { href: "/app/search/", label: "Medicine search", icon: Search },
      { href: "/app/prices/", label: "Price checker", icon: Scale },
      { href: "/app/interactions/", label: "Interaction checker", icon: ShieldAlert },
    ],
  },
  {
    label: "Daily care",
    items: [
      { href: "/app/schedule/", label: "Schedule & reminders", icon: CalendarClock },
      { href: "/app/history/", label: "Medical history", icon: History },
    ],
  },
  {
    label: "Account",
    items: [
      { href: "/app/profile/", label: "Profile", icon: UserRound },
      { href: "/app/settings/", label: "Settings", icon: Settings },
    ],
  },
];

export const ADMIN_NAV: NavGroup[] = [
  { label: "Admin", items: [{ href: "/admin/", label: "Overview", icon: BarChart3 }] },
  {
    label: "Manage",
    items: [
      { href: "/admin/users/", label: "Users", icon: Users },
      { href: "/admin/medicines/", label: "Medicines & prices", icon: Database },
      { href: "/admin/manufacturers/", label: "Manufacturers", icon: Building2 },
      { href: "/admin/generics/", label: "Generics", icon: Tags },
      { href: "/admin/interactions/", label: "Interactions", icon: ShieldAlert },
    ],
  },
  {
    label: "Quality",
    items: [
      { href: "/admin/reports/", label: "Reported issues", icon: Flag },
      { href: "/admin/sources/", label: "Data sources", icon: ShieldCheck },
      { href: "/admin/activity/", label: "Audit log", icon: Activity },
    ],
  },
];
