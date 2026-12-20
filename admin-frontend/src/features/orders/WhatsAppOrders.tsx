import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { cancelWaRequest, confirmWaRequest, getWaRequest, listWaRequests, uploadWaProof, waProofUrl } from "../../api/whatsappOrders";
import type { WaRequest, WaStatus } from "../../api/whatsappOrders";
import { useAuth } from "../../auth/AuthContext";
import { P } from "../../auth/permissions";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import "./whatsapp-orders.css";

const STATUS: Record<WaStatus, { label: string; tone: string }> = {
  PENDING: { label: "Awaiting payment", tone: "warn" },
  CONFIRMED: { label: "Paid · order made", tone: "ok" },
  CANCELLED: { label: "Cancelled", tone: "bad" },
  EXPIRED: { label: "Expired", tone: "muted" },
};
const FILTERS: { key: WaStatus | ""; label: string }[] = [
  { key: "PENDING", label: "Awaiting payment" },
  { key: "CONFIRMED", label: "Confirmed" },
  { key: "CANCELLED", label: "Cancelled" },
  { key: "EXPIRED", label: "Expired" },
  { key: "", label: "All" },
];
const rupees = (value: string | number | null) => `₹${Number(value ?? 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

function Pill({ status }: { status: WaStatus }) {
  const s = STATUS[status];
  return <span className={`wa-pill wa-pill-${s.tone}`}>{s.label}</span>;
}

/** Orders > WhatsApp orders: requests shoppers sent on WhatsApp, waiting for the store to confirm the payment. */
export default function WhatsAppOrders() {
  const { ref } = useParams();
  return ref ? <RequestDetail reference={ref} /> : <RequestList />;
}

function RequestList() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<WaStatus | "">("PENDING");
  const [q, setQ] = useState("");
  const [find, setFind] = useState("");
  const [findError, setFindError] = useState<string | null>(null);
  const list = useApi(() => listWaRequests({ status, q }), [status, q]);
  return (
    <section className="wa-page" aria-labelledby="wa-title">
      <header className="wa-head">
        <h1 id="wa-title">WhatsApp orders</h1>
        <p className="muted">
          Orders shoppers sent you on WhatsApp. Each has an ID like WA-100028 in their message. When the money reaches your bank or UPI app,
          open the request and confirm it: the order is made and the stock is held.
        </p>
      </header>

      <form className="panel wa-find" aria-label="Find a request by its ID" onSubmit={async (e) => {
        e.preventDefault();
        if (!find.trim()) return;
        setFindError(null);
        try {
          const found = await getWaRequest(find);
          navigate(`/whatsapp-orders/${found.data.request_number}`);
        } catch {
          setFindError(`No request with the ID ${find.trim().toUpperCase()}.`);
        }
      }}>
        <label htmlFor="wa-find-id">Request ID from the WhatsApp message</label>
        <div className="wa-row">
          <input id="wa-find-id" value={find} onChange={(e) => setFind(e.target.value)} placeholder="WA-100028" autoComplete="off" inputMode="text" />
          <button className="btn primary">Open</button>
        </div>
        {findError && <p className="status status-error" role="alert">{findError}</p>}
      </form>

      <div className="wa-filters">
        <div className="wa-chips" role="tablist" aria-label="Status">
          {FILTERS.map((f) => (
            <button key={f.label} type="button" role="tab" aria-selected={status === f.key} className={`chip${status === f.key ? " active" : ""}`} onClick={() => setStatus(f.key)}>{f.label}</button>
          ))}
        </div>
        <input className="wa-search" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, phone or ID" aria-label="Search requests" />
      </div>

      {list.error && <div className="status status-error" role="alert">{list.error}</div>}
      {!list.data && !list.error && <p className="muted">Loading…</p>}
      {list.data && list.data.length === 0 && <p className="panel wa-empty">No requests here.</p>}
      {list.data && list.data.length > 0 && (
        <ul className="wa-list" aria-label="WhatsApp order requests">
          {list.data.map((r) => (
            <li key={r.id}>
              <Link className="panel wa-card" to={`/whatsapp-orders/${r.request_number}`}>
                <div className="wa-card-top"><strong>{r.request_number}</strong><Pill status={r.status} /></div>
                <span>{r.customer_name} · {r.customer_phone}</span>
                <span className="muted">
                  {r.items.reduce((n, i) => n + i.quantity, 0)} item(s) · <strong>{rupees(r.total_amount)}</strong> · {when(r.created_at)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function RequestDetail({ reference }: { reference: string }) {
  const { can } = useAuth();
  const manage = can(P.ordersManage);
  const req = useApi(() => getWaRequest(reference), [reference]);
  if (req.error) return <section className="wa-page"><Link to="/whatsapp-orders" className="wa-back">← WhatsApp orders</Link><div className="status status-error" role="alert">{req.error}</div></section>;
  if (!req.data) return <section className="wa-page"><p className="muted">Loading…</p></section>;
  const r = req.data;
  const a = r.address;
  return (
    <section className="wa-page" aria-labelledby="wa-detail-title">
      <Link to="/whatsapp-orders" className="wa-back">← WhatsApp orders</Link>
      <header className="wa-detail-head">
        <h1 id="wa-detail-title">{r.request_number}</h1>
        <Pill status={r.status} />
      </header>
      <p className="muted">Sent {when(r.created_at)}{r.status === "PENDING" ? ` · expires ${when(r.expires_at)}` : ""}</p>

      {r.status === "CONFIRMED" && r.order_id && (
        <div className="panel wa-done" role="status">
          <strong>Order {r.order_number} made.</strong> Payment {rupees(r.received_amount)} · ref {r.transaction_reference}.{" "}
          <Link to={`/orders/${r.order_id}`}>Open the order</Link>
        </div>
      )}
      {r.status === "CANCELLED" && <div className="panel wa-done wa-done-bad">Cancelled{r.cancel_reason ? `: ${r.cancel_reason}` : "."}</div>}
      {r.status === "EXPIRED" && <div className="panel wa-done wa-done-bad">Expired: not paid within 7 days. Ask the customer to send the order again from your store.</div>}

      <div className="wa-grid">
        <div className="panel wa-block">
          <h2>Customer</h2>
          <p><strong>{r.customer_name}</strong></p>
          <p><a href={`tel:${r.customer_phone}`}>{r.customer_phone}</a>{r.customer_email ? <> · {r.customer_email}</> : null}</p>
          <a className="btn wa-chat" href={`https://wa.me/${r.customer_phone.replace(/\D/g, "")}`} target="_blank" rel="noreferrer">Chat on WhatsApp</a>
          <h2>Deliver to</h2>
          <p>{a.full_name}, {a.phone}<br />{a.address_line_1}{a.address_line_2 ? `, ${a.address_line_2}` : ""}<br />{a.city}, {a.state} {a.postal_code}</p>
        </div>

        <div className="panel wa-block">
          <h2>Items</h2>
          <ul className="wa-items">
            {r.items.map((i) => (
              <li key={i.variant_id}>
                <span><strong>{i.product_name}</strong>{i.variant_name && i.variant_name !== i.product_name ? <span className="muted"> · {i.variant_name}</span> : null}<br />
                  <span className="muted">{i.quantity} × {rupees(i.unit_price)} · SKU {i.sku}</span></span>
                <strong>{rupees(i.subtotal)}</strong>
              </li>
            ))}
          </ul>
          <dl className="wa-totals">
            <div><dt>Items</dt><dd>{rupees(r.subtotal)}</dd></div>
            {Number(r.discount_amount) > 0 && <div><dt>Discount{r.coupon_code ? ` (${r.coupon_code})` : ""}</dt><dd>−{rupees(r.discount_amount)}</dd></div>}
            <div><dt>Delivery</dt><dd>{Number(r.shipping_amount) > 0 ? rupees(r.shipping_amount) : "Free"}</dd></div>
            {Number(r.tax_amount) > 0 && <div><dt>GST</dt><dd>{rupees(r.tax_amount)}</dd></div>}
            <div className="wa-total"><dt>Total to receive</dt><dd>{rupees(r.total_amount)}</dd></div>
          </dl>
        </div>
      </div>

      {(r.status === "PENDING" || r.has_proof) && <ProofBlock request={r} canUpload={manage && r.status === "PENDING"} onSaved={req.reload} />}
      {r.status === "PENDING" && manage && <ConfirmBlock request={r} onDone={req.reload} />}
      {r.status === "PENDING" && manage && <CancelBlock request={r} onDone={req.reload} />}

      <details className="panel wa-message">
        <summary>The customer's WhatsApp message</summary>
        <pre>{r.message}</pre>
      </details>
    </section>
  );
}

