import { Link, useSearchParams } from "react-router-dom";
import SupportWhatsApp from "../../components/common/SupportWhatsApp";
import AuthShell from "../ecommee-auth/AuthShell";

/** The first message, with what the old sign-up address carried: the plan, the store's name and who sent them. */
export function newStoreMessage(params: URLSearchParams): string {
  const plan = { basic: "Basic", pro: "Pro" }[(params.get("plan") ?? "").trim().toLowerCase()];
  const store = (params.get("store") ?? "").trim().slice(0, 100);
  const partner = (params.get("partner") ?? "").trim().toUpperCase();
  const ref = (params.get("ref") ?? "").trim().toLowerCase();
  return [
    plan ? `Hi Ecommee, I would like an online store on the ${plan} plan.` : "Hi Ecommee, I would like an online store for my business.",
    store && `Store name: ${store}`,
    /^[A-Z0-9]{4,16}$/.test(partner) && `Partner code: ${partner}`,
    /^[a-z0-9-]{2,63}$/.test(ref) && `Referred by: ${ref}`,
  ].filter(Boolean).join("\n");
}

/** What the old sign-up addresses show while sign-up is closed: new clients come through a private link from the team. */
export default function SignupClosed() {
  const [params] = useSearchParams();
  return (
    <AuthShell
      title="Your own online store."
      lead="Set up with the Ecommee team."
      points={["Tell us about your shop on WhatsApp", "We send you a private link to add your details and pay", "We build it, you approve it"]}
      aside={<>Already a client? <Link to="/signin">Log in</Link></>}
    >
      <div className="eauth-card">
        <div>
          <h1>Stores are set up by our team</h1>
          <p className="muted">Message us on WhatsApp. We&apos;ll help you choose a plan and send you a private link to start your store.</p>
        </div>
        <SupportWhatsApp className="btn primary eauth-submit" label="Talk to us on WhatsApp" message={newStoreMessage(params)} />
        <p className="eauth-foot">Already started? <Link to="/signin">Log in</Link> and carry on where you stopped.</p>
      </div>
    </AuthShell>
  );
}
