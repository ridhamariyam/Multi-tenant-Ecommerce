import { useState } from "react";
import { confirmCheckout, getBilling, previewChange, startChange } from "../../api/billing";
import type { Billing, ChangePreview, PlanChange } from "../../api/billing";
import { confirmCharge, payOwnDomain, payTemplate } from "../../api/lifecycle";
import { useAuth } from "../../auth/AuthContext";
import StatusMessage from "../../components/common/StatusMessage";
import LaunchingSoon from "./LaunchingSoon";
import { useAction } from "../../hooks/useAction";
import { authorizeSubscription, payOrder } from "./razorpayCheckout";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
type Shown = { change: PlanChange; cost: ChangePreview; title: string };

/**
 * Beside the plan: move to Pro, extras on the plan's bill, own domain and template (paid once).
 * Every amount is the server's, shown before anything is paid. Hidden while switched off.
 */
export default function Addons({ data, onChange }: { data: Billing; onChange: (next: Billing) => void }) {
  const { merchant } = useAuth();
  const action = useAction();
  const [shown, setShown] = useState<Shown | null>(null);
  const sub = data.subscription;
  // A new amount needs a plan that is running and paid; the server refuses it otherwise too.
  const settled = !!sub && sub.status === "ACTIVE" && !data.paused && !sub.cancel_at_period_end && !data.payment_due && !data.in_setup && data.online_billing;
  const pro = data.plans.find((p) => p.code === "PRO" && p.is_public);
  const canMove = settled && !!data.self_upgrade && data.plan?.code === "BASIC" && !!pro;
  const extras = data.extras?.items ?? [];
  const once = !data.not_paid_yet && !data.paused && data.online_billing ? data.once ?? null : null;
  if (!canMove && !extras.length && !once) return null;

  const failed = (message: string) => action.setStatus({ type: "error", text: message });

  async function look(change: PlanChange, title: string) {
    const r = await action.run(() => previewChange(change), null, "Could not work out the price");
    if (r?.data) setShown({ change, cost: r.data, title });
  }

  async function approve({ change, cost, title }: Shown) {
    const started = await action.run(() => startChange(change, { pay_now: cost.pay_now, recurring: cost.recurring }), null, "Could not make the change");
    if (!started?.data) return;
    const c = started.data.checkout;
    if (!c) {
      setShown(null);
      action.setStatus({ type: "success", text: "Saved. It changes with your next payment." });
      if (started.data.billing) onChange(started.data.billing);
      return;
    }
    let result;
    try {
      result = await authorizeSubscription({ keyId: c.key_id, subscriptionId: c.subscription_id, description: title, email: merchant?.email }, failed);
    } catch (e) {
      return failed(e instanceof Error ? e.message : String(e));
    }
    if (result.kind === "dismissed") return failed("Payment window closed. Nothing has changed: your plan and payment stay as they were.");
    const { kind: _kind, ...signed } = result;
    void _kind;
    const done = await action.run(() => confirmCheckout(signed), `Done: ${title}.`, "Could not confirm the payment");
    if (done?.data) { setShown(null); onChange(done.data); }
  }

  async function buy(start: typeof payOwnDomain, done: string) {
    const started = await action.run(start, null, "Could not start the payment");
    if (!started?.data) return;
    const c = started.data;
    let result;
    try {
      result = await payOrder({ keyId: c.key_id, orderId: c.order_id, amount: c.amount, description: c.label, email: merchant?.email }, failed);
    } catch (e) {
      return failed(e instanceof Error ? e.message : String(e));
    }
    if (result.kind === "dismissed") return failed("Payment window closed. Nothing was paid.");
    const { kind: _kind, ...signed } = result;
    void _kind;
    if (!(await action.run(() => confirmCharge(signed), done, "Could not confirm the payment"))) return;
    const next = await getBilling().catch(() => null);
    if (next?.data) onChange(next.data);
  }

  const wanted = Object.fromEntries(extras.map((x) => [x.key, x.next_quantity]));
  const set = (key: string, n: number, title: string) => void look({ extras: { ...wanted, [key]: n } }, title);
  const each = data.extras ? `${rupees(data.extras.price)} a ${sub?.billing_period === "yearly" ? "year" : "month"}` : "";
  const full = !!data.extras?.basic_limit && extras.some((x) => x.next_quantity > 0);

  return (
    <div className="billing-addons">
      <StatusMessage status={action.status} />
      {shown && <Confirm shown={shown} busy={action.busy} onYes={() => void approve(shown)} onNo={() => setShown(null)} />}

      {canMove && !shown && (
        <section className="panel" aria-labelledby="move-to-pro">
          <h3 id="move-to-pro">Move to Pro</h3>
          <p className="muted">No setup fee. The days you haven&apos;t used on Basic are taken off your first Pro payment.</p>
          <LaunchingSoon heading="h4" />
          <div className="billing-addon-actions">
            <button type="button" className="primary" disabled={action.busy} onClick={() => void look({ upgrade: "monthly" }, "Move to Pro")}>Monthly, {rupees(pro.monthly_price)}</button>
            <button type="button" disabled={action.busy} onClick={() => void look({ upgrade: "yearly" }, "Move to Pro")}>Yearly, {rupees(pro.yearly_price)}</button>
          </div>
        </section>
      )}

      {extras.length > 0 && (
        <section className="panel" aria-labelledby="billing-extras">
          <h3 id="billing-extras">Extras</h3>
          <p className="muted">{each} each, on the same bill as your plan.{data.extras?.basic_limit ? " Basic can have one." : ""}</p>
          <ul className="billing-addon-list">
            {extras.map((x) => (
              <li key={x.key}>
                <div>
                  <strong>{x.name}{x.quantity > 1 ? ` x ${x.quantity}` : ""}</strong>
                  <span className="muted">{x.text}</span>
                  {x.quantity > 0 && x.next_quantity < x.quantity && x.paid_until && <span className="muted">{x.next_quantity ? `${x.next_quantity} from ${day(x.paid_until)}` : `Ends on ${day(x.paid_until)}`}</span>}
                </div>
                {settled ? (
                  <div className="billing-addon-actions">
                    {x.next_quantity > 0 && <button type="button" disabled={action.busy} onClick={() => set(x.key, x.next_quantity - 1, `Remove ${x.name}`)}>Remove{x.next_quantity > 1 ? " one" : ""}</button>}
                    {x.offered && x.next_quantity < x.most && !full && <button type="button" disabled={action.busy} onClick={() => set(x.key, x.next_quantity + 1, `Add ${x.name}`)}>{x.next_quantity > 0 ? "Add one more" : "Add"}</button>}
                  </div>
                ) : x.quantity === 0 && <span className="muted">Available once your store is live and paid</span>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {once && !once.domain.included && (
        <section className="panel" aria-labelledby="billing-domain">
          <h3 id="billing-domain">Your own domain</h3>
          <p className="muted">Use an address like yourshop.in. {rupees(once.domain.price)} once to connect it, no monthly fee. {once.domain.note}</p>
          <button type="button" disabled={action.busy} onClick={() => void buy(payOwnDomain, "Paid. Open Own domain in the menu to tell us your address.")}>Pay {rupees(once.domain.price)}</button>
        </section>
      )}

      {once && once.levels.length > 0 && (
        <section className="panel" aria-labelledby="billing-template">
          <h3 id="billing-template">Template: {once.level_name}</h3>
          <p className="muted">Want a richer design? Paid once. We agree the design with you, build it privately, and switch only when you&apos;re happy.</p>
          <ul className="billing-addon-list">
            {once.levels.map((l) => (
              <li key={l.key}>
                <div><strong>{l.name}</strong><span className="muted">{l.description}</span></div>
                <button type="button" disabled={action.busy} onClick={() => void buy(() => payTemplate(l.key), "Paid. We'll message you to agree the design.")}>Pay {rupees(l.amount)}</button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

/** What it costs now and later, before anything is approved. */
function Confirm({ shown: { cost, title }, busy, onYes, onNo }: { shown: Shown; busy: boolean; onYes: () => void; onNo: () => void }) {
  const period = cost.billing_period === "yearly" ? "year" : "month";
  return (
    <section className="panel billing-change" aria-label={title}>
      <h3>{title}</h3>
      <dl>
        {cost.lines.map((l) => <div key={l.label}><dt>{l.label}</dt><dd>{l.amount < 0 ? `− ${rupees(-l.amount)}` : rupees(l.amount)}</dd></div>)}
        {cost.tax > 0 && <div><dt>Tax</dt><dd>{rupees(cost.tax)}</dd></div>}
        <div className="billing-change-total"><dt>To pay today</dt><dd>{rupees(cost.pay_now)}</dd></div>
      </dl>
      <p>From {day(cost.next_at)}: {rupees(cost.recurring)} a {period}.</p>
      {cost.needs_approval && <p className="muted">You approve this new amount in Razorpay. Your old automatic payment stops only once the new one is approved, so you never pay both.</p>}
      <div className="billing-addon-actions">
        <button type="button" className="primary" disabled={busy} onClick={onYes}>{cost.pay_now ? `Continue and pay ${rupees(cost.pay_now)}` : cost.needs_approval ? "Continue to approve" : "Save"}</button>
        <button type="button" disabled={busy} onClick={onNo}>Go back</button>
      </div>
    </section>
  );
}
