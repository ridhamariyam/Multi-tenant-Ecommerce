import type {
  AssignableRole,
  DomainCheck,
  PlatformBrand,
  PlatformDomain,
  PlatformOverview,
  SystemHealth,
  BrandMembership,
  BrandRegistered,
  BrandToken,
  Member,
  MerchantAccount,
  MerchantSession,
  Store,
  StoreDomain,
  StoreUpdate,
  GalleryTemplate,
  TemplateInfo,
} from "../types/platform";
import { request } from "./client";
import { getPlatformRefreshToken } from "../utils/storage";

// Merchant account (one login for every brand the person belongs to).
export const registerMerchant = (body: { name: string; email: string; password: string; phone?: string | null }) =>
  request<MerchantSession>("/platform/auth/register", { method: "POST", body, auth: false });
export const loginMerchant = (email: string, password: string, code?: string) =>
  request<MerchantSession>("/platform/auth/login", { method: "POST", body: code ? { email, password, code } : { email, password }, auth: false });

/** The error code login answers with when the account needs its app code. */
export const TWO_STEP_REQUIRED = "AUTH_TWO_STEP_REQUIRED";

// Two-step login (super admins): authenticator app codes.
export interface TwoStepStatus { enabled: boolean; enabled_at: string | null; /** Super admins must have it on to use the console. */ required?: boolean; /** False: no code is asked from anyone. */ available?: boolean }
export const getTwoStep = () => request<TwoStepStatus>("/platform/auth/two-step", { session: "platform" });
export const startTwoStep = () =>
  request<{ secret: string; otpauth_uri: string }>("/platform/auth/two-step/setup", { method: "POST", session: "platform" });
export const enableTwoStep = (code: string) =>
  request<TwoStepStatus>("/platform/auth/two-step/enable", { method: "POST", body: { code }, session: "platform" });
export const disableTwoStep = (password: string, code: string) =>
  request<TwoStepStatus>("/platform/auth/two-step/disable", { method: "POST", body: { password, code }, session: "platform" });
export const logoutMerchant = (refreshToken: string) =>
  request<null>("/platform/auth/logout", { method: "POST", body: { refresh_token: refreshToken }, auth: false });
export const getMerchant = () => request<MerchantAccount>("/platform/auth/me", { session: "platform" });
export const updateMerchant = (body: { name: string; phone: string | null }) =>
  request<MerchantAccount>("/platform/auth/me", { method: "PATCH", body, session: "platform" });

// Brands: list, create, open.
export const listMyBrands = () => request<BrandMembership[]>("/brands/me", { session: "platform" });
export const registerBrand = (body: { name: string; subdomain?: string; description?: string | null; referral_code?: string; partner_code?: string }) =>
  request<BrandRegistered>("/brands/register", { method: "POST", body, session: "platform" });
export const switchBrand = (brandId: string) =>
  request<BrandToken>(`/brands/${encodeURIComponent(brandId)}/switch`, { method: "POST", session: "platform" });

// Team (platform session; the API checks the caller is the brand's owner or admin).
export const listMembers = (brandId: string) =>
  request<Member[]>(`/brands/${encodeURIComponent(brandId)}/members`, { session: "platform" });
export const addMember = (brandId: string, email: string, role: AssignableRole) =>
  request<Member>(`/brands/${encodeURIComponent(brandId)}/members`, { method: "POST", body: { email, role }, session: "platform" });
export const updateMember = (brandId: string, memberId: string, body: { role?: AssignableRole; status?: "ACTIVE" | "REMOVED" }) =>
  request<Member>(`/brands/${encodeURIComponent(brandId)}/members/${encodeURIComponent(memberId)}`, {
    method: "PATCH",
    body,
    session: "platform",
  });

// The open brand's store (brand token).
/** The merchant's template picker: gallery templates, and whether the plan allows each. */
export const galleryTemplates = () => request<GalleryTemplate[]>("/brand/theme/templates");
export const getStore = () => request<Store>("/brand/store");
export const updateStore = (body: StoreUpdate) => request<Store>("/brand/store", { method: "PUT", body });
export const publishStore = (published: boolean) =>
  request<Store>("/brand/store/publish", { method: "POST", body: { published } });
export const listDomains = () => request<StoreDomain[]>("/brand/domains");
export const addDomain = (domain: string, isPrimary = false) =>
  request<StoreDomain>("/brand/domains", { method: "POST", body: { domain, is_primary: isPrimary } });
export const removeDomain = (domainId: string) =>
  request<null>(`/brand/domains/${encodeURIComponent(domainId)}`, { method: "DELETE" });
export const checkDomain = (domainId: string) =>
  request<DomainCheck>(`/brand/domains/${encodeURIComponent(domainId)}/check`, { method: "POST" });

// Ecommee platform operators (merchant accounts with is_platform_admin).
export const platformOverview = () => request<PlatformOverview>("/platform/admin/overview", { session: "platform" });
export const platformBrands = (query: { page?: number; page_size?: number; search?: string; status?: string }) =>
  request<PlatformBrand[]>("/platform/admin/brands", { query, session: "platform" });
export const suspendBrand = (brandId: string, reason: string) =>
  request<PlatformBrand>(`/platform/admin/brands/${encodeURIComponent(brandId)}/suspend`, {
    method: "POST",
    body: { reason },
    session: "platform",
  });
