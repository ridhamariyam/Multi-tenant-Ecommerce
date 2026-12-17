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

export interface Salesperson {
  id: string;
  name: string;
  phone: string | null;
  is_active: boolean;
  clients: number;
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

export const listClients = () => request<Client[]>("/platform/admin/clients", P);
export const updateSetup = (id: string, body: SetupUpdate) => request<Client>(`/platform/admin/clients/${id}/setup`, { ...P, method: "PUT", body });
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
export const addSalesperson = (body: { name: string; phone: string | null; is_active: boolean }) =>
  request<Salesperson>("/platform/admin/salespeople", { ...P, method: "POST", body });
export const editSalesperson = (id: string, body: { name: string; phone: string | null; is_active: boolean }) =>
  request<Salesperson>(`/platform/admin/salespeople/${id}`, { ...P, method: "PUT", body });
export const commissionReport = (month: string) => request<CommissionReport>(`/platform/admin/commissions?month=${month}`, P);
