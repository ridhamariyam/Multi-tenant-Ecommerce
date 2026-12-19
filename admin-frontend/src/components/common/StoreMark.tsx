import { mediaUrl } from "../../api/client";

/**
 * A store's own square mark: its icon (favicon), else its logo, fitted in a white tile;
 * the first letter of its name on its colour when it has neither.
 */
export default function StoreMark({ name, iconUrl, logoUrl, color, size = 48, className }: {
  name?: string | null;
  iconUrl?: string | null;
  logoUrl?: string | null;
  color?: string | null;
  size?: number;
  className?: string;
}) {
  const src = iconUrl || logoUrl;
  const box = { width: size, height: size, flex: "none" as const, borderRadius: Math.round(size * 0.28) };
  if (src) {
    return (
      <span className={className} aria-hidden="true" style={{ ...box, display: "grid", placeItems: "center", background: "#fff", overflow: "hidden" }}>
        <img src={mediaUrl(src)} alt="" style={{ width: "86%", height: "86%", objectFit: "contain" }} />
      </span>
    );
  }
  return (
    <span className={className} aria-hidden="true" style={{ ...box, display: "grid", placeItems: "center", color: "#fff", fontWeight: 700, fontSize: Math.round(size * 0.42), ...(color ? { background: color } : {}) }}>
      {(name ?? "").trim().charAt(0).toUpperCase()}
    </span>
  );
}
