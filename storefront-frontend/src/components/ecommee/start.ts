import { whatsappLink } from './site/site';

/** What a "start" button says and does. `link` spreads onto the <a>. */
export type StartAction = {
  open: boolean;
  label: string;
  link: { href: string; target?: '_blank'; rel?: string; 'aria-label'?: string };
};

/**
 * A button that starts a new store. With public sign-up on it goes there; closed (signupUrl
 * is null) it opens WhatsApp with the plan already in the message, and the team sends a private link.
 */
export function startAction(signupUrl: string | null, label: string, { plan, store }: { plan?: string; store?: string } = {}): StartAction {
  if (signupUrl) {
    const query = new URLSearchParams();
    if (plan) query.set('plan', plan.toLowerCase());
    if (store) query.set('store', store);
    const extra = query.toString();
    return { open: true, label, link: { href: extra ? `${signupUrl}${signupUrl.includes('?') ? '&' : '?'}${extra}` : signupUrl } };
  }
  const text = `${plan ? `Hi Ecommee, I would like an online store on the ${plan} plan.` : 'Hi Ecommee, I would like an online store for my business.'}${store ? `\nStore name: ${store}` : ''}`;
  return {
    open: false,
    label: 'Talk to us on WhatsApp',
    link: { href: whatsappLink(text), target: '_blank', rel: 'noopener', ...(plan ? { 'aria-label': `Talk to us on WhatsApp about ${plan}` } : {}) },
  };
}
