/**
 * A client store's template with its dashboard settings filled in: the promo
 * bar (Site settings' announcement messages), the footer's contact details and
 * socials (Store details, the same source as the Contact page) and the checkout
 * box. A setting left unset keeps the template's own text, so a store whose
 * settings hold the template's text looks exactly as before.
 *
 * Never used for the demo store: its template is fixed.
 */
import { getStoreSite } from './brand';
import { classicDesign } from './design';
import type { StoreSite } from './brand';
import { sizeDemo } from './sizeDemo';
import type { CheckoutPromise, ClassicFooterDemo, DemoLink, SizeDemo } from './sizeDemo';
import { DEMO_STORE_SLUG } from './slydDemo';

type FooterSocial = ClassicFooterDemo['socials'][number];

/** The socials the footer draws, in the order it draws them. */
const FOOTER_NETWORKS = [
  ['instagram', 'Instagram'],
  ['facebook', 'Facebook'],
  ['youtube', 'YouTube'],
  ['tiktok', 'TikTok'],
] as const;

const digits = (value: string) => value.replace(/\D/g, '');

/**
 * The address as footer lines: its own line breaks, else, when it is long enough
 * (four or more parts), the first two comma-separated parts and then the rest.
 */
export function addressLines(address: string): string[] {
  const lines = address.split(/\r?\n/).map(l => l.trim().replace(/,$/, '')).filter(Boolean);
  if (lines.length > 1) return lines;
  const parts = address.split(',').map(p => p.trim()).filter(Boolean);
  return parts.length >= 4 ? [parts.slice(0, 2).join(', '), parts.slice(2).join(', ')] : [address.trim()];
}

function contactLink(link: DemoLink, site: StoreSite, storeName: string): DemoLink | null {
  const { contact, line, ...rest } = link;
  switch (contact) {
    case undefined:
      return link;
    case 'whatsapp':
      return site.whatsapp ? { ...rest, label: `WhatsApp ${site.whatsapp}`, href: `https://wa.me/${digits(site.whatsapp)}` } : null;
    case 'phone':
      return site.phone ? { ...rest, label: `Call ${site.phone}`, href: `tel:${site.phone.replace(/[^\d+]/g, '')}` } : null;
    case 'email':
      return site.email ? { ...rest, label: site.email, href: `mailto:${site.email}` } : null;
    case 'address': {
      if (!site.address) return null;
      const text = addressLines(site.address)[line ?? 0];
      if (!text) return null;
      const query = `${storeName}, ${site.address.replace(/\s*\r?\n\s*/g, ', ')}`;
      return { ...rest, label: text, href: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}` };
    }
  }
}

export function withSiteSettings(template: SizeDemo, site: StoreSite, storeName: string): SizeDemo {
  const header = site.announcementMessages ? { ...template.header, promo: site.announcementMessages } : template.header;
  const footer = template.footer && {
    ...template.footer,
    columns: template.footer.columns.map(column => ({
      ...column,
      links: column.links.flatMap(link => contactLink(link, site, storeName) ?? []),
    })),
    socials: FOOTER_NETWORKS.flatMap(([network, name]): FooterSocial[] =>
      site.socials[network] ? [{ network, label: `${storeName} on ${name}`, href: site.socials[network] }] : [],
    ),
  };
  const checkoutPromises: CheckoutPromise[] | undefined = site.checkoutPromises ?? template.checkoutPromises;
  return { ...template, header, footer, checkoutPromises };
}

/**
 * A client store's Classic content (its saved design from the console's Store design page, else
 * its code template) with its dashboard settings filled in; the demo exactly as it is.
 */
export async function storeDesign(
  store?: { slug: string; subdomain?: string | null; name: string; onlinePayments?: boolean } | null,
): Promise<SizeDemo | null> {
  const template = sizeDemo(store);
  if (!template || !store || store.slug === DEMO_STORE_SLUG) return template;
  const designed = (await classicDesign(store)) ?? template;
  const content = withSiteSettings(designed, await getStoreSite(), store.name);
  return store.onlinePayments === false ? withoutOnlinePayment(content) : content;
}

const PAY_ONLINE = /pay(ing)? online|\bupi\b|net ?banking|razorpay|credit card|debit card/i;

/**
 * While a client store takes no online payment (orders go by WhatsApp), it promises none:
 * no "Pay online" line in the promo bar and no card / UPI badges in the footer.
 */
export function withoutOnlinePayment(content: SizeDemo): SizeDemo {
  const promo = content.header.promo?.filter(item => !PAY_ONLINE.test(item.text));
  return {
    ...content,
    header: { ...content.header, promo: promo?.length ? promo : content.header.promo },
    footer: content.footer && { ...content.footer, payments: [] },
  };
}
