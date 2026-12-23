import { request } from "./client";
import type { OrderCheckout } from "./clientLinks";

export type Kind = "order" | "offer";
export interface WhatsAppOverview {
  available: boolean;
  /** The sending account is connected: until then messages wait and nothing goes out. */
  sending: boolean;
  daily_summary_available: boolean;
  settings: { order_updates: boolean; cod_confirmation: boolean; cart_reminders: boolean; daily_summary: boolean };
  messages: {
    balance: number;
    daily_limit: number;
    low_balance: number;
    sent_today: number;
    included: Record<Kind, { total: number; used: number; left: number }>;
    prices: Record<Kind, number>;
    min_top_up: number;
    running_low: boolean;
  } | null;
}
export type Settings = Partial<WhatsAppOverview["settings"] & { daily_limit: number; low_balance: number }>;
export interface Campaign {
  id: string;
  name: string;
  body: string;
  audience: "ALL" | "ORDERED_90";
  status: "DRAFT" | "QUEUED" | "STOPPED";
  recipients: number;
  sent_at: string | null;
  created_at: string;
  results: { sent: number; waiting: number; not_sent: number } | null;
}
export interface CampaignCost { messages: number; included: number; charge: number; balance: number; enough: boolean; daily_limit: number; days: number }
export interface SentMessage { id: string; template: string; to: string; status: string; reason: string | null; price: number; at: string }

const BASE = "/brand/whatsapp";
const send = (method: "POST" | "PUT", body?: unknown) => ({ method, body });
export const getWhatsApp = () => request<WhatsAppOverview>(BASE);
export const saveWhatsApp = (data: Settings) => request<WhatsAppOverview>(`${BASE}/settings`, send("PUT", data));
export const topUp = (amount: number) => request<OrderCheckout>(`${BASE}/top-up`, send("POST", { amount }));
export const listMessages = () => request<SentMessage[]>(`${BASE}/messages`);
export const listCampaigns = () => request<Campaign[]>(`${BASE}/campaigns`);
export const createCampaign = (data: { name: string; body: string; audience: string }) => request<Campaign>(`${BASE}/campaigns`, send("POST", data));
export const campaignCost = (audience: string) => request<CampaignCost>(`${BASE}/campaigns/cost?audience=${encodeURIComponent(audience)}`);
export const sendCampaign = (id: string, messages: number) => request<Campaign>(`${BASE}/campaigns/${id}/send`, send("POST", { messages }));
export const stopCampaign = (id: string) => request<Campaign>(`${BASE}/campaigns/${id}/stop`, send("POST"));
export const markCodConfirmed = (orderId: string) => request<{ cod_confirmation: string }>(`${BASE}/cod/${orderId}/confirm`, send("POST"));

export interface Asked { id: string; question: string; answer: string; at: string }
export const getAssistant = () => request<{ limit: number; left: number; questions: Asked[] }>("/brand/assistant");
export const askAssistant = (question: string) => request<{ answer: string; left: number }>("/brand/assistant", send("POST", { question }));
