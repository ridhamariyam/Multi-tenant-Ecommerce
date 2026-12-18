/** Ecommee's support WhatsApp (the same number as Billing's "Questions? Call …"). */
export const ECOMMEE_SUPPORT_WHATSAPP = "https://wa.me/919037206737";

/**
 * Shown instead of design controls on a store whose design the Ecommee team
 * manages (stores.design_managed): those controls would save but change nothing.
 */
export default function DesignManagedNote({ what }: { what?: string }) {
  return (
    <div className="panel design-managed" role="note">
      {what && <h3>{what}</h3>}
      <p>Your store's design is managed by the Ecommee team. Message us on WhatsApp to change it.</p>
      <a className="btn whatsapp-button" href={ECOMMEE_SUPPORT_WHATSAPP} target="_blank" rel="noreferrer">
        Message us on WhatsApp
      </a>
    </div>
  );
}
