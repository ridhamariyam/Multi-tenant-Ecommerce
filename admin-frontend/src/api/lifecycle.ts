import { request } from "./client";

export type Stage = "REGISTERED" | "SETUP_FEE_PAID" | "IN_SETUP" | "REVIEW" | "FIRST_PAYMENT" | "LIVE";

export interface StageInfo {
  stage: Stage;
  stage_label: string;
  stages: { key: Stage; label: string }[];
  setup_started_at: string | null;
  setup_deadline: string | null;
  deadline_days_left: number | null;
  free_revisions: number;
  revisions_used: number;
  review_at: string | null;
  first_paid_at: string | null;
  live_at: string | null;
  build_price: number | null;
  /** The build day by day, with the expected live date (null before payment and once live). */
  timeline?: Timeline | null;
}

export interface Timeline {
  expected_live: string; late_days: number; waiting_for_client: boolean; approved: boolean; ready_to_build: boolean;
  steps: { label: string; from: string; to: string; state: "done" | "now" | "next" }[];
}

export interface ChangeRequest {
  id: string;
  description: string;
  status: "OPEN" | "DONE" | "DECLINED";
  charged: boolean;
  quote_amount: number | null;
  requested_by: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface MerchantLifecycle extends StageInfo {
  preview_url: string | null;
  /** The first month (or year) is paid: waiting for go-live, or already running. */
  first_payment_done?: boolean;
  /** Custom: the rest of the build price, due before going live. */
  build_balance?: number;
  paused: boolean;
  razorpay_connected: boolean;
  razorpay_help_open: boolean;
  domain_request_open: boolean;
  change_requests: ChangeRequest[];
  support_whatsapp: string;
}

export const getLifecycle = () => request<MerchantLifecycle>("/brand/lifecycle");
export const approvePreview = () => request<{ timeline: Timeline | null }>("/brand/approve-preview", { method: "POST" });
export interface ChargeCheckout { order_id: string; key_id: string; amount: number; currency: string; label: string }
export const payOwnDomain = () => request<ChargeCheckout>("/brand/charges/domain", { method: "POST" });
export const payTemplate = (level: string) => request<ChargeCheckout>("/brand/charges/template", { method: "POST", body: { level } });
export const payBuildBalance = () => request<ChargeCheckout>("/brand/charges/build", { method: "POST" });
export const confirmCharge = (paid: { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }) =>
  request<{ paid: boolean }>("/brand/charges/confirm", { method: "POST", body: paid });
export const requestChange = (description: string) =>
  request<ChangeRequest>("/brand/change-requests", { method: "POST", body: { description } });
export const requestRazorpayHelp = (note?: string) =>
  request<{ sent: boolean; new: boolean }>("/brand/help/razorpay", { method: "POST", body: { note: note || null } });
export const requestDomain = (domain: string, note?: string) =>
  request<{ sent: boolean; domain: string }>("/brand/domain-request", { method: "POST", body: { domain, note: note || null } });
