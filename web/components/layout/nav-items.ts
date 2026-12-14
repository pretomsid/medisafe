import {
  ArrowLeftRight, LayoutDashboard, Upload, FileText, Pill, Search, Scale, CalendarClock, BellRing, History, ClipboardList, Bot, Building2, Bell, type LucideIcon,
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
    ],
  },
  {
    label: "Medicines", icon: Pill, items: [
      { href: "/app/check-interaction/", label: "Check interaction", icon: ArrowLeftRight, description: "Check several medicines together" },
      { href: "/app/search/", label: "Medicine search", icon: Search, description: "Uses, side effects, warnings, manufacturers" },
      { href: "/app/prices/", label: "Price checker", icon: Scale, description: "Estimate what a course costs" },
      { href: "/app/compare-brands/", label: "Alternative medicine", icon: Building2, description: "Same medicine, other companies" },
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
  // The interaction checker page (/app/interactions/) is not in the menu: "Check interaction" and the safety report
  // cover it. It stays reachable from medicine, prescription and dashboard buttons.
  { label: "Safety", icon: ClipboardList, href: "/app/safety-report/" },
  { label: "Assistant", icon: Bot, href: "/app/assistant/" },
];
