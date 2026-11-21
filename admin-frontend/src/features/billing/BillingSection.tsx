import { useState } from "react";
import { cancelSubscription, confirmCheckout, getBilling, startCheckout } from "../../api/billing";
import type { Billing, Plan } from "../../api/billing";
import { useAuth } from "../../auth/AuthContext";
import ConfirmButton from "../../components/common/ConfirmButton";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { formatMoney } from "../../utils/formatters";
import { authorizeSubscription } from "./razorpayCheckout";
import { usePlanState } from "./PlanGate";
import "./billing.css";

const FEATURE_LABELS: Record<string, string> = {
  custom_domains: "Your own domain",
  sheets_export: "Google Sheets order export",
  ai_studio: "AI studio",
  lookbooks: "Lookbooks",
};

const STATUS_TEXT: Record<string, string> = {
  TRIALING: "Free trial",
  ACTIVE: "Active",
  PAST_DUE: "Payment failed — Razorpay is retrying",
  CANCELLED: "Ended",
};

const date = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { dateStyle: "medium" });
const limit = (n: number | null, unit: string) => (n === null ? `Unlimited ${unit}` : `${n} ${unit}`);
const money = (paise: number, currency: string) => formatMoney(paise / 100, currency);

/** The brand's plan, what it uses, and upgrading / cancelling through Razorpay. */
export default function BillingSection() {
  const billing = useApi(getBilling, []);
  return (
    <div className="billing-page">
      <PageHeader title="Plan & billing" subtitle="Your plan, its limits, and payments to Ecomme" />
      {billing.error && <div className="status status-error" role="alert">{billing.error}</div>}
      {!billing.data && !billing.error && <div className="state">Loading…</div>}
      {billing.data && <BillingView initial={billing.data} />}
    </div>
  );
}

