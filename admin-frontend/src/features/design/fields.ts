import type { DesignContent } from "../../api/design";

export type Path = (string | number)[];
export type FieldKind = "text" | "longtext" | "link" | "picture";
export interface DesignField { path: Path; kind: FieldKind; label: string }
export interface DesignGroup { id: string; title: string; fields: DesignField[]; hidePath?: Path; hidden?: boolean }

const PICTURE_KEYS = new Set(["src", "image", "mobile", "logo", "poster", "hover"]);
const LINK_KEYS = new Set(["href", "link"]);
/** Structure and look, not words, pictures or links: never offered for editing. */
const FIXED_KEYS = new Set([
  "kind", "id", "fromStore", "maxWidth", "ctaOver", "tone", "width", "height", "columns", "hidden", "swatches",
  "badge", "network", "products", "payments", "rating", "background", "band", "video", "region",
]);
const LONG_KEYS = new Set(["text", "pitchLead", "pitchStrong", "copy"]);

const BLOCK_NAMES: Record<string, string> = {
  hero_image: "Hero banner", hero_video: "Hero video", cards: "Picture tiles", image_banner: "Picture banner",
  text_banner: "Text banner", brands: "Brands", grain_banner: "Campaign banner", info_strip: "Info strip",
  products: "Product row", banner_grid: "Banner grid", app_band: "App band",
};
const WORDS: Record<string, string> = {
  src: "Picture", mobile: "Phone picture", image: "Picture", logo: "Logo", poster: "Poster", hover: "Hover picture",
  href: "Link", link: "Link", cta: "Button text", alt: "Picture description", text: "Text", title: "Title",
  eyebrow: "Small heading", heading: "Heading", label: "Label", name: "Name", lines: "Line",
  pitchLead: "Footer pitch", pitchStrong: "Footer pitch (bold)", copy: "Footer text", copyright: "Copyright",
  privacyLabel: "Privacy link text", emailPlaceholder: "Email box text", searchPlaceholder: "Search box text", logoAlt: "Logo description",
};

function labelFor(path: Path): string {
  const parts: string[] = [];
  for (let i = 0; i < path.length; i += 1) {
    const p = path[i];
    if (typeof p === "number") {
      if (parts.length) parts[parts.length - 1] += ` ${p + 1}`;
      continue;
    }
    if (p === "picture" || p === "items" || p === "cards" || p === "brands" || p === "columns" || p === "links" || p === "promo" || p === "nav" || p === "socials" || p === "foot") {
      parts.push({ picture: "Picture", items: "Item", cards: "Tile", brands: "Brand", columns: "Column", links: "Link", promo: "Message", nav: "Menu item", socials: "Social", foot: "Below" }[p]);
      continue;
    }
    parts.push(WORDS[p] ?? p);
  }
  return parts.join(" · ");
}

function collect(value: unknown, path: Path, out: DesignField[]): void {
  const key = [...path].reverse().find((p) => typeof p === "string") as string | undefined;
  if (typeof value === "string") {
    if (key && FIXED_KEYS.has(key)) return;
    const kind: FieldKind = key && PICTURE_KEYS.has(key) ? "picture" : key && LINK_KEYS.has(key) ? "link" : key && LONG_KEYS.has(key) ? "longtext" : "text";
    out.push({ path, kind, label: labelFor(path) });
  } else if (Array.isArray(value)) {
    value.forEach((v, i) => collect(v, [...path, i], out));
  } else if (value && typeof value === "object") {
    for (const [k, v] of Object.entries(value)) {
      if (FIXED_KEYS.has(k)) continue;
      collect(v, [...path, k], out);
    }
  }
}

/** `labelFrom`: where labels start (a list's own name, e.g. "Message 1", is kept when it starts there). */
function fieldsOf(value: unknown, base: Path, labelFrom = base.length): DesignField[] {
  const out: DesignField[] = [];
  collect(value, base, out);
  return out.map((f) => ({ ...f, label: labelFor(f.path.slice(labelFrom)) || "Text" }));
}

/** The editable words, pictures and links of a design, grouped as the store shows them. */
export function designGroups(content: DesignContent): DesignGroup[] {
  const header = content.header ?? {};
  const groups: DesignGroup[] = [];
  const promo = fieldsOf(header.promo, ["header", "promo"], 1);
  if (promo.length) groups.push({ id: "promo", title: "Top bar messages", fields: promo });
  const nav = fieldsOf(header.nav, ["header", "nav"], 1);
  if (nav.length) groups.push({ id: "menu", title: "Menu", fields: nav });
  const rest = fieldsOf(Object.fromEntries(Object.entries(header).filter(([k]) => k !== "promo" && k !== "nav")), ["header"]);
  if (rest.length) groups.push({ id: "header", title: "Header", fields: rest });
  content.home.forEach((block, i) => {
    const kind = String(block.kind ?? "block");
    const title = typeof block.title === "string" && block.title ? `: ${block.title}` : "";
    groups.push({
      id: `home-${i}`, title: `${i + 1}. ${BLOCK_NAMES[kind] ?? kind}${title}`, fields: fieldsOf(block, ["home", i]),
      hidePath: ["home", i, "hidden"], hidden: block.hidden === true,
    });
  });
  if (content.footer) {
    const footer = fieldsOf(content.footer, ["footer"]);
    if (footer.length) groups.push({ id: "footer", title: "Footer", fields: footer });
  }
  return groups;
}

export function getAt(content: unknown, path: Path): unknown {
  return path.reduce<unknown>((v, p) => (v == null ? undefined : (v as Record<string | number, unknown>)[p]), content);
}

/** A copy of the design with one value changed. */
export function setAt<T>(content: T, path: Path, value: unknown): T {
  const copy = structuredClone(content) as Record<string | number, unknown>;
  let node = copy;
  for (const p of path.slice(0, -1)) node = node[p] as Record<string | number, unknown>;
  node[path[path.length - 1]] = value;
  return copy as T;
}

/** Same rule as the server: a link or picture is a /path, https://, mailto: or tel:. */
export function safeAddress(value: string): boolean {
  const v = value.trim();
  return v === "" || (v.startsWith("/") && !v.startsWith("//")) || /^(https:\/\/|mailto:|tel:)/i.test(v);
}
