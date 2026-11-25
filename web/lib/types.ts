/** Shapes returned by the Flask API (see backend/app/models.py to_dict()). */

export type Role = "patient" | "admin";

export interface User {
  name: string;
  email: string;
  phone: string;
  dob: string;
  gender: string;
  blood: string;
  height: number | null;
  weight: number | null;
  allergies: string[];
  conditions: string[];
  ecName: string;
  ecPhone: string;
  role?: Role;
}

export interface Medication {
  id: number;
  name: string;
  ingredient: string;
  strength: string;
  dose: string;
  freq: string;
  start: string;
  end: string;
  status: "Current" | "Previous" | "";
}

export interface ExtractedMedicine {
  name: string;
  strength?: string | null;
  dose?: string | null;
  frequency?: string | null;
  duration?: string | null;
  instructions?: string | null;
  raw?: string | null;
  match?: { id: number | null; brand: string | null; generic: string; strength: string | null } | null;
}

export interface Extraction {
  status: "ok" | "error" | "unavailable";
  message?: string;
  doctor?: string | null;
  date?: string | null;
  diagnosis?: string | null;
  medicines?: ExtractedMedicine[];
  imported: boolean;
  engine?: string;
}

export interface RecordItem {
  id: number;
  title: string;
  cat: "Report" | "Prescription";
  date: string;
  file: string;
  note: string;
  extracted: Extraction | null;
}

export interface CatalogItem {
  id: number;
  brand: string;
  generic: string;
  strength: string;
  form: string;
  maker: string;
  type: string;
  price: number | null;
  package: string;
}

export interface CatalogDetail extends CatalogItem {
  generics: { name: string; drug_class: string | null; indication: string | null }[];
  live_info?: unknown;
}

export interface Alternative extends CatalogItem {
  unit_price: number | null;
  unit: string | null;
  comparable: boolean;
  price_diff: number | null;
  reason: string;
  rank: number;
}

export interface AlternativesResponse {
  selected: CatalogItem & { unit_price: number | null; unit: string | null };
  alternatives: Alternative[];
  model: string;
  disclaimer: string;
}

export type Severity = "high" | "moderate" | "low" | "duplicate" | "documented" | "unknown";

export interface InteractionPair {
  a: string;
  b: string;
  category: Severity;
  predicted: string | null;
  verified: string[];
  management: string | null;
  references: { citation: string; source?: string; link?: string | null }[];
  a_source?: string;
  b_source?: string;
}

export interface SafetyWarning {
  kind: string;
  medicine?: string;
  text: string;
}

export interface InteractionReport {
  connected: boolean;
  medicines: { name: string; source: string }[];
  unmatched: string[];
  truncated: boolean;
  pairs: InteractionPair[];
  safety: SafetyWarning[];
  counts: Record<Severity, number>;
  level: "high" | "moderate" | "low" | "none";
  live_checked: boolean;
}

export interface Notification {
  id: number;
  type: string;
  title: string;
  text: string;
  date: string;
  read: boolean;
}

export interface Activity {
  text: string;
  date: string;
}

export interface ModelInfo {
  database: { products: number; generics: number };
  [k: string]: unknown;
}
