'use client';

import { createContext, useContext } from 'react';

import type { StoreContact, StorefrontBrand } from '@/lib/storefront/brand';
import { isStreetTheme } from '@/lib/storefront/theme';

export interface BrandView {
  name: string;
  logoUrl: string | null;
  onlinePayments: boolean;
  razorpayKeyId: string | null;
  /** The store's support email/phone from its site settings (null until the merchant sets them). */
  contactEmail: string | null;
  contactPhone: string | null;
  /** The published theme's template ('classic', 'modern', 'luxe', 'street', 'ethnic'); null when the API is unreachable. */
  theme: string | null;
  /** Top-level categories for theme navigation (only loaded for themes that show them). */
  navCategories: NavCategory[];
}

export interface NavCategory {
  name: string;
  href: string;
}

const BrandContext = createContext<BrandView>({
  name: 'Ecomme',
  logoUrl: null,
  onlinePayments: false,
  razorpayKeyId: null,
  contactEmail: null,
  contactPhone: null,
  theme: null,
  navCategories: [],
});

/** The current store's name and logo, for client components (header, footer). */
export function BrandProvider({
  brand,
  contact,
  navCategories = [],
  children,
}: {
  brand: StorefrontBrand | null;
  contact?: StoreContact;
  navCategories?: NavCategory[];
  children: React.ReactNode;
}) {
  return (
    <BrandContext.Provider
      value={{
        name: brand?.name ?? 'Ecomme',
        logoUrl: brand?.logoUrl ?? null,
        onlinePayments: brand?.onlinePayments ?? false,
        razorpayKeyId: brand?.razorpayKeyId ?? null,
        contactEmail: contact?.email ?? null,
        contactPhone: contact?.phone ?? null,
        theme: brand?.theme ?? null,
        navCategories,
      }}>
      {children}
    </BrandContext.Provider>
  );
}

export function useBrand(): BrandView {
  return useContext(BrandContext);
}

/** True when the store uses the street theme. */
export function useIsStreetTheme(): boolean {
  return isStreetTheme(useContext(BrandContext).theme);
}

/** The legacy CliQ. demo store logo path (tenant data): drawn as its CSS lockup rather than as an image. */
export const CLIQ_WORDMARK = '/images/cliq-wordmark.svg';
