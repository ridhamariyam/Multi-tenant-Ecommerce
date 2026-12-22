import { describe, expect, it } from "vitest";
import type { Billing } from "../../api/billing";
import { isBasic } from "./basic";

const withFeatures = (features: Record<string, boolean> | null) =>
  ({ effective_plan: features === null ? null : { code: "X", name: "X", features } }) as unknown as Billing;

describe("isBasic", () => {
  it("is false while the plan is unknown", () => {
    expect(isBasic(null)).toBe(false);
    expect(isBasic(withFeatures(null))).toBe(false);
  });
  it("is true for a plan with every feature off", () => {
    expect(isBasic(withFeatures({ customer_tags: false, team_roles: false }))).toBe(true);
  });
  it("is false once any feature is on", () => {
    expect(isBasic(withFeatures({ customer_tags: false, team_roles: true }))).toBe(false);
  });
});
