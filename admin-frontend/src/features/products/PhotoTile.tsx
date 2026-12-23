import type { ReactNode } from "react";
import ProductImage from "./ProductImage";

// One photo in the product form: remove on the picture, order and "main" under it.
function PhotoTile({ url, alt, name, first, last, main, disabled, onMove, remove, makeMain }: {
  url: string;
  alt: string;
  /** Said by screen readers on the arrows, e.g. "Move shirt.jpg left". */
  name: string;
  first: boolean;
  last: boolean;
  main: boolean;
  disabled?: boolean;
  onMove: (delta: number) => void;
  remove: ReactNode;
  makeMain?: () => void;
}) {
  return (
    <div className="photo-tile">
      <div className="photo-tile-picture">
        <ProductImage url={url} alt={alt} />
        {main && <span className="photo-tile-main">Main photo</span>}
        <div className="photo-tile-remove">{remove}</div>
      </div>
      {!(first && last) && (
        <div className="photo-tile-actions">
          <button type="button" disabled={first || disabled} onClick={() => onMove(-1)} aria-label={`Move ${name} left`}>←</button>
          {!main && makeMain && <button type="button" className="link" disabled={disabled} onClick={makeMain}>Make main</button>}
          <button type="button" disabled={last || disabled} onClick={() => onMove(1)} aria-label={`Move ${name} right`}>→</button>
        </div>
      )}
    </div>
  );
}

export default PhotoTile;
