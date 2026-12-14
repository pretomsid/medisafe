import { AssistantBubble, AssistantProvider } from "@/components/assistant/assistant-chat";
import { AppShell } from "@/components/layout/app-shell";
import { ReminderRunner } from "@/components/schedule/reminder-runner";

export default function PatientLayout({ children }: { children: React.ReactNode }) {
  return (
    <AssistantProvider>
      <AppShell>
        <ReminderRunner />
        {children}
      </AppShell>
      <AssistantBubble />
    </AssistantProvider>
  );
}
