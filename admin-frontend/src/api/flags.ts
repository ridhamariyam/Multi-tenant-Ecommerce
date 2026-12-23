import { request } from "./client";

/**
 * Platform feature flags: parked features (Shiprocket, AI studio) stay in the
 * code but are switched off for everyone until the operator turns them on.
 * The API refuses their endpoints with FEATURE_DISABLED; the console only hides them.
 */
export interface PlatformFlags {
  shiprocket: boolean;
  ai_studio: boolean;
  whatsapp_api?: boolean;
  sms_otp?: boolean;
  video_uploads?: boolean;
  free_domains?: boolean;
  razorpay_oauth?: boolean;
  referrals?: boolean;
  partners?: boolean;
  /** Ordering on WhatsApp (product-page button, WhatsApp orders): hidden for every client while off. */
  whatsapp_orders?: boolean;
  /** Extras paid for on top of the plan (product feed, email campaigns): hidden until they can be billed. */
  paid_extras?: boolean;
  /** Anyone can register a store on the website. Off: new clients come only through a private link. */
  public_signup?: boolean;
  /** Create a client and send them a private link. */
  client_links?: boolean;
  /** Expiry dates and reminders for own domains. */
  domain_reminders?: boolean;
  /** The owner's evening summary, GST invoices numbered in order, and the owner's assistant (Pro). */
  daily_summary?: boolean;
  gst_invoices?: boolean;
  assistant?: boolean;
  /** Announced as "Launching soon", included in Pro. One setting each; gone once the feature is on. */
  whatsapp_api_soon?: boolean;
  assistant_soon?: boolean;
  /** Small, Medium and Large Custom prices on the website. */
  custom_prices?: boolean;
}
export type PlatformFlag = keyof PlatformFlags;

export const getPlatformFlags = () => request<PlatformFlags>("/platform/flags", { auth: false });
