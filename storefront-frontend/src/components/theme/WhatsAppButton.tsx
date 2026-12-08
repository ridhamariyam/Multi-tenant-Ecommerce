'use client';

import { usePathname } from 'next/navigation';

import { ChatGlyph } from './icons';
import styles from './Theme.module.css';

/** wa.me wants the number as digits only, with the country code (India when none is given). */
export function whatsappLink(number: string, text: string): string {
  let digits = number.replace(/\D/g, '');
  if (digits.length === 10) digits = `91${digits}`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}

/** The floating "chat with the store" button. Hidden in checkout, where it would cover the pay button. */
export default function WhatsAppButton({ number, storeName }: { number: string; storeName: string }) {
  const path = usePathname();
  if (path.startsWith('/checkout')) return null;
  return (
    <a
      className={styles.whatsapp}
      href={whatsappLink(number, `Hi ${storeName}, I have a question about your store.`)}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={`Chat with ${storeName} on WhatsApp`}>
      <ChatGlyph size={26} />
    </a>
  );
}
