import { request } from "./client";
import type { ChangeRequest, Stage, StageInfo } from "./lifecycle";

const P = { session: "platform" } as const;

export interface Client {
  tenant_id: string;
  name: string;
  slug: string;
  subdomain: string | null;
  published: boolean;
  plan_code: string | null;
  plan_name: string | null;
  billing_period: string | null;
  subscription_status: string | null;
  billing_provider: string | null;
  billing_exempt: boolean;
  feature_overrides: Record<string, boolean>;
  in_setup: boolean;
  /** The private review link, while the store isn't public. */
  preview_url?: string | null;
  /** When the store pauses by itself if nothing is paid (null: it doesn't). */
  pause_on?: string | null;
  never_auto_pause?: boolean;
  paused: boolean;
  paused_by_team: boolean;
  paused_reason: string | null;
  next_payment_at: string | null;
  razorpay_connected: boolean;
  salesperson_id: string | null;
  salesperson: string | null;
  commission_amount: number | null;
  open_notifications: number;
  setup: StageInfo;
  owner_name?: string | null;
  owner_email?: string | null;
  owner_phone?: string | null;
  created_at?: string | null;
  /** The team closed this client: shop and dashboard shut, records kept. */
  closed_at?: string | null;
  /** What the client chose and accepted on their private link. */
  from_link?: {
    level: string; own_domain: boolean; found_by: string; commission: string | null;
    accepted_at: string | null; accepted_policies: Record<string, string> | null; paid_at: string | null;
  } | null;
  build_balance?: number;
  addons?: { name: string; quantity: number; until: string | null }[];
  domains?: { id: string; domain: string; verified: boolean; expires_at: string | null; source: string | null }[];
  /** Only right after a move to Review: the emailed one-time set-password link, to send on WhatsApp too. */
  set_password_link?: string | null;
}

export interface SetupUpdate {
  stage?: Stage;
  setup_deadline?: string;
  free_revisions?: number;
  revisions_used?: number;
  build_price?: number;
  salesperson_id?: string;
  clear_salesperson?: boolean;
  commission_amount?: number;
  clear_commission?: boolean;
  note?: string;
}

export interface TeamNotification {
  id: string;
  tenant_id: string | null;
  client: string | null;
  kind: string;
  kind_label: string;
  title: string;
  body: string | null;
  status: "OPEN" | "DONE";
  created_at: string;
  resolved_at: string | null;
  resolved_by: string | null;
}

/** A salesperson's details beyond name, phone and email. Money in paise. */
export interface SalespersonDetails {
  city: string | null;
  address: string | null;
  upi_id: string | null;
  bank_holder_name: string | null;
  bank_account_number: string | null;
  bank_ifsc: string | null;
  notes: string | null;
  /** Per client payment for their clients without an amount of their own; null = the platform default. */
  commission_amount: number | null;
}
export interface Salesperson extends SalespersonDetails {
  id: string;
  name: string;
  phone: string | null;
  email: string | null;
  is_active: boolean;
  clients: number;
  has_login: boolean;
}
export interface SalespersonInput extends Partial<SalespersonDetails> {
  name: string;
  phone: string | null;
  email: string | null;
  is_active: boolean;
}
export interface SalesClient {
  tenant_id: string;
  name: string;
  store_url: string | null;
  stage: string;
  first_paid_at: string | null;
  commission_until: string | null;
  commission: number;
  /** "Commission to be decided": nothing is earned automatically. */
  commission_on_hold?: boolean;
}
export interface SalesOverview {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  is_active: boolean;
  clients: SalesClient[];
  months: { month: string; payments: number; total: number }[];
  this_month: CommissionLine[];
  total_this_month: number;
  /** May create clients and send them a private link (the team's switch). */
  can_create_links?: boolean;
}

export interface CommissionLine {
  salesperson_id: string;
  salesperson: string;
  tenant_id: string;
  client: string;
  payment_id: string;
  receipt_number: string | null;
  paid_at: string;
  payment_amount: number;
  commission: number;
}

export interface CommissionReport {
  month: string;
  default_commission: number;
  totals: { salesperson_id: string; salesperson: string; payments: number; total: number }[];
  lines: CommissionLine[];
  total: number;
}

export const getClient = (id: string) => request<Client>(`/platform/admin/clients/${id}`, P);
export const listClients = () => request<Client[]>("/platform/admin/clients", P);
/** What "Delete client" would do for this client. */
export interface ClientRemoval { action: "delete" | "close" | "refused"; keeps: string[]; reason: string | null }
export const clientRemoval = (id: string) => request<ClientRemoval>(`/platform/admin/clients/${id}/removal`, P);
export const closeClient = (id: string, confirmName: string) =>
  request<Client>(`/platform/admin/clients/${id}/close`, { ...P, method: "POST", body: { confirm_name: confirmName } });
export const deleteClient = (id: string, confirmName: string) =>
  request<{ name: string; logins_removed: number }>(`/platform/admin/clients/${id}/delete`, { ...P, method: "POST", body: { confirm_name: confirmName } });
