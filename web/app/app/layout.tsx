import { AppShell } from "@/components/layout/app-shell";
import { ReminderRunner } from "@/components/schedule/reminder-runner";

export default function PatientLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell variant="patient">
      <ReminderRunner />
      {children}
    </AppShell>
  );
}
