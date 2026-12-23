import { useState } from "react";
import { cancelSubscription, confirmPack, getBilling, keepSubscription, startPackCheckout } from "../../api/billing";
import type { Billing, Pack, Plan } from "../../api/billing";
import { useAuth } from "../../auth/AuthContext";
import ConfirmButton from "../../components/common/ConfirmButton";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { formatMoney } from "../../utils/formatters";
import ReferralCard from "../referrals/ReferralCard";
import MeteredUsage from "./MeteredUsage";
import { payOrder } from "./razorpayCheckout";
import { isBasic } from "./basic";
import BasicBilling from "./BasicBilling";
import Addons from "./Addons";
import LaunchingSoon from "./LaunchingSoon";
import { usePlanCheckout } from "./usePlanCheckout";
import { usePlanState } from "./PlanGate";
import { useFlag } from "../../flags/FlagsContext";
import "./billing.css";

const STATUS_TEXT: Record<string, string> = {
  TRIALING: "First payment to come",
  ACTIVE: "Active",
  PAST_DUE: "Payment failed — Razorpay is retrying",
  CANCELLED: "Ended",
};

const date = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { dateStyle: "medium" });
const limit = (n: number | null, unit: string) => (n === null ? `Unlimited ${unit}` : `${n.toLocaleString("en-IN")} ${unit}`);
const money = (paise: number, currency: string) => formatMoney(paise / 100, currency);

/** The brand's plan, what it uses, and upgrading / cancelling through Razorpay. */
export default function BillingSection() {
  const billing = useApi(getBilling, []);
  return (
    <div className="billing-page">
      <PageHeader title="Plan & billing" subtitle={billing.data && isBasic(billing.data) ? "Your plan and what's due" : "Your plan, its limits, and payments to Ecommee"} />
      {billing.error && <div className="status status-error" role="alert">{billing.error}</div>}
      {!billing.data && !billing.error && <div className="state">Loading…</div>}
      {billing.data && (isBasic(billing.data) ? <BasicBilling data={billing.data} /> : <BillingView initial={billing.data} />)}
    </div>
  );
}

