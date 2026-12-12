import { useAuth } from "../../auth/AuthContext";
import { P } from "../../auth/permissions";
import PageHeader from "../../components/common/PageHeader";
import PaymentGatewayPanel from "./PaymentGatewayPanel";
import "./integrations.css";

/** Just the store's own Razorpay account: how shoppers pay online. */
export default function OnlinePayments() {
  const { can } = useAuth();
  return (
    <div className="integrations-page">
      <PageHeader title="Online payments" subtitle="UPI, cards and net banking, paid straight to your bank through your Razorpay account" />
      <PaymentGatewayPanel canEdit={can(P.settingsManage)} />
    </div>
  );
}
