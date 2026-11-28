"use client";

import useSWR, { type SWRConfiguration } from "swr";
import { fetcher } from "./api";
import type { Medication, Notification, RecordItem, User } from "./types";

/** GET an API path with caching; pass null to skip. */
export function useApi<T>(path: string | null, opts?: SWRConfiguration<T>) {
  return useSWR<T>(path, fetcher<T>, { revalidateOnFocus: false, ...opts });
}

export const useUser = () => useApi<User>("/user", { shouldRetryOnError: false });
export const useMeds = () => useApi<Medication[]>("/meds");
export const useRecords = () => useApi<RecordItem[]>("/records");
export const useNotifications = () => useApi<Notification[]>("/notifications");
