"use client";

import { useEffect } from "react";
import { useApi } from "@/lib/hooks";
import type { ScheduleResponse } from "@/lib/types";

const FIRED = "medisafe.reminders.fired";

/**
 * Best-effort browser reminders while MediSafe is open. Only for medicines with reminders turned on,
 * only after the user granted notification permission, and never marks a dose as taken.
 */
export function ReminderRunner() {
  const { data } = useApi<ScheduleResponse>("/schedule", { refreshInterval: 60_000 });
  useEffect(() => {
    if (!data || typeof Notification === "undefined") return;
    const tick = () => {
      if (Notification.permission !== "granted") return;
      const now = new Date();
      const hm = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
      const fired: string[] = JSON.parse(sessionStorage.getItem(FIRED) || "[]");
      for (const d of data.doses) {
        if (!d.reminders || d.status === "taken" || d.status === "missed") continue;
        const due = d.status === "snoozed" ? d.snooze_until : d.time;
        const key = `${data.date}|${d.medication_id}|${d.slot}|${due}`;
        if (!due || hm < due || fired.includes(key)) continue;
        // only remind within 30 minutes of the due time, so reopening the app later doesn't flood
        const [h, m] = due.split(":").map(Number);
        if (now.getHours() * 60 + now.getMinutes() - (h! * 60 + m!) > 30) continue;
        new Notification(`Time for ${d.name}`, { body: `${d.qty} ${d.dose || "unit(s)"} · ${d.slot}. Open MediSafe to mark it taken.`, tag: key });
        fired.push(key);
      }
      sessionStorage.setItem(FIRED, JSON.stringify(fired.slice(-100)));
    };
    tick();
    const id = setInterval(tick, 30_000);
    return () => clearInterval(id);
  }, [data]);
  return null;
}
