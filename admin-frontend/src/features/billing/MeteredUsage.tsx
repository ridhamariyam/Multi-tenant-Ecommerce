import type { Billing, LimitUsage, Pack } from "../../api/billing";

const KIND_OF: Record<string, Pack["kind"]> = { messages: "message", ai_images: "ai_image" };
const TITLES: Record<string, string> = { messages: "WhatsApp/SMS messages", ai_images: "AI try-on images" };

/** This month's messages and AI images against the allowance, with packs and warnings at 80% and 100%. */
export default function MeteredUsage({
  data,
  busy,
  onBuy,
}: {
  data: Billing;
  busy: boolean;
  onBuy: (pack: Pack) => void;
}) {
  const metered = data.limits.filter((l) => l.key === "messages" || l.key === "ai_images");
  if (metered.length === 0) return null;
  const trialing = data.subscription?.status === "TRIALING";
  return (
    <section className="panel billing-metered" aria-labelledby="billing-metered-title">
      <h3 id="billing-metered-title">This month's usage</h3>
      {trialing && (
        <p className="muted">
          {data.in_setup ? "Messages and AI images start once your first month is paid." : "Messages and AI images start with a paid plan."}
        </p>
      )}
      {metered.map((l) => (
        <UsageBar key={l.key} usage={l} packCredits={data.pack_credits?.[KIND_OF[l.key]] ?? 0}
          pack={data.packs?.find((p) => p.kind === KIND_OF[l.key])} canBuy={!trialing && !busy} onBuy={onBuy} />
      ))}
    </section>
  );
}

function UsageBar({ usage, packCredits, pack, canBuy, onBuy }: {
  usage: LimitUsage; packCredits: number; pack?: Pack; canBuy: boolean; onBuy: (pack: Pack) => void;
}) {
  const allowance = usage.limit;
  const percent = allowance ? Math.min(100, Math.round((usage.used / allowance) * 100)) : allowance === 0 ? 100 : 0;
  const level = allowance === null ? "ok" : usage.used >= (allowance ?? 0) && packCredits === 0 ? "full" : percent >= 80 ? "warn" : "ok";
  const title = TITLES[usage.key];
  return (
    <div className={`billing-meter billing-meter-${level}`} data-testid={`meter-${usage.key}`}>
      <div className="billing-meter-head">
        <strong>{title}</strong>
        <span>
          {usage.used.toLocaleString("en-IN")} / {allowance === null ? "unlimited" : allowance.toLocaleString("en-IN")} this month
          {packCredits > 0 && <> · {packCredits.toLocaleString("en-IN")} pack credits left</>}
        </span>
      </div>
      {allowance !== null && (
        <div className="billing-meter-track" role="progressbar" aria-label={`${title} used`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
          <span style={{ width: `${percent}%` }} />
        </div>
      )}
      {level === "full" && allowance !== 0 && (
        <p className="billing-meter-note" role="alert">You've used all of this month's {title.toLowerCase()}. Buy a pack or upgrade to keep going.</p>
      )}
      {level === "warn" && (
        <p className="billing-meter-note" role="status">You've used {percent}% of this month's {title.toLowerCase()}.</p>
      )}
      {pack && (
        <button type="button" className="btn" disabled={!canBuy} onClick={() => onBuy(pack)}>
          Buy pack: {pack.label} for ₹{(pack.price / 100).toLocaleString("en-IN")}
        </button>
      )}
    </div>
  );
}
