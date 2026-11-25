import {
  ScanText, BookOpenText, CalendarClock, Scale, ShieldAlert, GitCompareArrows,
  type LucideIcon,
} from "lucide-react";

/** Real numbers from the bundled datasets (backend/instance/medisafe.db). Update if the data is re-imported. */
export const DATA_STATS = [
  { value: "21,712", label: "Medicine brands indexed", note: "DGDA / MedEx catalogue" },
  { value: "50,000+", label: "Verified interaction records", note: "DDInter 2.0" },
  { value: "1,711", label: "Generic monographs", note: "Uses, side effects, precautions" },
];

export const DATA_SOURCES = [
  { name: "DGDA / MedEx", what: "Bangladeshi brands, generics, manufacturers and listed prices (dataset snapshot)" },
  { name: "DDInter 2.0", what: "Curated drug–drug interactions with severity grades" },
  { name: "OpenFDA", what: "U.S. drug label warnings and interaction text (live, optional)" },
  { name: "NIH RxNav", what: "Ingredient name normalisation (live, optional)" },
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
    a: "From the DGDA / MedEx catalogue snapshot bundled with MediSafe. They are listed prices, not live pharmacy prices, and each price shows its source and date.",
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
