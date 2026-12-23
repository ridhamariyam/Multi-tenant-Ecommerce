import type { Quote } from "../../api/clientLinks";

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN")}`;

/** What is paid today, line by line, and what comes after. Every figure is the server's. */
export default function Total({ quote }: { quote: Quote }) {
  return (
    <div className="cl-total">
      <ul>
        {quote.lines.map((l) => <li key={l.label}><span>{l.label}</span><span>{l.amount ? rupees(l.amount) : "Free"}</span></li>)}
        {quote.tax > 0 && <li><span>Tax</span><span>{rupees(quote.tax)}</span></li>}
        <li className="cl-total-sum"><strong>Total to pay today</strong><strong>{rupees(quote.total)}</strong></li>
      </ul>
      {quote.due_before_live > 0 && <p><strong>{rupees(quote.due_before_live)}</strong> more, the rest of the build price, is due before the store goes live.</p>}
      <p className="muted">After that, {rupees(quote.then)} a {quote.billing_period === "yearly" ? "year" : "month"}. The paid {quote.billing_period === "yearly" ? "year" : "month"} starts on the day the store goes live.</p>
      {quote.own_domain && <p className="muted">The domain itself is bought in the shop owner's name and paid to the domain company, including renewals.</p>}
    </div>
  );
}
