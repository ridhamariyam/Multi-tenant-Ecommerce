// Client links: create a client and send them a private link. The team, a partner and a
// salesperson use the same calls on their own address. Money in paise; the server sets every price.
import { request } from "./client";
import type { Answers } from "./onboarding";
import { call, callForm } from "./partner";

const fileForm = (file: File, token?: string) => {
  const form = new FormData();
  if (token) form.append("token", token);
  form.append("file", file);
  return form;
};

export interface Quote {
  plan_code: string; plan_name: string; billing_period: "monthly" | "yearly"; level: string; own_domain: boolean; extras?: Record<string, number>;
  lines: { label: string; amount: number }[]; tax: number; total: number; then: number; due_before_live: number; currency: string;
}
export type LinkStatus = "not_sent" | "sent" | "opened" | "details" | "paid";
export type LinkState = "active" | "expired" | "cancelled" | "paid";
export interface ClientLink {
  id: string; client_name: string; shop_name: string; whatsapp: string; email: string | null; status: LinkStatus; state: LinkState;
  url: string | null; whatsapp_url: string | null; found_by: "me" | "partner" | "salesperson"; found_by_name: string | null;
  commission: string | null; created_at: string; expires_at: string; renewal_asked_at: string | null;
  accepted_at: string | null; tenant_id: string | null; quote: Quote | null;
}
export interface Choice { plan_code: "BASIC" | "PRO" | "CUSTOM"; billing_period: "monthly" | "yearly"; level: string; own_domain: boolean; extras?: Record<string, number> }
export interface LinkInput extends Choice {
  client_name: string; shop_name: string; whatsapp: string; email: string | null;
  found_by?: "me" | "partner" | "salesperson"; person_id?: string | null; confirm_duplicate?: boolean; custom_request_id?: string;
}
export interface LevelOption { key: string; name: string; description: string; amount: number }
export interface ExtraOption { key: string; name: string; description: string; most: number }
export interface CustomSize {
  key: string; name: string; starts_from: boolean; build: number; plan_monthly: number; plan_yearly: number; software_monthly: number; software_yearly: number;
}
export interface LinkOptions {
  levels: LevelOption[]; extras?: Record<string, ExtraOption[]>; extra_price?: Record<string, number>; included?: Record<string, string[]>; custom_sizes?: CustomSize[];
}

/** What the total is asked for: a plan, or the team's quote. */
export type QuoteChoice = Choice & { custom_request_id?: string };

export interface RequestInput {
  client_name: string; need: string; problem: string | null; example_url: string | null; budget: string | null; deadline: string | null;
}
export interface CustomRequest extends RequestInput {
  id: string; state: "asked" | "question" | "quoted" | "expired" | "declined"; asked_by: string; question: string | null; answer: string | null;
  setup_price: number | null; upfront_price: number | null; monthly_price: number | null; yearly_price: number | null; days: number | null;
  included: string | null; not_included: string | null; valid_until: string | null; created_at: string;
}

type Send = <T>(path: string, method?: "GET" | "POST" | "PUT", body?: unknown) => Promise<T>;
export interface LinksApi {
  list: () => Promise<ClientLink[]>;
  options: () => Promise<LinkOptions>;
  quote: (choice: QuoteChoice) => Promise<Quote>;
  create: (body: LinkInput) => Promise<ClientLink>;
  act: (id: string, action: "sent" | "renew" | "cancel") => Promise<ClientLink>;
  requests: () => Promise<CustomRequest[]>;
  ask: (body: RequestInput) => Promise<CustomRequest>;
  answer: (id: string, text: string) => Promise<CustomRequest>;
  picture: (file: File) => Promise<string>;
}
const linksApi = (base: string, requests: string, send: Send, upload: (path: string, form: FormData) => Promise<{ url: string }>): LinksApi => ({
  list: () => send(base),
  options: () => send(`${base}/options`),
  quote: (choice) => send(`${base}/quote`, "POST", choice),
  create: (body) => send(base, "POST", body),
  act: (id, action) => send(`${base}/${id}/${action}`, "POST"),
  requests: () => send(requests),
  ask: (body) => send(requests, "POST", body),
  answer: (id, text) => send(`${requests}/${id}/answer`, "POST", { text }),
  picture: async (file) => (await upload(`${requests}/picture`, fileForm(file))).url,
});

const platform: Send = async <T>(path: string, method: "GET" | "POST" | "PUT" = "GET", body?: unknown) =>
  (await request<T>(path, { session: "platform", method, body })).data;
const platformUpload = async (path: string, formData: FormData) => (await request<{ url: string }>(path, { session: "platform", method: "POST", formData })).data;
const ADMIN = "/platform/admin/client-links";
const REQUESTS = "/platform/admin/custom-requests";
export const adminLinks = linksApi(ADMIN, REQUESTS, platform, platformUpload);
export const salesLinks = linksApi("/sales/client-links", "/sales/custom-requests", platform, platformUpload);
export const partnerLinks = linksApi("/partner/client-links", "/partner/custom-requests", call, callForm);

// ------------------------------------------------ Super admin: prices, people

export interface PriceItem { key: string; name: string; amount: number }
export interface LinkPerson { kind: "partner" | "salesperson"; id: string; name: string; active: boolean; can_create_links: boolean }
export const listPrices = () => platform<PriceItem[]>(`${ADMIN}/prices`);
export const savePrice = (key: string, amount: number) => platform<PriceItem>(`${ADMIN}/prices/${key}`, "PUT", { amount });

export interface QuoteInput {
  setup_price: number; upfront_price: number; monthly_price: number | null; yearly_price: number | null; days: number; included: string; not_included: string;
}
export const setQuote = (id: string, body: QuoteInput) => platform<CustomRequest>(`${REQUESTS}/${id}/quote`, "PUT", body);
export const replyToRequest = (id: string, body: { question?: string; decline?: string }) => platform<CustomRequest>(`${REQUESTS}/${id}/reply`, "POST", body);
export const listPeople = () => platform<LinkPerson[]>(`${ADMIN}/people`);
export const setPerson = (p: LinkPerson, on: boolean) => platform<LinkPerson>(`${ADMIN}/people/${p.kind}/${p.id}`, "PUT", { can_create_links: on });

// ------------------------------------------------------------- the client

export interface ClientView {
  state: LinkState; shop_name: string; asked: boolean; client_name: string | null; expires_at: string | null; quote: Quote | null;
  email: string | null; answers: Answers; missing: string[]; levels: LevelOption[]; included: string[]; not_included: string | null;
  build_days: number | null; policies: Record<string, string>; refund_terms: string[]; domain_note: string; sign_in_email: string | null;
}
export interface SaveInput { answers?: Partial<Answers>; client_name?: string; email?: string; level?: string; own_domain?: boolean }
export interface OrderCheckout { order_id: string; key_id: string; amount: number; currency: string; label: string }
const open = async <T = ClientView>(path: string, token: string, body: object = {}) =>
  (await request<T>(path, { method: "POST", body: { ...body, token }, auth: false })).data;
export const openLink = (token: string) => open("/client-links/open", token);
export const askForNewLink = (token: string) => open("/client-links/ask-new", token);
export const saveDetails = (token: string, body: SaveInput) => open("/client-links/save", token, body);
export const payLink = (token: string, policies: Record<string, string>) => open<OrderCheckout>("/client-links/pay", token, { policies });
export const sendPasswordAgain = (token: string) => open<{ sent: boolean }>("/client-links/password", token);
export const linkPicture = async (token: string, file: File) =>
  (await request<{ url: string }>("/client-links/picture", { method: "POST", formData: fileForm(file, token), auth: false })).data.url;
