import type { ReactNode } from 'react';

/** Line icons for the Ecommee website: 24px grid, 2px rounded strokes, drawn here. */
const PATHS: Record<string, ReactNode> = {
  whatsapp: null,
  store: <path d="M4 9.5V19h16V9.5M3 5.5h18l-1.2 3.6a2.6 2.6 0 0 1-5 0 2.6 2.6 0 0 1-5 0 2.6 2.6 0 0 1-5 0L3 5.5Zm7 13.5v-5h4v5" />,
  support: <path d="M4 13v-1a8 8 0 0 1 16 0v1M4 13h3v5H5a1 1 0 0 1-1-1v-4Zm16 0h-3v5h2a1 1 0 0 0 1-1v-4Zm-3 5c0 1.7-2 2.5-5 2.5" />,
  percent: <path d="M19 5 5 19M7.5 9.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm9 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z" />,
  card: <path d="M3 6.5h18v11H3zM3 10h18M7 14.5h4" />,
  cash: <path d="M3 7h18v10H3zM12 14.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM6.5 10v4M17.5 10v4" />,
  chart: <path d="M4 20V4M4 20h16M8 16v-4M12 16V8M16 16v-6" />,
  bag: <path d="M6 8h12l1 12H5L6 8Zm3 0V6.5a3 3 0 0 1 6 0V8" />,
  phone: <path d="M8 3h8a1.5 1.5 0 0 1 1.5 1.5v15A1.5 1.5 0 0 1 16 21H8a1.5 1.5 0 0 1-1.5-1.5v-15A1.5 1.5 0 0 1 8 3Zm3 15h2" />,
  eye: <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Zm9.5 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z" />,
  receipt: <path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3Zm3 5h6M9 12h6M9 16h3" />,
  brush: <path d="M14.5 4.5 19.5 9.5 11 18H6v-5l8.5-8.5ZM12.5 6.5l5 5" />,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  rocket: <path d="M5 19c0-3 1.5-4.5 3-5M12 15l-3-3c1-5 4.5-8.5 10.5-9-.5 6-4 9.5-7.5 12Zm2.5-6.5h.01M9 12l-3.5.5L4 15l3 .5M12 15l-.5 3.5L9 20l-.5-3" />,
  tag: <path d="M3.5 12V4.5H11l9.5 9.5-7.5 7.5L3.5 12Zm4.5-4h.01" />,
  upload: <path d="M12 16V4m0 0-4.5 4.5M12 4l4.5 4.5M4 15v4h16v-4" />,
  globe: <path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-9-9h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9Z" />,
  users: <path d="M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm-6 9a6 6 0 0 1 12 0M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14a6 6 0 0 1 3 6" />,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  gift: <path d="M4 10h16v4H4zM5 14h14v7H5zM12 10v11M12 10c-2-4-6.5-4-6-1.5S10 10 12 10Zm0 0c2-4 6.5-4 6-1.5S14 10 12 10Z" />,
  truck: <path d="M3 6.5h11v9H3zM14 9.5h4l3 3v3h-7M7 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm10 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z" />,
  pin: <path d="M12 21s-7-6.3-7-11.5a7 7 0 1 1 14 0C19 14.7 12 21 12 21Zm0-9a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z" />,
};

export type IconName = keyof typeof PATHS;

export function Icon({ name, className }: Readonly<{ name: IconName; className?: string }>) {
  if (name === 'whatsapp') return <WhatsAppIcon className={className} />;
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {PATHS[name]}
    </svg>
  );
}

/** WhatsApp's own glyph, as WhatsApp's brand guidelines ask for on "chat with us" buttons. */
export function WhatsAppIcon({ className }: Readonly<{ className?: string }>) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">
      <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.9 11.9 0 0 0 4.5 4c1.7.7 2.4.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.2-1.2-.1-.1-.3-.2-.5-.3Z" />
    </svg>
  );
}