export const reinstateBrand = (brandId: string) =>
  request<PlatformBrand>(`/platform/admin/brands/${encodeURIComponent(brandId)}/activate`, { method: "POST", session: "platform" });
export const platformDomains = (query: { page?: number; page_size?: number; status?: string; search?: string }) =>
  request<PlatformDomain[]>("/platform/admin/domains", { query, session: "platform" });
export const platformCheckDomain = (domainId: string) =>
  request<DomainCheck>(`/platform/admin/domains/${encodeURIComponent(domainId)}/check`, { method: "POST", session: "platform" });
export const platformVerifyDomain = (domainId: string) =>
  request<StoreDomain>(`/platform/admin/domains/${encodeURIComponent(domainId)}/verify`, { method: "POST", session: "platform" });
/** Every registered template (app/themes/registry.py), including ones merchants can't pick yet. */
export const platformTemplates = () => request<TemplateInfo[]>("/platform/admin/templates", { session: "platform" });
export interface PrivateTemplate { template: string | null; preview_url: string | null }
const privateTemplate = (brandId: string) => `/platform/admin/brands/${encodeURIComponent(brandId)}/private-template`;
export const getPrivateTemplate = (brandId: string) => request<PrivateTemplate>(privateTemplate(brandId), { session: "platform" });
export const buildPrivately = (brandId: string, template: string | null) =>
  request<PrivateTemplate>(privateTemplate(brandId), { method: "PUT", body: { template }, session: "platform" });
export const switchToPrivate = (brandId: string) => request<PrivateTemplate>(`${privateTemplate(brandId)}/switch`, { method: "POST", session: "platform" });
export const saveDomainExpiry = (domainId: string, expires_on: string | null) =>
  request<StoreDomain>(`/platform/admin/domains/${encodeURIComponent(domainId)}/expiry`, { method: "PUT", body: { expires_on }, session: "platform" });
export const lookUpDomainExpiry = (domainId: string) =>
  request<StoreDomain>(`/platform/admin/domains/${encodeURIComponent(domainId)}/expiry/look-up`, { method: "POST", session: "platform" });
export const assignTemplate = (brandId: string, template: string) =>
  request<PlatformBrand>(`/platform/admin/brands/${encodeURIComponent(brandId)}/template`, {
    method: "POST",
    body: { template },
    session: "platform",
  });
export const platformSystem = () => request<SystemHealth>("/platform/admin/system", { session: "platform" });

/** The signed-in account changes its password; this browser stays signed in, other sessions end. */
export const changePassword = (currentPassword: string, newPassword: string) =>
  request<null>("/platform/auth/password/change", {
    method: "POST",
    body: { current_password: currentPassword, new_password: newPassword, refresh_token: getPlatformRefreshToken() },
    session: "platform",
  });

export interface ClientStoreInput {
  owner_name: string;
  owner_email: string;
  owner_phone?: string | null;
  store_name: string;
  subdomain: string;
  description?: string | null;
  support_phone?: string | null;
}
export interface ClientStoreCreated {
  brand: PlatformBrand;
  /** New account only: the emailed set-password link, to send on WhatsApp too. */
  set_password_link: string | null;
  existing_account: boolean;
}
/** Operators set up a store for a client: their account (no password yet) and brand. */
export const createClientStore = (body: ClientStoreInput) =>
  request<ClientStoreCreated>("/platform/admin/clients", { method: "POST", body, session: "platform" });

// Sign-ups from ecommee.online ("Start your store") and their review.
export interface ApplicationRow {
  brand_id: string; brand_name: string; subdomain: string | null; owner_name: string | null; owner_email: string | null;
  owner_phone: string | null; status: "DRAFT" | "SUBMITTED" | "CHANGES_REQUESTED" | "LIVE"; plan_code: string | null;
  billing_period: string; paid: boolean; submitted_at: string | null; live_at: string | null;
}
export interface ApplicationDetail extends ApplicationRow {
  answers: import("./onboarding").Answers; review_note: string | null; set_up_at: string | null; missing: string[];
}
export interface ApplicationsSummary { waiting: number; live_last_7_days: number; revenue_this_month: number }
const APPS = "/platform/admin/applications";
export const applicationsSummary = () => request<ApplicationsSummary>(`${APPS}/summary`, { session: "platform" });
export const listApplications = (status?: string) =>
  request<ApplicationRow[]>(APPS, { query: status ? { status } : {}, session: "platform" });
export const getApplicationDetail = (brandId: string) =>
  request<ApplicationDetail>(`${APPS}/${encodeURIComponent(brandId)}`, { session: "platform" });
export const setUpApplicationStore = (brandId: string) =>
  request<ApplicationDetail>(`${APPS}/${encodeURIComponent(brandId)}/setup`, { method: "POST", session: "platform" });
export const makeApplicationLive = (brandId: string, confirmUnpaid = false) =>
  request<ApplicationDetail>(`${APPS}/${encodeURIComponent(brandId)}/live`, { method: "POST", body: { confirm_unpaid: confirmUnpaid }, session: "platform" });
export const askForChanges = (brandId: string, note: string) =>
  request<ApplicationDetail>(`${APPS}/${encodeURIComponent(brandId)}/changes`, { method: "POST", body: { note }, session: "platform" });
