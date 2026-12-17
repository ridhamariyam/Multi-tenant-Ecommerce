import { listAbandonedCarts } from "../../api/growth";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const rupees = (value: string) => `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

/** Pro: carts left with items and a contact. The seller sends each WhatsApp message by hand. */
export default function AbandonedCarts() {
  const carts = useApi(listAbandonedCarts, []);
  return (
    <div>
      <PageHeader title="Abandoned carts" subtitle="Shoppers who added items and left their number, but didn't order (last 30 days)" />
      {carts.error && <div className="status status-error" role="alert">{carts.error}</div>}
      {!carts.data && !carts.error && <div className="state">Loading…</div>}
      {carts.data && carts.data.length === 0 && (
        <section className="panel"><p className="muted">No abandoned carts right now. They show here an hour after a shopper leaves.</p></section>
      )}
      {carts.data && carts.data.length > 0 && (
        <section className="panel">
          <p className="muted">Tap “Message on WhatsApp” to open a ready message. You send it yourself: nothing is sent automatically.</p>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Shopper</th><th>Items</th><th>Value</th><th>Left</th><th aria-label="Actions" /></tr>
              </thead>
              <tbody>
                {carts.data.map((cart) => (
                  <tr key={cart.id}>
                    <td>
                      <strong>{cart.name || "Shopper"}</strong>
                      <div className="muted">{[cart.phone, cart.email].filter(Boolean).join(" · ")}</div>
                    </td>
                    <td>{cart.items.map((i) => `${i.name} × ${i.quantity}`).join(", ")}</td>
                    <td>{rupees(cart.value)}</td>
                    <td>{when(cart.last_activity_at)}</td>
                    <td>
                      {cart.whatsapp_url
                        ? <a className="btn primary" href={cart.whatsapp_url} target="_blank" rel="noopener noreferrer">Message on WhatsApp</a>
                        : cart.email ? <a className="btn" href={`mailto:${cart.email}`}>Email</a> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
