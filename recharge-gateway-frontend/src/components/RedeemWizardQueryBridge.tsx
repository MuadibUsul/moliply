"use client";

import { useSearchParams } from "next/navigation";
import { RedeemWizard } from "@/components/RedeemWizard";

export function RedeemWizardQueryBridge() {
  const searchParams = useSearchParams();
  const code = searchParams.get("code") || "";
  return <RedeemWizard initialCode={code} />;
}
