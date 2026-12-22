import { useState } from "react";
import type { FormEvent } from "react";
import Field from "../../components/common/Field";
import type { CatalogueStatus } from "../../types/api";
import { CATALOGUE_STATUSES } from "../../types/api";
import type { Variant, VariantInput } from "../../types/catalogue";
import { emptyToNull, formatMoney, isoToLocalInput, localInputToIso } from "../../utils/formatters";

// The less common settings of one saved size: sale price and dates, SKU, display name, status.
// Its size, colour, price and quantity are changed on the Details tab.
function VariantForm({ variant, busy, onSubmit, onCancel }: { variant: Variant; busy: boolean; onSubmit: (data: Partial<VariantInput>) => void; onCancel: () => void }) {
  const [sku, setSku] = useState(variant.sku);
  const [name, setName] = useState(variant.name);
  const [status, setStatus] = useState<CatalogueStatus>(variant.status);
  const [salePrice, setSalePrice] = useState(variant.sale_price ?? "");
  const [saleStart, setSaleStart] = useState(isoToLocalInput(variant.sale_starts_at));
  const [saleEnd, setSaleEnd] = useState(isoToLocalInput(variant.sale_ends_at));
  const [attempted, setAttempted] = useState(false);
  const validate = () => {
    const problems: Record<string, string> = {};
    if (!sku.trim()) problems.sku = "SKU is required.";
    if (salePrice && !(Number(salePrice) > 0 && Number(salePrice) < Number(variant.price))) problems.salePrice = `Sale price must be above 0 and below the regular price (${formatMoney(variant.price)}).`;
    if (!salePrice && (saleStart || saleEnd)) problems.salePrice = "Set a sale price for the scheduled sale.";
    if (saleStart && saleEnd && new Date(saleEnd) <= new Date(saleStart)) problems.saleEnd = "Sale end must be after sale start.";
    return problems;
  };
  const fieldErrors = attempted ? validate() : {};

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setAttempted(true);
    if (Object.keys(validate()).length) return;
    setAttempted(false);
    onSubmit({
      sku: sku.trim().toUpperCase(),
      name: name.trim() || Object.values(variant.options).join(" / ") || "Standard",
      status,
      sale_price: emptyToNull(salePrice),
      sale_starts_at: salePrice ? localInputToIso(saleStart) : null,
      sale_ends_at: salePrice ? localInputToIso(saleEnd) : null,
    });
  };

  return (
    <form className="form" onSubmit={submit} noValidate>
      <p className="muted">Regular price {formatMoney(variant.price)}. Change the size, price and quantity on the Details tab.</p>
      <div className="form-grid">
        <Field label="Sale price (₹)" required={!!(saleStart || saleEnd)} error={fieldErrors.salePrice} hint="Blank = no sale"><input type="number" min="0" step="0.01" value={salePrice} onChange={(e) => setSalePrice(e.target.value)} /></Field>
        <Field label="Sale starts" hint="Blank = now"><input type="datetime-local" value={saleStart} onChange={(e) => setSaleStart(e.target.value)} /></Field>
        <Field label="Sale ends" error={fieldErrors.saleEnd} hint="Blank = until removed"><input type="datetime-local" value={saleEnd} onChange={(e) => setSaleEnd(e.target.value)} /></Field>
        <Field label="Status">
          <select value={status} onChange={(e) => setStatus(e.target.value as CatalogueStatus)}>
            {CATALOGUE_STATUSES.map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="SKU" required error={fieldErrors.sku}><input value={sku} onChange={(e) => setSku(e.target.value)} /></Field>
        <Field label="Display name" hint="Blank = size / colour"><input value={name} onChange={(e) => setName(e.target.value)} /></Field>
      </div>
      <div className="form-actions">
        <button type="button" onClick={onCancel}>Cancel</button>
        <button className="primary" disabled={busy}>Save</button>
      </div>
    </form>
  );
}

export default VariantForm;
