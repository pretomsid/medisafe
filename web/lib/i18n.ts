"use client";

import { useCallback, useSyncExternalStore } from "react";

/**
 * Small, hand-written dictionary for fixed UI strings that matter most for safety: schedule slots,
 * severity labels and disclaimers. Medicine content is never machine-translated.
 */
export type Lang = "en" | "bn";

const DICT = {
  morning: { en: "Morning", bn: "সকাল" },
  noon: { en: "Noon", bn: "দুপুর" },
  evening: { en: "Evening", bn: "সন্ধ্যা" },
  night: { en: "Night", bn: "রাত" },
  beforeMeal: { en: "Before meal", bn: "খাবারের আগে" },
  afterMeal: { en: "After meal", bn: "খাবারের পরে" },
  taken: { en: "Taken", bn: "খেয়েছি" },
  missed: { en: "Missed", bn: "বাদ পড়েছে" },
  high: { en: "High risk", bn: "উচ্চ ঝুঁকি" },
  moderate: { en: "Moderate", bn: "মাঝারি" },
  low: { en: "Low", bn: "কম" },
  unknown: { en: "No data", bn: "তথ্য নেই" },
  durationMissing: { en: "Duration not specified in prescription.", bn: "প্রেসক্রিপশনে কতদিন খেতে হবে তা লেখা নেই।" },
  noInteraction: {
    en: "No known interaction was identified in the available database. This does not guarantee that the combination is completely safe.",
    bn: "উপলব্ধ ডেটাবেসে কোনো পরিচিত মিথস্ক্রিয়া পাওয়া যায়নি। এর মানে এই নয় যে এই ওষুধগুলো একসাথে খাওয়া সম্পূর্ণ নিরাপদ।",
  },
  disclaimer: {
    en: "MediSafe is for information only and does not replace your doctor or pharmacist. Do not start, stop or change a medicine without asking them.",
    bn: "MediSafe শুধু তথ্যের জন্য; এটি ডাক্তার বা ফার্মাসিস্টের বিকল্প নয়। তাঁদের জিজ্ঞেস না করে কোনো ওষুধ শুরু, বন্ধ বা পরিবর্তন করবেন না।",
  },
} satisfies Record<string, Record<Lang, string>>;

export type Key = keyof typeof DICT;

const KEY = "medisafe.lang";
const listeners = new Set<() => void>();
const read = (): Lang => (typeof localStorage !== "undefined" && localStorage.getItem(KEY) === "bn" ? "bn" : "en");

export function useLang(): [Lang, (l: Lang) => void] {
  const lang = useSyncExternalStore(
    (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
    read,
    () => "en" as Lang,
  );
  const set = useCallback((l: Lang) => {
    localStorage.setItem(KEY, l);
    listeners.forEach((f) => f());
  }, []);
  return [lang, set];
}

export function useT() {
  const [lang] = useLang();
  return (k: Key) => DICT[k][lang];
}
