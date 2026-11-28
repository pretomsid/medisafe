"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { BellRing, KeyRound, Languages, ShieldCheck, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/layout/app-shell";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Alert } from "@/components/ui/feedback";
import { Modal } from "@/components/ui/modal";
import { useToast } from "@/components/ui/toast";
import { api, request } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { passwordProblem } from "@/lib/utils";

export default function SettingsPage() {
  const toast = useToast();
  const router = useRouter();
  const [lang, setLang] = useLang();
  const [pw, setPw] = useState({ current: "", next: "", confirm: "" });
  const [pwErr, setPwErr] = useState<Record<string, string>>({});
  const [savingPw, setSavingPw] = useState(false);
  const [del, setDel] = useState(false);
  const [delPw, setDelPw] = useState("");
  const [delErr, setDelErr] = useState("");
  const [deleting, setDeleting] = useState(false);

  async function changePw(e: React.FormEvent) {
    e.preventDefault();
    const v: Record<string, string> = {};
    if (!pw.current) v.current = "Enter your current password";
    if (passwordProblem(pw.next)) v.next = passwordProblem(pw.next);
    if (pw.next !== pw.confirm) v.confirm = "Passwords do not match";
    setPwErr(v);
    if (Object.keys(v).length) return;
    setSavingPw(true);
    try {
      await api.changePassword(pw.current, pw.next);
      setPw({ current: "", next: "", confirm: "" });
      toast.success("Password changed");
    } catch (err) { toast.error(err); } finally { setSavingPw(false); }
  }

  async function deleteAccount() {
    setDeleting(true);
    setDelErr("");
    try {
      await request("DELETE", "/user", { password: delPw });
      router.replace("/?deleted=1");
    } catch (err) {
      setDelErr(err instanceof Error ? err.message : "Could not delete account");
      setDeleting(false);
    }
  }

  return (
    <>
      <PageHeader eyebrow="Account" title="Settings" description="Security, language and your data." />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader icon={<KeyRound className="size-4.5" />} title="Change password" />
          <CardBody>
            <form onSubmit={changePw} noValidate className="space-y-4">
              <Input label="Current password" type="password" autoComplete="current-password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} error={pwErr.current} />
              <Input label="New password" type="password" autoComplete="new-password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} error={pwErr.next} hint="8+ characters with a letter and a number" />
              <Input label="Confirm new password" type="password" autoComplete="new-password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} error={pwErr.confirm} />
              <Button type="submit" loading={savingPw}>Update password</Button>
            </form>
          </CardBody>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader icon={<Languages className="size-4.5" />} title="Language" description="Menus, buttons and messages across the site. You can also switch with the button in the top bar." />
            <CardBody>
              <div className="inline-flex rounded-2xl bg-slate-100 p-1" role="radiogroup" aria-label="Language">
                {([["en", "English"], ["bn", "বাংলা"]] as const).map(([k, l]) => (
                  <button key={k} role="radio" aria-checked={lang === k} onClick={() => setLang(k)}
                    className={`rounded-xl px-5 py-2 text-sm font-medium ${lang === k ? "bg-white text-ink shadow-soft" : "text-slate-500"}`}>{l}</button>
                ))}
              </div>
              <p className="mt-3 text-sm text-slate-500">Medicine monographs are only available in English in our data source, so they are not machine-translated.</p>
            </CardBody>
          </Card>
          <Card>
            <CardHeader icon={<BellRing className="size-4.5" />} title="Reminders" description="Set reminder times per medicine on the Schedule page." />
            <CardBody><Button variant="outline" onClick={() => router.push("/app/schedule/")}>Open schedule</Button></CardBody>
          </Card>
          <Card>
            <CardHeader icon={<ShieldCheck className="size-4.5" />} title="Privacy" />
            <CardBody className="space-y-2 text-sm text-slate-600">
              <p>Your profile, prescriptions and medicines are visible only to you. Admins manage the medicine catalogue and can see your name and email, not your health records.</p>
              <p>Prescription images are stored privately and are never available at a public link.</p>
            </CardBody>
          </Card>
        </div>

        <Card className="border-rose-200 lg:col-span-2">
          <CardHeader icon={<Trash2 className="size-4.5" />} title="Delete account and data"
            description="Permanently deletes your profile, prescriptions, uploaded files, medicines, schedule and history." />
          <CardBody><Button variant="danger" onClick={() => setDel(true)}>Delete my account</Button></CardBody>
        </Card>
      </div>

      <Modal open={del} onClose={() => { setDel(false); setDelPw(""); setDelErr(""); }} title="Delete your account?" size="sm"
        footer={<><Button variant="ghost" onClick={() => setDel(false)}>Cancel</Button><Button variant="danger" onClick={deleteAccount} loading={deleting} disabled={!delPw}>Delete permanently</Button></>}>
        <div className="space-y-4">
          <Alert tone="danger">This cannot be undone. Everything in your account will be deleted immediately.</Alert>
          <Input label="Enter your password to confirm" type="password" autoComplete="current-password" value={delPw} onChange={(e) => setDelPw(e.target.value)} error={delErr} />
        </div>
      </Modal>
    </>
  );
}
