import type { Timeline } from "../../api/lifecycle";

const short = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

/** The build, day by day, and when the store should be live. The same for the client and the team. */
export default function BuildDays({ plan }: { plan: Timeline }) {
  return (
    <div className="build-days">
      <p>Expected live date: <strong>{short(plan.expected_live)}</strong></p>
      {plan.late_days > 0 && <p className="muted">Moved by {plan.late_days} {plan.late_days === 1 ? "day" : "days"} while waiting for an answer to the preview.</p>}
      <ol>
        {plan.steps.map((s) => (
          <li key={s.label} data-state={s.state} aria-current={s.state === "now" ? "step" : undefined}>
            <span>{s.label}</span><span>{s.from === s.to ? short(s.to) : `${short(s.from)} to ${short(s.to)}`}{s.state === "done" ? " · done" : ""}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
