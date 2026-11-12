import { Link } from "react-router-dom";
import { getSetup } from "../../api/setup";
import { useAuth } from "../../auth/AuthContext";
import { useApi } from "../../hooks/useApi";
import "./setup.css";

/** Dashboard nudge while required setup steps remain (merchant mode only). */
export default function SetupCard() {
  const { merchant, brandId } = useAuth();
  const enabled = Boolean(merchant && brandId);
  const setup = useApi(() => (enabled ? getSetup() : Promise.reject(new Error("not a brand session"))), [enabled]);
  const data = setup.data;
  if (!enabled || !data || data.required_done >= data.required_total) return null;
  const next = data.items.find((i) => i.required && !i.done);
  return (
    <section className="panel setup-card" aria-label="Finish setting up your store">
      <div>
        <strong>Finish setting up your store</strong>
        <span className="muted"> · {data.required_done} of {data.required_total} required steps done</span>
        {next && <p className="muted">Next: {next.title}</p>}
      </div>
      <Link className="btn primary" to="/setup">Open checklist</Link>
    </section>
  );
}
