/**
 * A referral code from a brand's link (/register?ref=theirstore), kept until
 * this browser creates its first brand: the account is made first, the brand
 * a step later on the brand list.
 */
const KEY = "ecommee.referral";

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
  } catch {
    /* nothing to forget */
  }
}
