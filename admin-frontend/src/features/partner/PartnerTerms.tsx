import { Link } from "react-router-dom";
import "./partner.css";

/**
 * DRAFT partner terms. Not legal advice and not final: the programme stays off
 * (FEATURE_PARTNERS) until a lawyer has reviewed the compensation model and
 * this text. Keep the figures in step with the commission rules (Super admin > Partners > Rules).
 */
export default function PartnerTerms() {
  return (
    <div className="pp-terms">
      <p className="notice"><strong>Draft for legal review.</strong> These terms are not in force yet.</p>
      <h1>Ecommee Referral Partner Terms</h1>
      <p className="muted">Draft of 19 December 2026</p>

      <h2>1. What the programme is</h2>
      <p>Partners introduce businesses to Ecommee. Ecommee pays partners a commission from the subscription payments those businesses make. Joining is free; there is no fee, purchase, stock or target.</p>

      <h2>2. No guaranteed income</h2>
      <p>What you earn depends only on the businesses you introduce and the payments they make. Ecommee does not promise or guarantee any income. You must not tell anyone that they will earn money by joining.</p>

      <h2>3. Becoming a partner</h2>
      <p>You may join with or without an invitation. Ecommee checks each new partner and may refuse or end a partnership. A partner may invite at most three partners directly. Inviting partners earns nothing by itself.</p>

      <h2>4. Linking a business to you</h2>
      <p>A business is linked to you when it signs up with your link or code and its first payment is verified by Ecommee. A business is linked once and is not moved to another partner. You may not refer yourself, your own businesses, or businesses using false details.</p>

      <h2>5. What you earn (Basic plan)</h2>
      <ul>
        <li>₹150 for each monthly payment the business makes, for at most 12 paid months. Months it does not pay earn nothing, and the 12 months do not restart.</li>
        <li>If a partner you invited links a business, ₹100 once, when that business first pays.</li>
        <li>If a partner invited by your invitee links a business, ₹50 once, when that business first pays.</li>
        <li>Nothing is earned beyond those two levels.</li>
      </ul>
      <p>Amounts for the Pro and Custom plans, yearly payments, and businesses that pause, return, upgrade or downgrade are not set yet; until they are, those payments earn nothing. A change to these amounts applies only to businesses linked after the change.</p>

      <h2>6. When earnings can be paid</h2>
      <p>Each earning waits at least 7 days, and until the business's store is live. Ecommee then approves it and makes it available. If a payment is refunded or charged back, the earnings it created are cancelled; if they were already paid, the amount is taken from your next payouts.</p>

      <h2>7. Payouts</h2>
      <p>You may ask for the amount available to you. Ecommee pays it by hand to a UPI ID or bank account in your name, after checking those details. Ecommee may deduct tax at source where the law requires it, and you are responsible for your own taxes.</p>

      <h2>8. Conduct</h2>
      <p>Describe Ecommee accurately, using the Marketing Kit. Do not spam, impersonate Ecommee, make promises on its behalf, or collect payments for it. Ecommee may withhold earnings linked to fraud or breach of these terms, and may suspend or end a partnership.</p>

      <h2>9. Privacy</h2>
      <p>You will see the names and plan status of the businesses you introduced, never their contact details or sales. Ecommee keeps your payout details encrypted.</p>

      <h2>10. Changes and ending</h2>
      <p>Ecommee may change or end the programme with notice. Earnings already approved before the end will still be paid.</p>

      <p><Link to="/partner">Back to the partner portal</Link></p>
    </div>
  );
}
