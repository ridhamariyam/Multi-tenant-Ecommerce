import { listIntegrations } from "../../api/integrations";
import { useAuth } from "../../auth/AuthContext";
import { P } from "../../auth/permissions";
import DataTable from "../../components/common/DataTable";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";
import type { Integration } from "../../types/settings";
import OrderSheetPanel from "./OrderSheetPanel";
import PaymentGatewayPanel from "./PaymentGatewayPanel";
import "./integrations.css";

const SETUP_STEPS: Record<string, string> = {
  ccavenue: "Merchant credentials and payment gateway integration are required. Contact Ecommee support to complete setup.",
  shiprocket: "Connect your own Shiprocket API user in Delivery → Shiprocket account.",
  msg91_customer_otp: "OTP verification is implemented. Contact Ecommee support to configure the provider account.",
  msg91_admin_otp: "Admin OTP template and sign-in integration are required. Contact Ecommee support to complete setup.",
  email: "Email provider configuration and sending integration are required. Contact Ecommee support to complete setup.",
  google_sheets: "Add the Google service account key on the server, then connect a sheet above.",
  whatsapp: "WhatsApp provider configuration and messaging integration are required. Contact Ecommee support to complete setup.",
};
const IMPLEMENTATION_STEPS: Record<string, string> = {
  ccavenue: "Merchant credentials are present. Contact Ecommee support to complete and verify payment gateway integration.",
  shiprocket: "Connected. Set your pickup location in Delivery and book a test shipment to verify.",
  msg91_admin_otp: "Credentials are present. Contact Ecommee support to complete admin OTP sign-in integration.",
  email: "Credentials are present. Contact Ecommee support to complete email sending integration.",
  whatsapp: "Credentials are present. Contact Ecommee support to complete messaging integration.",
};

// The current API reports configuration and implementation, not live provider health.
function setupStatus(integration: Integration) {
  if (!integration.credentials_configured) return { text: "Credentials missing", tone: "warn" };
  if (!integration.integrated) return { text: "Configuration incomplete", tone: "info" };
  return { text: "Configured · not verified", tone: "info" };
}

function nextStep(integration: Integration) {
  if (integration.credentials_configured && integration.integrated) return "Provider health cannot be checked here; the sign-in flow is configured.";
  if (integration.credentials_configured) return IMPLEMENTATION_STEPS[integration.key] ?? "Contact Ecommee support to complete and verify the provider integration.";
  return SETUP_STEPS[integration.key] ?? "Contact Ecommee support to complete this integration's server setup.";
}

// Read-only: credentials live in the backend's environment, never in this app.
function IntegrationsSection() {
  const list = useApi(() => listIntegrations(), []);
  const { can, isAdmin } = useAuth();
  return (
    <div className="integrations-page">
      <PageHeader title="Integrations" subtitle="External services and their setup progress" />
      <p className="muted integrations-intro">Shared services are configured by the Ecommee platform; connect your own accounts (Razorpay, Shiprocket) from their settings screens. Status shows setup progress, not a verified live connection.</p>
      {/* Payment keys decide where shoppers' money goes: the store owner only. */}
      <PaymentGatewayPanel canEdit={isAdmin} />
      <OrderSheetPanel canEdit={can(P.settingsManage)} />
      <div className="panel integrations-table-panel">
        <DataTable
          rows={list.data}
          loading={list.loading}
          error={list.error}
          rowKey={(i) => i.key}
          columns={[
            { key: "name", header: "Service", render: (i) => <strong>{i.name}</strong> },
            { key: "purpose", header: "Used for" },
            { key: "status", header: "Status", render: (i) => {
              const status = setupStatus(i);
              return <span className={`badge badge-${status.tone}`}>{status.text}</span>;
            } },
            { key: "next", header: "Next step", render: (i) => <><span>{nextStep(i)}</span><details className="integrations-technical"><summary>Technical setup</summary><p>{i.note}</p><p>Server settings: <code>{i.required_settings.join(", ")}</code></p></details></> },
          ]}
        />
      </div>
    </div>
  );
}

export default IntegrationsSection;
