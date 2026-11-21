'use client';

import { createContext, useContext } from 'react';

import type { StoreContact, StorefrontBrand } from '@/lib/storefront/brand';

export interface BrandView {
  name: string;
  logoUrl: string | null;
  onlinePayments: boolean;
  razorpayKeyId: string | null;
  /** The store's support email/phone from its site settings (null until the merchant sets them). */
  contactEmail: string | null;
  contactPhone: string | null;
}

const BrandContext = createContext<BrandView>({
  name: 'Ecomme',
  logoUrl: null,
  onlinePayments: false,
  razorpayKeyId: null,
  contactEmail: null,
  contactPhone: null,
});

/** The current store's name and logo, for client components (header, footer). */
export function BrandProvider({
  brand,
  contact,
  children,
}: {
  brand: StorefrontBrand | null;
  contact?: StoreContact;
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
