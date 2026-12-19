import { request } from "./client";

export type ApplicationStatus = "DRAFT" | "SUBMITTED" | "CHANGES_REQUESTED" | "LIVE";

export interface SignupProduct { name: string; price: number | string; photo_url: string; category: string }
export interface Answers {
  shop?: { town?: string; instagram?: string };
  look?: { logo_url?: string; color?: string; tagline?: string; about?: string };
  catalogue?: { categories?: string[]; products?: SignupProduct[] };
  delivery?: {
    area?: string; charge?: number | string; days?: string; cod?: boolean; returns?: string;
    address?: string; support_whatsapp?: string; razorpay_ready?: boolean;
  };
}

export interface Application {
  status: ApplicationStatus;
  answers: Answers;
  plan_code: "BASIC" | "PRO" | null;
  billing_period: "monthly" | "yearly";
  review_note: string | null;
  submitted_at: string | null;
  live_at: string | null;
  missing: string[];
  product_limit: number;
  /** The plan is paid: sending again after changes needs no second payment. */
  paid?: boolean;
}

/** The open brand's sign-up, or null when it did not sign up on ecommee.online. */
export const getApplication = () => request<Application | null>("/brand/application");
export const saveApplication = (body: { answers?: Answers; plan_code?: string; billing_period?: string }) =>
  request<Application>("/brand/application", { method: "PUT", body: { answers: {}, ...body } });
export const submitApplication = () => request<Application>("/brand/application/submit", { method: "POST" });

/** Upload a picture for the store (logo, product photo); returns its URL. */
export function uploadPicture(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<{ url: string }>("/catalogue/images/upload", { method: "POST", formData: form });
}

/** Only a real sign-up record counts (anything else means the brand did not sign up here). */
export const isApplication = (value: unknown): value is Application =>
  !!value && typeof value === "object" && !Array.isArray(value) && typeof (value as Application).status === "string";
