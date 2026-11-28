"use client";

import { useState } from "react";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";
import { Select, Textarea } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { useToast } from "@/components/ui/toast";
import { request } from "@/lib/api";

export function ReportIssueModal({ productId, name, onClose }: { productId: number; name: string; onClose: () => void }) {
  const toast = useToast();
  const [field, setField] = useState("price");
  const [message, setMessage] = useState("");
  const [err, setErr] = useState("");
  const [saving, setSaving] = useState(false);

  async function send() {
    if (message.trim().length < 5) return setErr("Tell us briefly what looks wrong");
    setSaving(true);
    try {
      await request("POST", "/data-reports", { product_id: productId, field, message: message.trim() });
      toast.success("Thanks. An admin will review it.");
      onClose();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not send"); setSaving(false); }
  }

  return (
    <Modal open onClose={onClose} title={`Report an issue with ${name}`} description="Admins check reports against the source before changing anything." size="sm"
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button onClick={send} loading={saving}>Send report</Button></>}>
      <div className="space-y-4">
        {err && <Alert tone="danger">{err}</Alert>}
        <Select label="What's wrong?" value={field} onChange={(e) => setField(e.target.value)}>
          <option value="price">Price</option><option value="name">Brand or generic name</option><option value="strength">Strength or form</option>
          <option value="manufacturer">Manufacturer</option><option value="monograph">Medicine information</option><option value="other">Something else</option>
        </Select>
        <Textarea label="Details" rows={4} maxLength={1000} value={message} onChange={(e) => setMessage(e.target.value)} placeholder="e.g. The pharmacy price for a 10-tablet strip is ৳120" />
        <p className="text-xs text-slate-500">Don&apos;t include personal health details.</p>
      </div>
    </Modal>
  );
}