function BillingView({ initial }: { initial: Billing }) {
  const aiStudio = useFlag("ai_studio");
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
  // Any running plan can be cancelled here, paid by Razorpay or by hand; a store still being built is not billed yet.
  const canCancel = !!sub && !data.paused && !data.in_setup && !sub.cancel_at_period_end
    && (paid || sub.status === "ACTIVE" || sub.status === "PAST_DUE");

  // The team opened the store before its first payment: it is live, not being set up.
  const owedFirst = !data.paused && data.payment_due?.kind === "first";

  const checkout = usePlanCheckout(update, action);
  const upgrade = (plan: Plan) => checkout.pay(plan.code);
  // In setup, before the client's review: only the plan card; nothing can be paid (the API refuses it too).
  const closed = data.checkout_open === false;

  async function buyPack(pack: Pack) {
    const started = await action.run(() => startPackCheckout(pack.code), null, "Could not start the payment");
    if (!started?.data) return;
    const c = started.data;
    let result;
    try {
      result = await payOrder(
        { keyId: c.key_id, orderId: c.order_id, amount: c.amount, description: c.label, email: merchant?.email },
        (message) => action.setStatus({ type: "error", text: message }),
      );
    } catch (e) {
      action.setStatus({ type: "error", text: e instanceof Error ? e.message : String(e) });
      return;
    }
    if (result.kind === "dismissed") {
      action.setStatus({ type: "error", text: "Payment window closed. Nothing was charged." });
      return;
    }
    const { kind: _kind, ...signed } = result;
    void _kind;
    const confirmed = await action.run(() => confirmPack(signed), `${c.label} added.`, "Could not confirm the payment");
    if (confirmed?.data) update(confirmed.data);
  }

  return (
    <>
      <StatusMessage status={action.status} />
      <section className="panel billing-current" aria-labelledby="billing-current">
        <h3 id="billing-current">Current plan: {current?.name ?? "Unlimited"}</h3>
        {sub && (
          <p className="muted">
            {owedFirst
              ? "Your first payment is due"
              : !data.paused && data.payment_due?.kind === "autopay_stopped"
              ? "Your last automatic payment didn't go through"
              : !data.paused && data.payment_due?.kind === "late"
                ? `Payment overdue since ${date(data.payment_due.due_at ?? sub.current_period_end)}`
              : data.in_setup
              ? data.first_month_prepaid
                ? "In setup: your first month is paid and starts the day your store goes live"
                : "In setup: the first month is paid after you review your store"
              : data.not_paid_yet
                ? "Not paid yet: your store is private until you pay"
                : sub.status === "TRIALING" && paid
                  ? `Authorised: first payment on ${date(sub.current_period_end)}`
                  : STATUS_TEXT[sub.status] ?? sub.status}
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
            {data.limits.map((l) => (
              <div key={l.key}>
                <dt>{l.label[0].toUpperCase() + l.label.slice(1)}</dt>
                <dd>{l.used.toLocaleString("en-IN")} / {l.limit === null ? "∞" : l.limit.toLocaleString("en-IN")}</dd>
              </div>
            ))}
          </dl>
        )}
        {sub?.cancel_at_period_end && !paid && !data.paused && (
          <button
            className="btn"
            disabled={action.busy}
            onClick={async () => {
              const r = await action.run(() => keepSubscription(), "Your plan is kept.", "Could not keep your plan");
              if (r?.data) update(r.data);
            }}
          >
            Keep my plan
          </button>
        )}
        {canCancel && (
          <ConfirmButton
            className="btn"
            title="Cancel your subscription?"
            confirmLabel="Cancel subscription"
            message={sub?.status === "TRIALING"
              ? "Nothing has been charged yet, and nothing will be. Your store is then private until you pay."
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

      {current?.code !== "BASIC" && <LaunchingSoon />}
      <Addons data={data} onChange={update} />

      {!closed && data.packs && <MeteredUsage data={data} busy={action.busy || !data.online_billing} onBuy={buyPack} />}

      {!closed && !data.online_billing && (
        <div className="notice" role="status">Online payment for plans isn't set up yet. Contact the Ecommee team to change plans.</div>
      )}

      {!closed && <div className="billing-plans">
        {data.plans.map((plan) => {
          const isCurrent = plan.code === current?.code;
          // Not paid yet (or paused): the current plan still needs paying for; a period paid by hand
          // opens for renewal a few days before it ends (the API refuses earlier charges too).
          const notDue = !!data.payment_opens_at || (data.in_setup && !!data.first_month_prepaid);
          const payable = !isCurrent || data.paused || data.payment_due?.kind === "autopay_stopped" || (!paid && !notDue);
          const label = !isCurrent
            ? sub?.status === "TRIALING" && !paid ? `Choose ${plan.name}` : `Switch to ${plan.name}`
            : `Pay for ${plan.name}`;
          return (
            <section key={plan.code} className={`panel billing-plan ${isCurrent ? "is-current" : ""}`} aria-label={plan.name}>
              <h3>{plan.name}</h3>
              <p className="billing-price">
                {money(plan.monthly_price, plan.currency)}<span className="billing-per">/month</span>
              </p>
              <p className="muted billing-gross">
                or {money(plan.yearly_price, plan.currency)}/year · {money(plan.setup_fee, plan.currency)} one-time setup
              </p>
              <ul>
                <li>{limit(plan.product_limit, "products")}</li>
                <li>{limit(plan.monthly_order_limit, "orders a month")}</li>
                <li>{limit(plan.staff_limit, plan.staff_limit === 1 ? "staff login" : "staff logins")}</li>
                {plan.monthly_message_quota > 0 && <li>{plan.monthly_message_quota.toLocaleString("en-IN")} WhatsApp/SMS messages a month</li>}
                {aiStudio && <li>{plan.monthly_ai_images.toLocaleString("en-IN")} AI try-on images a month</li>}
                {data.features.map((f) => (
                  <li key={f.key} className={plan.features[f.key] ? "" : "billing-missing"}>{plan.features[f.key] ? "✓" : "—"} {f.label}</li>
                ))}
              </ul>
              {isCurrent && !payable && <span className="badge badge-ok">Your plan</span>}
              {isCurrent && !payable && !paid && data.payment_opens_at && sub && (
                <p className="muted">Paid until {new Date(sub.current_period_end).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}. The next payment opens on {new Date(data.payment_opens_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}.</p>
              )}
              {payable && (
                <button className="primary" disabled={action.busy || !data.online_billing} onClick={() => upgrade(plan)}>
                  {label}
                </button>
              )}
            </section>
          );
        })}
      </div>}
      <p className="muted billing-note">
        {Number(data.tax_percent) > 0
          ? `Plan prices are before ${Number(data.tax_percent)}% tax. `
          : "Prices are final: no tax is added. "}
        {data.in_setup && !owedFirst
          ? data.first_month_prepaid
            ? "We're building your store. Your first month is paid and starts the day it goes live. "
            : "We're building your store; you pay the first month after you've reviewed it. "
          : data.not_paid_yet && !owedFirst
            ? "Pay when you're ready: your first month starts the day your store goes live. "
            : ""}
        Each store pays a one-time setup fee once, with its first payment.
        Plans renew until you cancel. Your store always keeps its brandname.ecommee.online address.
      </p>
      <ReferralCard />
    </>
  );
}
