'use client';

import { useEffect, useRef } from 'react';

import { trackAds } from '@/lib/ads';
import type { AdsEventName, AdsItem } from '@/lib/ads';

/** Sends one ads event when shown (product view, checkout, purchase); see lib/ads. */
export default function AdsEvent({
  event,
  value,
  currency,
  items,
  orderNumber,
}: {
  event: AdsEventName;
  value: number;
  currency: string;
  items: AdsItem[];
  orderNumber?: string;
}) {
  const sent = useRef<string | null>(null);
  const key = `${event}:${orderNumber ?? items.map(i => i.id).join(',')}`;
  useEffect(() => {
    if (sent.current === key) return;
    let tries = 0;
    // The pixel scripts load after the page: wait for them a little.
    const attempt = () => {
      if (sent.current === key) return;
      const w = window as unknown as { fbq?: unknown; gtag?: unknown };
      if (w.fbq || w.gtag || tries >= 20) {
        sent.current = key;
        trackAds(event, { value, currency, items, orderNumber });
        return;
      }
      tries += 1;
      timer = window.setTimeout(attempt, 250);
    };
    let timer = window.setTimeout(attempt, 0);
    return () => window.clearTimeout(timer);
  }, [key, event, value, currency, items, orderNumber]);
  return null;
}
