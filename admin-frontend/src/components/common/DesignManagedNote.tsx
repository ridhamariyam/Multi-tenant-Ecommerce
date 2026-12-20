import { Link } from "react-router-dom";
import SupportWhatsApp from "./SupportWhatsApp";

/** Ecommee's support WhatsApp (the same number as Billing's "Questions? Call …"). */
export const ECOMMEE_SUPPORT_WHATSAPP = "https://wa.me/919037206737";

/**
 * Shown instead of design controls on a store whose design comes from its own
 * template (stores.design_managed): those controls would save but change nothing.
 * The template's words, pictures and links are edited on the Store design page.
 */
export default function DesignManagedNote({ what }: { what?: string }) {
  return (
    <div className="panel design-managed" role="note">
      {what && <h3>{what}</h3>}
      <p>
        Your store has its own design. Change its words, pictures and links in Store design, or message us on
        WhatsApp for anything else.
      </p>
      <div className="design-managed-actions">
        <Link className="btn primary" to="/design">Open Store design</Link>
        <SupportWhatsApp className="btn whatsapp-button" label="Message us on WhatsApp" message="Hi Ecommee, I'd like a change to my store's design." />
      </div>
    </div>
  );
}
