// The Referral Partner portal's own session: a partner is not a merchant, so
// it has its own tokens (/partner/auth/...) kept apart from the console's.
// Money is in paise, as everywhere in the API.

import { ApiError, apiUrl } from "./client";

const KEY = "ecommee.partner.session";

interface Tokens { access: string; refresh: string }

function load(): Tokens | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Tokens) : null;
  } catch {
    return null;
  }
}

function store(tokens: Tokens | null): void {
  try {
    if (tokens) localStorage.setItem(KEY, JSON.stringify(tokens));
    else localStorage.removeItem(KEY);
  } catch {
    /* storage off: the session lasts for this page only */
  }
}

export const partnerSignedIn = (): boolean => !!load();
export const partnerSignOut = (): void => store(null);

async function parse(response: Response): Promise<{ data?: unknown; message?: string; error?: { code?: string; details?: { field?: string; message: string }[] } } | null> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function fail(status: number, body: Awaited<ReturnType<typeof parse>>): ApiError {
  const details = (body?.error?.details ?? []).map((d) => ({ field: d.field ?? null, message: d.message })) as never[];
  return new ApiError(body?.message || `Something went wrong (HTTP ${status}). Try again.`, status, details, body?.error?.code ?? null);
}

let refreshing: Promise<boolean> | null = null;

async function refresh(): Promise<boolean> {
  const tokens = load();
  if (!tokens) return false;
  refreshing ??= (async () => {
    try {
      const response = await fetch(apiUrl("/partner/auth/refresh"), {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: tokens.refresh }),
      });
      if (!response.ok) return false;
      const data = (await parse(response))?.data as PartnerSession | undefined;
      if (!data?.access_token) return false;
      store({ access: data.access_token, refresh: data.refresh_token });
      return true;
    } catch {
      return false;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

type Method = "GET" | "POST" | "PUT" | "PATCH";

/** A file upload with the partner's session. */
export const callForm = <T>(path: string, form: FormData): Promise<T> => call<T>(path, "POST", form);

export async function call<T>(path: string, method: Method = "GET", body?: unknown, auth = true): Promise<T> {
  const form = body instanceof FormData ? body : null; // the browser sets its own Content-Type
  const send = () => {
    const headers: Record<string, string> = form ? {} : { "Content-Type": "application/json" };
    const tokens = load();
    if (auth && tokens) headers.Authorization = `Bearer ${tokens.access}`;
    return fetch(apiUrl(path), { method, headers, body: form ?? (body === undefined ? undefined : JSON.stringify(body)) });
  };
  let response: Response;
  try {
    response = await send();
    if (auth && response.status === 401 && (await refresh())) response = await send();
  } catch {
    throw new ApiError("Could not reach Ecommee. Check your connection and try again.", 0);
  }
  const json = await parse(response);
  if (!response.ok) {
    if (auth && response.status === 401) store(null);
    throw fail(response.status, json);
  }
  return json?.data as T;
}

// ------------------------------------------------------------------ types

export interface Partner {
  id: string; email: string; name: string; phone: string | null; city: string | null;
  status: "pending" | "active" | "suspended"; referral_code: string; created_at: string; approved_at: string | null; has_inviter: boolean;
  /** May create clients and send them a private link (the team's switch). */
  can_create_links?: boolean;
}
export interface PartnerSession { access_token: string; refresh_token: string; token_type: string; partner: Partner }
export interface Overview {
  total_earnings: number; this_month: number; sales_commissions: number; referral_rewards: number;
  pending: number; available: number; processing: number; paid: number;
  direct_customers: number; active_customers: number; cancelled_customers: number;
  direct_partners: number; invite_slots_left: number; history: { month: string; amount: number }[];
}
export interface Customer {
  business_name: string; plan: string | null; registered_at: string; status: string; subscription_status: string;
  monthly_commission: number; paid_commission_months: number; months_left: number; total_earned: number;
}
export interface NetworkNode {
  name: string; joined_at: string; status: string; customers: number; rewards_to_you: number; slot: number | null; partners?: NetworkNode[];
}
export interface Network { slots: number; slots_left: number; partners: NetworkNode[] }
export interface Links { code: string; active: boolean; customer_link: string; partner_link: string | null; slots_left: number; website: string }
export interface LedgerRow {
  id: string; kind: "sales_commission" | "reward_level1" | "reward_level2" | "reversal"; amount: number; status: string;
  period_number: number | null; customer: string | null; created_at: string; hold_until: string | null; note: string | null;
}
export interface PayoutAccount { method: "upi" | "bank"; holder_name: string; masked: string; verified: boolean }
export interface PayoutRow { id: string; amount: number; status: string; account_masked: string; requested_at: string; paid_at: string | null; reference: string | null; note: string | null }
export interface MarketingItem { id: string; kind: string; title: string; body: string | null; url: string | null }

// --------------------------------------------------------------- calls

async function begin(path: string, body: unknown): Promise<Partner> {
  const session = await call<PartnerSession>(path, "POST", body, false);
  store({ access: session.access_token, refresh: session.refresh_token });
  return session.partner;
}

export const checkCode = (code: string) => call<{ valid: boolean; code?: string; partner?: string }>(`/partner/codes/${encodeURIComponent(code)}`, "GET", undefined, false);
export const registerPartner = (body: { email: string; password: string; name: string; phone?: string; city?: string; invite_code?: string; accept_terms: boolean }) =>
  begin("/partner/auth/register", body);
export const loginPartner = (email: string, password: string) => begin("/partner/auth/login", { email, password });
/** A partner the team added: choose a password and accept the terms, from the emailed link. */
export const finishPartnerSetup = (token: string, password: string) => begin("/partner/auth/setup", { token, password, accept_terms: true });
export const getMe = () => call<Partner>("/partner/me");
export const updateMe = (body: { name?: string; phone?: string | null; city?: string | null }) => call<Partner>("/partner/me", "PATCH", body);
export async function changePassword(current_password: string, new_password: string): Promise<void> {
  const session = await call<PartnerSession>("/partner/me/password", "POST", { current_password, new_password });
  store({ access: session.access_token, refresh: session.refresh_token });
}
export const getOverview = () => call<Overview>("/partner/overview");
export const getCustomers = () => call<Customer[]>("/partner/customers");
export const getNetwork = () => call<Network>("/partner/network");
export const getLinks = () => call<Links>("/partner/links");
export const getLedger = (kind: "all" | "commissions" | "rewards") => call<LedgerRow[]>(`/partner/ledger?kind=${kind}`);
export const getPayoutAccount = () => call<PayoutAccount | null>("/partner/payout-account");
export const savePayoutAccount = (body: { method: "upi" | "bank"; holder_name: string; upi_id?: string; account_number?: string; ifsc?: string }) =>
  call<PayoutAccount>("/partner/payout-account", "PUT", body);
export const getPayouts = () => call<PayoutRow[]>("/partner/payouts");
export const requestPayout = () => call<PayoutRow>("/partner/payouts", "POST");
export const getMarketing = () => call<MarketingItem[]>("/partner/marketing");

/** ₹1,234 (paise in); keeps paise only when there are some. */
export function rupees(paise: number): string {
  const value = paise / 100;
  const whole = Number.isInteger(value);
  return `${value < 0 ? "−" : ""}₹${Math.abs(value).toLocaleString("en-IN", { minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: 2 })}`;
}
