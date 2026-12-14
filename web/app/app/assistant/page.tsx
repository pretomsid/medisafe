"use client";

import { Bot, ShieldAlert } from "lucide-react";
import { Composer, Conversation, LangSwitch } from "@/components/assistant/assistant-chat";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Alert, Disclaimer } from "@/components/ui/feedback";
import { useApi } from "@/lib/hooks";

/** The full-size assistant. The same conversation is also open from the round bubble on every page. */
export default function AssistantPage() {
  const { data: status } = useApi<{ configured: boolean; message: string | null }>("/assistant/status");

  return (
    <>
      <PageHeader icon={Bot} eyebrow="Assistant" title="Ask about MediSafe, your medicines or your health"
        description="Answers in plain language from your own records, the MediSafe guide, published drug labels and the MedlinePlus health library. It never diagnoses or changes your treatment."
        actions={<LangSwitch />} />

      {status && !status.configured && (
        <Alert tone="info" className="mb-5" title="AI explanations are switched off on this server">
          {status.message} You&apos;ll still see the passages MediSafe finds for each question.
        </Alert>
      )}

      <div className="grid gap-5 lg:grid-cols-[1fr_300px]">
        <Card className="flex min-h-[28rem] flex-col">
          <div className="flex-1"><Conversation /></div>
          <Composer />
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<ShieldAlert className="size-4.5" />} title="What it won't do" />
            <CardBody>
              <ul className="space-y-2 text-sm text-slate-600">
                {["Diagnose an illness", "Tell you to start, stop or change a medicine", "Invent a dose or duration", "Replace your doctor or pharmacist"].map((x) => (
                  <li key={x} className="flex gap-2"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-rose-400" />{x}</li>
                ))}
              </ul>
            </CardBody>
          </Card>
          <Alert tone="danger" title="Feeling very unwell?">For chest pain, trouble breathing, fainting or a severe allergic reaction, get medical help now or call 999.</Alert>
          <Disclaimer />
        </div>
      </div>
    </>
  );
}
