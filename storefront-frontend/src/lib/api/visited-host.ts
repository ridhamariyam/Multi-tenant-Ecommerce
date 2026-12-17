import { unstable_rethrow } from 'next/navigation';

/**
 * The domain the shopper is on, for server-side API calls.
 *
 * The API picks the brand from the host it is asked about. Server-side calls
 * go straight to the API, so they say which storefront domain they are for
 * with X-Forwarded-Host (honoured when the API has TRUST_FORWARDED_HOST).
 * Next keys its fetch cache on request headers, so cached catalogue reads
 * stay separate per brand.
 *
 * Null in the browser (calls go through the same-origin /api/v1 proxy,
 * which sets the header itself) and outside a request (build time).
 */
export async function visitedHost(): Promise<string | null> {
  if (typeof window !== 'undefined') return null;
  try {
    const { headers } = await import('next/headers');
    return shopperHost(await headers());
  } catch (error) {
    // Let Next's own signals (dynamic rendering, redirects) through.
    unstable_rethrow(error);
    return null;
  }
}

/**
 * The shopper's IP, for server-side API calls.
 *
 * Server-side calls reach the API from the storefront container, so without
 * this every shopper of a brand would share one per-IP rate limit (guest
 * checkout, order tracking, search, sign-in). Caddy sets X-Forwarded-For to
 * the connecting client and ignores any value the client sent, so the first
 * entry is the shopper. Null in the browser and outside a request.
 */
export async function visitorIp(): Promise<string | null> {
  if (typeof window !== 'undefined') return null;
  try {
    const { headers } = await import('next/headers');
    return forwardedClientIp((await headers()).get('x-forwarded-for'));
  } catch (error) {
    unstable_rethrow(error);
    return null;
  }
}

/** First address in an X-Forwarded-For value (the original client). */
export function forwardedClientIp(value: string | null | undefined): string | null {
  return value?.split(',')[0]?.trim() || null;
}

/**
 * The storefront domain a request is for.
 *
 * In local development only, a tunnel (VS Code / devtunnels) rewrites Host to
 * localhost:3000 and puts the public address in X-Forwarded-Host; honour that so
 * a tunnel address registered as a brand's domain opens that brand's store.
 * In production the Host header is authoritative (Caddy sets it).
 */
export function shopperHost(h: { get(name: string): string | null }): string | null {
  if (process.env.NODE_ENV !== 'production') {
    const forwarded = h.get('x-forwarded-host')?.split(',')[0]?.trim();
    if (forwarded) return forwarded;
  }
  return h.get('host');
}

/** The cookie that holds a store's private review link (set by middleware from ?preview=). */
export const STORE_PREVIEW_COOKIE = 'store_preview';

/**
 * The private review token, for server-side API calls: the API then serves the
 * client's unpublished store to them alone. Null without one, in the browser
 * and outside a request.
 */
export async function storePreview(): Promise<string | null> {
  if (typeof window !== 'undefined') return null;
  try {
    const { cookies } = await import('next/headers');
    const value = (await cookies()).get(STORE_PREVIEW_COOKIE)?.value ?? null;
    return value && /^[A-Za-z0-9._-]{10,400}$/.test(value) ? value : null;
  } catch (error) {
    unstable_rethrow(error);
    return null;
  }
}
