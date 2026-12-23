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
  /** Photos per product. */
  photo_limit?: number | null;
  staff_limit: number | null;
  monthly_message_quota: number;
  monthly_ai_images: number;
  /** Soft: orders over it are still accepted; null = unlimited. */
  monthly_order_limit: number | null;
  features: Record<string, boolean>;
  is_active: boolean;
  is_public: boolean;
}

export interface FeatureInfo {
  key: string;
  label: string;
  description: string;
  /** "plan": part of a plan; "extra": switched on per Custom client. */
  group?: "plan" | "extra";
}

export interface LimitUsage {
  key: "products" | "photos" | "staff" | "messages" | "ai_images" | "orders";
  label: string;
  used: number;
  limit: number | null;
  /** Never enforced: going over shows an upgrade banner instead. */
  soft: boolean;
}

/** The brand took more orders this month than its plan includes (all were accepted). */
export interface OrderLimitNotice {
  used: number;
  limit: number;
  plan_name: string | null;
  upgrade_plan: string | null;
  upgrade_plan_name: string | null;
}

/** What the next plan payment will charge (the server's quote: tax and any unpaid setup fee included). */
export interface NextPayment {
  plan_code: string;
  billing_period: "monthly" | "yearly";
  subscription_amount: number;
  setup_fee: number;
  tax: number;
  total: number;
  due_at: string | null;
}

/** Before the first payment: the plan chosen at sign-up, and what each plan and period charges today. */
export interface PlanChoice {
  plan_code: string;
  billing_period: "monthly" | "yearly";
  options: NextPayment[];
}

/** A payment to make now. "first": the store was opened before its first payment. "autopay_failed": Razorpay is still
 * retrying, so nothing may be paid; "autopay_stopped": it has given up. */
export interface PaymentDue {
  kind: "first" | "soon" | "late" | "autopay_failed" | "autopay_stopped";
  due_at: string | null;
  /** Null: the store does not pause by itself. */
  pauses_at: string | null;
  /** Marked "never pause automatically": never suggest the store will close. */
  never_pauses?: boolean;
}

/** Something the plan can have more of, on its own bill. Prices in paise, from the server. */
export interface ExtraItem {
  key: string; name: string; text: string; most: number; quantity: number;
  /** What the next period will have (0: it ends with this one). */
  next_quantity: number;
  paid_until: string | null; offered: boolean;
}
export interface BoughtOnce {
  domain: { included: boolean; price: number; note: string };
  level: string; level_name: string;
  levels: { key: string; name: string; description: string; amount: number }[];
}
export type PlanChange = { upgrade: "monthly" | "yearly" } | { extras: Record<string, number> };
export interface ChangePreview {
  kind: "extras" | "upgrade"; plan_name: string; billing_period: "monthly" | "yearly"; lines: { label: string; amount: number }[];
  credit: number; tax: number; pay_now: number; recurring: number; next_at: string; needs_approval: boolean;
}

export interface Billing {
  /** Null while extras are switched off for everyone. */
  extras?: { items: ExtraItem[]; price: number; basic_limit: boolean } | null;
  once?: BoughtOnce | null;
  domain_notices?: { title: string; text: string }[];
  /** Null when nothing is owed now. */
  payment_due?: PaymentDue | null;
  /** Null once anything is paid. */
  plan_choice?: PlanChoice | null;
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
  /** Billed by hand, setup fee paid, first month due after the review: being built. */
  in_setup?: boolean;
  /** Registered, nothing paid: the dashboard is open, the store private, with no deadline. */
  not_paid_yet?: boolean;
  /** The platform's demo store: no billing, no limits, never paused. */
  exempt?: boolean;
  /** Basic terms (none of Pro's tools): the simple console, Pro screens locked. */
  is_basic?: boolean;
  /** Features this store has now (plan, per-store switches, minus anything not offered). */
  enabled_features?: string[];
  /** Ecommee's support WhatsApp number, digits with country code. */
  support_whatsapp?: string;
  /** The Ecommee team paused the store (a missed payment). */
  paused_by_team?: boolean;
  trial_ends_at: string | null;
  trial_days_left: number | null;
  /** Tax added to plan prices, as a decimal string ("0.00" = prices are final). */
  tax_percent: string;
  packs: Pack[];
  next_payment?: NextPayment | null;
  /** The first charge of moving up to Pro: plan, tax and the setup-fee difference. */
  upgrade?: NextPayment | null;
  /** Off: Basic merchants ask the team on WhatsApp to move to Pro. */
  self_upgrade?: boolean;
  /** False while the store is in setup (before the client's review): no plan or pack can be paid yet. */
  checkout_open?: boolean;
  /** The first month was paid at sign-up with the setup fee; it starts when the store goes live. */
  first_month_prepaid?: boolean;
  /** When the next payment for the current plan opens; set while a paid period has more than a few days left. */
  payment_opens_at?: string | null;
  /** Unused prepaid credits by kind; they never expire. */
  pack_credits: { message: number; ai_image: number };
  order_limit?: OrderLimitNotice | null;
}

export interface Pack {
  code: string;
  label: string;
  kind: "message" | "ai_image";
  credits: number;
  price: number; // paise, final
}

export interface PackCheckout {
  order_id: string;
  key_id: string;
  amount: number;
  currency: string;
  pack_code: string;
  label: string;
}

