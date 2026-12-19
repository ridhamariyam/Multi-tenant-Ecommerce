/**
 * A referral code from a brand's link (/register?ref=theirstore), kept until
 * this browser creates its first brand: the account is made first, the brand
 * a step later on the brand list.
 */
const KEY = "ecommee.referral";
/**
 * A Referral Partner's code from their customer link (/register?partner=EP...),
 * kept the same way. Separate from a brand's ?ref= (the two programmes never combine).
 */
const PARTNER_KEY = "ecommee.partner-code";

export function rememberReferral(search: string): void {
  const code = new URLSearchParams(search).get("ref")?.trim().toLowerCase();
  if (!code || !/^[a-z0-9-]{2,63}$/.test(code)) return;
  try {
    localStorage.setItem(KEY, code);
  } catch {
    /* storage off: the referral is simply not kept */
  }
}

export function referralCode(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function forgetReferral(): void {
  try {
    localStorage.removeItem(KEY);
    localStorage.removeItem(PARTNER_KEY);
  } catch {
    /* nothing to forget */
  }
}

export function rememberPartnerCode(search: string): void {
  const code = new URLSearchParams(search).get("partner")?.trim().toUpperCase();
  if (!code || !/^[A-Z0-9]{4,16}$/.test(code)) return;
  try {
    localStorage.setItem(PARTNER_KEY, code);
  } catch {
    /* storage off */
  }
}

export function partnerCode(): string | null {
  try {
    return localStorage.getItem(PARTNER_KEY);
  } catch {
    return null;
  }
}
