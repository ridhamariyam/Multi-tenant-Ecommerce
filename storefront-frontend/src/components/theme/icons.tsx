/**
 * Line icons for the Classic and Pulse templates. Drawn for Ecommee on a
 * 24px grid, 1.6px strokes, round caps; colour comes from currentColor.
 */
import type { ReactNode } from 'react';

import type { TrustIcon } from '@/types/theme';

function Icon({ size = 22, children, label }: { size?: number; children: ReactNode; label?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}>
      {children}
    </svg>
  );
}

export const MenuGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <path d="M4 7h16M4 12h16M4 17h10" />
  </Icon>
);

export const CloseGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <path d="M6 6l12 12M18 6 6 18" />
  </Icon>
);

export const SearchGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <circle cx="11" cy="11" r="6.5" />
    <path d="m16 16 4 4" />
  </Icon>
);

export const BagGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <path d="M5 8.5h14l-1 11a1.5 1.5 0 0 1-1.5 1.4h-9A1.5 1.5 0 0 1 6 19.5l-1-11Z" />
    <path d="M9 10.5V7a3 3 0 0 1 6 0v3.5" />
  </Icon>
);

export const HeartGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <path d="M12 19.5s-7.5-4.4-7.5-10A4.2 4.2 0 0 1 12 7a4.2 4.2 0 0 1 7.5 2.5c0 5.6-7.5 10-7.5 10Z" />
  </Icon>
);

export const PersonGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <circle cx="12" cy="8.5" r="3.5" />
    <path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5" />
  </Icon>
);

export const ArrowGlyph = ({ size, direction = 'right' }: { size?: number; direction?: 'left' | 'right' }) => (
  <Icon size={size}>
    {direction === 'right' ? <path d="M5 12h14M13 6l6 6-6 6" /> : <path d="M19 12H5M11 6l-6 6 6 6" />}
  </Icon>
);

export const StarGlyph = ({ filled }: { filled: boolean }) => (
  <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
    <path
      d="m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9L12 3.5Z"
      fill={filled ? 'currentColor' : 'none'}
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinejoin="round"
    />
  </svg>
);

/** The Instagram mark is a rounded square, a circle and a dot; drawn here as plain strokes. */
export const InstagramGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <rect x="4" y="4" width="16" height="16" rx="4.5" />
    <circle cx="12" cy="12" r="3.6" />
    <circle cx="16.8" cy="7.2" r=".6" fill="currentColor" />
  </Icon>
);

export const FacebookGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <path d="M14.5 8H16V4.8h-2.2C11.6 4.8 10.5 6.2 10.5 8.4V10H8.5v3h2v7h3v-7h2.3l.5-3h-2.8V8.6c0-.4.3-.6 1-.6Z" />
  </Icon>
);

export const YoutubeGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <rect x="3.5" y="6" width="17" height="12" rx="3.5" />
    <path d="m10.5 9.5 4 2.5-4 2.5v-5Z" />
  </Icon>
);

/** A speech bubble with a handset: reads as "chat on WhatsApp" without copying the logo. */
export const ChatGlyph = ({ size }: { size?: number }) => (
  <Icon size={size}>
    <path d="M4.5 19.5 5.6 16A8 8 0 1 1 8 18.4l-3.5 1.1Z" />
    <path d="M9.4 9.2c.2-.5.5-.6.8-.6h.4c.2 0 .3.1.4.3l.6 1.4c.1.2 0 .4-.1.5l-.4.5c.4.9 1.2 1.7 2.1 2.1l.5-.4c.1-.1.3-.2.5-.1l1.4.6c.2.1.3.2.3.4v.4c0 .3-.1.6-.6.8-.6.3-1.5.3-2.6-.2a7 7 0 0 1-3.3-3.3c-.5-1.1-.5-2-.1-2.4Z" />
  </Icon>
);

const TRUST: Record<TrustIcon, ReactNode> = {
  cod: (
    <>
      <rect x="3" y="7" width="18" height="11" rx="2" />
      <circle cx="12" cy="12.5" r="2.4" />
      <path d="M6.5 10v5M17.5 10v5" />
    </>
  ),
  secure: (
    <>
      <path d="M12 3.5 19 6v5.5c0 4.4-3 7.6-7 9-4-1.4-7-4.6-7-9V6l7-2.5Z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),
  shipping: (
    <>
      <path d="M3 7h11v9H3zM14 10h4l3 3v3h-7" />
      <circle cx="7" cy="17.5" r="1.6" />
      <circle cx="17" cy="17.5" r="1.6" />
    </>
  ),
  whatsapp: (
    <>
      <path d="M4.5 19.5 5.6 16A8 8 0 1 1 8 18.4l-3.5 1.1Z" />
      <path d="M9 11h6M9 13.8h4" />
    </>
  ),
  exchange: (
    <>
      <path d="M5 9h12l-3-3M19 15H7l3 3" />
    </>
  ),
  quality: (
    <>
      <circle cx="12" cy="10" r="5" />
      <path d="m9 14-1.5 6.5L12 18l4.5 2.5L15 14" />
    </>
  ),
};

export const TrustGlyph = ({ icon }: { icon: TrustIcon }) => <Icon size={28}>{TRUST[icon]}</Icon>;
