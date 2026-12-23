import { useState } from "react";
import { cancelSubscription, choosePlan, keepSubscription } from "../../api/billing";
import type { Billing, NextPayment, PlanChoice } from "../../api/billing";
import ConfirmButton from "../../components/common/ConfirmButton";
import StatusMessage from "../../components/common/StatusMessage";
import SupportWhatsApp from "../../components/common/SupportWhatsApp";
import { usePlanState } from "./PlanGate";
import Addons from "./Addons";
import { usePlanCheckout } from "./usePlanCheckout";
import "../onboarding/onboarding.css";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

/** Plan & billing on Basic: the plan and what is due, nothing else. */
export default function BasicBilling({ data: initial }: { data: Billing }) {
  const planState = usePlanState();
  const [data, setData] = useState(initial);
  const [openedAt] = useState(() => Date.now());
  const [confirming, setConfirming] = useState(false);
  const update = (next: Billing) => {
    setData(next);
    planState.refresh();
  };
  const { action, pay } = usePlanCheckout(update);
  const plan = data.effective_plan;
  const sub = data.subscription;
  if (!plan) return null;

  // Nothing paid yet: the plan chosen at sign-up is what this page shows and charges, and it can still be changed.
  const choice = data.plan_choice ?? null;
  const shown = (choice && data.plans.find((p) => p.code === choice.plan_code)) || plan;
  const period = choice?.billing_period ?? sub?.billing_period;
  const yearly = period === "yearly";
  const price = yearly ? shown.yearly_price : shown.monthly_price;
  // The server's quote is what Razorpay charges (plan tax, unpaid setup fee); recompute only without one.
  const next = data.next_payment;
  const setup = next ? next.setup_fee : sub?.setup_fee_paid ? 0 : shown.setup_fee;
  const tax = next ? next.tax : 0;
  const due = next ? next.total : price + setup;
  const pro = data.plans.find((p) => p.code === "PRO" && p.is_public);
  const byRazorpay = sub?.billing_provider === "razorpay";
  // A period already paid for opens for payment on its due date (a store that has not paid yet can pay any time).
  const notDueYet = !data.paused && data.payment_due?.kind !== "soon" && sub?.status === "ACTIVE"
    && (!!data.payment_opens_at || new Date(sub.current_period_end).getTime() > openedAt);
  // Something to pay now. A live store is not "in setup", even with its first payment still to come.
  const owed = data.paused ? null : data.payment_due ?? null;
  const building = !!data.in_setup && !owed;

  // Listed plans and a Custom price (the brand's own quote) are both paid through Razorpay.
  const closed = data.checkout_open === false; // in setup, before the client's review (the API refuses checkouts too)
  const canPayOnline = !closed && (shown.is_public || plan.code === "CUSTOM") && data.online_billing && (!byRazorpay || data.paused || owed?.kind === "autopay_stopped");

  // Cancelled: the store stays open until the paid period ends, then closes.
  const ending = !data.paused && !!sub?.cancel_at_period_end;
  // Anything running and billed can be cancelled here; a store still being built is not billed yet.
  const unpaid = !!data.not_paid_yet;
  const canCancel = !!sub && !unpaid && !data.paused && !data.in_setup && !sub.cancel_at_period_end
    && (sub.status === "ACTIVE" || sub.status === "TRIALING" || sub.status === "PAST_DUE");

  async function cancelPlan() {
    const r = await action.run(() => cancelSubscription(), "Plan cancelled. Your store stays open until the end of what you've paid for.", "Could not cancel");
    if (r?.data) update(r.data);
  }
  async function keepPlan() {
    const r = await action.run(() => keepSubscription(), "Your plan is kept.", "Could not keep your plan");
    if (r?.data) update(r.data);
  }

  async function change(code: string, next: "monthly" | "yearly") {
    const r = await action.run(() => choosePlan(code, next), null, "Could not change your plan");
    if (r?.data) update(r.data);
  }

  let status = "";
  if (data.paused) status = "Your store is paused until you pay";
  else if (ending) status = `Cancelled: your store stays open until ${day(sub!.current_period_end)}, then closes`;
  else if (owed?.kind === "first") status = "Your first payment is due";
  else if (owed?.kind === "late") status = `Payment overdue since ${day(sub!.current_period_end)}`;
  else if (owed?.kind === "autopay_failed" || owed?.kind === "autopay_stopped") status = "Your last automatic payment didn't go through";
  else if (building) status = "In setup: we're building your store";
  else if (unpaid) status = "Not paid yet: your store is private until you pay";
  else if (sub?.status === "TRIALING") status = `First payment on ${day(sub.current_period_end)}`;
  else if (sub?.status === "ACTIVE") status = `Paid until ${day(sub.current_period_end)}`;

  // A running plan moves with the unused days taken off (Addons); one that has stopped just pays for Pro.
  const running = !data.paused && !ending && !owed && sub?.status === "ACTIVE" && !data.in_setup;

  return (
    <>
    <section className="panel basic-billing" aria-labelledby="basic-billing-plan">
      <StatusMessage status={action.status} />
      <h3 id="basic-billing-plan">{shown.name}</h3>
      <p className="basic-billing-price">{rupees(price)}/{yearly ? "year" : "month"}</p>
      {status && <p className="muted">{status}</p>}
      {choice && choice.options.length > 1 && (
        <PlanPicker data={data} choice={choice} busy={action.busy} onChange={change} />
      )}
      {sub && building && data.first_month_prepaid ? (
        <div className="basic-billing-due">
          <span>First month paid</span>
          <span className="muted">It starts the day your store goes live.</span>
        </div>
      ) : sub && building ? (
        <div className="basic-billing-due">
          <span>First month due after your review</span>
          <strong className="basic-billing-amount">{rupees(due)}</strong>
          {tax > 0 && <span className="muted">includes {rupees(tax)} tax</span>}
        </div>
      ) : sub && !ending && (
        <div className="basic-billing-due">
          <span>{data.paused || owed?.kind === "first" || owed?.kind === "autopay_stopped" ? "Due now" : unpaid ? "Pay when you're ready" : `Due on ${day(sub.current_period_end)}`}</span>
          <strong className="basic-billing-amount">{rupees(due)}</strong>
          {setup > 0 && <span className="muted">includes {rupees(setup)} one-time setup fee (non-refundable)</span>}
          {tax > 0 && <span className="muted">includes {rupees(tax)} tax</span>}
        </div>
      )}
      {ending ? (
        <>
          <p className="muted">No more payments are due. Nothing is deleted: pay again any time to reopen your store.</p>
          {!byRazorpay && (
            <button className="btn" disabled={action.busy} onClick={keepPlan}>Keep my plan</button>
          )}
        </>
      ) : building && data.first_month_prepaid ? (
        <p className="muted">Nothing to pay now. Your next payment is due a month after your store goes live.</p>
      ) : building && canPayOnline ? (
        // Review stage: the first month is paid here, to Ecommee through Razorpay.
        <>
          <p className="muted">Your store is ready for your review. Pay your first month here to go live.</p>
          <button className="primary" disabled={action.busy} onClick={() => pay(plan.code, sub?.billing_period)}>Pay {rupees(due)}</button>
        </>
      ) : building ? (
        <p className="muted">You can pay your first month right here once your store is ready for your review.</p>
      ) : notDueYet && !byRazorpay ? (
        <p className="muted">Next payment opens on {day(sub!.current_period_end)}</p>
      ) : canPayOnline ? (
        <>
          {owed?.kind === "soon" && <p className="muted">Set up automatic payment now. {rupees(due)} is charged on {day(sub!.current_period_end)}, not before.</p>}
          <button className="primary" disabled={action.busy} onClick={() => pay(shown.code, period)}>{owed?.kind === "soon" ? "Set up automatic payment" : `Pay ${rupees(due)}`}</button>
        </>
      ) : byRazorpay && !data.paused ? (
        <p className="muted">{owed ? "Razorpay takes this payment automatically. Check that your UPI or card has enough money, or message us on WhatsApp." : "Paid automatically through Razorpay on the due date."}</p>
      ) : (
        <p className="muted">We'll send you a payment link on WhatsApp.</p>
      )}
      {pro && data.self_upgrade && data.online_billing && plan.code !== "PRO" && !choice && !data.in_setup && !closed && !confirming && !running && (
        <button className="btn basic-billing-upgrade" disabled={action.busy} onClick={() => setConfirming(true)}>
          Upgrade to Pro · {rupees(pro.monthly_price)}/month
        </button>
      )}
      {pro && data.self_upgrade && confirming && !choice && !running && (
        <UpgradeConfirm
          upgrade={data.upgrade ?? null}
          price={yearly ? pro.yearly_price : pro.monthly_price}
          yearly={yearly}
          busy={action.busy}
          onConfirm={() => pay("PRO", sub?.billing_period)}
          onCancel={() => setConfirming(false)}
        />
      )}
      {pro && shown.code !== "PRO" && (
        <p className="muted">Pro adds your own domain, abandoned carts, customer accounts, more templates, 2 staff logins and more.</p>
      )}
      {canCancel && (
        <ConfirmButton
          className="btn basic-billing-cancel"
          disabled={action.busy}
          title="Cancel your plan?"
          confirmLabel="Cancel plan"
          message={`Your store stays open until ${day(sub!.current_period_end)} and no more payments are due. After that it closes: shoppers can't see it. Nothing is deleted, and you can pay again any time to reopen it.`}
          onConfirm={cancelPlan}
        >
          Cancel plan
        </ConfirmButton>
      )}
      <SupportWhatsApp
        number={data.support_whatsapp}
        message={pro && plan.code !== "PRO" && !choice ? "Hi Ecommee, I'd like to upgrade to Pro." : "Hi Ecommee, I have a question about my plan."}
        label={pro && plan.code !== "PRO" && !choice ? (data.self_upgrade ? "Ask about Pro on WhatsApp" : "Want Pro? Message us on WhatsApp") : "WhatsApp support"}
      />
    </section>
    <Addons data={data} onChange={update} />
    </>
  );
}

