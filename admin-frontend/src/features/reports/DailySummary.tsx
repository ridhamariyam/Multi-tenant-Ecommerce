import { getWhatsApp, saveWhatsApp } from "../../api/whatsapp";
import { useOptionalAuth } from "../../auth/AuthContext";
import StatusMessage from "../../components/common/StatusMessage";
import { useFlags } from "../../flags/FlagsContext";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

/** Pro: today's orders, sales and low stock, sent to the owner each evening. */
export default function DailySummary() {
  const flags = useFlags();
  const auth = useOptionalAuth();
  return flags.daily_summary && auth?.isAdmin && auth.brandId ? <Choice /> : null;
}

function Choice() {
  const { data, reload } = useApi(getWhatsApp, []);
  const action = useAction();
  if (!data?.daily_summary_available) return null;
  return (
    <section className="panel">
      <label className="checkbox">
        <input type="checkbox" checked={data.settings.daily_summary} disabled={action.busy} onChange={async (e) => {
          const r = await action.run(() => saveWhatsApp({ daily_summary: e.target.checked }), "Saved", "Could not save");
          if (r) reload();
        }} />{" "}
        Send me a summary every evening: orders, sales and low stock
      </label>
      <StatusMessage status={action.status} />
    </section>
  );
}
