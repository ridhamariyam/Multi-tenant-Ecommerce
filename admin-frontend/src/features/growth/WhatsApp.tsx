import { useState } from "react";
import type { FormEvent } from "react";
import { confirmCharge } from "../../api/lifecycle";
import { campaignCost, createCampaign, getWhatsApp, listCampaigns, listMessages, saveWhatsApp, sendCampaign, stopCampaign, topUp } from "../../api/whatsapp";
import type { Campaign, CampaignCost, Settings, WhatsAppOverview } from "../../api/whatsapp";
import { useAuth } from "../../auth/AuthContext";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { payOrder } from "../billing/razorpayCheckout";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const price = (paise: number) => `₹${(paise / 100).toFixed(2)}`;
const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const count = (n: number) => `${n.toLocaleString("en-IN")} message${n === 1 ? "" : "s"}`;

const CHOICES = [
  { key: "order_updates", title: "Order updates", text: "Tell shoppers when their order is confirmed, shipped and delivered." },
  { key: "cod_confirmation", title: "Confirm cash on delivery", text: "Ask the shopper to confirm a cash order with one tap. No reply in 24 hours shows as “Not confirmed”. Orders are never cancelled for you." },
  { key: "cart_reminders", title: "Cart reminders", text: "One reminder an hour after a shopper leaves their bag, only if they agreed to offers. Counts as an offer message." },
] as const;

const NAMES: Record<string, string> = {
  order_confirmed: "Order confirmed", order_shipped: "Order shipped", order_delivered: "Order delivered",
  cod_confirm: "Confirm cash order", cart_reminder: "Cart reminder", store_offer: "Offer",
};
const STATUS: Record<string, string> = { PENDING: "Waiting", SENDING: "Sending", SENT: "Sent", DELIVERED: "Delivered", READ: "Read", FAILED: "Not delivered", SKIPPED: "Not sent" };

/** Pro: automatic WhatsApp messages, what they cost, the wallet, and offers to shoppers who agreed. */
export default function WhatsApp() {
  const overview = useApi(getWhatsApp, []);
  const data = overview.data;
  return (
    <div>
      <PageHeader title="WhatsApp messages" subtitle="Sent for you, from Ecommee's WhatsApp number with your store's name" />
      {overview.error && <div className="status status-error" role="alert">{overview.error}</div>}
      {!data && !overview.error && <div className="state">Loading…</div>}
      {data && !data.messages && <section className="panel"><p className="muted">WhatsApp messages aren&apos;t available for your store yet.</p></section>}
      {data?.messages && (
        <>
          {!data.sending && <div className="notice" role="status">Sending isn&apos;t connected yet. You can choose your settings now; nothing goes out until it is.</div>}
          <Balance messages={data.messages} onPaid={overview.reload} />
          <Choices data={data} onSaved={overview.reload} />
          <Campaigns onSent={overview.reload} />
          <Latest />
        </>
      )}
    </div>
  );
}

type Messages = NonNullable<WhatsAppOverview["messages"]>;