function ProofBlock({ request, canUpload, onSaved }: { request: WaRequest; canUpload: boolean; onSaved: () => void }) {
  const [url, setUrl] = useState<string | null>(null);
  const action = useAction();
  useEffect(() => {
    let made: string | null = null;
    if (request.has_proof) {
      waProofUrl(request.request_number).then((u) => { made = u; setUrl(u); }).catch(() => setUrl(null));
    }
    return () => { if (made) URL.revokeObjectURL(made); };
  }, [request.request_number, request.has_proof, request.id]);
  return (
    <div className="panel wa-block">
      <h2>Payment screenshot</h2>
      <p className="muted">Keep the customer's screenshot with the order. It is not proof on its own: check your bank or UPI app.</p>
      <StatusMessage status={action.status} />
      {url && <a href={url} target="_blank" rel="noreferrer"><img className="wa-proof" src={url} alt={`Payment screenshot for ${request.request_number}`} /></a>}
      {canUpload && (
        <label className="btn wa-upload">
          {request.has_proof ? "Replace screenshot" : "Upload screenshot"}
          <input type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file && (await action.run(() => uploadWaProof(request.request_number, file), "Screenshot saved.", "Could not save the screenshot"))) onSaved();
          }} />
        </label>
      )}
    </div>
  );
}

