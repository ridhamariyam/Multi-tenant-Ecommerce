/** Classic's thin chevrons (Size's carousel and promo-bar arrows). */
export const ChevronGlyph = ({ size = 16, direction = 'right' }: { size?: number; direction?: 'left' | 'right' | 'down' }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.6"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true">
    {direction === 'right' ? <path d="m9 5 7 7-7 7" /> : direction === 'down' ? <path d="m5 9 7 7 7-7" /> : <path d="m15 5-7 7 7 7" />}
  </svg>
);

/** Quick View's eye. */
export const EyeGlyph = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12Z" />
    <circle cx="12" cy="12" r="2.6" />
  </svg>
);

/** Union flag disc (the region picker). */
export const UkFlag = () => (
  <svg width="16" height="16" viewBox="0 0 60 60" aria-hidden="true">
    <clipPath id="ukflag-c">
      <circle cx="30" cy="30" r="30" />
    </clipPath>
    <g clipPath="url(#ukflag-c)">
      <path fill="#012169" d="M0 0h60v60H0z" />
      <path stroke="#fff" strokeWidth="12" d="m0 0 60 60M60 0 0 60" />
      <path stroke="#C8102E" strokeWidth="5" d="m0 0 60 60M60 0 0 60" />
      <path stroke="#fff" strokeWidth="18" d="M30 0v60M0 30h60" />
      <path stroke="#C8102E" strokeWidth="10" d="M30 0v60M0 30h60" />
    </g>
  </svg>
);

/** TikTok note (footer socials). */
export const TikTokGlyph = ({ size = 20 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M16.6 2h-3.3v13.2a2.9 2.9 0 1 1-2.9-2.9c.3 0 .6 0 .9.1V9a6.3 6.3 0 1 0 5.3 6.2V8.6a7.7 7.7 0 0 0 4.5 1.4V6.7a4.6 4.6 0 0 1-4.5-4.7Z" />
  </svg>
);

/** Trustpilot-style star. */
export const RatingStar = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="m12 2 2.9 6.9 7.1.6-5.4 4.7 1.6 7.3L12 17.8 5.8 21.5l1.6-7.3L2 9.5l7.1-.6Z" />
  </svg>
);
