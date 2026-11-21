import { useEffect, useRef, useState } from "react";

/**
 * Tracks an element's rendered width so SVG charts can draw in real pixels
 * (labels stay at their CSS font size on phones instead of shrinking with a
 * fixed viewBox). Falls back to `fallback` before layout / without ResizeObserver.
 */
export function useElementWidth<T extends Element>(fallback: number) {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const update = (w: number) => { if (w > 0) setWidth(Math.round(w)); };
    update(el.getBoundingClientRect().width);
    const observer = new ResizeObserver((entries) => update(entries[0]?.contentRect.width ?? 0));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}
