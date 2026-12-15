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
  chronicConditions: string[];
  medicalHistory: string;
  hasPhoto: boolean;
}

export interface Medication {
  id: number;
  slots?: { slot: string; time: string; qty: number }[];
  reminders?: boolean;
  prescription_item_id?: number | null;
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
  price_source?: string;
  price_updated?: string;
  unit_price?: number | null;
  unit?: string | null;
  is_demo?: boolean;
  /** DGDA registry status: verified only with a registry reference */
  dgda_status?: VerificationStatus;
  dgda_ref?: string;
  dgda_checked_at?: string;
  /** "hf-abm" (HF catalogue), "oushodh", "demo", "admin" ... */
  data_source?: string;
  /** date_unknown: the source gives no price date; outdated: older than 180 days */
  price_status?: "date_unknown" | "outdated" | "dated";
  /** original: as imported; scraped_update: price updated from a verified MedEx page; scraped_new: added from MedEx */
  data_status?: CatalogueDataStatus;
  last_price_update?: string;
  last_scrape_attempt?: string;
  last_scrape_result?: string;
}

export type CatalogueDataStatus = "original" | "scraped_update" | "scraped_new";

export type VerificationStatus = "unverified" | "possible_match" | "verified_registry" | "not_matched" | "listed_oushodh";

export interface ProductIngredient {
  position: number;
  name: string;
  generic_id: number | null;
  salt: string;
  strength_value: number | null;
  strength_unit: string;
  per: string;
  /** how this ingredient is matched to the interaction database (DDInter 2.0) */
  interaction_data: { status: "exact" | "normalized" | "synonym" | "candidate" | "unmatched" | "not_mapped"; accepted: boolean;
    ddinter_name: string; suggestion: string; method: string };
}

export interface Provenance {
  source: string; name: string; license: string; url: string; note: string; record_id: string;
  retrieved_at: string; imported_at: string;
}

/** A generic monograph from the imported dataset. Empty string = not in the data source. */
export interface GenericMonograph {
  id: number;
  name: string;
  drug_class: string;
  therapeutic_class: string;
  indication: string;
  indication_text: string;
  pharmacology: string;
  side_effects: string;
  precautions: string;
  contraindications: string;
  interactions: string;
  pregnancy: string;
  storage: string;
  source: string;
}

export interface CatalogDetail extends CatalogItem {
  generics: GenericMonograph[];
  missing_generics: string[];
  live_info?: unknown;
  ingredients?: ProductIngredient[];
  provenance?: Provenance;
  verification?: { status: VerificationStatus; label: string; ref: string; checked_at: string };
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

export type Severity = "high" | "moderate" | "ungraded" | "low" | "duplicate" | "class_duplicate" | "documented" | "unknown";

/** One interaction record behind a result, with its source (admin record, DDInter 2.0 local or live). */
export interface InteractionRecord {
  pair: string; severity: string; level_raw: string; source: string; license: string; source_url: string;
  mechanism: string; management: string; external_id: string; verified_at: string;
}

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
  a_origin?: string;
  b_origin?: string;
  /** where the grade came from: verified database, monograph mention, model estimate, duplicate rule, or nothing */
  basis?: "verified" | "documented" | "predicted" | "rule" | "none";
  /** both medicines are in this drug class (from imported monographs) */
  same_class?: string;
  records?: InteractionRecord[];
  /** different sources grade the same pair differently: every record is shown */
  conflict?: boolean;
  /** ingredients whose match to the interaction database is uncertain or missing */
  mapping_uncertain?: string[];
  /** external sources that didn't answer during this check */
  sources_unavailable?: string[];
  /** plain-language result for patients (backend/app/risk.py): never a probability */
  assessment?: RiskAssessment;
}

export type RiskLevel = "high" | "medium" | "low" | "unknown";

export interface RiskAssessment {
  risk: RiskLevel;
  /** 0 unknown, 1 low, 2 medium, 3 high: a severity step, not a percentage */
  level: number;
  reason: string;
  reason_kind: "duplicate" | "interaction" | "same_class" | "label" | "none_recorded" | "no_data" | "enzyme";
  /** plain-language mechanism from the U.S. FDA liver-enzyme table, one line per direction (may be empty) */
  why?: string[];
  enzyme_evidence?: string[];
  /** fixed vocabulary, only when the pair's source text mentions it */
  risks: string[];
  next_step: string;
  same_class: string | null;
  class_evidence: string | null;
  class_note: string | null;
  basis: string;
}

export interface DoseCheck {
  ingredient: string;
  total_mg: number;
  limit_mg: number;
  over: boolean;
  source: string;
  note: string;
  parts: { name: string; origin: string; mg_per_day: number }[];
}

