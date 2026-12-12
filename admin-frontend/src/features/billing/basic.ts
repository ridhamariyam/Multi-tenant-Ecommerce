import type { Billing } from "../../api/billing";

/**
 * Basic terms: a known plan with no plan features on (the BASIC plan, or a
 * Custom quote built on Basic). These brands get the simple console.
 * Unknown (billing not loaded, staff without billing access) is not Basic.
 */
export function isBasic(billing: Billing | null): boolean {
  const plan = billing?.effective_plan;
  return !!plan && !Object.values(plan.features).some(Boolean);
}
