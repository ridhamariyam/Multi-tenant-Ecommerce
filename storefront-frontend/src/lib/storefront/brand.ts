import { cache } from 'react';

import { apiRequest } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import { NO_FEATURES } from '@/lib/storefront/features';
import type { StorefrontFeatures } from '@/lib/storefront/features';
import { fallbackTheme } from '@/lib/storefront/themeFallback';
import type { ThemeDocument } from '@/types/theme';
import type { CheckoutPromise } from '@/lib/storefront/sizeDemo';

/**
 * Which brand's store this request is for, from `GET /storefront/resolve`.
 *
 * The API answers from the visited domain (see lib/api/visited-host.ts), so
 * one deployment serves every brand: its own name, logo, colours and SEO.
 *
 * Never cached: Next keeps serving a cached success when a later revalidation
 * fails, so a suspended or unpublished store (the API then answers 404) would
 * stay online indefinitely. One indexed lookup per page render, shared by
 * every component of that render through React's cache().
 */

export interface StorefrontBrand {
  name: string;
  slug: string;
  /** <subdomain>.<platform root>; null for a store without one. */
  subdomain: string | null;
  description: string | null;
  logoUrl: string | null;
  faviconUrl: string | null;
  primaryColor: string | null;
  secondaryColor: string | null;
  currency: string;
  /** The published theme's template (stores.theme). */
  theme: string;
  /** The published theme: design tokens and the home page's sections. */
  themeDocument: ThemeDocument;
  /** The brand's own Razorpay account is connected (online payment offered). */
  onlinePayments: boolean;
  /** Public Razorpay key id for Checkout; null when online payment is off. */
  razorpayKeyId: string | null;
  /** The store takes cash on delivery (true when an older API doesn't say). */
  cashOnDelivery: boolean;
  /** Only on the platform's root domain: show the Ecommee website, not a shop. */
  platformHome: PlatformHome | null;
  /** Shoppers may sign in, see their account and keep a wishlist (Growth and up). False on Basic: guest orders only. */
  customerAccounts: boolean;
  /** What the store's plan switches on for shoppers. All off unless the API says so. */
  features: StorefrontFeatures;
  /** An unpublished store opened by staff or through the client's private review link. */
  preview: boolean;
}

export { NO_FEATURES } from '@/lib/storefront/features';
export type { StorefrontFeatures } from '@/lib/storefront/features';

/** Where the Ecommee website's buttons go (from the API, so they match each environment). */
export interface PlatformHome {
  /** Public sign-up, or null while it is closed: then the buttons open WhatsApp and the team sends a private link. */
  signupUrl: string | null;
  consoleUrl: string;
  demoUrl: string;
}

export type StorefrontState =
  | { status: 'ok'; brand: StorefrontBrand }
  /** No published store answers at this domain. */
  | { status: 'unknown' }
  /** The Ecommee team paused this store: a polite "temporarily unavailable" page. */
  | { status: 'paused' }
  /** The API could not be reached; pages render with fallbacks and fail on their own data. */
  | { status: 'unavailable' };

interface ResolveResponse {
  brand: { name: string; slug: string; description: string | null; logo_url: string | null; currency: string };
  store: {
    name: string;
    subdomain: string | null;
    theme: string;
    logo_url: string | null;
    favicon_url: string | null;
    primary_color: string | null;
    secondary_color: string | null;
  };
  payments?: { online: boolean; razorpay_key_id: string | null; cod?: boolean };
  /** Absent from an API older than the theme engine. */
  theme?: ThemeDocument;
  platform_home?: { signup_url: string | null; console_url: string; demo_url: string } | null;
  /** Absent from an API older than the Basic guest-only rule. */
  customer_accounts?: boolean;
  preview?: boolean;
  /** Absent from an API older than the plans document. */
  features?: {
    whatsapp_order_button: boolean;
    whatsapp_number: string | null;
    powered_by_footer: boolean;
    coupons: boolean;
    abandoned_cart_list: boolean;
    /** Absent from an API older than WhatsApp order requests. */
    whatsapp_order_requests?: boolean;
    /** Absent from an API older than the WhatsApp-ordering switch: treated as off. */
    whatsapp_ordering?: boolean;
    /** Absent from an API older than the marketing-email switch. */
    marketing_emails?: boolean;
    /** Absent from an API older than WhatsApp messages. */
    whatsapp_offers?: boolean;
    photo_limit: number | null;
  };
}

/**
 * Local preview of a theme without changing the store: `DEV_THEME_OVERRIDE=pulse npm run dev`.
 * Ignored in production builds.
 */
function devThemeOverride(): string | null {
  if (process.env.NODE_ENV === 'production') return null;
  return process.env.DEV_THEME_OVERRIDE?.trim() || null;
}

/** Name used only when the API is down, so a page can still say something. */
export const FALLBACK_BRAND_NAME = 'Ecommee';

