import type { Billing } from "../../api/billing";

/**
 * Basic terms: a known plan with no plan features on (the BASIC plan, or a
 * Custom quote built on Basic). These brands get the simple console.
 * Unknown (billing not loaded, staff without billing access) is not Basic.
 */
export function isBasic(billing: Billing | null): boolean {
  if (billing && typeof billing.is_basic === "boolean") return billing.is_basic;
  const plan = billing?.effective_plan;
  return !!plan && !Object.values(plan.features).some(Boolean);
}

/** GST is for Pro and Custom; a Basic store may add it as its extra. */
export const mayChargeGst = (billing: Billing | null) => !isBasic(billing) || !!billing?.enabled_features?.includes("gst_invoices");

/** Whether the store has `feature` now. Unknown billing (staff without billing access) counts as yes: the API decides. */
export function hasFeature(billing: Billing | null, feature: string): boolean {
  if (!billing) return true;
  if (billing.enabled_features) return billing.enabled_features.includes(feature);
  return Boolean(billing.effective_plan?.features[feature]);
}
