import {
  ScanText, BookOpenText, CalendarClock, Scale, ShieldAlert, GitCompareArrows,
  type LucideIcon,
} from "lucide-react";

/** Real numbers from the bundled datasets (backend/instance/medisafe.db). Update if the data is re-imported. */
export const DATA_STATS = [
  { value: "4", label: "Live medical data services", note: "DDInter, OpenFDA, RxNav, DailyMed" },
  { value: "1+0+1", label: "Local schedule notation understood", note: "You confirm every line" },
  { value: "PDF", label: "Reports for your doctor", note: "Prescription and safety reports" },
];

export const DATA_SOURCES = [
  { name: "DDInter", what: "Drug–drug interaction checker with severity grades (live)" },
  { name: "OpenFDA", what: "U.S. drug labels: uses, side effects, warnings, interactions (live)" },
  { name: "NIH RxNav", what: "Ingredient name normalisation (live)" },
  { name: "DailyMed", what: "Links to full prescribing information (live)" },
];

export type Feature = { icon: LucideIcon; title: string; text: string; points: string[] };

export const FEATURES: Feature[] = [
  {
    icon: ScanText,
    title: "Prescription scanner",
    text: "Upload a photo or PDF. MediSafe reads the medicine names, strength and frequency, and you review every line before anything is saved.",
    points: ["JPG, PNG or PDF up to 10 MB", "Unclear lines are flagged, never guessed", "Type medicines manually any time"],
  },
  {
    icon: BookOpenText,
    title: "Medicine information",
    text: "See the generic name, drug class, uses, common side effects, precautions and storage for each medicine, taken from monographs.",
    points: ["Every section shows its source", "Missing data is marked, not invented"],
  },
  {
    icon: CalendarClock,
    title: "Medicine schedule",
    text: "Turn the prescription into a daily plan for morning, noon, evening and night, then tick off each dose as you take it.",
    points: ["Course progress and history", "Reminders you control"],
  },
  {
    icon: Scale,
    title: "Price comparison",
    text: "Compare brands with the same generic, strength and dosage form, priced per tablet, ml or gram so packs of different sizes compare fairly.",
    points: ["Estimated course cost", "Lowest valid match highlighted"],
  },
  {
    icon: ShieldAlert,
    title: "Interaction checker",
    text: "Combine medicines from several prescriptions and check them against each other, your allergies and your conditions.",
    points: ["High, moderate, low or no data", "No data is never shown as safe"],
  },
  {
    icon: GitCompareArrows,
    title: "Prescription comparison",
    text: "Pick two prescriptions to see what was added, removed or changed in strength, dose, frequency and duration.",
    points: ["Side-by-side changes", "Ask your doctor about any change"],
  },
];

export const STEPS = [
  { title: "Upload your prescription", text: "Take a clear photo or upload a PDF. You can also type the medicines in." },
  { title: "Review detected medicines", text: "Check each line against the original. Fix anything that was misread." },
  { title: "Explore your medicines", text: "Read what each medicine is for, how to take it and what to watch for." },
  { title: "Check prices and interactions", text: "Compare brands and see potential interactions across all your prescriptions." },
];

/** Built-in "Our purpose" text on the About page. Admins can replace it under Admin → Quality → Site text. */
export const ABOUT_PURPOSE = [
  "MediSafe is an AI-assisted medicine and prescription management platform. It reads prescriptions, explains each medicine using published monograph data, compares listed prices of equivalent brands and highlights potential interactions.",
  "It is not a diagnostic or prescribing tool. Every page reminds you to confirm decisions with your doctor or pharmacist, and the app never recommends stopping, starting or switching a medicine.",
  "MediSafe began as a Software Engineering capstone project and is built to be maintainable by a small student team.",
];

/** Built-in FAQ. Admins can replace it under Admin → Quality → Site text. */
export const FAQ = [
  {
    q: "Does MediSafe replace my doctor or pharmacist?",
    a: "No. MediSafe helps you understand your prescriptions. Decisions about starting, stopping or switching a medicine should always be made with your doctor or pharmacist.",
  },
  {
    q: "How accurate is the prescription reading?",
    a: "Printed prescriptions are read well; handwriting is harder. That is why every detected medicine goes through a review screen. Lines MediSafe is unsure about are flagged so you can check them against the original.",
  },
  {
    q: "Where do the prices come from?",
    a: "From MediSafe's medicine catalogue, which is being rebuilt from a new Bangladeshi dataset. Until it's loaded, a small demo catalogue with made-up prices is shown, clearly badged DEMO. Prices are never shown as live pharmacy prices, and each one shows its source and date.",
  },
  {
    q: "If no interaction is found, is the combination safe?",
    a: "Not necessarily. It means no interaction was recorded in the data MediSafe checks. MediSafe never labels a combination as safe.",
  },
  {
    q: "Who can see my prescriptions?",
    a: "Only you. Files are stored privately and served only to your signed-in account. You can delete any prescription, or your whole account and data, from Settings.",
  },
];
