import type { LinkOptions } from "../../api/clientLinks";
import { rupees } from "./Total";

const List = ({ title, lines }: { title: string; lines: string[] }) => lines.length === 0 ? null : (
  <div>
    <h3>{title}</h3>
    <ul aria-label={title}>{lines.map((line) => <li key={line}>{line}</li>)}</ul>
  </div>
);

/** What the chosen plan includes, from the server: the same list the client reads on their link. Pro shows what is different first. */
export default function PlanIncludes({ plan, options }: { plan: "BASIC" | "PRO" | "CUSTOM"; options: LinkOptions | null }) {
  const lines = options?.included?.[plan] ?? [];
  if (lines.length === 0) return null;
  if (plan === "PRO") {
    const basic = new Set(options?.included?.BASIC);
    return (
      <div className="cl-includes">
        <List title="Only in Pro" lines={lines.filter((x) => !basic.has(x))} />
        <List title="Same as Basic" lines={lines.filter((x) => basic.has(x))} />
      </div>
    );
  }
  const sizes = plan === "CUSTOM" ? options?.custom_sizes ?? [] : [];
  return (
    <div className="cl-includes">
      <List title={plan === "CUSTOM" ? "Included in Custom" : "Included in Basic"} lines={lines} />
      {sizes.length > 0 && (
        <div>
          <h3>Custom prices</h3>
          <ul aria-label="Custom prices">
            {sizes.map((s) => (
              <li key={s.key}>
                <strong>{s.name}:</strong> {s.starts_from && "from "}{rupees(s.build)} once, then {rupees(s.plan_monthly)} a month on top of Basic or Pro,
                or {rupees(s.software_monthly)} a month on its own
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
