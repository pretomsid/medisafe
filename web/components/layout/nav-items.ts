import {
  LayoutDashboard, Upload, FileText, GitCompareArrows, Pill, Search, Scale, ShieldAlert, CalendarClock, BellRing,
  History, ClipboardList, Bot, BookOpenText, Users, Database, Building2, Tags, Activity, Flag, BarChart3, ShieldCheck,
  FileUp, Bell, Gauge, PenLine, ClipboardCheck, type LucideIcon,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon; description?: string };
/** A top-level menu: either a direct link (href) or a dropdown of items. */
export type NavMenu = { label: string; icon: LucideIcon; href?: string; items?: NavItem[] };

export const PATIENT_MENUS: NavMenu[] = [
  { label: "Dashboard", icon: LayoutDashboard, href: "/app/" },
  {
    label: "Prescriptions", icon: FileText, items: [
      { href: "/app/upload/", label: "Upload prescription", icon: Upload, description: "Photo, PDF or typed list" },
      { href: "/app/prescriptions/", label: "My prescriptions", icon: FileText, description: "History, details and reports" },
      { href: "/app/compare-prescriptions/", label: "Compare prescriptions", icon: GitCompareArrows, description: "What was added, removed or changed" },
    ],
  },
  {
    label: "Medicines", icon: Pill, items: [
      { href: "/app/medicines/", label: "My medicines", icon: Pill, description: "Current and previous" },
      { href: "/app/search/", label: "Medicine search", icon: Search, description: "Brand, generic or manufacturer" },
      { href: "/app/medicine-info/", label: "Medicine information", icon: BookOpenText, description: "Uses, side effects, warnings" },
      { href: "/app/prices/", label: "Price checker", icon: Scale, description: "Estimate what a course costs" },
      { href: "/app/compare-brands/", label: "Brand comparison", icon: Building2, description: "Same medicine, other companies" },
    ],
  },
  {
    label: "Schedule", icon: CalendarClock, items: [
      { href: "/app/schedule/", label: "Today's schedule", icon: CalendarClock, description: "Mark doses taken or missed" },
      { href: "/app/reminders/", label: "Reminders", icon: BellRing, description: "Times and notifications" },
      { href: "/app/history/", label: "Medical history", icon: History, description: "Prescriptions and dose log" },
      { href: "/app/notifications/", label: "Notifications", icon: Bell, description: "Warnings and reminders" },
    ],
  },
  {
    label: "Safety", icon: ShieldAlert, items: [
      { href: "/app/interactions/", label: "Interaction checker", icon: ShieldAlert, description: "Across several prescriptions" },
      { href: "/app/safety-report/", label: "Safety report", icon: ClipboardList, description: "Duplicates, allergies, interactions (PDF)" },
    ],
  },
  { label: "Assistant", icon: Bot, href: "/app/assistant/" },
];

export const ADMIN_MENUS: NavMenu[] = [
  { label: "Overview", icon: BarChart3, href: "/admin/" },
  {
    label: "Catalogue", icon: Database, items: [
      { href: "/admin/medicines/", label: "Medicines & prices", icon: Database, description: "Brands, strengths, prices" },
      { href: "/admin/manufacturers/", label: "Manufacturers", icon: Building2, description: "Companies and renames" },
      { href: "/admin/generics/", label: "Generics", icon: Tags, description: "Ingredients and monographs" },
      { href: "/admin/import/", label: "Data import", icon: FileUp, description: "Load the new dataset (CSV)" },
      { href: "/admin/data-review/", label: "Data sources & review", icon: ClipboardCheck, description: "Imports, matches, duplicates, verification" },
    ],
  },
  {
    label: "Safety data", icon: ShieldAlert, items: [
      { href: "/admin/interactions/", label: "Interaction records", icon: ShieldAlert, description: "Verified drug pairs" },
      { href: "/admin/safety/", label: "Doses & food", icon: Gauge, description: "Max daily doses, food and drink" },
    ],
  },
  { label: "Users", icon: Users, href: "/admin/users/" },
  {
    label: "Quality", icon: ShieldCheck, items: [
      { href: "/admin/reports/", label: "Reported issues", icon: Flag, description: "Patients' corrections" },
      { href: "/admin/sources/", label: "Data sources & AI", icon: ShieldCheck, description: "What's connected" },
      { href: "/admin/content/", label: "Site text", icon: PenLine, description: "FAQ and About page" },
      { href: "/admin/activity/", label: "Audit log", icon: Activity, description: "Every admin change" },
    ],
  },
];
