import Field from "../../components/common/Field";
import type { CheckoutPromise, CheckoutPromiseIcon, PromoMessage } from "../../types/cms";

export const MAX_PROMO = 6;
export const MAX_CHECKOUT_LINES = 4;
const LINK = /^(\/([^/\s]\S*)?|https:\/\/\S+)$/;

const ICONS: { value: CheckoutPromiseIcon; label: string }[] = [
  { value: "truck", label: "Delivery van" },
  { value: "shield", label: "Shield (payment)" },
  { value: "return", label: "Return arrow" },
  { value: "support", label: "Chat (help)" },
];

/** The first problem in the promo messages, or null. */
export function promoProblem(messages: PromoMessage[]): string | null {
  for (const [i, m] of messages.entries()) {
    if (!m.text.trim()) return `Promo message ${i + 1}: write the message, or remove it.`;
    if (m.link && m.link.trim() && !LINK.test(m.link.trim())) return `Promo message ${i + 1}: the link must start with / (a page of your store) or https://.`;
  }
  return null;
}

/** The first problem in the checkout lines, or null. */
export function checkoutProblem(lines: CheckoutPromise[]): string | null {
  for (const [i, l] of lines.entries()) {
    if (!l.title.trim()) return `Checkout line ${i + 1}: write the heading, or remove the line.`;
  }
  return null;
}

/** What to save: trimmed, blank links as none. An empty list saves as `empty` (none, or "show nothing"). */
export const promoToSave = (messages: PromoMessage[], empty: [] | null) =>
  messages.length ? messages.map((m) => ({ text: m.text.trim(), link: m.link?.trim() || null })) : empty;
export const checkoutToSave = (lines: CheckoutPromise[], empty: [] | null) =>
  lines.length ? lines.map((l) => ({ icon: l.icon, title: l.title.trim(), text: l.text.trim() })) : empty;

function move<T>(list: T[], from: number, to: number): T[] {
  if (to < 0 || to >= list.length) return list;
  const next = [...list];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

function RowButtons({ index, count, onMove, onRemove, what }: { index: number; count: number; onMove: (to: number) => void; onRemove: () => void; what: string }) {
  return (
    <div className="row-actions" style={{ display: "flex", gap: 6, alignItems: "flex-end" }}>
      <button type="button" onClick={() => onMove(index - 1)} disabled={index === 0} aria-label={`Move ${what} ${index + 1} up`}>↑</button>
      <button type="button" onClick={() => onMove(index + 1)} disabled={index === count - 1} aria-label={`Move ${what} ${index + 1} down`}>↓</button>
      <button type="button" className="danger" onClick={onRemove} aria-label={`Remove ${what} ${index + 1}`}>Remove</button>
    </div>
  );
}

/** The thin bar above the header: one or more short messages, shown in turn, each optionally a link. */
export function PromoPanel({ value, onChange }: { value: PromoMessage[]; onChange: (next: PromoMessage[]) => void }) {
  const set = (i: number, patch: Partial<PromoMessage>) => onChange(value.map((m, j) => (j === i ? { ...m, ...patch } : m)));
  return (
    <div className="panel">
      <h3>Promo bar</h3>
      <p className="muted">Short messages in the bar above your header, shown one after another. Each can open a page when tapped. Remove them all to hide the bar.</p>
      {value.map((m, i) => (
        <div className="form-grid" key={i} style={{ alignItems: "end" }}>
          <Field label={`Message ${i + 1}`}>
            <input value={m.text} onChange={(e) => set(i, { text: e.target.value })} maxLength={80} placeholder="Delivery across Kerala: ₹100" />
          </Field>
          <Field label="Opens (optional)" hint="/about, /products or an https:// link">
            <input value={m.link ?? ""} onChange={(e) => set(i, { link: e.target.value || null })} maxLength={500} placeholder="/products" />
          </Field>
          <RowButtons index={i} count={value.length} what="message" onMove={(to) => onChange(move(value, i, to))} onRemove={() => onChange(value.filter((_, j) => j !== i))} />
        </div>
      ))}
      {value.length < MAX_PROMO && (
        <div><button type="button" onClick={() => onChange([...value, { text: "", link: null }])}>Add a message</button></div>
      )}
    </div>
  );
}

/** The box beside the order summary at checkout: what the shop promises (delivery, payment, returns, help). */
export function CheckoutBoxPanel({ value, onChange, emptyHint }: { value: CheckoutPromise[]; onChange: (next: CheckoutPromise[]) => void; emptyHint: string }) {
  const set = (i: number, patch: Partial<CheckoutPromise>) => onChange(value.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  return (
    <div className="panel">
      <h3>Checkout box</h3>
      <p className="muted">The lines beside the order summary at checkout, e.g. delivery time, how to pay, returns and where to get help. Keep them true for your shop. {value.length === 0 && emptyHint}</p>
      {value.map((l, i) => (
        <div className="form-grid" key={i} style={{ alignItems: "end" }}>
          <Field label="Icon">
            <select value={l.icon} onChange={(e) => set(i, { icon: e.target.value as CheckoutPromiseIcon })}>
              {ICONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </Field>
          <Field label={`Line ${i + 1} heading`}>
            <input value={l.title} onChange={(e) => set(i, { title: e.target.value })} maxLength={40} placeholder="Delivery across Kerala" />
          </Field>
          <Field label="Detail (optional)">
            <input value={l.text} onChange={(e) => set(i, { text: e.target.value })} maxLength={80} placeholder="₹100 by India Post, about 5 days" />
          </Field>
          <RowButtons index={i} count={value.length} what="line" onMove={(to) => onChange(move(value, i, to))} onRemove={() => onChange(value.filter((_, j) => j !== i))} />
        </div>
      ))}
      {value.length < MAX_CHECKOUT_LINES && (
        <div><button type="button" onClick={() => onChange([...value, { icon: "truck", title: "", text: "" }])}>Add a line</button></div>
      )}
    </div>
  );
}
