'use client';

import Script from 'next/script';
import { useEffect, useRef, useState, useTransition } from 'react';

import BrandLogo from '@/components/BrandLogo';
import EmailSignIn from '@/components/EmailSignIn';
import PhoneSignIn from '@/components/PhoneSignIn';
import { useBrand } from '@/context/BrandContext';
import type { SignInMethods } from '@/lib/api/auth';
import { signInWithGoogleCredential } from '@/lib/auth/actions';

import styles from './SignInModal.module.css';

const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (options: { client_id: string; ux_mode: 'popup'; callback: (response: { credential: string }) => void }) => void;
          renderButton: (element: HTMLElement, options: { theme: string; size: string; text: string; width: number }) => void;
        };
      };
    };
  }
}

/**
 * Sign-in over whatever page the shopper is on, offering only what this
 * store's plan allows (GET /storefront/auth-methods): email + password and
 * Google on every plan, phone OTP on Growth and above while the store has
 * messages left. Guest checkout needs no account at all.
 */
export default function SignInModal({ next, onClose }: { next: string; onClose: () => void }) {
  const brand = useBrand();
  const [methods, setMethods] = useState<SignInMethods | null>(null);
  const [usePhone, setUsePhone] = useState(false);
  const [googleError, setGoogleError] = useState('');
  const [mockEmail, setMockEmail] = useState('');
  const [, startTransition] = useTransition();
  const googleButtonRef = useRef<HTMLDivElement>(null);

  const googleConfigured = Boolean(GOOGLE_CLIENT_ID) && Boolean(methods?.google);
  const phoneOffered = Boolean(methods?.phone_otp);

  useEffect(() => {
    let live = true;
    fetch('/api/v1/storefront/auth-methods', { cache: 'no-store' })
      .then(response => response.json())
      .then(body => live && setMethods(body.data ?? null))
      .catch(() => live && setMethods(null));
    return () => {
      live = false;
    };
  }, []);

  // Escape closes, and the page underneath stops scrolling while open.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = overflow;
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [onClose]);

  const signInWithGoogle = (credential: string) => {
    setGoogleError('');
    startTransition(async () => {
      try {
        const result = await signInWithGoogleCredential(credential, next);
        if (result?.error) setGoogleError(result.error);
      } catch {
        setGoogleError('Could not complete Google sign-in. Please try again.');
      }
    });
  };

  const initializeGoogle = () => {
    const button = googleButtonRef.current;
    if (!GOOGLE_CLIENT_ID || !window.google || !button || button.dataset.initialized) return;
    button.dataset.initialized = 'true';
    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      ux_mode: 'popup',
      callback: response => {
        if (!response.credential) setGoogleError('Google sign-in did not return a credential. Try again.');
        else signInWithGoogle(response.credential);
      },
    });
    window.google.accounts.id.renderButton(button, {
      theme: 'outline',
      size: 'large',
      text: 'continue_with',
      width: Math.min(Math.floor(button.getBoundingClientRect().width), 400),
    });
  };

  return (
    <>
      {googleConfigured && (
        <Script
          src="https://accounts.google.com/gsi/client"
          strategy="afterInteractive"
          onReady={initializeGoogle}
          onError={() => setGoogleError('Could not load Google sign-in. Check your connection and retry.')}
        />
      )}

      <div
        className={styles.overlay}
        onMouseDown={event => {
          if (event.target === event.currentTarget) onClose();
        }}>
        <div className={styles.modal} role="dialog" aria-modal="true" aria-labelledby="signin-modal-title">
          <button type="button" className={styles.close} onClick={onClose} aria-label="Close sign in">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M5 5l14 14M19 5L5 19" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>

          <div className={styles.brandPanel}>
            <BrandLogo
              cliqMark={
                <div className={styles.brandLockup} role="img" aria-label={brand.name}>
                  <span className={styles.brandSymbol} aria-hidden="true" />
                  <span className={styles.brandWordmark} aria-hidden="true" />
                </div>
              }
              className={styles.brandImage}
              textClassName={styles.brandName}
            />
          </div>

          <section className={styles.formPanel}>
            <div className={styles.formInner}>
              <h2 id="signin-modal-title" className={styles.title}>Sign in</h2>

              {usePhone && phoneOffered ? (
                <PhoneSignIn next={next} onUnavailable={() => setMethods(m => (m ? { ...m, phone_otp: false } : m))} />
              ) : (
                <EmailSignIn next={next} storeName={brand.name} />
              )}

              {googleConfigured && (
                <>
                  <div className={styles.divider}><span>OR CONTINUE WITH</span></div>
                  <div className={styles.googleButton}>
                    <div ref={googleButtonRef} />
                  </div>
                </>
              )}

              {methods?.google_mock && (
                <form
                  className={styles.fields}
                  data-testid="google-mock"
                  onSubmit={event => {
                    event.preventDefault();
                    signInWithGoogle(`mock:${mockEmail.trim()}`);
                  }}>
                  <div className={styles.divider}><span>GOOGLE (TEST STAND-IN)</span></div>
                  <label className={styles.label} htmlFor="signin-google-mock">Google account email (development only)</label>
                  <input id="signin-google-mock" type="email" className={styles.input} value={mockEmail} onChange={e => setMockEmail(e.target.value)} />
                  <button type="submit" className={styles.continue}>Continue with Google (test)</button>
                </form>
              )}
              {googleError && <p className={styles.error} role="alert">{googleError}</p>}

              {phoneOffered && (
                <button type="button" className={styles.altMethod} data-testid="use-phone" onClick={() => setUsePhone(v => !v)}>
                  {usePhone ? 'Use email instead' : 'Use your phone number instead'}
                </button>
              )}

              <p className={styles.note}>Just want to buy? You can check out as a guest from your bag, no account needed.</p>
            </div>
          </section>
        </div>
      </div>
    </>
  );
}