function Balance({ messages, onPaid }: { messages: Messages; onPaid: () => void }) {
  const { merchant } = useAuth();
  const action = useAction();
  const least = messages.min_top_up / 100;
  const [amount, setAmount] = useState(String(least));
  const wanted = Number(amount);
  const valid = Number.isInteger(wanted) && wanted >= least;
  const failed = (text: string) => action.setStatus({ type: "error", text });

  async function pay(e: FormEvent) {
    e.preventDefault();
    const started = await action.run(() => topUp(wanted * 100), null, "Could not start the payment");
    if (!started?.data) return;
    const c = started.data;
    let result;
    try {
      result = await payOrder({ keyId: c.key_id, orderId: c.order_id, amount: c.amount, description: c.label, email: merchant?.email }, failed);
    } catch (error) {
      return failed(error instanceof Error ? error.message : String(error));
    }
    if (result.kind === "dismissed") return failed("Payment window closed. Nothing was paid.");
    const signed = { razorpay_order_id: result.razorpay_order_id, razorpay_payment_id: result.razorpay_payment_id, razorpay_signature: result.razorpay_signature };
    if (await action.run(() => confirmCharge(signed), `${rupees(wanted * 100)} added to your wallet.`, "Could not confirm the payment")) onPaid();
  }

  return (
    <section className="panel" aria-labelledby="wa-balance">
      <h3 id="wa-balance">What you have</h3>
      <dl className="kv">
        <dt>Order messages</dt><dd>{messages.included.order.left.toLocaleString("en-IN")} of {messages.included.order.total.toLocaleString("en-IN")} left this month, then {price(messages.prices.order)} each</dd>
        <dt>Offer messages</dt><dd>{messages.included.offer.left.toLocaleString("en-IN")} of {messages.included.offer.total.toLocaleString("en-IN")} left this month, then {price(messages.prices.offer)} each</dd>
        <dt>Wallet</dt><dd><strong>{rupees(messages.balance)}</strong>{messages.running_low && <> <span className="badge badge-warn">Running low</span></>}</dd>
        <dt>Sent today</dt><dd>{messages.sent_today.toLocaleString("en-IN")} of {messages.daily_limit.toLocaleString("en-IN")} a day</dd>
      </dl>
      <p className="muted">The included messages are used first. When both are used up, messages stop and your store carries on as normal.</p>
      <form className="filters" onSubmit={pay}>
        <label>Add money (₹) <input type="number" min={least} step={1} value={amount} onChange={(e) => setAmount(e.target.value)} aria-label="Amount to add in rupees" /></label>
        <button className="primary" type="submit" disabled={action.busy || !valid}>Add {valid ? rupees(wanted * 100) : "money"}</button>
      </form>
      {!valid && <p className="muted">Add at least ₹{least}, in whole rupees.</p>}
      <StatusMessage status={action.status} />
    </section>
  );
}

function Choices({ data, onSaved }: { data: WhatsAppOverview; onSaved: () => void }) {
  const action = useAction();
  const [limit, setLimit] = useState(String(data.messages?.daily_limit ?? ""));
  const save = async (change: Settings) => {
    if (await action.run(() => saveWhatsApp(change), "Saved", "Could not save")) onSaved();
  };
  const validLimit = Number.isInteger(Number(limit)) && Number(limit) >= 1 && Number(limit) <= 100000;
  return (
    <section className="panel" aria-labelledby="wa-choices">
      <h3 id="wa-choices">What to send</h3>
      {CHOICES.map((c) => (
        <label key={c.key} className="wa-choice">
          <input type="checkbox" checked={data.settings[c.key]} disabled={action.busy} onChange={(e) => void save({ [c.key]: e.target.checked })} />
          <span><strong>{c.title}</strong><span className="muted">{c.text}</span></span>
        </label>
      ))}
      <form className="filters" onSubmit={(e) => { e.preventDefault(); void save({ daily_limit: Number(limit) }); }}>
        <label>Most messages in one day <input type="number" min={1} max={100000} value={limit} onChange={(e) => setLimit(e.target.value)} /></label>
        <button type="submit" disabled={action.busy || !validLimit || Number(limit) === data.messages?.daily_limit}>Save limit</button>
      </form>
      <StatusMessage status={action.status} />
    </section>
  );
}

