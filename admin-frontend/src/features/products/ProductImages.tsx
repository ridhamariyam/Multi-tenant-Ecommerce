import { useState } from "react";
import { addImageUrl, deleteImage, listImages, makePrimary, reorderImages, uploadImage } from "../../api/images";
import ConfirmButton from "../../components/common/ConfirmButton";
import ImageUploadPicker from "../../components/common/ImageUploadPicker";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { emptyToNull } from "../../utils/formatters";
import ProductImage from "./ProductImage";
import { IMAGE_TYPES, checkNewImages } from "./newImages";

function ProductImages({ productId, canManage }: { productId: string; canManage: boolean }) {
  const images = useApi(() => listImages(productId), [productId]);
  const action = useAction();
  const [url, setUrl] = useState("");
  const [alt, setAlt] = useState("");
  const list = images.data ?? [];

  const move = (index: number, delta: number) => {
    const next = [...list];
    const [item] = next.splice(index, 1);
    next.splice(index + delta, 0, item);
    action.run(async () => { await reorderImages(productId, next.map((img, i) => ({ id: img.id, sort_order: i }))); images.reload(); }, null, "Could not reorder");
  };

  // Chosen photos are saved straight away, one after the other.
  const upload = (chosen: File[]) => {
    const problem = checkNewImages(chosen);
    if (problem) return action.setStatus({ type: "error", text: problem });
    action.run(async () => {
      try {
        for (const file of chosen) await uploadImage(productId, file, emptyToNull(alt));
        setAlt("");
      } finally {
        images.reload();
      }
    }, chosen.length > 1 ? "Photos added" : "Photo added", "Could not add the photo");
  };

  return (
    <div className="panel product-photos">
      <h3>Photos</h3>
      <StatusMessage status={action.status} />
      {images.error && <div className="status status-error">{images.error}</div>}
      <div className="image-grid">
        {list.map((img, i) => (
          <div className="image-card" key={img.id}>
            <ProductImage url={img.url} alt={img.alt_text ?? ""} />
            {img.is_primary ? <strong>Main photo</strong> : canManage && <button className="link" onClick={() => action.run(async () => { await makePrimary(img.id); images.reload(); }, "Main image set", "Could not set main image")}>Make main</button>}
            {canManage && (
              <div className="toolbar">
                <button disabled={i === 0 || action.busy} onClick={() => move(i, -1)} aria-label="Move left">←</button>
                <button disabled={i === list.length - 1 || action.busy} onClick={() => move(i, 1)} aria-label="Move right">→</button>
                <ConfirmButton message="Delete this image?" onConfirm={() => action.run(async () => { await deleteImage(img.id); images.reload(); }, "Image deleted", "Could not delete image")}>✕</ConfirmButton>
              </div>
            )}
          </div>
        ))}
        {list.length === 0 && !images.loading && <p className="muted">No photos yet.</p>}
      </div>
      {canManage && (
        <>
          <div className="product-photo-add">
            <ImageUploadPicker inputLabel="Choose product photos" buttonLabel={action.busy ? "Adding…" : "Add photos"} accept={IMAGE_TYPES.join(",")} multiple onFiles={upload} disabled={action.busy} />
            <small className="muted">JPEG, PNG or WebP, up to 5 MB each. Photos are saved straight away.</small>
          </div>
          <details className="product-photo-more">
            <summary>More photo options</summary>
            <div className="form">
              <input aria-label="Photo description" placeholder="Describe the next photo (optional)" value={alt} onChange={(e) => setAlt(e.target.value)} />
            </div>
          <form className="form" onSubmit={(e) => { e.preventDefault(); if (!/^(https?:\/\/|\/)/.test(url.trim())) return action.setStatus({ type: "error", text: "Enter an https:// or /media/ URL." }); action.run(async () => { await addImageUrl(productId, url.trim(), emptyToNull(alt)); setUrl(""); images.reload(); }, "Image added", "Could not add image"); }}>
            <input aria-label="Photo link" placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} />
            <button disabled={!url.trim() || action.busy}>Add image</button>
          </form>
          </details>
        </>
      )}
    </div>
  );
}

export default ProductImages;