export const getStorefront = cache(async (): Promise<StorefrontState> => {
  try {
    const { brand, store, payments, theme, platform_home: home, customer_accounts: accounts, features, preview } = await apiRequest<ResolveResponse>('/storefront/resolve', {
      cache: 'no-store',
    });
    const override = devThemeOverride();
    const themeDocument = override ? fallbackTheme(override) : (theme ?? fallbackTheme(store.theme));
    return {
      status: 'ok',
      brand: {
        name: store.name || brand.name,
        slug: brand.slug,
        subdomain: store.subdomain ?? null,
        description: brand.description,
        logoUrl: store.logo_url ?? brand.logo_url,
        faviconUrl: store.favicon_url,
        primaryColor: store.primary_color,
        secondaryColor: store.secondary_color,
        currency: brand.currency,
        theme: themeDocument.template,
        themeDocument,
        onlinePayments: payments?.online ?? false,
        razorpayKeyId: payments?.razorpay_key_id ?? null,
        cashOnDelivery: payments?.cod ?? true,
        platformHome: home ? { signupUrl: home.signup_url, consoleUrl: home.console_url, demoUrl: home.demo_url } : null,
        customerAccounts: accounts ?? true,
        preview: preview ?? false,
        features: features
          ? {
              whatsappOrderButton: features.whatsapp_order_button,
              whatsappNumber: features.whatsapp_number,
              poweredByFooter: features.powered_by_footer,
              coupons: features.coupons,
              abandonedCartList: features.abandoned_cart_list,
              whatsappOrderRequests: features.whatsapp_order_requests ?? false,
              whatsappOrdering: features.whatsapp_ordering ?? false,
              marketingEmails: features.marketing_emails ?? false,
              whatsappOffers: features.whatsapp_offers ?? false,
              photoLimit: features.photo_limit,
            }
          : NO_FEATURES,
      },
    };
  } catch (error) {
    if (error instanceof ApiError && error.code === 'UNKNOWN_STOREFRONT') return { status: 'unknown' };
    if (error instanceof ApiError && error.code === 'STORE_PAUSED') return { status: 'paused' };
    if (error instanceof ApiError && error.isNotFound) return { status: 'unknown' };
    return { status: 'unavailable' };
  }
});

export async function getBrand(): Promise<StorefrontBrand | null> {
  const state = await getStorefront();
  return state.status === 'ok' ? state.brand : null;
}

export async function brandName(): Promise<string> {
  return (await getBrand())?.name ?? FALLBACK_BRAND_NAME;
}

/** The store's own site settings (CMS): contact details, socials, tagline, announcement bar. */
export interface StoreSite {
  tagline: string | null;
  email: string | null;
  phone: string | null;
  whatsapp: string | null;
  address: string | null;
  socials: Record<string, string>;
  copyright: string | null;
  announcement: { text: string; link: string | null } | null;
  /** The promo bar's messages from the dashboard; null: not set (the template's, else `announcement`). */
  announcementMessages: { text: string; link: string | null }[] | null;
  /** The checkout box's lines from the dashboard; null: not set (the template's, else a generic pair). */
  checkoutPromises: CheckoutPromise[] | null;
}

/** Kept for the pages that only need contact details. */
export type StoreContact = Pick<StoreSite, 'email' | 'phone' | 'whatsapp' | 'address'>;

const NO_SITE: StoreSite = {
  tagline: null,
  email: null,
  phone: null,
  whatsapp: null,
  address: null,
  socials: {},
  copyright: null,
  announcement: null,
  announcementMessages: null,
  checkoutPromises: null,
};

interface SiteResponse {
  tagline: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  whatsapp_number: string | null;
  address: string | null;
  social_links: Record<string, string> | null;
  copyright_text: string | null;
  announcement_text?: string | null;
  announcement_link?: string | null;
  announcement_messages?: { text: string; link: string | null }[] | null;
  checkout_promises?: CheckoutPromise[] | null;
}

/** One request per render, shared like getStorefront(). Never throws: this is optional chrome. */
export const getStoreSite = cache(async (): Promise<StoreSite> => {
  if ((await getStorefront()).status !== 'ok') return NO_SITE;
  try {
    const site = await apiRequest<SiteResponse>('/storefront/cms/site', { cache: 'no-store' });
    return {
      tagline: site.tagline || null,
      email: site.contact_email || null,
      phone: site.contact_phone || null,
      whatsapp: site.whatsapp_number || null,
      address: site.address || null,
      socials: site.social_links ?? {},
      copyright: site.copyright_text || null,
      announcement: site.announcement_text
        ? { text: site.announcement_text, link: site.announcement_link || null }
        : null,
      announcementMessages: site.announcement_messages ?? null,
      checkoutPromises: site.checkout_promises ?? null,
    };
  } catch {
    return NO_SITE;
  }
});

export async function getStoreContact(): Promise<StoreContact> {
  const { email, phone, whatsapp, address } = await getStoreSite();
  return { email, phone, whatsapp, address };
}
