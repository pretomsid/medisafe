"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Skeleton } from "@/components/ui/feedback";

/** Medicine information now lives in Medicine search; old links (/app/medicine-info/?name=…) are sent there. */
function Redirect() {
  const params = useSearchParams();
  const router = useRouter();
  useEffect(() => {
    const name = (params.get("name") || "").trim();
    router.replace(name ? `/app/search/?q=${encodeURIComponent(name)}` : "/app/search/");
  }, [params, router]);
  return <Skeleton className="h-52 rounded-[2rem]" />;
}

export default function MedicineInfoPage() {
  return <Suspense fallback={<Skeleton className="h-52 rounded-[2rem]" />}><Redirect /></Suspense>;
}
