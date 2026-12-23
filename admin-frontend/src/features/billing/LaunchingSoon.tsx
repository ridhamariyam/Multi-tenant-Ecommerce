import { Navigate } from "react-router-dom";
import PageHeader from "../../components/common/PageHeader";
import { useFlags } from "../../flags/FlagsContext";
import type { PlatformFlag } from "../../api/flags";
import { isBasic } from "./basic";
import { usePlanState } from "./PlanGate";
import "./billing.css";

export const SOON_LINE = "Included in Pro at no extra cost when it launches.";
const SOON: { flag: PlatformFlag; label: PlatformFlag; name: string; text: string }[] = [
  { flag: "whatsapp_api", label: "whatsapp_api_soon", name: "WhatsApp messages", text: "Order updates, cash on delivery confirmation, cart reminders and offers, sent to your shoppers for you." },
  { flag: "assistant", label: "assistant_soon", name: "Quick answers", text: "Ask about your sales, orders and stock in plain words." },
];

/** What Pro gets soon, wherever Pro is described. Shows nothing once a feature is on or its label is switched off. */
export default function LaunchingSoon({ heading = "h3" }: { heading?: "h2" | "h3" | "h4" }) {
  const flags = useFlags();
  const items = SOON.filter((x) => flags[x.label]);
  const Heading = heading;
  if (!items.length) return null;
  return (
    <section className="launching-soon" aria-label="Launching soon">
      <Heading>Launching soon</Heading>
      <ul>{items.map((x) => <li key={x.label}><strong>{x.name}</strong><span className="muted">{x.text}</span></li>)}</ul>
      <p className="muted">{SOON_LINE}</p>
    </section>
  );
}

/** The feature's own page: the real screen once it is on; until then only the notice, and only on Pro. */
export function SoonPage({ flag, children }: { flag: PlatformFlag; children: React.ReactElement }) {
  const flags = useFlags();
  const { billing, ready } = usePlanState();
  if (flags[flag]) return children;
  const item = SOON.find((x) => x.flag === flag);
  if (!ready) return <div className="state">Loading…</div>;
  if (!item || !flags[item.label] || isBasic(billing)) return <Navigate to="/" replace />;
  return (
    <div>
      <PageHeader title={item.name} subtitle="Launching soon" />
      <section className="panel"><p>{item.text}</p><p className="muted">{SOON_LINE} There is nothing to set up or pay now.</p></section>
    </div>
  );
}
