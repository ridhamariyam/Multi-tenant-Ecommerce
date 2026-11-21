'use client';

import { useState, useTransition } from 'react';

import { sendPhoneCode, signInWithPhoneCode } from '@/lib/auth/actions';

import styles from './SignInModal.module.css';

/** Phone OTP sent by the server (each text is metered against the store's plan). */
export default function PhoneSignIn({ next, onUnavailable }: { next: string; onUnavailable: () => void }) {
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [step, setStep] = useState<'phone' | 'code'>('phone');
  const [error, setError] = useState('');
  const [pending, startTransition] = useTransition();

  const send = (event?: React.FormEvent) => {
    event?.preventDefault();
    setError('');
    startTransition(async () => {
      const result = await sendPhoneCode(phone.trim());
      if (result.sent) setStep('code');
      else {
        setError(result.error ?? 'Could not send the code.');
        if (result.exhausted) onUnavailable();
      }
    });
  };

  const verify = (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    startTransition(async () => {
      const result = await signInWithPhoneCode(phone.trim(), code, next);
      if (result?.error) setError(result.error);
    });
  };

  if (step === 'phone') {
    return (
      <form className={styles.fields} onSubmit={send} noValidate aria-label="Sign in with phone" data-testid="phone-signin">
        <div className={styles.fieldGroup}>
          <label className={styles.label} htmlFor="signin-phone">Mobile number</label>
          <input id="signin-phone" type="tel" inputMode="tel" className={styles.input} value={phone} onChange={e => setPhone(e.target.value)} autoComplete="tel" />
        </div>
        {error && <p className={styles.error} role="alert">{error}</p>}
        <button type="submit" className={styles.continue} disabled={pending || !phone.trim()}>
          {pending ? 'Sending code…' : 'Text me a code'}
        </button>
      </form>
    );
  }
  return (
    <form className={styles.fields} onSubmit={verify} noValidate aria-label="Enter the code">
      <p className={styles.verifyIntro}>Enter the code sent to {phone}.</p>
      <div className={styles.fieldGroup}>
        <label className={styles.label} htmlFor="signin-otp">Code</label>
        <input
          id="signin-otp"
          inputMode="numeric"
          pattern="[0-9]*"
          maxLength={8}
          className={styles.input}
          value={code}
          onChange={e => setCode(e.target.value.replace(/\D/g, ''))}
          autoComplete="one-time-code"
        />
      </div>
      {error && <p className={styles.error} role="alert">{error}</p>}
      <button type="submit" className={styles.continue} disabled={pending || code.length < 4}>
        {pending ? 'Checking…' : 'Sign in'}
      </button>
      <div className={styles.resend}>
        <button type="button" onClick={() => send()} disabled={pending}>Send again</button>
        <button type="button" onClick={() => { setStep('phone'); setCode(''); setError(''); }}>Change number</button>
      </div>
    </form>
  );
}