export interface FoodRecord {
  id: number;
  ingredient: string;
  food: string;
  severity: "high" | "moderate" | "low";
  advice: string;
  source: string;
  medicine?: string;
}

export interface SafetyWarning {
  kind: "allergy" | "condition" | string;
  brand?: string;
  severity?: string;
  text: string;
}

export interface InteractionReport {
  connected: boolean;
  /** every distinct medicine sent (medicines = the ones that could be checked) */
  total?: number;
  medicines: { name: string; source: string; origin?: string }[];
  checked_at?: string;
  unmatched: string[];
  truncated: boolean;
  /** the same medicine appears in more than one list (could be taken twice) */
  repeats?: { name: string; origins: string[] }[];
  pairs: InteractionPair[];
  safety: SafetyWarning[];
  counts: Record<Severity, number>;
  /** total daily dose per ingredient, only where a published limit with a source exists */
  dose_checks?: DoseCheck[];
  /** ingredients whose daily total could be worked out but have no limit data */
  dose_no_limit?: string[];
  food?: FoodRecord[];
  /** risks that add up across several medicines (e.g. "triple whammy"), each with its published source */
  combinations?: ComboFinding[];
  level: "high" | "moderate" | "low" | "none";
  live_checked: boolean;
}

export interface ComboFinding {
  id: string;
  title: string;
  severity: "high" | "moderate";
  risk: string;
  next_step: string;
  members: { group: string; medicines: string[]; evidence?: { medicine: string; ingredient: string; url: string }[] }[];
  medicines: string[];
  source: string;
  url: string;
  more_urls?: string[];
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

export type Slot = "morning" | "noon" | "evening" | "night";
export type Pattern = Record<Slot, number>;

/** One medicine line on the review screen / in a confirmed prescription. null = not specified. */
export interface DraftItem {
  id?: number;
  position?: number;
  raw_text: string;
  name: string;
  product_id: number | null;
  generic: string;
  strength: string;
  form: string;
  dose: string;
  frequency: string;
  pattern: Pattern | null;
  duration_text: string;
  duration_days: number | null;
  meal: "" | "before" | "after";
  instructions: string;
  uncertain: boolean;
  matched?: boolean;
  /** a catalogue brand close to a misread name, applied only if the patient accepts it */
  suggestion?: { name: string; product_id: number; generic: string; form: string; strength: string } | null;
}

export interface Draft {
  record_id: number;
  title: string;
  rx_date: string;
  doctor: string;
  patient_name: string;
  engine: string;
  status: string;
  message: string;
  items: DraftItem[];
}

export interface ItemCost {
  estimate: number | null;
  reason: string | null;
  unit_price?: number | null;
  unit?: string | null;
  per_day?: number;
  quantity?: number;
  product?: CatalogItem | null;
}

export interface PrescriptionItem extends DraftItem {
  id: number;
  cost: ItemCost;
  start: string;
  end: string;
}

export interface PrescriptionSummary {
  id: number;
  record_id: number | null;
  title: string;
  doctor: string;
  patient_name: string;
  rx_date: string;
  notes: string;
  source: string;
  created: string;
  item_count: number;
  medicines?: string[];
  uncertain?: number;
  has_file?: boolean;
}

export interface PrescriptionDetail extends PrescriptionSummary {
  items: PrescriptionItem[];
  cost_total: number | null;
  cost_priced: number;
  record?: { id: number; file: string; has_file: boolean } | null;
}

export interface PendingRecord {
  record_id: number;
  title: string;
  date: string;
  file: string;
  status: string;
  found: number;
}

export interface PrescriptionList {
  prescriptions: PrescriptionSummary[];
  pending: PendingRecord[];
}

export interface ScheduledDose {
  medication_id: number;
  name: string;
  strength: string;
  dose: string;
  slot: Slot;
  time: string;
  qty: number;
  status: "taken" | "missed" | "snoozed" | null;
  snooze_until: string;
  reminders: boolean;
  course: { day: number; total: number; pct: number } | null;
}

export interface ScheduleResponse {
  date: string;
  doses: ScheduledDose[];
  unscheduled: (Medication & { course: ScheduledDose["course"] })[];
  summary: { total: number; taken: number; missed: number; pending: number };
}

export interface DoseHistory {
  days: number;
  logs: { id: number; medication_id: number; name: string; date: string; slot: Slot; status: string; at: string }[];
  summary: { taken: number; missed: number; adherence: number | null };
}

/** GET /api/doses/calendar: what the patient recorded, day by day, for one month. */
export interface DoseCalendarItem { medication_id: number; name: string; strength: string; slot: Slot; status: "taken" | "missed"; at: string }
export interface DoseCalendarDay { taken: number; missed: number; items: DoseCalendarItem[] }
export interface DoseCalendar {
  month: string;
  days: Record<string, DoseCalendarDay>;
  streak: number;
  summary: { taken: number; missed: number; days_recorded: number; days_all_taken: number; adherence: number | null };
}

export interface LabelSection { key: string; title: string; text: string }

export interface OpenFdaLabel {
  generic: string;
  found: boolean;
  sections: LabelSection[];
  brand_names?: string[];
  source: string;
  dailymed_link?: string | null;
}

export interface MedicineInfo {
  name: string;
  monograph: GenericMonograph | null;
  label: OpenFdaLabel | null;
  products: CatalogItem[];
  /** recorded food/drink interactions (with source) */
  food?: FoodRecord[];
  /** sentences from the FDA label that mention food, meals, alcohol … (quoted) */
  label_food?: string[];
  /** set when the text typed was a brand name: the catalogue products and the generic(s) they contain */
  brand?: { query: string; brand: string; generics: string[];
    products: { id: number; generic: string; strength?: string | null; form?: string | null; maker?: string | null }[] } | null;
  /** the separate ingredients when `name` is a combination ("Paracetamol + Caffeine") */
  ingredients?: string[];
}

export interface ModelStatus { connected: boolean; note: string }

export interface ModelInfoResponse {
  models: Record<string, ModelStatus>;
  live_apis: Record<string, { name: string; provider: string; connected: boolean; tier?: string; capabilities?: string[] }>;
  database: { products: number; demo_products: number; generics: number; interaction_records: number };
  note: string;
}

export interface AssistantFact { kind: string; title: string; text: string; source: string; url?: string }

export interface AssistantAnswer {
  configured: boolean;
  records: AssistantFact[];
  explanation: string | null;
  message?: string;
  engine?: string;
  label?: string;
  lang?: "en" | "bn";
  retry?: boolean;      // the AI service was busy: asking again may work
}

export interface PriceLine {
  name: string;
  strength: string;
  product: CatalogItem | null;
  unit_price: number | null;
  unit: string | null;
  per_day: number | null;
  duration_days: number | null;
  quantity: number | null;
  quantity_source: "prescription" | "entered" | null;
  estimate: number | null;
  reason: string | null;
  cheapest: { product: CatalogItem; unit_price: number; estimate: number | null; saving: number | null } | null;
  /** "tablet/capsule" or a bottle label such as "100 ml bottle" */
  quantity_unit: string | null;
  /** several catalogue products fit the written name; the patient picks one (never chosen automatically) */
  candidates: (CatalogItem & { unit_price: number | null; price_unit: string | null })[] | null;
  quote: PriceQuote | null;
  data_status: "available" | "stale" | "unavailable" | "ambiguous";
  /** MedEx adapter state: not_authorized (default), fresh, cached, stale, mismatch, unreachable ... */
  price_source_status: string | null;
  /** the smallest listed pack (strip or pack) of a per-tablet product, offered as a one-click quantity */
  pack: { size: number; label: "strip" | "pack"; price: number } | null;
}

export interface PriceQuote {
  medicine_name: string; brand_name: string; generic_name: string; strength: string; dosage_form: string;
  manufacturer: string; listed_price: number | null; price_unit: string | null; pack_price: number | null;
  package: string; source: string; source_url: string; fetched_at: string; last_updated: string;
  data_status: string; currency: "BDT"; price_type: "listed";
}

export interface PriceEstimate {
  items: PriceLine[];
  total: number | null;
  priced: number;
  count: number;
  cheapest_total: number | null;
  saving: number | null;
  demo: boolean;
  note: string;
  disclaimer: string;
  unpriced: string[];
  /** a listed price is known, only the quantity is missing */
  needs_quantity?: string[];
  /** no listed price for these */
  no_price?: string[];
}

export interface PriceRequestItem {
  name: string;
  strength?: string;
  product_id?: number | null;
  pattern?: Pattern | null;
  duration_days?: number | null;
  quantity?: number | null;
  form?: string;
  dose?: string;
  generic?: string;
}

/** One medicine in POST /api/reminders, typed by name (no prescription or catalogue match needed). */
export interface NewReminder {
  name: string;
  strength?: string;
  slots: { slot: Slot; time: string; qty: number }[];
  /** number of days from `today`; leave out for every day until turned off */
  days?: number;
  /** the patient's local date, YYYY-MM-DD */
  today?: string;
}
