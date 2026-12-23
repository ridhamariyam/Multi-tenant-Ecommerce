import { Link } from "react-router-dom";
import SupportWhatsApp from "../../components/common/SupportWhatsApp";
import { usePlanState } from "./PlanGate";

// The extra on sale that opens a screen Basic doesn't include.
const EXTRA_FOR: Record<string, string> = { customer_accounts: "customer_accounts", team_roles: "staff_login", gst_invoices: "gst_invoices" };

/** "On Basic you can add this as your extra": only while that extra is on sale to this store. */
export function ExtraOffer({ feature }: { feature?: string }) {
  const { billing } = usePlanState();
  const extra = billing?.extras?.items.find((x) => x.offered && x.key === EXTRA_FOR[feature ?? ""]);
  if (!billing?.extras || !extra) return null;
  const yearly = billing.subscription?.billing_period === "yearly";
  return <p>On Basic you can add this as your one extra, for ₹{(billing.extras.price / 100).toLocaleString("en-IN")} a {yearly ? "year" : "month"}. <Link to="/billing">Go to Plan &amp; billing</Link></p>;
}

/** A Pro screen opened on Basic: what it does, locked, and how to get it. */
export default function ProLock({ title, description, feature }: { title: string; description: string; feature?: string }) {
  const { billing } = usePlanState();
  const domain = billing?.once?.domain;
  const pro = billing?.plans.find((p) => p.code === "PRO" && p.is_public);
  return (
    <section className="panel plan-paywall pro-lock" aria-labelledby="pro-lock-title">
      <p className="pro-lock-badge">
        <svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
          <path d="M12 2a5 5 0 0 0-5 5v3H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8a2 2 0 0 0-2-2h-1V7a5 5 0 0 0-5-5Zm-3 8V7a3 3 0 1 1 6 0v3H9Z" />
        </svg>
        Available on Pro
      </p>
      <h2 id="pro-lock-title">{title}</h2>
      <p>{description}</p>
      {feature === "custom_domains" && domain && !domain.included && (
        <p>On Basic you can connect your own domain for ₹{(domain.price / 100).toLocaleString("en-IN")}, once. <Link to="/billing">Go to Plan &amp; billing</Link></p>
      )}
      <ExtraOffer feature={feature} />
      <div className="plan-paywall-actions">
        {pro && billing?.self_upgrade && <Link className="btn primary" to="/billing">Upgrade to Pro</Link>}
        <SupportWhatsApp message={`Hi Ecommee, I'd like to know more about Pro (${title}).`} label={billing?.self_upgrade ? "Ask us on WhatsApp" : "Want Pro? Message us on WhatsApp"} number={billing?.support_whatsapp} />
      </div>
    </section>
  );
}