/** Basic or Pro, monthly or yearly, until the first payment. */
function PlanPicker({ data, choice, busy, onChange }: {
  data: Billing;
  choice: PlanChoice;
  busy: boolean;
  onChange: (code: string, period: "monthly" | "yearly") => void;
}) {
  const yearly = choice.billing_period === "yearly";
  const codes = [...new Set(choice.options.map((o) => o.plan_code))];
  const plans = codes.flatMap((code) => data.plans.find((p) => p.code === code) ?? []);
  return (
    <>
      <fieldset className="onboarding-plans" disabled={busy}>
        <legend className="field-label">Your plan</legend>
        {plans.map((p) => (
          <label key={p.code} className={choice.plan_code === p.code ? "onboarding-plan selected" : "onboarding-plan"}>
            <input type="radio" name="billing-plan" checked={choice.plan_code === p.code} onChange={() => onChange(p.code, choice.billing_period)} aria-label={p.name} />
            <strong>{p.name}</strong>
            <span>{yearly ? `${rupees(p.yearly_price)}/year` : `${rupees(p.monthly_price)}/month`} · {rupees(p.setup_fee)} one-time setup</span>
          </label>
        ))}
      </fieldset>
      <fieldset className="onboarding-choices" disabled={busy}>
        <legend className="field-label">Billing</legend>
        <label><input type="radio" name="billing-period" checked={!yearly} onChange={() => onChange(choice.plan_code, "monthly")} /> Monthly</label>
        <label><input type="radio" name="billing-period" checked={yearly} onChange={() => onChange(choice.plan_code, "yearly")} /> Yearly</label>
      </fieldset>
    </>
  );
}

