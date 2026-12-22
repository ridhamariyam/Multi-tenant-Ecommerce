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
  paused: boolean;
  razorpay_connected: boolean;
  razorpay_help_open: boolean;
  domain_request_open: boolean;
  change_requests: ChangeRequest[];
  support_whatsapp: string;
}

export const getLifecycle = () => request<MerchantLifecycle>("/brand/lifecycle");
export const requestChange = (description: string) =>
  request<ChangeRequest>("/brand/change-requests", { method: "POST", body: { description } });
export const requestRazorpayHelp = (note?: string) =>
  request<{ sent: boolean; new: boolean }>("/brand/help/razorpay", { method: "POST", body: { note: note || null } });
export const requestDomain = (domain: string, note?: string) =>
  request<{ sent: boolean; domain: string }>("/brand/domain-request", { method: "POST", body: { domain, note: note || null } });
