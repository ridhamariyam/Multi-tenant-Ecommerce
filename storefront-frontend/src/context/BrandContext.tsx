'use client';

import { createContext, useContext } from 'react';

import type { StoreSite, StorefrontBrand } from '@/lib/storefront/brand';
import { NO_FEATURES } from '@/lib/storefront/features';
import type { StorefrontFeatures } from '@/lib/storefront/features';

export interface BrandView {
  name: string;
  logoUrl: string | null;
  onlinePayments: boolean;
  razorpayKeyId: string | null;
  /** The store's support email/phone from its site settings (null until the merchant sets them). */
  contactEmail: string | null;
  contactPhone: string | null;
  /** The published theme's template ('classic' or 'pulse'); null when the API is unreachable. */
  theme: string | null;
  /** Top-level categories for the header and footer. */
  navCategories: NavCategory[];
  /** Site settings: tagline, socials, WhatsApp, announcement bar (null fields until set). */
  site: StoreSite | null;
  /** Shoppers may sign in and keep a wishlist; false on Basic (guest orders only). */
  customerAccounts: boolean;
  /** What the store's plan switches on for shoppers. */
  features: StorefrontFeatures;
}

export interface NavCategory {
  name: string;
  href: string;
}

const BrandContext = createContext<BrandView>({
  name: 'Ecommee',
  logoUrl: null,
  onlinePayments: false,
  razorpayKeyId: null,
  contactEmail: null,
  contactPhone: null,
  theme: null,
  navCategories: [],
  site: null,
  customerAccounts: true,
  features: NO_FEATURES,
});

/** The current store's name and logo, for client components (header, footer). */
export function BrandProvider({
  brand,
  site = null,
  navCategories = [],
  children,
}: {
  brand: StorefrontBrand | null;
  site?: StoreSite | null;
  navCategories?: NavCategory[];
  children: React.ReactNode;
}) {
  return (
    <BrandContext.Provider
      value={{
        name: brand?.name ?? 'Ecommee',
        logoUrl: brand?.logoUrl ?? null,
        onlinePayments: brand?.onlinePayments ?? false,
        razorpayKeyId: brand?.razorpayKeyId ?? null,
        contactEmail: site?.email ?? null,
        contactPhone: site?.phone ?? null,
        theme: brand?.theme ?? null,
        navCategories,
        site,
        customerAccounts: brand?.customerAccounts ?? true,
        features: brand?.features ?? NO_FEATURES,
      }}>
      {children}
    </BrandContext.Provider>
  );
}

export function useBrand(): BrandView {
  return useContext(BrandContext);
}

/** The legacy CliQ. demo store logo path (tenant data): drawn as its CSS lockup rather than as an image. */
export const CLIQ_WORDMARK = '/images/cliq-wordmark.svg';
