import { useEffect, useId, useState } from "react";
import type { ClipboardEvent, KeyboardEvent, ReactNode } from "react";
import Field from "../../components/common/Field";
import type { Variant } from "../../types/catalogue";
import { canPriceEach, newGroup, newRow, otherOptions, removedVariants, restoreVariants } from "./sizeRows";
import type { ColourGroup, SizeErrors, SizeRow, SizesState } from "./sizeRows";
import { splitSizes } from "./sizes";

type Box = "size" | "qty" | "colour";

/** Size | Quantity | Remove, one row per size. With colours, one such list per colour. */
function SizesEditor({ state, onChange, errors, variants, live }: {
  state: SizesState;
  onChange: (next: SizesState) => void;
  errors: SizeErrors;
  /** What is saved now, to say which sizes will leave the shop. */
  variants: Variant[];
  /** The product is in the shop: say which sizes shoppers can't see. */
  live: boolean;
}) {
  const id = useId();
  const boxId = (box: Box, key: number) => `${id}-${box}-${key}`;
  // Set together with the new row, so the cursor is in it as soon as it appears.
  const [focusNext, setFocusNext] = useState<{ id: string } | null>(null);
  const focusOn = (box: Box, key: number) => setFocusNext({ id: boxId(box, key) });
  useEffect(() => { if (focusNext) document.getElementById(focusNext.id)?.focus(); }, [focusNext]);

  const priceEach = state.ownPrices && canPriceEach(state);
  const removed = removedVariants(state, variants);

  const changeGroup = (group: ColourGroup, changes: Partial<ColourGroup>) =>
    onChange({ ...state, groups: state.groups.map((g) => (g.key === group.key ? { ...g, ...changes } : g)) });
  const changeRow = (group: ColourGroup, row: SizeRow, changes: Partial<SizeRow>) =>
    changeGroup(group, group.single.key === row.key
      ? { single: { ...row, ...changes } }
      : { rows: group.rows.map((r) => (r.key === row.key ? { ...r, ...changes } : r)) });

  // "22,24,26" typed or pasted becomes a row per size; a comma just typed opens the next row.
  const changeSize = (group: ColourGroup, row: SizeRow, text: string) => {
    if (!/[,;\n]/.test(text)) return changeRow(group, row, { size: text });
    const parts = splitSizes(text);
    const rows = [{ ...row, size: parts[0] ?? "" }, ...parts.slice(1).map((size) => newRow({ size }))];
    if (parts.length > 0 && /[,;\n]\s*$/.test(text)) {
      rows.push(newRow());
      focusOn("size", rows[rows.length - 1].key);
    } else {
      focusOn("qty", (rows.find((r) => !r.qty) ?? rows[0]).key);
    }
    const at = group.rows.findIndex((r) => r.key === row.key);
    changeGroup(group, { rows: [...group.rows.slice(0, at), ...rows, ...group.rows.slice(at + 1)] });
  };
  const addRow = (group: ColourGroup) => {
    const row = newRow();
    focusOn("size", row.key);
    changeGroup(group, { rows: [...group.rows, row] });
  };
  const removeRow = (group: ColourGroup, row: SizeRow) => {
    const rows = group.rows.filter((r) => r.key !== row.key);
    changeGroup(group, { rows: rows.length ? rows : [newRow()] });
  };
  // Enter moves on instead of saving a half-filled form: to the next unfinished row, or a new one.
  const quantityEnter = (group: ColourGroup, row: SizeRow) => (event: KeyboardEvent) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    if (state.noSizes) return;
    const next = group.rows.slice(group.rows.findIndex((r) => r.key === row.key) + 1).find((r) => !r.size.trim() || !r.qty.trim());
    if (!next) return addRow(group);
    document.getElementById(boxId(next.size.trim() ? "qty" : "size", next.key))?.focus();
  };
  const enterGoesTo = (box: Box, key: number) => (event: KeyboardEvent) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    document.getElementById(boxId(box, key))?.focus();
  };

  const addColours = () => {
    focusOn("colour", state.groups[0].key);
    onChange({ ...state, hasColours: true });
  };
  // A new colour usually comes in the same sizes: copy them, and ask only for the quantities.
  const addColour = () => {
    const sizes = state.groups[state.groups.length - 1].rows.filter((row) => row.size.trim());
    const group = newGroup("", sizes.length ? sizes.map((row) => newRow({ size: row.size, price: row.price })) : undefined);
    focusOn("colour", group.key);
    onChange({ ...state, groups: [...state.groups, group] });
  };

  const box = (group: ColourGroup, row: SizeRow, field: "size" | "qty" | "price", props: Record<string, unknown>, label: string) => {
    const error = errors[`${row.key}:${field}`];
    return <input id={field === "price" ? undefined : boxId(field, row.key)} type="text" autoComplete="off" aria-label={group.colour.trim() && state.hasColours ? `${label}, ${group.colour.trim()}` : label}
      aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-${row.key}-${field}-error` : undefined} {...props} />;
  };
  const messages = (row: SizeRow, fields: string[]): ReactNode => fields.map((field) => errors[`${row.key}:${field}`] && (
    <span key={field} id={`${id}-${row.key}-${field}-error`} className="field-error" role="alert">{errors[`${row.key}:${field}`]}</span>
  ));
  const notes = (row: SizeRow) => {
    const held = row.variant?.inventory?.reserved_quantity ?? 0;
    const lines = [
      row.note,
      ...otherOptions(row.variant).map(([name, value]) => `${name}: ${value}`),
      held > 0 && !row.note ? `${held} more kept aside for orders you have not sent yet.` : null,
      live && row.variant && row.variant.status !== "ACTIVE" ? "Shoppers can't see this size. Turn it on under “Sale prices & stock history”." : null,
    ].filter(Boolean);
    return lines.map((line) => <span key={line} className={line === row.note ? "size-row-note size-row-notice" : "size-row-note"}>{line}</span>);
  };

  const quantity = (group: ColourGroup, row: SizeRow, label: string) => box(group, row, "qty", {
    value: row.qty, inputMode: "numeric", pattern: "[0-9]*", enterKeyHint: "next", "aria-required": true,
    onChange: (e: { target: { value: string } }) => changeRow(group, row, { qty: e.target.value }),
    onKeyDown: quantityEnter(group, row),
  }, label);
  const price = (group: ColourGroup, row: SizeRow, label: string) => priceEach && box(group, row, "price", {
    value: row.price, inputMode: "decimal", placeholder: state.price.trim() || "Price",
    onChange: (e: { target: { value: string } }) => changeRow(group, row, { price: e.target.value }),
  }, label);

  const list = (group: ColourGroup) => state.noSizes ? (
    <div className={`size-row size-row-single${priceEach ? " size-row-priced" : ""}`}>
      <span className="size-head" aria-hidden="true">Quantity</span>
      {priceEach && <span className="size-head" aria-hidden="true">Price (₹)</span>}
      {quantity(group, group.single, "Quantity")}
      {price(group, group.single, "Price")}
      <div className="size-row-messages">{messages(group.single, ["qty", "price"])}{notes(group.single)}</div>
    </div>
  ) : (
    <>
      <div className={`size-row size-heads${priceEach ? " size-row-priced" : ""}`} aria-hidden="true">
        <span className="size-head">Size</span><span className="size-head">Quantity</span>{priceEach && <span className="size-head">Price (₹)</span>}<span />
      </div>
      {group.rows.map((row, index) => {
        const name = row.size.trim() ? `size ${row.size.trim()}` : `row ${index + 1}`;
        return (
          <div key={row.key} className={`size-row${priceEach ? " size-row-priced" : ""}`} role="group" aria-label={name}>
            {box(group, row, "size", {
              value: row.size, enterKeyHint: "next", "aria-required": true,
              onChange: (e: { target: { value: string } }) => changeSize(group, row, e.target.value),
              // A one-line box drops line breaks: keep sizes pasted from a column (Excel) apart.
              onPaste: (e: ClipboardEvent<HTMLInputElement>) => {
                const text = e.clipboardData.getData("text").trim();
                if (!/\n/.test(text)) return;
                e.preventDefault();
                changeSize(group, row, text);
              },
              onKeyDown: enterGoesTo("qty", row.key),
            }, `Size, row ${index + 1}`)}
            {quantity(group, row, `Quantity for ${name}`)}
            {price(group, row, `Price for ${name}`)}
            <button type="button" className="size-remove" aria-label={`Remove ${name}${state.hasColours && group.colour.trim() ? `, ${group.colour.trim()}` : ""}`} onClick={() => removeRow(group, row)}>Remove</button>
            <div className="size-row-messages">{messages(row, ["size", "qty", "price"])}{notes(row)}</div>
          </div>
        );
      })}
      <button type="button" className="size-add" onClick={() => addRow(group)}>+ Add another size</button>
    </>
  );

  return (
    <div className="sizes-editor">
      <label className="check"><input type="checkbox" checked={state.noSizes} onChange={(e) => onChange({ ...state, noSizes: e.target.checked })} /> This product has no sizes</label>
      {state.groups.map((group) => state.hasColours ? (
        <fieldset key={group.key} className="colour-group">
          <legend>{group.colour.trim() || "New colour"}</legend>
          <div className="colour-head">
            <Field label="Colour" required error={errors[`${group.key}:colour`]}>
              <input id={boxId("colour", group.key)} value={group.colour} placeholder="Blue" autoComplete="off" enterKeyHint="next" onChange={(e) => changeGroup(group, { colour: e.target.value })}
                onKeyDown={enterGoesTo(state.noSizes ? "qty" : "size", state.noSizes ? group.single.key : group.rows[0].key)} />
            </Field>
            {state.groups.length > 1
              ? <button type="button" className="link" onClick={() => onChange({ ...state, groups: state.groups.filter((g) => g.key !== group.key) })}>Remove colour</button>
              : <button type="button" className="link" onClick={() => onChange({ ...state, hasColours: false })}>No colours</button>}
          </div>
          {list(group)}
        </fieldset>
      ) : <div key={group.key}>{list(group)}</div>)}
      {removed.length > 0 && (
        <div className="size-removed" role="status">
          <span>{removed.length === 1 ? "Leaves" : "Leave"} your shop when you save: <strong>{removed.map((v) => Object.values(v.options).join(" / ") || "the quantity without a size").join(", ")}</strong>. Past orders stay as they are.</span>
          {!state.noSizes && <button type="button" className="link" onClick={() => onChange(restoreVariants(state, removed))}>Undo</button>}
        </div>
      )}
      <button type="button" className="link colours-link" onClick={state.hasColours ? addColour : addColours}>{state.hasColours ? "+ Add another colour" : "+ Add colours"}</button>
    </div>
  );
}

export default SizesEditor;
