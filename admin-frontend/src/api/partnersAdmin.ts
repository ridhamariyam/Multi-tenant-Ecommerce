// Super admin: the Referral Partner Program (/platform/partners). Money in paise.
import { download, request } from "./client";

const P = { session: "platform" as const };

export interface AdminPartner {
  id: string; name: string; email: string; phone: string | null; city: string | null; status: "pending" | "active" | "suspended";
  referral_code: string; parent: { id: string; name: string } | null; invite_slot: number | null; created_at: string;
  approved_at: string | null; status_reason: string | null; customers: number; earned: number;
  payout_account: { method: string; masked: string; holder_name: string; verified: boolean } | null;
}
export interface PartnerSummary {
  enabled: boolean; partners: number; pending_partners: number; active_partners: number; customers: number;
  ledger: Record<string, number>; open_alerts: number; open_payouts: number;
}
export interface TreeNode { id: string; name: string; code: string; status: string; customers: number; children: TreeNode[] }
export interface AdminLedgerRow {
  id: string; partner_id: string; partner: string; tenant_id: string | null; customer: string | null; kind: string; amount: number;
  status: string; period_number: number | null; hold_until: string | null; created_at: string; status_changed_by: string | null; note: string | null;
}
export interface AdminPayout {
  id: string; partner_id: string; partner: string; amount: number; status: string; account_masked: string; requested_at: string;
  decided_at: string | null; decided_by: string | null; paid_at: string | null; reference: string | null; note: string | null;
}
export interface Rule {
  id: string; plan_code: string; version: number; effective_from: string; enabled: boolean; monthly_commission: number | null;
  commission_months: number; level1_reward: number | null; level2_reward: number | null; hold_days: number; note: string | null; created_by: string;
}
export interface Attribution {
  id: string; tenant_id: string; business: string; partner_id: string; partner: string; code: string; status: string; source: string;
  assigned_by: string | null; created_at: string; confirmed_at: string | null;
  contract: { plan_code: string; monthly_commission: number; commission_months: number; started_at: string; ended_at: string | null; end_reason: string | null } | null;
}
export interface Alert { id: string; kind: string; message: string; partner_id: string | null; tenant_id: string | null; created_at: string }
export interface Kit { id: string; kind: string; title: string; body: string | null; url: string | null; sort_order: number; is_published: boolean }
export type KitInput = Omit<Kit, "id">;
export interface Performance { partner_id: string; partner: string; status: string; customers: number; earned: number }
export interface Acquisition { plan_code: string; customers: number; partner_earnings: number; per_customer: number }
export interface LedgerFilters { partner_id?: string; status?: string; kind?: string; date_from?: string; date_to?: string }

const base = "/platform/partners";
export const partnerSummary = () => request<PartnerSummary>(`${base}/summary`, P);
export const listPartners = (query: { status?: string; q?: string }) => request<AdminPartner[]>(base, { ...P, query });
export const setPartnerStatus = (id: string, action: "approve" | "suspend" | "reactivate", reason?: string) =>
  request<{ status: string }>(`${base}/${id}/status`, { ...P, method: "POST", body: { action, reason } });
export const editPartner = (id: string, body: { name: string; email: string; phone: string | null; city: string | null }) =>
  request<{ id: string }>(`${base}/${id}`, { ...P, method: "PUT", body });
/** Add a partner: they get an email to choose a password and accept the terms (the link is returned too). */
export const addPartner = (body: { name: string; email: string; phone: string | null; city: string | null }) =>
  request<{ id: string; referral_code: string; setup_link: string }>(base, { ...P, method: "POST", body });
export const partnerSetupLink = (id: string) => request<{ id: string; setup_link: string }>(`${base}/${id}/setup-link`, { ...P, method: "POST" });
export const deletePartner = (id: string) => request<null>(`${base}/${id}`, { ...P, method: "DELETE" });
export const verifyPayoutAccount = (id: string) => request(`${base}/${id}/payout-account/verify`, { ...P, method: "POST" });
export const partnerTree = () => request<TreeNode[]>(`${base}/tree`, P);
export const listAttributions = () => request<Attribution[]>(`${base}/attributions`, P);
export const assignCustomer = (body: { tenant_id: string; code: string; reason: string }) =>
  request(`${base}/attributions`, { ...P, method: "POST", body });
export const listRules = () => request<Rule[]>(`${base}/rules`, P);
export const addRule = (body: Omit<Rule, "id" | "version" | "created_by">) => request<Rule>(`${base}/rules`, { ...P, method: "POST", body });
export const listLedger = (query: LedgerFilters) => request<AdminLedgerRow[]>(`${base}/ledger`, { ...P, query });
export const ledgerCsv = (query: LedgerFilters) => download(`${base}/ledger.csv`, query, "partner-ledger.csv", P);
export const releaseEntries = (entry_ids: string[]) => request<{ released: number }>(`${base}/ledger/release`, { ...P, method: "POST", body: { entry_ids } });
export const rejectEntry = (id: string, reason: string) => request(`${base}/ledger/${id}/reject`, { ...P, method: "POST", body: { reason } });
export const reverseEntry = (id: string, reason: string) => request(`${base}/ledger/${id}/reverse`, { ...P, method: "POST", body: { reason } });
export const settleNow = () => request<{ approved: number }>(`${base}/ledger/settle`, { ...P, method: "POST" });
export const listPayouts = (status?: string) => request<AdminPayout[]>(`${base}/payouts`, { ...P, query: { status } });
export const decidePayout = (id: string, body: { action: "approve" | "paid" | "failed" | "reject"; reference?: string; note?: string }) =>
  request(`${base}/payouts/${id}`, { ...P, method: "POST", body });
export const listAlerts = () => request<Alert[]>(`${base}/alerts`, P);
export const resolveAlert = (id: string) => request(`${base}/alerts/${id}/resolve`, { ...P, method: "POST" });
export const listKit = () => request<Kit[]>(`${base}/marketing`, P);
export const addKit = (body: KitInput) => request(`${base}/marketing`, { ...P, method: "POST", body });
export const deleteKit = (id: string) => request(`${base}/marketing/${id}`, { ...P, method: "DELETE" });
export const performance = () => request<Performance[]>(`${base}/reports/performance`, P);
export const acquisitionCost = () => request<Acquisition[]>(`${base}/reports/acquisition-cost`, P);
