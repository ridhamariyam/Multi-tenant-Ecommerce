import { useState } from "react";
import { listDuplicatePayments, resolveDuplicatePayment } from "../../api/clients";
import type { DuplicatePayment } from "../../api/clients";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN")}`;

/** Sign-up payments received after the brand had already paid. Shown only when there are some. */
export default function DuplicatePayments() {
  const list = useApi(() => listDuplicatePayments(), []);
  if (!list.data?.length) return null;
  return (
    <section aria-label="Payments to refund" className="panel">
      <h3>Payments to refund</h3>
      <p className="muted">
        These clients paid their sign-up twice. Only the first payment was used. Refund the second in the Razorpay
        dashboard, then mark it here with the refund id.
      </p>
      <div className="table-wrap">
        <table>
          <thead><tr><th scope="col">Client</th><th scope="col">Paid on</th><th scope="col">Payment</th><th scope="col">Amount</th><th scope="col">Settle</th></tr></thead>
          <tbody>{list.data.map((d) => <Row key={d.id} row={d} onDone={list.reload} />)}</tbody>
        </table>
      </div>
    </section>
  );
}

function Row({ row, onDone }: { row: DuplicatePayment; onDone: () => void }) {
  const [reference, setReference] = useState("");
  const action = useAction();
  return (
    <tr>
      <td>{row.brand_name ?? row.brand_id}</td>
      <td>{row.paid_at ? new Date(row.paid_at).toLocaleDateString("en-GB") : "—"}</td>
      <td><code>{row.razorpay_payment_id}</code></td>
      <td>{rupees(row.amount)}</td>
      <td>
        <StatusMessage status={action.status} />
        <input aria-label="Razorpay refund id" placeholder="rfnd_…" value={reference} onChange={(e) => setReference(e.target.value)} />
        <button
          type="button" className="secondary" disabled={action.busy || !reference.trim()}
          onClick={async () => {
            if (await action.run(() => resolveDuplicatePayment(row.id, { resolution: "refunded", reference: reference.trim(), note: null }), null, "Could not save")) onDone();
          }}
        >Mark refunded</button>
      </td>
    </tr>
  );
}
