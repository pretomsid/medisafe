/**
 * The only place the frontend talks to the Flask backend.
 * Same origin in production (Flask serves this static export), proxied by `next dev` in development,
 * so the HttpOnly session cookie is sent automatically.
 */
import type {
  Activity, AlternativesResponse, CatalogItem, CatalogDetail, InteractionReport, Medication, ModelInfo,
  Notification, RecordItem, User,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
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
  if (!res.ok) throw new ApiError((data as { error?: string })?.error || "Request failed", res.status);
  return data as T;
}

/** SWR fetcher: key is the API path, e.g. "/meds". */
export const fetcher = <T,>(path: string) => request<T>("GET", path);

export const api = {
  // auth
  login: (email: string, password: string) => request<{ ok: true }>("POST", "/auth/login", { email, password }),
  register: (d: { name: string; email: string; password: string }) => request<{ ok: true }>("POST", "/auth/register", d),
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

  // catalog
  catalog: (q = "", form = "", limit = 30) =>
    request<CatalogItem[]>("GET", "/catalog?" + new URLSearchParams({ q, form, limit: String(limit) })),
  catalogItem: (id: number) => request<CatalogDetail>("GET", `/catalog/${id}`),
  alternatives: (id: number) => request<AlternativesResponse>("GET", `/alternatives/${id}`),
  modelInfo: () => request<ModelInfo>("GET", "/model-info"),

  // safety
  report: (extra: { name: string; ingredient?: string }[] = [], live = false) =>
    request<InteractionReport>("POST", "/interactions/report", { extra, live }),

  notifications: () => request<Notification[]>("GET", "/notifications"),
  readAllNotifications: () => request<{ ok: true }>("POST", "/notifications/read-all"),
  activity: () => request<Activity[]>("GET", "/activity"),
};

export type Warning = { title?: string; text: string; kind?: string };
