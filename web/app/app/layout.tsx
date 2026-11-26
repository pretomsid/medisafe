import { AppShell } from "@/components/layout/app-shell";
import { PATIENT_NAV } from "@/components/layout/nav-items";
import { ReminderRunner } from "@/components/schedule/reminder-runner";

export default function PatientLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell groups={PATIENT_NAV}>
      <ReminderRunner />
      {children}
    </AppShell>
  );
}
