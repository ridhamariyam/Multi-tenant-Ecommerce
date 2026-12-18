import { useState } from "react";
import { getReferrals } from "../../api/billing";
import { useFlag } from "../../flags/FlagsContext";
import { useApi } from "../../hooks/useApi";

const STATUS: Record<string, string> = {
  signed_up: "Signed up, not paid yet",
  earned: "Paid: your free month is on its way",
  given: "Free month given",
};

const date = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

/** Hidden (and never loaded) while the platform's referral switch is off. */
export default function ReferralCard() {
  return useFlag("referrals") ? <ReferralCardBody /> : null;
}

/** "Refer a brand": the brand's link and what each referral has earned. */
function ReferralCardBody() {
  const referrals = useApi(getReferrals, []);
  const [copied, setCopied] = useState(false);
  const data = referrals.data;
  if (!data?.link) return null;

  async function copy() {
    try {
      await navigator.clipboard.writeText(data!.link);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="panel billing-referral" aria-labelledby="billing-referral">
      <h3 id="billing-referral">Refer a brand, get a month free</h3>
      <p className="muted">
        Share your link. When a brand signs up with it and pays for a plan (and keeps it past the 7-day refund window),
        you get one month of your plan free. There is no limit.
      </p>
      <div className="billing-referral-link">
        <input readOnly value={data.link} aria-label="Your referral link" onFocus={(e) => e.currentTarget.select()} />
        <button type="button" className="btn" onClick={copy}>
          {copied ? "Copied" : "Copy link"}
        </button>
      </div>
      {data.referrals.length > 0 && (
        <>
          <p className="muted">
            {data.free_months} free {data.free_months === 1 ? "month" : "months"} so far.
          </p>
          <ul className="billing-referral-list">
            {data.referrals.map((r) => (
              <li key={`${r.brand_name}-${r.signed_up_at}`}>
                <strong>{r.brand_name}</strong>
                <span className="muted">
                  {" "}
                  signed up {date(r.signed_up_at)} · {STATUS[r.status] ?? r.status}
                  {r.given_at && ` on ${date(r.given_at)}`}
                  {r.given_how === "refunded" && " (refunded to your card)"}
                  {r.given_how === "extended" && " (added to your plan)"}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
