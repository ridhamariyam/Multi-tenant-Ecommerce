import { whatsappOrderHref } from '@/lib/storefront/whatsappOrder';

/**
 * "Order on WhatsApp": opens a chat with the store with the order already written
 * (see lib/storefront/whatsappOrder.ts for the message).
 */
export default function OrderOnWhatsApp({
  number,
  text,
  label = 'Order on WhatsApp',
  solid = false,
}: {
  number: string;
  text: string;
  label?: string;
  /** Filled green (the main action, e.g. at checkout while online payment is off); default outlined. */
  solid?: boolean;
}) {
  const href = whatsappOrderHref(number, text);
  if (!href) return null;
  return (
    <a
      className="order-on-whatsapp"
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 8,
        width: '100%',
        minHeight: 48,
        marginTop: 12,
        borderRadius: 6,
        border: '1px solid #25d366',
        color: solid ? '#ffffff' : '#128c4a',
        background: solid ? '#1faa59' : '#ffffff',
        fontWeight: 700,
        textDecoration: 'none',
      }}>
      <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="currentColor">
        <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.2.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.1-1.2l-.4-.2Z" />
      </svg>
      {label}
    </a>
  );
}
