import { useAuth } from "../../auth/AuthContext";
import PageHeader from "../../components/common/PageHeader";
import PaymentGatewayPanel from "./PaymentGatewayPanel";
import "./integrations.css";

/** Just the store's own Razorpay account: how shoppers pay online. */
export default function OnlinePayments() {
  const { isAdmin } = useAuth();
  return (
    <div className="integrations-page">
      <PageHeader title="Online payments" subtitle="UPI, cards and net banking, paid straight to your bank through your Razorpay account" />
      {/* Payment keys decide where shoppers' money goes: the store owner only. */}
      <PaymentGatewayPanel canEdit={isAdmin} />
    </div>
  );
}
