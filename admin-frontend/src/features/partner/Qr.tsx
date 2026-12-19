import { useMemo } from "react";
import qrcode from "qrcode-generator";

/** A QR code for a link, drawn as SVG (sharp at any size, printable, downloadable). */
export function qrSvg(text: string, ink = "#001462"): string {
  const qr = qrcode(0, "M");
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  const quiet = 4;
  let path = "";
  for (let y = 0; y < n; y += 1) {
    for (let x = 0; x < n; x += 1) {
      if (qr.isDark(y, x)) path += `M${x + quiet} ${y + quiet}h1v1h-1z`;
    }
  }
  const size = n + quiet * 2;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${size} ${size}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="#fff"/><path d="${path}" fill="${ink}"/></svg>`;
}

export default function Qr({ value, label, file }: { value: string; label: string; file: string }) {
  const svg = useMemo(() => qrSvg(value), [value]);
  const href = useMemo(() => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`, [svg]);
  return (
    <figure className="pp-qr">
      <img src={href} alt={label} width={168} height={168} />
      <figcaption>
        <a href={href} download={file}>Download QR</a>
      </figcaption>
    </figure>
  );
}
