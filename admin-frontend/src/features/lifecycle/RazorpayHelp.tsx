import { useState } from "react";
import { requestRazorpayHelp } from "../../api/lifecycle";
import StatusMessage from "../../components/common/StatusMessage";
import SupportWhatsApp from "../../components/common/SupportWhatsApp";
import { useAction } from "../../hooks/useAction";

/** "Request help connecting Razorpay": the Ecommee team gets it in its inbox and connects the account. */
export default function RazorpayHelp({ connected, selfConnect = false }: { connected: boolean; selfConnect?: boolean }) {
  const [note, setNote] = useState("");
  const [sent, setSent] = useState(false);
  const action = useAction();
  return (
    <div className="razorpay-help">
      {connected ? (
        <p className="muted">To change or disconnect your Razorpay account, message us on WhatsApp.</p>
      ) : selfConnect ? (
        <p>Stuck? Send us a note and we&apos;ll help you on WhatsApp, or message us now.</p>
      ) : (
        <p>
          Online payments go straight to your own Razorpay account. We connect it for you: tap below and we&apos;ll get in touch.
          Until then shoppers can pay cash on delivery or order on WhatsApp.
        </p>
      )}
      <StatusMessage status={action.status} />
      {!connected && !sent && (
        <form
          className="form"
          onSubmit={async (e) => {
            e.preventDefault();
            const done = await action.run(() => requestRazorpayHelp(note.trim()), "Request sent. We'll message you on WhatsApp.", "Could not send the request");
            if (done) setSent(true);
          }}
        >
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000} placeholder="Anything we should know? (optional)" aria-label="Note for the Ecommee team" />
          <button className="primary" disabled={action.busy}>{selfConnect ? "Send to Ecommee" : "Request help connecting Razorpay"}</button>
        </form>
      )}
      <SupportWhatsApp message="Hi Ecommee, I need help with Razorpay for my store." />
    </div>
  );
}
