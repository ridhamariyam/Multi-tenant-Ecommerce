'use client';

import { useState, useTransition } from 'react';

import { requestPasswordReset, signInWithEmail, signUpWithEmail } from '@/lib/auth/actions';

import styles from './SignInModal.module.css';

type Mode = 'signin' | 'signup' | 'forgot';

/**
 * Email + password at this store: sign in, create an account, or ask for a
 * reset link. Accounts belong to this store only. The reset answer is the
 * same whether or not the email has an account.
 */
export default function EmailSignIn({ next, storeName }: { next: string; storeName: string }) {
  const [mode, setMode] = useState<Mode>('signin');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [sent, setSent] = useState(false);
  const [pending, startTransition] = useTransition();

  const switchTo = (to: Mode) => {
    setMode(to);
    setError('');
    setFieldErrors({});
    setSent(false);
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    setFieldErrors({});
    startTransition(async () => {
      if (mode === 'forgot') {
        const result = await requestPasswordReset(email.trim());
        if (result.error) setError(result.error);
        else setSent(true);
        return;
      }
      const result =
        mode === 'signin'
          ? await signInWithEmail(email.trim(), password, next)
          : await signUpWithEmail(name.trim(), email.trim(), password, next);
      // A successful action redirects; anything returned is an error.
      if (result?.error) {
        setError(result.error);
        setFieldErrors(result.fieldErrors ?? {});
      }
    });
  };

  const title = mode === 'signin' ? 'Sign in with email' : mode === 'signup' ? `Create your ${storeName} account` : 'Reset your password';

  return (
    <form className={styles.fields} onSubmit={submit} noValidate aria-label={title} data-testid={`email-${mode}`}>
      <p className={styles.verifyIntro}>{title}</p>
      {mode === 'signup' && (
        <div className={styles.fieldGroup}>
          <label className={styles.label} htmlFor="signin-name">Name</label>
          <input id="signin-name" className={styles.input} value={name} onChange={e => setName(e.target.value)} autoComplete="name" maxLength={150} />
        </div>
      )}
      <div className={styles.fieldGroup}>
        <label className={styles.label} htmlFor="signin-email">Email</label>
        <input
          id="signin-email"
          type="email"
          className={styles.input}
          value={email}
          onChange={e => setEmail(e.target.value)}
          autoComplete="email"
          inputMode="email"
          aria-invalid={fieldErrors.email ? true : undefined}
        />
        {fieldErrors.email && <p className={styles.error}>{fieldErrors.email}</p>}
      </div>
      {mode !== 'forgot' && (
        <div className={styles.fieldGroup}>
          <label className={styles.label} htmlFor="signin-password">Password</label>
          <input
            id="signin-password"
            type="password"
            className={styles.input}
            value={password}
            onChange={e => setPassword(e.target.value)}
            autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
            minLength={mode === 'signup' ? 8 : undefined}
            aria-invalid={fieldErrors.password ? true : undefined}
            aria-describedby={mode === 'signup' ? 'signin-password-hint' : undefined}
          />
          {mode === 'signup' && <p id="signin-password-hint" className={styles.hint}>At least 8 characters, not a common password.</p>}
          {fieldErrors.password && <p className={styles.error}>{fieldErrors.password}</p>}
        </div>
      )}
      {error && <p className={styles.error} role="alert">{error}</p>}
      {sent && (
        <p className={styles.hint} role="status">
          If an account uses that email, we&apos;ve sent a link to reset the password. It works for one hour.
        </p>
      )}
      <button type="submit" className={styles.continue} disabled={pending}>
        {pending ? 'Please wait…' : mode === 'signin' ? 'Sign in' : mode === 'signup' ? 'Create account' : 'Email me a link'}
      </button>
      <div className={styles.resend}>
        {mode === 'signin' ? (
          <>
            <button type="button" onClick={() => switchTo('signup')}>Create an account</button>
            <button type="button" onClick={() => switchTo('forgot')}>Forgot password?</button>
          </>
        ) : (
          <button type="button" onClick={() => switchTo('signin')}>Back to sign in</button>
        )}
      </div>
    </form>
  );
}
