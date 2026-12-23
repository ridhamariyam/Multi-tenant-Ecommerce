export interface MerchantAccount {
  id: string;
  email: string;
  name: string | null;
  phone: string | null;
  status: string;
  is_platform_admin: boolean;
  /** Two-step login (authenticator app codes) is on for this account. */
  two_step_enabled?: boolean;
  created_at: string;
}

export interface MerchantSession {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  account: MerchantAccount;
}

export interface Brand {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  logo_url: string | null;
  contact_email: string | null;
  phone: string | null;
  currency: string;
  status: string;
  owner_account_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface Store {
  id: string;
  name: string;
  subdomain: string;
  url: string;
  theme: string;
  logo_url: string | null;
  favicon_url: string | null;
  primary_color: string | null;
  secondary_color: string | null;
  published: boolean;
  published_at: string | null;
  /** The Ecommee team manages this store's design (home, menu, header logo): no design controls. */
  design_managed?: boolean;
  /** Why the owner can't publish yet (sign-up not made live by the team), or null. */
  publish_blocked?: string | null;
}

export interface BrandMembership {
  membership_id: string;
  role: string;
  brand: Brand;
  store: Store | null;
  /** On Basic terms: one store, the simple console. */
  basic?: boolean;
}

export interface BrandToken {
  access_token: string;
  expires_in: number;
  brand_id: string;
  membership_id: string;
}

export interface BrandRegistered {
  brand: Brand;
  store: Store;
  token: BrandToken;
}

export interface Member {
  id: string;
  account_id: string;
  email: string;
  name: string | null;
  role: string;
  status: string;
  created_at: string;
}

export interface DnsRecord {
  type: "TXT" | "CNAME" | "A";
  name: string;
  value: string;
  purpose: string;
}

export interface StoreDomain {
  id: string;
  domain: string;
  is_primary: boolean;
  verified_at: string | null;
  verification_record: string | null;
  /** Everything to add at the registrar: ownership TXT (until verified) and the CNAME/A that points here. */
  records?: DnsRecord[];
  created_at: string;
  expires_at?: string | null;
}

export type StoreUpdate = Partial<
  Pick<Store, "name" | "subdomain" | "theme" | "logo_url" | "favicon_url" | "primary_color" | "secondary_color">
>;

export type AssignableRole = "ADMIN" | "PRODUCT_MANAGER" | "ORDER_MANAGER";

export interface DomainCheck {
  domain: StoreDomain;
  verified: boolean;
  record_name: string;
  expected: string;
  found: string[];
  problem: string | null;
  routing_ok?: boolean;
  routing_found?: string[];
  routing_problem?: string | null;
  certificate_ready?: boolean;
  /** The custom address once it fully works; until then the store stays on its subdomain. */
  live_url?: string | null;
  store_url?: string;
}

export interface PlatformBrand {
  brand: Brand;
  store: Store | null;
  member_count: number;
  suspended_at: string | null;
  suspension_reason: string | null;
  plan_code?: string | null;
  subscription_status?: string | null;
}

export interface PlatformDomain {
  domain: StoreDomain;
  brand_id: string;
  brand_name: string;
  store_subdomain: string | null;
}

export interface PlatformOverview {
  brands_total: number;
  brands_active: number;
  brands_suspended: number;
  stores_published: number;
  domains_pending: number;
  merchant_accounts: number;
}

export interface JobHealth {
  name: string;
  status: "ok" | "failed" | "stale" | "never_ran";
  last_run_at: string | null;
  last_ok_at: string | null;
  every_seconds: number;
  error: string | null;
}

export interface ProviderStatus {
  key: string;
  name: string;
  configured: boolean;
  needed_for: string;
}

export interface SystemHealth {
  environment: string;
  release: string | null;
  database: boolean;
  redis: boolean;
  error_reporting: boolean;
  alerts: boolean;
  jobs: JobHealth[];
  providers: ProviderStatus[];
}

/** A registered store template, as operators see it. */
export interface TemplateInfo {
  key: string;
  name: string;
  description: string;
  /** Merchants see it in their template picker. */
  in_gallery: boolean;
  /** Every plan may use it (otherwise it needs "Every store template"). */
  every_plan: boolean;
  /** Default, Classic, Premium or Pro template. */
  level?: string;
}

/** A template in the merchant's picker. */
export interface GalleryTemplate {
  key: string;
  name: string;
  description: string;
  current: boolean;
  available: boolean;
  level?: string;
}
