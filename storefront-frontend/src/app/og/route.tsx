import { ImageResponse } from 'next/og';

import { mediaUrl } from '@/lib/media';
import { FALLBACK_BRAND_NAME, getBrand } from '@/lib/storefront/brand';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';

/** The store's logo as a data URL, or null when it can't be loaded (the card then shows the name only). */
async function logoDataUrl(url: string | null): Promise<string | null> {
  if (!url) return null;
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(4000) });
    const type = response.headers.get('content-type') ?? '';
    if (!response.ok || !/^image\/(png|jpeg|gif|webp)/.test(type)) return null;
    const bytes = Buffer.from(await response.arrayBuffer());
    return `data:${type.split(';')[0]};base64,${bytes.toString('base64')}`;
  } catch {
    return null;
  }
}

/** The default share card (1200x630) for this domain's brand, for pages without an image of their own. */
export async function GET() {
  const brand = await getBrand();
  const name = brand?.name ?? FALLBACK_BRAND_NAME;
  const tagline = brand ? (brand.description ?? '').split(/(?<=[.!?])\s/)[0].slice(0, 80) : '';
  // Client stores show their own logo on a white card; the demo keeps its name-only card.
  const logo = brand && brand.slug !== DEMO_STORE_SLUG ? await logoDataUrl(mediaUrl(brand.logoUrl)) : null;

  if (logo) {
    return new ImageResponse(
      (
        <div
          style={{
            width: '100%',
            height: '100%',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            alignItems: 'center',
            background: '#ffffff',
            borderBottom: `24px solid ${brand?.primaryColor ?? '#0f1238'}`,
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={logo} alt={name} style={{ maxWidth: 900, maxHeight: 360, objectFit: 'contain' }} />
          {tagline ? <div style={{ fontSize: 40, marginTop: 28, color: brand?.primaryColor ?? '#0f1238' }}>{tagline}</div> : null}
        </div>
      ),
      { width: 1200, height: 630, headers: { 'Cache-Control': 'public, max-age=3600', Vary: 'Host' } },
    );
  }

  return new ImageResponse(
    (
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'center',
          background: brand?.primaryColor ?? '#0f1238',
          color: brand?.secondaryColor ?? '#f3ead8',
        }}
      >
        <div style={{ fontSize: name.length > 12 ? 104 : 168, fontWeight: 700, letterSpacing: -4 }}>{name}</div>
        {tagline ? <div style={{ fontSize: 40, marginTop: 12, opacity: 0.85 }}>{tagline}</div> : null}
      </div>
    ),
    { width: 1200, height: 630, headers: { 'Cache-Control': 'public, max-age=3600', Vary: 'Host' } },
  );
}
