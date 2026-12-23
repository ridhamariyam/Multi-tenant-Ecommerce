import { useState } from "react";
import { Link } from "react-router-dom";
import { approvePreview, confirmCharge, getLifecycle, payBuildBalance, requestChange } from "../../api/lifecycle";
import type { MerchantLifecycle } from "../../api/lifecycle";
import StatusMessage from "../../components/common/StatusMessage";
import SupportWhatsApp from "../../components/common/SupportWhatsApp";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { payOrder } from "../billing/razorpayCheckout";
import BuildDays from "./BuildDays";
import "./lifecycle.css";

const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

/** Where the store is, in simple words: setup, review, first payment, live. Hidden once live. */
export default function StoreProgress({ support = true }: { support?: boolean }) {
  const life = useApi(getLifecycle, []);
  if (!life.data?.stage || life.data.stage === "LIVE") return null;
  return <Progress data={life.data} reload={life.reload} support={support} />;
}

/** Home: where the store is, in one line, linking to the full progress under Settings › Setup checklist. */
export function StoreStatusLine() {
  const life = useApi(getLifecycle, []);
  if (!life.data || life.data.stage === "LIVE") return null;
  return (
    <p className="store-status-line" role="status">
      <span>Your store: <strong>{life.data.stage_label}</strong></span>
      <Link to="/setup">See progress</Link>
    </p>
  );
}

const SIMPLE: Record<string, string> = {
  REGISTERED: "Add your products and details. Once your setup fee is paid we start building your store.",
  SETUP_FEE_PAID: "Setup fee received. We're about to start building your store.",
  IN_SETUP: "We're building your store.",
  REVIEW: "Your store is ready for you to review. Check everything, then pay the first month to go live.",
  FIRST_PAYMENT: "First payment received. Your store goes live within 24 hours, with cash on delivery and WhatsApp ordering on.",
};

const REVIEW_PAID = "Your store is ready for you to review. Check everything and ask for any changes. Your first payment is already in, and your paid time starts the day your store goes live.";

function Progress({ data, reload, support }: { data: MerchantLifecycle; reload: () => void; support: boolean }) {
  const [text, setText] = useState("");
  const action = useAction();
  const steps = data.stages.filter((s) => s.key !== "SETUP_FEE_PAID");
  const at = steps.findIndex((s) => s.key === data.stage);
  const freeLeft = Math.max(0, data.free_revisions - data.revisions_used);
  const canAsk = ["IN_SETUP", "REVIEW"].includes(data.stage);
  return (
    <section className="panel store-progress" aria-labelledby="store-progress-title">
      <h3 id="store-progress-title">Your store: {data.stage_label}</h3>
      <ol className="store-progress-steps">
        {steps.map((s, i) => (
          <li key={s.key} className={i < at ? "done" : i === at ? "current" : undefined} aria-current={i === at ? "step" : undefined}>{s.label}</li>
        ))}
      </ol>
      <p>{data.stage === "REVIEW" && data.first_payment_done ? REVIEW_PAID : SIMPLE[data.stage] ?? ""}</p>
      {data.timeline && <BuildDays plan={data.timeline} />}
      {!data.timeline && data.stage === "IN_SETUP" && data.setup_deadline && (
        <p className="muted">
          Ready by <strong>{day(data.setup_deadline)}</strong>
          {data.deadline_days_left !== null && data.deadline_days_left >= 0 ? ` (${data.deadline_days_left} ${data.deadline_days_left === 1 ? "day" : "days"} left)` : ""}.
        </p>
      )}
      {data.preview_url && ["IN_SETUP", "REVIEW", "FIRST_PAYMENT"].includes(data.stage) && (
        <p><a className="btn" href={data.preview_url} target="_blank" rel="noopener noreferrer">Preview your store</a> <span className="muted">Only people with this link can see it.</span></p>
      )}
      {data.timeline?.waiting_for_client && <Approve reload={reload} />}
      {data.timeline?.approved && data.stage === "REVIEW" && <p role="status">You approved your store. We&apos;re finishing it and testing an order.</p>}
      {!!data.build_balance && <PayBalance amount={data.build_balance} reload={reload} />}
      {canAsk && (
        <div className="store-progress-changes">
          <h4>Changes</h4>
          <p className="muted">
            {data.revisions_used} of {data.free_revisions} free {data.free_revisions === 1 ? "revision" : "revisions"} used.{" "}
            {freeLeft === 0 ? "More changes are charged: we'll quote the price before we start." : ""}
          </p>
          <StatusMessage status={action.status} />
          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              const done = await action.run(
                () => requestChange(text.trim()),
                freeLeft > 0 ? "Change request sent." : "Change request sent. We'll send you a quote before we start.",
                "Could not send the request",
              );
              if (done) {
                setText("");
                reload();
              }
            }}
          >
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} minLength={3} maxLength={2000} required placeholder="What would you like changed?" aria-label="What would you like changed?" />
            <button className="primary" disabled={action.busy}>{freeLeft > 0 ? "Request a change" : "Request a quote"}</button>
          </form>
          {data.change_requests.length > 0 && (
            <ul className="store-progress-list">
              {data.change_requests.map((c) => (
                <li key={c.id}>
                  <span>{c.description}</span>{" "}
                  <span className="muted">
                    {c.status === "DONE" ? "Done" : c.status === "DECLINED" ? "Declined" : "Open"}
                    {c.charged ? ` · charged${c.quote_amount !== null ? ` ₹${(c.quote_amount / 100).toLocaleString("en-IN")}` : ", quote coming"}` : " · free"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {support && <SupportWhatsApp number={data.support_whatsapp} />}
    </section>
  );
}

/** Happy with the preview: we finish, test an order and make it live. */
function Approve({ reload }: { reload: () => void }) {
  const action = useAction();
  return (
    <div className="store-progress-approve">
      <p>Happy with your store? Tell us and we&apos;ll finish it. If something should change, write it below instead.</p>
      <StatusMessage status={action.status} />
      <button type="button" className="primary" disabled={action.busy} onClick={async () => {
        if (await action.run(approvePreview, "Thank you.", "Could not save that")) reload();
      }}>I like it, make it live</button>
    </div>
  );
}

/** Custom builds: the rest of the build price, paid once before the store goes live. */
function PayBalance({ amount, reload }: { amount: number; reload: () => void }) {
  const action = useAction();
  const price = `₹${(amount / 100).toLocaleString("en-IN")}`;
  const pay = async () => {
    const { data: order } = await payBuildBalance();
    let failed: string | null = null;
    const result = await payOrder({ keyId: order.key_id, orderId: order.order_id, amount: order.amount, description: order.label }, (m) => { failed = m; });
    if (result.kind === "dismissed") throw new Error(failed ?? "Payment window closed. Nothing was charged.");
    const { razorpay_order_id, razorpay_payment_id, razorpay_signature } = result;
    return confirmCharge({ razorpay_order_id, razorpay_payment_id, razorpay_signature });
  };
  return (
    <div className="store-progress-approve">
      <p><strong>{price}</strong> of your build price is left to pay before your store goes live.</p>
      <StatusMessage status={action.status} />
      <button type="button" className="primary" disabled={action.busy} onClick={async () => {
        if (await action.run(pay, "Payment received. Thank you.", "The payment didn't go through")) reload();
      }}>Pay {price}</button>
    </div>
  );
}
