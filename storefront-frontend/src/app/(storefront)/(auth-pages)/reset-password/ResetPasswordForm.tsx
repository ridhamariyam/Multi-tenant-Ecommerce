'use client';

import Link from 'next/link';
import { useState, useTransition } from 'react';

import { resetPasswordWithToken } from '@/lib/auth/actions';
import { signInUrl } from '@/lib/auth/sign-in-url';

import styles from '../AuthPages.module.css';

export default function ResetPasswordForm({ token }: { token: string }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const [pending, startTransition] = useTransition();

  if (done) {
    return (
      <>
        <p role="status">Your password is changed and you&apos;ve been signed out everywhere. Sign in with the new password.</p>
        <div className={styles.actions}>
          <Link className={styles.button} href={signInUrl('/account')}>Sign in</Link>
        </div>
      </>
    );
  }

  return (
    <form
      className={styles.form}
      onSubmit={event => {
        event.preventDefault();
        setError('');
        startTransition(async () => {
          const result = await resetPasswordWithToken(token, password);
          if (result.error) setError(result.error);
          else setDone(true);
        });
      }}>
      <label className={styles.label} htmlFor="new-password">New password</label>
      <input
        id="new-password"
        type="password"
        className={styles.input}
        value={password}
        onChange={e => setPassword(e.target.value)}
        autoComplete="new-password"
        minLength={8}
        required
      />
      <p className={styles.hint}>At least 8 characters, not a common password. The link works once, for one hour.</p>
      {error && <p className={styles.error} role="alert">{error}</p>}
      <button type="submit" className={styles.button} disabled={pending || !token}>
        {pending ? 'Saving…' : 'Save new password'}
      </button>
    </form>
  );
}
