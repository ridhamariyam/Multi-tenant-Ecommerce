import { request } from "./client";

/** Prices are integer paise and final (plus the platform's plan tax, 0% by default). null limit = unlimited. */
export interface Plan {
  code: string;
  name: string;
  monthly_price: number;
  yearly_price: number;
  setup_fee: number; // once, with the first payment
  currency: string;
  product_limit: number | null;
  staff_limit: number | null;
  published_look_limit: number | null;
  monthly_message_quota: number;
  monthly_ai_images: number;
  features: Record<string, boolean>;
  is_active: boolean;
  is_public: boolean;
}

export interface FeatureInfo {
  key: string;
  label: string;
  description: string;
}

export interface LimitUsage {
  key: "products" | "staff" | "published_looks" | "messages" | "ai_images";
  label: string;
  used: number;
  limit: number | null;
}

export interface Billing {
  plan: Plan | null;
  effective_plan: Plan | null;
  subscription: {
    status: "TRIALING" | "ACTIVE" | "PAST_DUE" | "CANCELLED";
    billing_provider: string;
    current_period_start: string;
    current_period_end: string;
    cancel_at_period_end: boolean;
    trial_used: boolean;
    lapsed: boolean;
    billing_period: "monthly" | "yearly";
    setup_fee_paid: boolean;
  } | null;
  usage: Record<LimitUsage["key"], number>;
  limits: LimitUsage[];
  features: FeatureInfo[];
  plans: Plan[];
  online_billing: boolean;
  /** The storefront is closed to shoppers until the brand pays. */
  paused: boolean;
  trial_ends_at: string | null;
  trial_days_left: number | null;
  /** Tax added to plan prices, as a decimal string ("0.00" = prices are final). */
  tax_percent: string;
}

export interface BillingCheckout {
  subscription_id: string;
  key_id: string;
  plan_code: string;
  plan_name: string;
  amount: number; // what is charged (incl. any plan tax)
  amount_before_tax: number;
  currency: string;
  trial_days: number;
  first_charge_at: string | null;
}

export const getBilling = () => request<Billing>("/brand/billing");
export const startCheckout = (planCode: string) =>
  request<BillingCheckout>("/brand/billing/checkout", { method: "POST", body: { plan_code: planCode } });
export const confirmCheckout = (body: { razorpay_payment_id: string; razorpay_subscription_id: string; razorpay_signature: string }) =>
  request<Billing>("/brand/billing/confirm", { method: "POST", body });
export const cancelSubscription = () => request<Billing>("/brand/billing/cancel", { method: "POST" });

// Platform operators.
export type PlanTerms = Pick<
  Plan,
  | "monthly_price" | "yearly_price" | "setup_fee" | "product_limit" | "staff_limit" | "published_look_limit"
  | "monthly_message_quota" | "monthly_ai_images" | "features"
>;
export interface PlatformSettings {
  trial_days: number;
  plan_tax_percent: string;
}

export const listPlans = () => request<Plan[]>("/platform/admin/plans", { session: "platform" });
export const listPlanFeatures = () => request<FeatureInfo[]>("/platform/admin/features", { session: "platform" });
export const savePlan = (code: string, body: PlanTerms & { name: string; is_active: boolean; is_public: boolean }) =>
  request<Plan>(`/platform/admin/plans/${encodeURIComponent(code)}`, { method: "PUT", body, session: "platform" });
export const assignPlan = (brandId: string, planCode: string, billingPeriod: "monthly" | "yearly" = "monthly") =>
  request<Plan>(`/platform/admin/brands/${encodeURIComponent(brandId)}/plan`, {
    method: "PUT",
    body: { plan_code: planCode, billing_period: billingPeriod },
    session: "platform",
  });
export const getCustomTerms = (brandId: string) =>
  request<Plan | null>(`/platform/admin/brands/${encodeURIComponent(brandId)}/custom-terms`, { session: "platform" });
export const saveCustomTerms = (brandId: string, body: PlanTerms & { note?: string | null }) =>
  request<Plan>(`/platform/admin/brands/${encodeURIComponent(brandId)}/custom-terms`, { method: "PUT", body, session: "platform" });
export const getPlatformSettings = () => request<PlatformSettings>("/platform/admin/settings", { session: "platform" });
export const savePlatformSettings = (body: PlatformSettings) =>
  request<PlatformSettings>("/platform/admin/settings", { method: "PUT", body, session: "platform" });