export interface BrandUsage {
  brand_id: string;
  brand_name: string;
  plan: string | null;
  status: string | null;
  /** "exempt", "in setup", "paused", "not paid yet" or null. */
  stage?: string | null;
  period: string;
  messages_used: number;
  messages_allowance: number | null;
  ai_images_used: number;
  ai_images_allowance: number | null;
  message_pack_credits: number;
  ai_image_pack_credits: number;
}

export interface BillingCheckout {
  subscription_id: string;
  key_id: string;
  plan_code: string;
  plan_name: string;
  amount: number; // the plan's price per period (incl. any plan tax)
  amount_before_tax: number;
  setup_fee?: number; // one-time, on the first payment only (0 once paid)
  first_charge?: number; // amount + setup_fee
  billing_period?: "monthly" | "yearly";
  currency: string;
  trial_days: number;
  first_charge_at: string | null;
}

/** Before the store is open: one payment for the first period, which starts at go-live. */
export type FirstPeriodCheckout = Pick<PackCheckout, "order_id" | "key_id" | "amount" | "label">;

export const getBilling = () => request<Billing>("/brand/billing");

export interface Referral {
  brand_name: string;
  status: "signed_up" | "earned" | "given";
  signed_up_at: string;
  given_at: string | null;
  given_how: "extended" | "refunded" | null;
}
export interface Referrals {
  code: string;
  link: string;
  free_months: number;
  referrals: Referral[];
}
export const getReferrals = () => request<Referrals>("/brand/referrals");
export const choosePlan = (plan_code: string, billing_period: "monthly" | "yearly") =>
  request<Billing>("/brand/billing/plan-choice", { method: "PUT", body: { plan_code, billing_period } });
export const startCheckout = (planCode: string, billingPeriod?: "monthly" | "yearly") =>
  request<BillingCheckout | FirstPeriodCheckout>("/brand/billing/checkout", {
    method: "POST",
    body: billingPeriod ? { plan_code: planCode, billing_period: billingPeriod } : { plan_code: planCode },
  });
export const confirmCheckout = (body: { razorpay_payment_id: string; razorpay_subscription_id: string; razorpay_signature: string }) =>
  request<Billing>("/brand/billing/confirm", { method: "POST", body });
export const startPackCheckout = (code: string) =>
  request<PackCheckout>(`/brand/billing/packs/${encodeURIComponent(code)}/checkout`, { method: "POST" });
export const confirmPack = (body: { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }) =>
  request<Billing>("/brand/billing/packs/confirm", { method: "POST", body });
/** Sign-up: the one-time setup fee on its own (the plan is paid after the client's review). */
/** The sign-up payment: the one-time setup fee and the first month (or year) together. */
export const startSetupFeeCheckout = (planCode: string, billingPeriod: "monthly" | "yearly" = "monthly") =>
  request<PackCheckout>("/brand/billing/setup-fee/checkout", { method: "POST", body: { plan_code: planCode, billing_period: billingPeriod } });
export const confirmSetupFee = (body: { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }) =>
  request<Billing>("/brand/billing/setup-fee/confirm", { method: "POST", body });
export const platformUsage = () => request<BrandUsage[]>("/platform/admin/usage", { session: "platform" });
export const previewChange = (change: PlanChange) => request<ChangePreview>("/brand/billing/change/preview", { method: "POST", body: change });
export const startChange = (change: PlanChange, shown: { pay_now: number; recurring: number }) =>
  request<{ checkout: { subscription_id: string; key_id: string; plan_name: string } | null; billing: Billing | null }>("/brand/billing/change", { method: "POST", body: { ...change, ...shown } });
export const cancelSubscription = () => request<Billing>("/brand/billing/cancel", { method: "POST" });
export const keepSubscription = () => request<Billing>("/brand/billing/resume", { method: "POST" });

// Platform operators.
export type PlanTerms = Pick<
  Plan,
  | "monthly_price" | "yearly_price" | "setup_fee" | "product_limit" | "staff_limit"
  | "monthly_message_quota" | "monthly_ai_images" | "monthly_order_limit" | "features"
>;
export interface PlatformSettings {
  plan_tax_percent: string;
  /** Salesperson commission per client payment, paise (first 12 months). */
  default_commission?: number;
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
export interface ManualPaymentInput {
  kind: "plan" | "setup_fee";
  plan_code: string;
  billing_period: "monthly" | "yearly";
  /** Paise received. */
  amount: number;
  paid_at: string;
  reference: string;
  note?: string | null;
}
export interface RecordedPayment {
  id: string;
  kind: string;
  receipt_number: string;
  plan_code: string | null;
  billing_period: string | null;
  period_end: string | null;
  amount: number;
}
/** Operator: a plan payment or setup fee received outside online checkout; a plan payment activates or extends the plan. */
export const recordPayment = (brandId: string, input: ManualPaymentInput) =>
  request<RecordedPayment>(`/platform/admin/brands/${encodeURIComponent(brandId)}/payments`, {
    method: "POST",
    body: input,
    session: "platform",
  });
export const getCustomTerms = (brandId: string) =>
  request<Plan | null>(`/platform/admin/brands/${encodeURIComponent(brandId)}/custom-terms`, { session: "platform" });
export const saveCustomTerms = (brandId: string, body: PlanTerms & { note?: string | null }) =>
  request<Plan>(`/platform/admin/brands/${encodeURIComponent(brandId)}/custom-terms`, { method: "PUT", body, session: "platform" });
export const getPlatformSettings = () => request<PlatformSettings>("/platform/admin/settings", { session: "platform" });
export const savePlatformSettings = (body: PlatformSettings) =>
  request<PlatformSettings>("/platform/admin/settings", { method: "PUT", body, session: "platform" });