/** What moving up to Pro charges now, shown before the merchant confirms. */
function UpgradeConfirm({ upgrade, price, yearly, busy, onConfirm, onCancel }: {
  upgrade: NextPayment | null;
  price: number;
  yearly: boolean;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const plan = upgrade ? upgrade.subscription_amount : price;
  const setup = upgrade?.setup_fee ?? 0;
  const tax = upgrade?.tax ?? 0;
  const total = upgrade ? upgrade.total : price;
  return (
    <div className="basic-billing-confirm" role="group" aria-label="Upgrade to Pro">
      <strong>Upgrade to Pro: what you pay now</strong>
      <dl>
        <dt>Pro plan</dt>
        <dd>{rupees(plan)}/{yearly ? "year" : "month"}</dd>
        {setup > 0 && (
          <>
            <dt>Setup fee difference: Pro minus what you already paid (non-refundable)</dt>
            <dd>{rupees(setup)}</dd>
          </>
        )}
        {tax > 0 && (
          <>
            <dt>Tax</dt>
            <dd>{rupees(tax)}</dd>
          </>
        )}
        <dt>Total now</dt>
        <dd><strong>{rupees(total)}</strong></dd>
      </dl>
      <p className="muted">After this, Pro renews at {rupees(price)}/{yearly ? "year" : "month"}{tax > 0 ? " plus tax" : ""}.</p>
      <div className="basic-billing-confirm-actions">
        <button className="primary" disabled={busy} onClick={onConfirm}>Confirm and pay {rupees(total)}</button>
        <button className="btn" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}
