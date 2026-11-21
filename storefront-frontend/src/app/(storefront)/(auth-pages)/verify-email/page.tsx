import type { Metadata } from 'next';
import Link from 'next/link';

import { authApi } from '@/lib/api/auth';
import { ApiError } from '@/lib/api/errors';

import styles from '../AuthPages.module.css';

export const metadata: Metadata = { title: 'Confirm your email', robots: { index: false } };
export const dynamic = 'force-dynamic';

/** The link from the confirmation email: single use, 24 hours. Links earlier guest orders with this email. */
export default async function VerifyEmailPage({ searchParams }: { searchParams: Promise<{ token?: string }> }) {
  const { token } = await searchParams;
  let outcome: { ok: true; linked: number } | { ok: false; message: string };
  try {
    if (!token) {
      outcome = { ok: false, message: 'This link is incomplete. Open it from the email again.' };
    } else {
      const result = await authApi.verifyEmail(token);
      outcome = { ok: true, linked: result.linked_orders };
    }
  } catch (error) {
    outcome = { ok: false, message: error instanceof ApiError ? error.message : 'Could not confirm your email right now. Try again shortly.' };
  }

  return (
    <main className={styles.page}>
      <section className={styles.card} aria-labelledby="verify-title">
        <h1 id="verify-title" className={styles.title}>{outcome.ok ? 'Email confirmed' : 'Link not valid'}</h1>
        {outcome.ok ? (
          <p data-testid="email-verified">
            Thanks, your email is confirmed.
            {outcome.linked > 0
              ? ` ${outcome.linked === 1 ? 'An earlier order' : `${outcome.linked} earlier orders`} placed with this email ${outcome.linked === 1 ? 'is' : 'are'} now in My Orders.`
              : ''}
          </p>
        ) : (
          <p role="alert">{outcome.message}</p>
        )}
        <div className={styles.actions}>
          <Link className={styles.button} href="/account/orders">My orders</Link>
          <Link className={styles.link} href="/">Continue shopping</Link>
        </div>
      </section>
    </main>
  );
}
