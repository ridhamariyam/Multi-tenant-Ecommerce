import type { Metadata } from 'next';

import styles from '../AuthPages.module.css';
import ResetPasswordForm from './ResetPasswordForm';

export const metadata: Metadata = { title: 'Choose a new password', robots: { index: false } };

/** The link from the reset email: single use, one hour. Every signed-in session ends when it is used. */
export default async function ResetPasswordPage({ searchParams }: { searchParams: Promise<{ token?: string }> }) {
  const { token } = await searchParams;
  return (
    <main className={styles.page}>
      <section className={styles.card} aria-labelledby="reset-title">
        <h1 id="reset-title" className={styles.title}>Choose a new password</h1>
        <ResetPasswordForm token={token ?? ''} />
      </section>
    </main>
  );
}
