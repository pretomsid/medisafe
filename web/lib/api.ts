/**
 * The only place the frontend talks to the Flask backend.
 * Same origin in production (Flask serves this static export), proxied by `next dev` in development,
 * so the HttpOnly session cookie is sent automatically.
 */
import type {
  Activity, AlternativesResponse, AssistantAnswer, PriceEstimate, PriceRequestItem, CatalogItem, CatalogDetail, Draft, DraftItem, InteractionReport,
  Medication, ModelInfo, Notification, PrescriptionDetail, PrescriptionList, RecordItem, SyncRun, User,
} from "./types";

import { mutate } from "swr";

export type PendingSignup = { ok: true; pending: true; email: string; email_masked: string; expires_in: number; resend_in: number };

/** After any change, refetch every cached GET so no page shows stale data (e.g. right after a correction). */
// Skipped: read-only POSTs, and auth/account calls (the page navigates away; refetching would race with it)
const NO_REFRESH = ["/interactions/report", "/interactions/check", "/auth/"];
function refreshCaches(method: string, path: string) {
  if (method === "GET" || NO_REFRESH.some((p) => path.startsWith(p)) || (method === "DELETE" && path === "/user")) return;
  void mutate(() => true);
}

export class ApiError extends Error {
  status: number;
  /** the error body (e.g. resend_in, unverified) */
  data: Record<string, unknown>;
  constructor(message: string, status: number, data: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

const UNREACHABLE =
  "Cannot reach the MediSafe server. If you are running it locally, start it with `python run.py` in the backend folder.";

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: "include", headers: {} };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch("/api" + path, init);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  const isJson = (res.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await res.json().catch(() => ({})) : null;
  if (!isJson) throw new ApiError(res.ok ? "Unexpected server response" : `Server error (${res.status})`, res.status);
  if (!res.ok) throw new ApiError((data as { error?: string })?.error || "Request failed", res.status, (data || {}) as Record<string, unknown>);
  refreshCaches(method, path);
  return data as T;
}

/** SWR fetcher: key is the API path, e.g. "/meds". */
export const fetcher = <T,>(path: string) => request<T>("GET", path);

export const api = {
  // auth
  /** login: email address or username */
  login: (login: string, password: string) => request<{ ok: true }>("POST", "/auth/login", { login, password }),
  /** starts a registration: the account exists only after verifyEmail with the emailed code */
  register: (d: { name: string; username: string; email: string; password: string; confirm: string }) =>
    request<PendingSignup>("POST", "/auth/register", d),
  verifyEmail: (email: string, code: string) => request<{ ok: true }>("POST", "/auth/verify-email", { email, code }),
  resendOtp: (email: string) => request<{ ok: true; expires_in?: number; resend_in: number }>("POST", "/auth/resend-otp", { email }),
  logout: () => request<{ ok: true }>("POST", "/auth/logout"),
  changePassword: (current: string, next: string) =>
    request<{ ok: true }>("POST", "/auth/change-password", { current, new: next }),
  forgot: (email: string) => request<{ ok: true; message?: string }>("POST", "/auth/forgot", { email }),
  reset: (token: string, password: string) => request<{ ok: true }>("POST", "/auth/reset", { token, password }),

  // profile
  user: () => request<User>("GET", "/user"),
  saveProfile: (d: Partial<User>) => request<User>("PUT", "/user", d),

  // medicines the patient takes
  addMed: (d: Partial<Medication>) => request<Medication & { warnings: Warning[] }>("POST", "/meds", d),
  updateMed: (id: number, d: Partial<Medication>) =>
    request<Medication & { warnings: Warning[] }>("PUT", `/meds/${id}`, d),
  deleteMed: (id: number) => request<{ ok: true }>("DELETE", `/meds/${id}`),

  // records / prescriptions
  uploadRecord: (fd: FormData) => request<RecordItem>("POST", "/records", fd),
  deleteRecord: (id: number) => request<{ ok: true }>("DELETE", `/records/${id}`),
  recordFileUrl: (id: number) => `/api/records/${id}/file`,

  record: (id: number) => request<RecordItem & { has_file: boolean; prescription_id: number | null }>("GET", `/records/${id}`),
  recordInlineUrl: (id: number) => `/api/records/${id}/file?inline=1`,
  readRecord: (id: number) => request<RecordItem>("POST", `/records/${id}/extract`),
  readText: (id: number, text: string, manual = false) => request<RecordItem>("POST", `/records/${id}/read-text`, { text, manual }),
  typedRx: (d: { text: string; title?: string; date?: string }) => request<RecordItem>("POST", "/records/typed", d),
  draft: (recordId: number) => request<Draft>("GET", `/records/${recordId}/draft`),

  // confirmed prescriptions
  prescriptions: () => request<PrescriptionList>("GET", "/prescriptions"),
  prescription: (id: number) => request<PrescriptionDetail>("GET", `/prescriptions/${id}`),
  confirmPrescription: (d: RxPayload & { record_id?: number; add_to_medicines?: boolean }) =>
    request<{ prescription: PrescriptionDetail; added: Medication[]; skipped: string[]; warnings: Warning[] }>("POST", "/prescriptions", d),
  updatePrescription: (id: number, d: RxPayload) => request<PrescriptionDetail>("PUT", `/prescriptions/${id}`, d),
  deletePrescription: (id: number, withFile: boolean) => request<{ ok: true }>("DELETE", `/prescriptions/${id}${withFile ? "?file=1" : ""}`),

  // catalog
  catalog: (q = "", form = "", limit = 30) =>
    request<CatalogItem[]>("GET", "/catalog?" + new URLSearchParams({ q, form, limit: String(limit) })),
  catalogItem: (id: number) => request<CatalogDetail>("GET", `/catalog/${id}`),
  alternatives: (id: number) => request<AlternativesResponse>("GET", `/alternatives/${id}`),
  modelInfo: () => request<ModelInfo>("GET", "/model-info"),

  // safety
  report: (extra: { name: string; ingredient?: string; source?: "manual" | "prescription" }[] = [], live = false,
    opts: { prescription_ids?: number[]; include_current?: boolean; log?: boolean } = {}) =>
    request<InteractionReport>("POST", "/interactions/report", { extra, live, ...opts }),

  // schedule
  setSchedule: (medId: number, slots: { slot: string; time: string; qty: number }[], reminders?: boolean) =>
    request<Medication>("PUT", `/meds/${medId}/schedule`, { slots, ...(reminders === undefined ? {} : { reminders }) }),
  recordDose: (d: { medication_id: number; slot: string; status: "taken" | "missed" | "snoozed" | "clear"; date?: string; minutes?: number }) =>
    request<{ status: string | null }>("POST", "/doses", d),

  // reminders & notifications
  reminders: () => request<(Medication & { has_times: boolean })[]>("GET", "/reminders"),
  setReminders: (medId: number, on: boolean) => request<Medication>("PUT", `/meds/${medId}/reminders`, { on }),
  readNotification: (id: number) => request<Notification>("PUT", `/notifications/${id}/read`),
  deleteNotification: (id: number) => request<{ ok: true }>("DELETE", `/notifications/${id}`),

  // profile photo
  uploadPhoto: (file: File) => { const fd = new FormData(); fd.append("photo", file); return request<User>("POST", "/user/photo", fd); },
  deletePhoto: () => request<User>("DELETE", "/user/photo"),

  // assistant (uses the free Gemini key on the server)
  assistantStatus: () => request<{ configured: boolean; message: string | null }>("GET", "/assistant/status"),
  ask: (question: string, lang: "en" | "bn") => request<AssistantAnswer>("POST", "/assistant", { question, lang }),

  // whole-prescription price calculator (nothing is saved)
  estimatePrices: (items: PriceRequestItem[]) => request<PriceEstimate>("POST", "/prices/estimate", { items }),

  // admin data
  adminImport: (fd: FormData) => request<{ imported: Record<string, number>; skipped: string[] }>("POST", "/admin/import", fd),
  adminMedexSync: (body: { limit: number; dry_run: boolean; new_ids?: string }) => request<SyncRun>("POST", "/admin/medex-sync", body),
  adminDemo: (action: "load" | "remove") => request<{ ok: true; products: number }>("POST", "/admin/demo-data", { action }),

  notifications: () => request<Notification[]>("GET", "/notifications"),
  readAllNotifications: () => request<{ ok: true }>("POST", "/notifications/read-all"),
  activity: () => request<Activity[]>("GET", "/activity"),
};

export type Warning = { title?: string; text: string; kind?: string };

export type RxPayload = { title: string; doctor: string; patient_name: string; rx_date: string; notes?: string; items: DraftItem[] };

/** Multipart upload with progress (fetch has no upload progress events). */
export function uploadWithProgress(fd: FormData, onProgress: (pct: number) => void): Promise<RecordItem> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/records");
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => {
      let data: { error?: string } = {};
      try { data = JSON.parse(xhr.responseText); } catch { /* not json */ }
      if (xhr.status >= 200 && xhr.status < 300) { refreshCaches("POST", "/records"); resolve(data as RecordItem); }
      else reject(new ApiError(data.error || (xhr.status === 413 ? "File is larger than 10 MB" : `Upload failed (${xhr.status})`), xhr.status));
    };
    xhr.onerror = () => reject(new ApiError(UNREACHABLE, 0));
    xhr.send(fd);
  });
}

/** Download a server-made file (e.g. a PDF report) and save it with the server's file name. */
export async function downloadFile(method: "GET" | "POST", path: string, fallbackName: string, body?: unknown): Promise<void> {
  let res: Response;
  try {
    res = await fetch("/api" + path, {
      method, credentials: "include",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError((data as { error?: string }).error || `Download failed (${res.status})`, res.status);
  }
  const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") || "")?.[1] || fallbackName;
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
