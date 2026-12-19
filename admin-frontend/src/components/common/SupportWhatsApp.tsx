/** Ecommee's support line (priority support on every plan). */
export const SUPPORT_WHATSAPP = "919037206737";

export function supportLink(message = "Hi Ecommee, I need help with my store.", number = SUPPORT_WHATSAPP): string {
  return `https://wa.me/${number}?text=${encodeURIComponent(message)}`;
}

/** "WhatsApp support": opens a chat with the Ecommee team, with a message ready to send. */
export default function SupportWhatsApp({
  message,
  label = "WhatsApp support",
  className = "btn",
  number,
  iconOnly = false,
}: {
  message?: string;
  label?: string;
  className?: string;
  number?: string;
  /** Only the WhatsApp icon (the header); the label becomes its name and tooltip. */
  iconOnly?: boolean;
}) {
  return (
    <a
      className={`${className} support-whatsapp`}
      href={supportLink(message, number || SUPPORT_WHATSAPP)}
      target="_blank"
      rel="noopener noreferrer"
      {...(iconOnly && { "aria-label": label, title: label })}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
        <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.2.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.1-1.2l-.4-.2Z" />
      </svg>
      {!iconOnly && <span>{label}</span>}
    </a>
  );
}
