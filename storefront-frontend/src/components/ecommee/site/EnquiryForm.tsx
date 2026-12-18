'use client';

import { useActionState } from 'react';

import { WhatsAppIcon } from './icons';
import { sendEnquiry, type EnquiryState } from './enquiry-action';
import { whatsappLink } from './site';
import s from './site.module.css';

const START: EnquiryState = { status: 'idle', message: null, fields: {}, values: {} };

/** Name, business, phone and what they sell. A hidden "website" field catches bots. */
export default function EnquiryForm() {
  const [state, action, pending] = useActionState(sendEnquiry, START);

  if (state.status === 'sent') {
    return (
      <div className={s.formDone} role="status">
        <h2>Thank you. We’ll message you on WhatsApp soon.</h2>
        <p style={{ marginTop: 8 }}>
          In a hurry?{' '}
          <a href={whatsappLink()} target="_blank" rel="noopener">
            Message us now
          </a>
          .
        </p>
      </div>
    );
  }

  const field = (name: keyof EnquiryState['fields'], label: string, props: Record<string, unknown>, hint?: string) => {
    const error = state.fields[name];
    const ids = [hint ? `${name}-hint` : null, error ? `${name}-error` : null].filter(Boolean).join(' ') || undefined;
    const Tag = name === 'sells' ? 'textarea' : 'input';
    return (
      <div className={s.field}>
        <label htmlFor={`enquiry-${name}`}>{label}</label>
        {hint && (
          <span id={`${name}-hint`} className={s.hint}>
            {hint}
          </span>
        )}
        <Tag id={`enquiry-${name}`} name={name} defaultValue={state.values[name] ?? ''} aria-invalid={error ? true : undefined} aria-describedby={ids} required {...props} />
        {error && (
          <span id={`${name}-error`} className={s.error}>
            {error}
          </span>
        )}
      </div>
    );
  };

  return (
    <form action={action} className={s.form} noValidate>
      {state.message && (
        <p className={s.error} role="alert">
          {state.message}
        </p>
      )}
      {field('name', 'Your name', { autoComplete: 'name', maxLength: 80 })}
      {field('business', 'Business name', { autoComplete: 'organization', maxLength: 120 })}
      {field('phone', 'WhatsApp number', { type: 'tel', autoComplete: 'tel', inputMode: 'tel', maxLength: 20 }, 'We reply on WhatsApp. 10-digit Indian mobile number.')}
      {field('sells', 'What do you sell?', { maxLength: 300, rows: 3 }, 'For example: abayas and hijabs, bridal wear, kids’ clothes.')}
      <div className={s.honey} aria-hidden="true">
        <label htmlFor="enquiry-website">Leave this empty</label>
        <input id="enquiry-website" name="website" tabIndex={-1} autoComplete="off" />
      </div>
      <div className={s.actions}>
        <button type="submit" className={`${s.btn} ${s.btnPrimary}`} disabled={pending}>
          {pending ? 'Sending…' : 'Send enquiry'}
        </button>
        <a href={whatsappLink()} className={`${s.btn} ${s.btnWa}`} target="_blank" rel="noopener">
          <WhatsAppIcon />
          WhatsApp us instead
        </a>
      </div>
    </form>
  );
}
