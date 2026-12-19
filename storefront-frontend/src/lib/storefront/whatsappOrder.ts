/**
 * "Order on WhatsApp": the message a shopper sends the store, with everything the store needs to take
 * the order by hand (what, which size, how many, the price, and who and where when the shopper gave it).
 */

export interface WhatsAppOrderLine {
  name: string;
  /** The chosen size or other option ("M", "Size: M / Colour: Navy"); empty when there is none. */
  option?: string | null;
  quantity: number;
  /** Price of one, already formatted ("₹999.00"). */
  price?: string | null;
  /** A link back to the product. */
  url?: string | null;
}

export interface WhatsAppOrderContact {
  name?: string;
  phone?: string;
  email?: string;
  address?: string;
}

/** The store's number as wa.me wants it (digits with the country code; India when none is given); null if unusable. */
export function whatsappDigits(number: string | null | undefined): string | null {
  let digits = (number ?? '').replace(/\D/g, '');
  if (digits.length === 10) digits = `91${digits}`;
  return digits.length >= 11 && digits.length <= 15 ? digits : null;
}

export function whatsappOrderText({
  lines,
  total,
  contact,
}: {
  lines: WhatsAppOrderLine[];
  /** Order total so far, formatted; left out when unknown. */
  total?: string | null;
  contact?: WhatsAppOrderContact;
}): string {
  const out: string[] = [lines.length > 1 ? "Hi, I'd like to order these:" : "Hi, I'd like to order this:", ''];
  lines.forEach((line, i) => {
    const head = lines.length > 1 ? `${i + 1}. ${line.name}` : `• ${line.name}`;
    out.push(head);
    if (line.option) out.push(line.option.includes(':') ? `   ${line.option}` : `   Size: ${line.option}`);
    out.push(`   Quantity: ${line.quantity}`);
    if (line.price) out.push(`   Price: ${line.price}${line.quantity > 1 ? ' each' : ''}`);
    if (line.url) out.push(`   ${line.url}`);
  });
  if (total) out.push('', `Total (before delivery): ${total}`);
  const who = contact ?? {};
  const details = [
    who.name && `Name: ${who.name}`,
    who.phone && `Phone: ${who.phone}`,
    who.email && `Email: ${who.email}`,
    who.address && `Address: ${who.address}`,
  ].filter(Boolean) as string[];
  if (details.length) out.push('', ...details);
  return out.join('\n');
}

export function whatsappOrderHref(number: string, text: string): string | null {
  const digits = whatsappDigits(number);
  return digits ? `https://wa.me/${digits}?text=${encodeURIComponent(text)}` : null;
}