export const updateSetup = (id: string, body: SetupUpdate) => request<Client>(`/platform/admin/clients/${id}/setup`, { ...P, method: "PUT", body });
export const makeClientLive = (id: string, confirmUnpaid = false) =>
  request<Client>(`/platform/admin/clients/${id}/live`, { ...P, method: "POST", body: { confirm_unpaid: confirmUnpaid } });
export const saveLatePayment = (id: string, body: { extra_days?: number; never_auto_pause?: boolean }) =>
  request<Client>(`/platform/admin/clients/${id}/late-payment`, { ...P, method: "PUT", body });
export const pauseClient = (id: string, reason: string) => request<Client>(`/platform/admin/clients/${id}/pause`, { ...P, method: "POST", body: { reason } });
export const unpauseClient = (id: string) => request<Client>(`/platform/admin/clients/${id}/unpause`, { ...P, method: "POST" });
export const saveOverrides = (id: string, body: { billing_exempt: boolean; feature_overrides: Record<string, boolean> }) =>
  request<Client>(`/platform/admin/clients/${id}/overrides`, { ...P, method: "PUT", body });
export const saveClientRazorpay = (id: string, body: { key_id: string; key_secret: string | null; webhook_secret: string | null; is_enabled: boolean }) =>
  request<{ connected: boolean; webhook_url: string }>(`/platform/admin/clients/${id}/razorpay`, { ...P, method: "PUT", body });
export const clientChangeRequests = (id: string) => request<ChangeRequest[]>(`/platform/admin/clients/${id}/change-requests`, P);
export const updateChangeRequest = (id: string, body: { status?: string; charged?: boolean; quote_amount?: number }) =>
  request<ChangeRequest>(`/platform/admin/change-requests/${id}`, { ...P, method: "PUT", body });
export const listNotifications = (status: "OPEN" | "DONE" | "ALL") => request<TeamNotification[]>(`/platform/admin/notifications?status=${status}`, P);
export const notificationDone = (id: string) => request<{ id: string }>(`/platform/admin/notifications/${id}/done`, { ...P, method: "POST" });
export const listSalespeople = () => request<Salesperson[]>("/platform/admin/salespeople", P);
export const addSalesperson = (body: SalespersonInput) =>
  request<Salesperson>("/platform/admin/salespeople", { ...P, method: "POST", body });
export const editSalesperson = (id: string, body: SalespersonInput) =>
  request<Salesperson>(`/platform/admin/salespeople/${id}`, { ...P, method: "PUT", body });
export const deleteSalesperson = (id: string) => request<null>(`/platform/admin/salespeople/${id}`, { ...P, method: "DELETE" });
export const assignSalesClient = (id: string, tenantId: string) =>
  request<SalesOverview>(`/platform/admin/salespeople/${id}/clients`, { ...P, method: "POST", body: { tenant_id: tenantId } });
export const unassignSalesClient = (id: string, tenantId: string) =>
  request<SalesOverview>(`/platform/admin/salespeople/${id}/clients/${tenantId}`, { ...P, method: "DELETE" });
export const commissionReport = (month: string) => request<CommissionReport>(`/platform/admin/commissions?month=${month}`, P);

/** A sign-up payment that arrived after the brand had already paid: the team refunds it in Razorpay, then marks it here. */
export type DuplicatePayment = {
  id: string;
  brand_id: string;
  brand_name: string | null;
  razorpay_order_id: string;
  razorpay_payment_id: string | null;
  amount: number;
  plan_code: string;
  paid_at: string | null;
  paid_via: string | null;
  resolved_at: string | null;
  resolution: "refunded" | "kept" | null;
  resolution_reference: string | null;
  resolution_note: string | null;
};
export const listDuplicatePayments = () => request<DuplicatePayment[]>("/platform/admin/billing/duplicate-payments", P);
export const resolveDuplicatePayment = (id: string, body: { resolution: "refunded" | "kept"; reference: string | null; note: string | null }) =>
  request<DuplicatePayment>(`/platform/admin/billing/duplicate-payments/${id}/resolve`, { ...P, method: "POST", body });

export interface SentEmail {
  id: string;
  tenant_id: string | null;
  client: string | null;
  kind: string;
  subject: string;
  to_address: string;
  status: "PENDING" | "SENT" | "FAILED" | "SKIPPED" | string;
  attempts: number;
  created_at: string;
  sent_at: string | null;
  last_error: string | null;
}
export const listEmails = (tenantId?: string) =>
  request<SentEmail[]>(`/platform/admin/emails${tenantId ? `?tenant_id=${tenantId}` : ""}`, P);

export const getSalesperson = (id: string) => request<SalesOverview>(`/platform/admin/salespeople/${id}`, P);
export const salespersonLogin = (id: string) =>
  request<{ email: string; set_password_link: string }>(`/platform/admin/salespeople/${id}/login`, { ...P, method: "POST" });
/** The signed-in salesperson's own clients and commission (404 when the account is not a salesperson). */
export const mySales = () => request<SalesOverview>("/sales/me", P);

/** The team has begun the build. */
export const startBuilding = (tenantId: string) => request<Client>(`/platform/admin/clients/${tenantId}/start-building`, { ...P, method: "POST" });