function ConfirmBlock({ request, onDone }: { request: WaRequest; onDone: () => void }) {
  const [reference, setReference] = useState("");
  const [amount, setAmount] = useState(Number(request.total_amount).toFixed(2));
  const [checked, setChecked] = useState(false);
  const action = useAction();
  const ready = checked && reference.trim().length >= 4 && Number(amount) >= Number(request.total_amount);
  return (
    <form className="panel wa-block wa-confirm" aria-label="Confirm payment" onSubmit={async (e) => {
      e.preventDefault();
      if (!ready) return;
      if (await action.run(
        () => confirmWaRequest(request.request_number, { transaction_reference: reference.trim(), received_amount: amount, payment_verified: true }),
        "Payment confirmed. The order is made.",
        "Could not confirm",
      )) onDone();
    }}>
      <h2>Confirm payment</h2>
      <StatusMessage status={action.status} />
      <label>Transaction reference (UTR / UPI ref)
        <input value={reference} onChange={(e) => setReference(e.target.value)} maxLength={100} required autoComplete="off" placeholder="e.g. 412345678901" />
      </label>
      <label>Amount received (₹)
        <input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="decimal" required />
      </label>
      {Number(amount) < Number(request.total_amount) && <p className="status status-error">Less than the total to receive ({rupees(request.total_amount)}).</p>}
      <label className="checkbox wa-check">
        <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
        <span>I checked my bank or UPI app: <strong>{rupees(request.total_amount)}</strong> has arrived. (A screenshot alone is not proof.)</span>
      </label>
      <button className="btn primary wa-confirm-button" disabled={!ready || action.busy}>{action.busy ? "Creating the order…" : "Confirm Payment & Create Order"}</button>
    </form>
  );
}

function CancelBlock({ request, onDone }: { request: WaRequest; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const action = useAction();
  if (!open) return <button type="button" className="btn wa-cancel-open" onClick={() => setOpen(true)}>Cancel this request</button>;
  return (
    <form className="panel wa-block" aria-label="Cancel request" onSubmit={async (e) => {
      e.preventDefault();
      if (await action.run(() => cancelWaRequest(request.request_number, reason.trim() || null), "Request cancelled.", "Could not cancel")) onDone();
    }}>
      <h2>Cancel {request.request_number}?</h2>
      <p className="muted">For a request that was never paid. Nothing was ordered or held, so nothing else changes.</p>
      <StatusMessage status={action.status} />
      <label>Reason (optional)<input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} placeholder="Customer stopped replying" /></label>
      <div className="wa-row"><button className="btn danger" disabled={action.busy}>Cancel request</button><button type="button" className="btn" onClick={() => setOpen(false)}>Keep it</button></div>
    </form>
  );
}
