import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import { cache } from 'react';

import { apiRequest } from '@/lib/api/client';
import { shopperHost } from '@/lib/api/visited-host';
import { isMarketingHost } from '@/lib/ecommee-site';
import { getBrand } from '@/lib/storefront/brand';

import { DEMO_SHOP_URL } from './site';

/** The website exists only on its own domain: anywhere else its pages are a 404. */
export async function requireSiteHost(): Promise<void> {
  if (!isMarketingHost(shopperHost(await headers()))) notFound();
}

/** Where the demo store and the merchant console are (from the API; fixed fallbacks). */
export const siteLinks = cache(async () => {
  const home = (await getBrand().catch(() => null))?.platformHome;
  const demo = home?.demoUrl ? `${home.demoUrl.replace(/\/+$/, '')}/products` : DEMO_SHOP_URL;
  return {
    demoUrl: demo,
    consoleUrl: home?.consoleUrl ?? 'https://app.ecommee.online/',
    /** null: sign-up is closed (or the API can't say), so the buttons open WhatsApp. */
    signupUrl: home?.signupUrl ?? null,
  };
});

/** Whether referral rewards are switched on (FEATURE_REFERRALS). Off when the API can't say. */
export const referralsOn = cache(async (): Promise<boolean> => {
  try {
    const flags = await apiRequest<Record<string, boolean>>('/platform/flags', { revalidate: 60, tags: ['platform-flags'] });
    return flags.referrals === true;
  } catch {
    return false;
  }
});