function BillingView({ initial }: { initial: Billing }) {
  const { merchant } = useAuth();
  const plan = usePlanState();
  const [data, setData] = useState(initial);
  const update = (next: Billing) => {
    setData(next);
    plan.refresh();
  };
  const action = useAction();
  const current = data.plan;
  const effective = data.effective_plan ?? current;
  const sub = data.subscription;
  const paid = sub?.billing_provider === "razorpay";

  async function upgrade(plan: Plan) {
    const started = await action.run(() => startCheckout(plan.code), null, "Could not start the payment");
    if (!started?.data) return;
    const c = started.data;
    let result;
    try {
      result = await authorizeSubscription(
        {
          keyId: c.key_id,
          subscriptionId: c.subscription_id,
          description: c.first_charge_at
            ? `${c.plan_name} — first charge ${date(c.first_charge_at)}, then monthly (incl. GST)`
            : `${c.plan_name} — monthly (incl. GST)`,
          email: merchant?.email,
        },
        (message) => action.setStatus({ type: "error", text: message }),
      );
    } catch (e) {
      action.setStatus({ type: "error", text: e instanceof Error ? e.message : String(e) });
      return;
    }
    if (result.kind === "dismissed") {
      action.setStatus({ type: "error", text: "Payment window closed. Your plan has not changed." });
      return;
    }
    const { kind: _kind, ...signed } = result;
    void _kind;
    const confirmed = await action.run(() => confirmCheckout(signed), `You're on ${c.plan_name}.`, "Could not confirm the payment");
    if (confirmed?.data) update(confirmed.data);
  }

  return (
    <>
      <StatusMessage status={action.status} />
      <section className="panel billing-current" aria-labelledby="billing-current">
        <h3 id="billing-current">Current plan: {current?.name ?? "Unlimited"}</h3>
        {sub && (
          <p className="muted">
            {STATUS_TEXT[sub.status] ?? sub.status}
            {sub.status === "TRIALING" && !paid && <> until {date(sub.current_period_end)} ({data.trial_days_left ?? 0} days left) — no payment details needed yet</>}
            {sub.status === "TRIALING" && paid && <> until {date(sub.current_period_end)} — your first charge is that day</>}
            {sub.status === "ACTIVE" && paid && !sub.cancel_at_period_end && <> · renews {date(sub.current_period_end)}</>}
            {sub.cancel_at_period_end && <> · ends {date(sub.current_period_end)}, then your store pauses</>}
          </p>
        )}
        {data.paused && (
          <div className="status status-error" role="alert">
            Your store is paused: shoppers can't see it or order. Choose a plan below to reopen it straight away —
            nothing has been deleted.
          </div>
        )}
        {effective && (
          <dl className="billing-usage">
            <div><dt>Products</dt><dd>{data.usage.products} / {effective.product_limit ?? "∞"}</dd></div>
            <div><dt>Team</dt><dd>{data.usage.staff} / {effective.staff_limit ?? "∞"}</dd></div>
          </dl>
        )}
        {paid && !sub?.cancel_at_period_end && (
          <ConfirmButton
            className="btn"
            title="Cancel your subscription?"
            confirmLabel="Cancel subscription"
            message={sub?.status === "TRIALING"
              ? "Nothing has been charged yet. Your free trial continues until it ends; then your store pauses until you choose a plan."
              : "You keep your plan until the end of the period you've paid for. Then your store pauses (shoppers can't see it) until you choose a plan again. Nothing is deleted."}
            onConfirm={async () => {
              const r = await action.run(() => cancelSubscription(), "Subscription cancelled.", "Could not cancel");
              if (r?.data) update(r.data);
            }}
          >
            Cancel subscription
          </ConfirmButton>
        )}
      </section>

      {!data.online_billing && (
        <div className="notice" role="status">Online payment for plans isn't set up yet. Contact the Ecomme team to change plans.</div>
      )}

      <div className="billing-plans">
        {data.plans.map((plan) => {
          const isCurrent = plan.code === current?.code;
          // On the free trial (or paused) the current plan still needs paying for.
          const payable = !isCurrent || !paid || data.paused;
          const label = !isCurrent
            ? sub?.status === "TRIALING" && !paid ? `Choose ${plan.name}` : `Switch to ${plan.name}`
            : `Pay for ${plan.name}`;
          return (
            <section key={plan.code} className={`panel billing-plan ${isCurrent ? "is-current" : ""}`} aria-label={plan.name}>
              <h3>{plan.name}</h3>
              <p className="billing-price">
                {money(plan.monthly_price, plan.currency)}<span className="billing-per">/month + GST</span>
              </p>
              <p className="muted billing-gross">
                {money(plan.monthly_price_with_gst, plan.currency)}/month incl. {data.gst_percent}% GST
              </p>
              <ul>
                <li>{limit(plan.product_limit, "products")}</li>
                <li>{limit(plan.staff_limit, plan.staff_limit === 1 ? "team member" : "team members")}</li>
                {plan.monthly_ai_credits > 0 && <li>{plan.monthly_ai_credits} AI credits a month</li>}
                {Object.entries(FEATURE_LABELS).map(([key, label]) => (
                  <li key={key} className={plan.features[key] ? "" : "billing-missing"}>{plan.features[key] ? "✓" : "—"} {label}</li>
                ))}
              </ul>
              {isCurrent && !payable && <span className="badge badge-ok">Your plan</span>}
              {payable && (
                <button className="primary" disabled={action.busy || !data.online_billing} onClick={() => upgrade(plan)}>
                  {label}
                </button>
              )}
            </section>
          );
        })}
      </div>
      <p className="muted billing-note">
        Prices are before {data.gst_percent}% GST. Every brand starts with a 14-day free trial of Basic, no payment
        details needed; if you choose a plan during the trial, the first charge is on the day the trial ends. Plans renew
        monthly by UPI AutoPay or card until you cancel. No annual plans or setup fees.
      </p>
    </>
  );
}
