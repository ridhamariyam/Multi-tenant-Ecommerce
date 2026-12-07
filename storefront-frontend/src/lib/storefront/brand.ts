import { cache } from 'react';

import { apiRequest } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import { fallbackTheme } from '@/lib/storefront/themeFallback';
import type { ThemeDocument } from '@/types/theme';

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
}

export type StorefrontState =
  | { status: 'ok'; brand: StorefrontBrand }
  /** No published store answers at this domain. */
  | { status: 'unknown' }
  /** The API could not be reached; pages render with fallbacks and fail on their own data. */
  | { status: 'unavailable' };

interface ResolveResponse {
  brand: { name: string; slug: string; description: string | null; logo_url: string | null; currency: string };
  store: {
    name: string;
    theme: string;
    logo_url: string | null;
    favicon_url: string | null;
    primary_color: string | null;
    secondary_color: string | null;
  };
  payments?: { online: boolean; razorpay_key_id: string | null };
  /** Absent from an API older than the theme engine. */
  theme?: ThemeDocument;
}

/**
 * Local preview of a theme without changing the store: `DEV_THEME_OVERRIDE=street npm run dev`.
 * Ignored in production builds.
 */
function devThemeOverride(): string | null {
  if (process.env.NODE_ENV === 'production') return null;
  return process.env.DEV_THEME_OVERRIDE?.trim() || null;
}

/** Name used only when the API is down, so a page can still say something. */
export const FALLBACK_BRAND_NAME = 'Ecomme';

export const getStorefront = cache(async (): Promise<StorefrontState> => {
  try {
    const { brand, store, payments, theme } = await apiRequest<ResolveResponse>('/storefront/resolve', {
      cache: 'no-store',
    });
    const override = devThemeOverride();
    const themeDocument = override ? fallbackTheme(override) : (theme ?? fallbackTheme(store.theme));
    return {
      status: 'ok',
      brand: {
        name: store.name || brand.name,
        slug: brand.slug,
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
      },
    };
  } catch (error) {
    if (error instanceof ApiError && error.code === 'UNKNOWN_STOREFRONT') return { status: 'unknown' };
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

/** The store's own contact details (CMS site settings); null fields when not set yet. */
export interface StoreContact {
  email: string | null;
  phone: string | null;
  whatsapp: string | null;
  address: string | null;
}

const NO_CONTACT: StoreContact = { email: null, phone: null, whatsapp: null, address: null };

/** One request per render, shared like getStorefront(). Never throws: contact is optional chrome. */
export const getStoreContact = cache(async (): Promise<StoreContact> => {
  if ((await getStorefront()).status !== 'ok') return NO_CONTACT;
  try {
    const site = await apiRequest<{
      contact_email: string | null;
      contact_phone: string | null;
      whatsapp_number: string | null;
      address: string | null;
    }>('/storefront/cms/site', { cache: 'no-store' });
    return {
      email: site.contact_email || null,
      phone: site.contact_phone || null,
      whatsapp: site.whatsapp_number || null,
      address: site.address || null,
    };
  } catch {
    return NO_CONTACT;
  }
});
