import { ImageResponse } from 'next/og';

import { requireSiteHost } from '@/components/ecommee/site/data';

import { LOGO_PATH, LOGO_RATIO, LOGO_VIEWBOX } from './logo';

/** Share cards (1200x630) for the Ecommee website's pages. */
const CARDS: Record<string, { title: string; line: string }> = {
  home: { title: 'Your own online store from ₹699 a month.', line: 'Stop taking orders in DMs. See your store before you pay the first month.' },
  pricing: { title: 'Basic ₹699. Pro ₹1,499. No commission.', line: 'One-time setup fee, then monthly or yearly.' },
  'how-it-works': { title: 'Live in about 8 days.', line: 'Demo, setup fee, we build, you review, you go live.' },
  features: { title: 'UPI, cards, cash on delivery and WhatsApp orders.', line: 'Everything your clothing shop needs to sell online.' },
  demo: { title: 'Try a working store.', line: 'Browse, pick a size, see the checkout.' },
  about: { title: 'Online stores, made in Kerala.', line: 'For businesses that sell on Instagram and WhatsApp.' },
  contact: { title: 'Talk to us on WhatsApp.', line: '+91 90372 06737' },
  refer: { title: 'Invite a business. Get a month free.', line: 'Refer a business to Ecommee.' },
  legal: { title: 'Ecommee', line: 'Your own online store from ₹699 a month.' },
};

export async function GET(_request: Request, { params }: { params: Promise<{ card: string }> }) {
  await requireSiteHost();
  const card = CARDS[(await params).card] ?? CARDS.home;
  const logoH = 64;
  return new ImageResponse(
    (
      <div style={{ width: '100%', height: '100%', display: 'flex', flexDirection: 'column', background: '#000c4e', color: '#fff', padding: '64px 72px 0' }}>
        <svg width={logoH * LOGO_RATIO} height={logoH} viewBox={LOGO_VIEWBOX}>
          <path fill="#ffffff" fillRule="evenodd" d={LOGO_PATH} />
        </svg>
        <div style={{ display: 'flex', flexDirection: 'column', flex: 1, justifyContent: 'center' }}>
          <div style={{ fontSize: card.title.length > 34 ? 66 : 80, fontWeight: 800, lineHeight: 1.05, letterSpacing: -2, maxWidth: 1000 }}>{card.title}</div>
          <div style={{ fontSize: 34, marginTop: 24, color: '#c7cdee', maxWidth: 1000 }}>{card.line}</div>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', margin: '0 -72px' }}>
          <div style={{ height: 18, background: '#c9a043' }} />
          <div style={{ height: 6, background: '#000c4e' }} />
          <div style={{ height: 5, background: '#c9a043' }} />
          <div style={{ height: 14, background: '#000c4e' }} />
        </div>
      </div>
    ),
    { width: 1200, height: 630, headers: { 'Cache-Control': 'public, max-age=86400' } },
  );
}
