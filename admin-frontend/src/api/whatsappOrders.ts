import { blobUrl, request } from "./client";

export type WaStatus = "PENDING" | "CONFIRMED" | "CANCELLED" | "EXPIRED";

export interface WaItem {
  product_id: string;
  variant_id: string;
  product_name: string;
  variant_name: string;
  sku: string;
  quantity: number;
  unit_price: string;
  subtotal: string;
}

export interface WaRequest {
  id: string;
  request_number: string;
  status: WaStatus;
  created_at: string;
  expires_at: string;
  customer_name: string;
  customer_phone: string;
  customer_email: string | null;
  address: { full_name: string; phone: string; address_line_1: string; address_line_2?: string | null; city: string; state: string; postal_code: string; country: string };
  items: WaItem[];
  coupon_code: string | null;
  subtotal: string;
  discount_amount: string;
  shipping_amount: string;
  tax_amount: string;
  total_amount: string;
  message: string;
  has_proof: boolean;
  transaction_reference: string | null;
  received_amount: string | null;
  payment_verified: boolean;
  order_id: string | null;
  order_number: string | null;
  confirmed_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
}

const B = "/admin/whatsapp-orders";
export const listWaRequests = (query: { status?: string; q?: string } = {}) =>
  request<WaRequest[]>(B, { query: Object.fromEntries(Object.entries(query).filter(([, v]) => v)) });
export const getWaRequest = (ref: string) => request<WaRequest>(`${B}/${encodeURIComponent(ref.trim())}`);
export function uploadWaProof(ref: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<WaRequest>(`${B}/${encodeURIComponent(ref)}/proof`, { method: "POST", formData: form });
}
export const waProofUrl = (ref: string) => blobUrl(`${B}/${encodeURIComponent(ref)}/proof`);
export const confirmWaRequest = (ref: string, body: { transaction_reference: string; received_amount: string; payment_verified: boolean }) =>
  request<WaRequest>(`${B}/${encodeURIComponent(ref)}/confirm`, { method: "POST", body });
export const cancelWaRequest = (ref: string, reason: string | null) =>
  request<WaRequest>(`${B}/${encodeURIComponent(ref)}/cancel`, { method: "POST", body: { reason } });
