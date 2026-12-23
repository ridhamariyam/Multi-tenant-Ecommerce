import { apiRequest } from '@/lib/api/client';

export const dynamic = 'force-dynamic';

/** A WhatsApp message's button. Opening it changes nothing: it only goes on to the shop's page. */
export async function GET(_request: Request, { params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  let target = '/';
  try {
    const { url } = await apiRequest<{ url: string }>(`/whatsapp/links/${encodeURIComponent(code)}`, { cache: 'no-store' });
    if (/^https?:\/\//.test(url)) target = url;
  } catch {
    // An old or wrong link opens the Ecommee website.
  }
  return new Response(null, { status: 302, headers: { Location: target, 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex' } });
}