function Campaigns({ onSent }: { onSent: () => void }) {
  const list = useApi(listCampaigns, []);
  const action = useAction();
  const [name, setName] = useState("");
  const [body, setBody] = useState("");
  const [audience, setAudience] = useState<Campaign["audience"]>("ALL");
  const [ready, setReady] = useState<{ campaign: Campaign; cost: CampaignCost } | null>(null);

  async function check(campaign: Campaign) {
    const r = await action.run(() => campaignCost(campaign.audience), null, "Could not count the messages");
    if (r?.data) setReady({ campaign, cost: r.data });
  }
  async function write(e: FormEvent) {
    e.preventDefault();
    const r = await action.run(() => createCampaign({ name: name.trim(), body: body.trim(), audience }), null, "Could not save");
    if (!r?.data) return;
    setName("");
    setBody("");
    list.reload();
    await check(r.data);
  }
  async function go() {
    if (!ready) return;
    const done = await action.run(() => sendCampaign(ready.campaign.id, ready.cost.messages), `Sending ${count(ready.cost.messages)}.`, "Not sent");
    setReady(null);
    if (done) { list.reload(); onSent(); }
  }

  return (
    <section className="panel" aria-labelledby="wa-offers">
      <h3 id="wa-offers">Offers</h3>
      <p className="muted">Sent only to shoppers who ticked “Send me offers on WhatsApp” at checkout, between 9 am and 9 pm. Every message has a “Stop offers” button.</p>
      <StatusMessage status={action.status} />
      {ready ? (
        <div className="notice" role="group" aria-label="Check before sending">
          <p><strong>{ready.campaign.name}</strong></p>
          <p>{ready.campaign.body}</p>
          {ready.cost.messages === 0 ? <p>Nobody has agreed to offers yet, so there is nothing to send.</p> : (
            <>
              <p>This sends <strong>{count(ready.cost.messages)}</strong>: {ready.cost.included.toLocaleString("en-IN")} from this month&apos;s included ones{ready.cost.charge > 0 && <> and {rupees(ready.cost.charge)} from your wallet</>}.</p>
              {ready.cost.days > 1 && <p>With your daily limit of {ready.cost.daily_limit.toLocaleString("en-IN")}, it takes about {ready.cost.days} days.</p>}
              {!ready.cost.enough && <p role="alert">Your wallet has {rupees(ready.cost.balance)}. Add money above first.</p>}
            </>
          )}
          <div className="filters">
            <button className="primary" disabled={action.busy || !ready.cost.messages || !ready.cost.enough} onClick={() => void go()}>Send now</button>
            <button disabled={action.busy} onClick={() => setReady(null)}>Not now</button>
          </div>
        </div>
      ) : (
        <form className="wa-write" onSubmit={write}>
          <label>Name, only you see it <input value={name} maxLength={100} required onChange={(e) => setName(e.target.value)} /></label>
          <label>Your message <textarea value={body} maxLength={500} rows={3} required placeholder="All cotton sarees are 20% off until Sunday." onChange={(e) => setBody(e.target.value)} /></label>
          <label>Send to <select value={audience} onChange={(e) => setAudience(e.target.value as Campaign["audience"])}>
            <option value="ALL">Everyone who agreed to offers</option>
            <option value="ORDERED_90">Those who also ordered in the last 90 days</option>
          </select></label>
          <button type="submit" disabled={action.busy || !name.trim() || !body.trim()}>See how many messages it takes</button>
        </form>
      )}
      {!!list.data?.length && (
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>Offer</th><th>Sent</th><th>Waiting</th><th>Not sent</th><th aria-label="Actions" /></tr></thead>
            <tbody>
              {list.data.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.name}</strong><div className="muted">{c.status === "DRAFT" ? "Not sent yet" : c.status === "STOPPED" ? "Stopped" : c.sent_at && when(c.sent_at)}</div></td>
                  <td>{c.results?.sent ?? 0}</td><td>{c.results?.waiting ?? 0}</td><td>{c.results?.not_sent ?? 0}</td>
                  <td>
                    {c.status === "DRAFT" && <button disabled={action.busy} onClick={() => void check(c)}>Check and send</button>}
                    {c.status === "QUEUED" && !!c.results?.waiting && (
                      <button disabled={action.busy} onClick={async () => { if (await action.run(() => stopCampaign(c.id), "Stopped. Messages already sent can't be taken back.", "Could not stop it")) list.reload(); }}>Stop</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Latest() {
  const list = useApi(listMessages, []);
  if (!list.data?.length) return null;
  return (
    <section className="panel" aria-labelledby="wa-latest">
      <h3 id="wa-latest">Latest messages</h3>
      <div className="table-wrap">
        <table className="data-table">
          <thead><tr><th>Message</th><th>To</th><th>Status</th><th>Cost</th><th>When</th></tr></thead>
          <tbody>
            {list.data.map((m) => (
              <tr key={m.id}>
                <td>{NAMES[m.template] ?? m.template}</td><td>{m.to}</td>
                <td>{STATUS[m.status] ?? m.status}{m.reason && ["FAILED", "SKIPPED"].includes(m.status) && <div className="muted">{m.reason}</div>}</td>
                <td>{m.price ? price(m.price) : "Included"}</td><td>{when(m.at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
