const SAID: Record<string, [text: string, tone: string]> = {
  WAITING: ["Waiting for the shopper", "badge-warn"],
  CONFIRMED: ["Shopper confirmed", "badge-ok"],
  NOT_CONFIRMED: ["Not confirmed", "badge-bad"],
};

/** Whether the shopper confirmed a cash order on WhatsApp. For the owner to decide: the order itself never changes by it. */
export default function CodConfirmation({ value }: { value?: string | null }) {
  const said = value ? SAID[value] : undefined;
  return said ? <span className={`badge ${said[1]}`}>{said[0]}</span> : null;
}
