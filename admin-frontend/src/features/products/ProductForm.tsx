import { useEffect, useRef, useState } from "react";
import type { FormEvent, MutableRefObject, ReactNode } from "react";
import { useAuth } from "../../auth/AuthContext";
import { mayChargeGst } from "../billing/basic";
import { usePlanState } from "../billing/PlanGate";
import Field from "../../components/common/Field";
import ImageUploadPicker from "../../components/common/ImageUploadPicker";
import type { AttributeValue, Category, Product, ProductFields, Variant } from "../../types/catalogue";
import { createAttributeValue, listAttributeValues } from "../../api/products";
import { useApi } from "../../hooks/useApi";
import type { AttributeName } from "../../types/catalogue";
import { emptyToNull } from "../../utils/formatters";
import { slugProblem } from "../../utils/slug";
import AttributeSelect from "./AttributeSelect";
import { IMAGE_TYPES, MAX_IMAGE_BYTES, checkNewImages } from "./newImages";
import { chartFrom, chartPayload, missingFromChart, withSizes } from "./sizeChart";
import type { ChartState } from "./sizeChart";
import ProductImage from "./ProductImage";
import SizesEditor from "./SizesEditor";
import { canPriceEach, duplicateErrors, emptySizes, isUntouched, matchToSaved, readKeptSizes, sizeNames, sizeProblems, sizesFrom, sizesSignature } from "./sizeRows";
import type { SizesState } from "./sizeRows";
import { clearUnsavedProductDraft, productDraftKey, readUnsavedProductDraft, saveUnsavedProductDraft } from "./productDraft";

type Text = Record<
  | "name" | "short_description" | "description" | "brand" | "fabric" | "occasion" | "sleeve" | "neckline"
  | "fabric_details" | "washing_instructions" | "country_of_origin" | "hsn_code" | "gst_rate" | "seo_title" | "seo_description",
  string
>;

type UnsavedProduct = { text: Text; categoryId: string; featured: boolean; slug: string; chart: ChartState; sizes?: SizesState };
type SelectedImage = { id: number; file: File; preview: string };

/** What the product page needs to save a new product as a draft when its maker leaves. */
export type ProductDraftHandle = {
  /** The product ready to create as a Draft, or null while name, category or a photo is missing. */
  complete: () => { fields: ProductFields; files: File[]; sizes: SizesState; sizesReady: boolean } | null;
  /** The draft is now a product: forget the copy kept on this computer. */
  saved: () => void;
};

// Problems with these fields sit inside "More details", which opens to show them.
const MORE_DETAILS = ["slug", "chart", "hsn", "gst", "short_description"];
const MAX_NAME = 150;
const MAX_DESCRIPTION = 2000;

function ProductForm({
  product,
  variants = [],
  keptSizes = null,
  photos,
  categories,
  busy,
  onSave,
  reloadVariants,
  onCancel,
  onDirtyChange,
  draftRef,
  onStartFresh,
}: {
  product: Product | null;
  /** Every saved size and colour, removed ones included. */
  variants?: Variant[];
  /** Sizes typed for this product that could not be saved with it. */
  keptSizes?: SizesState | null;
  /** The saved product's photos; a new product picks its photos in the form. */
  photos?: ReactNode;
  categories: Category[];
  busy: boolean;
  /** Saves everything (`sizes` null = leave them alone) and answers with what is saved now. Throws when it could not. */
  onSave: (fields: ProductFields, files: File[], sizes: SizesState | null, variants: Variant[]) => Promise<Variant[]>;
  reloadVariants?: () => Promise<Variant[]>;
  onCancel: () => void;
  onDirtyChange: (dirty: boolean) => void;
  draftRef?: MutableRefObject<ProductDraftHandle | null>;
  onStartFresh?: () => void;
}) {
  const noGst = !mayChargeGst(usePlanState().billing); // Basic without the GST extra: no GST fields
  const { user } = useAuth();
  const draftKey = productDraftKey(user?.tenant_id ?? "", user?.id ?? "");
  const [savedDraft] = useState(() => product ? null : readUnsavedProductDraft<UnsavedProduct>(draftKey));
  const [text, setText] = useState<Text>(() => {
    const keys: (keyof Text)[] = ["name", "short_description", "description", "brand", "fabric", "occasion", "sleeve", "neckline", "fabric_details", "washing_instructions", "country_of_origin", "hsn_code", "gst_rate", "seo_title", "seo_description"];
    return Object.fromEntries(keys.map((k) => [k, product ? ((product[k] as string | null) ?? "") : (savedDraft?.text[k] ?? "")])) as Text;
  });
  const [categoryId, setCategoryId] = useState(product?.category_id ?? savedDraft?.categoryId ?? "");
  const [featured, setFeatured] = useState(product?.is_featured ?? savedDraft?.featured ?? false);
  const [saved, setSaved] = useState(variants);
  const [sizes, setSizes] = useState<SizesState>(() => {
    if (!product) return readKeptSizes(savedDraft?.sizes) ?? emptySizes();
    const kept = readKeptSizes(keptSizes);
    return kept ? matchToSaved(kept, variants).state : sizesFrom(variants);
  });
  const [recheck, setRecheck] = useState(false);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const archived = product?.status === "ARCHIVED";
  const [selectedImages, setSelectedImages] = useState<SelectedImage[]>([]);
  const [imageSelectionError, setImageSelectionError] = useState<string | null>(null);
  const previewUrls = useRef<string[]>([]);
  const nextImageId = useRef(0);
  const files = selectedImages.map((image) => image.file);
  const [slug, setSlug] = useState(product?.slug ?? savedDraft?.slug ?? "");
  const attributes = useApi(() => listAttributeValues(), []);
  const [createdOptions, setCreatedOptions] = useState<AttributeValue[]>([]);
  const allOptions = [...(attributes.data ?? []), ...createdOptions.filter((created) => !(attributes.data ?? []).some((item) => item.id === created.id))];
  const optionsFor = (name: AttributeName) => allOptions.filter((item) => item.attribute === name && item.is_active);
  const existingFor = (name: AttributeName) => allOptions.filter((item) => item.attribute === name);
  const createValue = async (name: AttributeName, value: string) => {
    const created = (await createAttributeValue(name, value)).data;
    setCreatedOptions((current) => [...current, created]);
    attributes.reload();
    return created.value;
  };
  const [chart, setChart] = useState<ChartState>(() => savedDraft?.chart ?? chartFrom(product));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  useEffect(() => () => { if (typeof URL.revokeObjectURL === "function") previewUrls.current.forEach((url) => URL.revokeObjectURL(url)); }, []);
  const signatureWith = (list: SizesState) => JSON.stringify({ text, categoryId, featured, files: files.map((file) => [file.name, file.size, file.lastModified]), slug, chart, sizes: sizesSignature(list) });
  const signature = signatureWith(sizes);
  const [baseline, setBaseline] = useState(() => signatureWith(product ? sizesFrom(variants) : sizes));
  const dirty = signature !== baseline || (!!savedDraft && !product);

  useEffect(() => {
    if (product || submitted || !dirty) return;
    saveUnsavedProductDraft(draftKey, { text, categoryId, featured, slug, chart, sizes } satisfies UnsavedProduct);
  }, [product, submitted, dirty, draftKey, text, categoryId, featured, slug, chart, sizes]);

  useEffect(() => { onDirtyChange(dirty); }, [dirty, onDirtyChange]);

  const t = (k: keyof Text) => ({ value: text[k], onChange: (e: { target: { value: string } }) => setText({ ...text, [k]: e.target.value }) });
  // A product saved without sizes can still have its other details changed.
  const skipSizes = archived || (!!product && isUntouched(sizes) && saved.every((variant) => variant.status === "ARCHIVED"));
  const validate = () => {
    const problems: Record<string, string> = {};
    if (!text.name.trim()) problems.name = "Enter the product name.";
    else if (text.name.trim().length > MAX_NAME) problems.name = `This name is too long. Keep it under ${MAX_NAME} letters.`;
    if (!categoryId) problems.category = "Choose a category.";
    if (!product) {
      const imageProblem = imageSelectionError ?? checkNewImages(files);
      if (imageProblem) problems.photos = imageProblem;
    }
    if (text.description.trim().length > MAX_DESCRIPTION) problems.description = `This description is too long: ${text.description.trim().length} letters. The most is ${MAX_DESCRIPTION}.`;
    const { error: chartError } = chartPayload(chart);
    if (chartError) problems.chart = chartError;
    const slugError = slugProblem(slug);
    if (slugError) problems.slug = slugError;
    if (text.hsn_code && !/^\d{4}(\d{2}){0,2}$/.test(text.hsn_code.trim())) problems.hsn = "HSN code must be 4, 6 or 8 digits.";
    if (text.gst_rate.trim() && !(Number(text.gst_rate) >= 0 && Number(text.gst_rate) <= 100)) problems.gst = "GST rate must be between 0 and 100.";
    return problems;
  };
  const fieldErrors: Record<string, string> = attempted ? validate() : {};
  const sizeErrors = skipSizes ? {} : attempted ? sizeProblems(sizes) : duplicateErrors(sizes);
  const problemCount = attempted ? Object.keys(fieldErrors).length + Object.keys(sizeErrors).length : 0;

  const buildFields = (sizeChart: ProductFields["size_chart"]): ProductFields => ({
    category_id: categoryId,
    name: text.name.trim(),
    short_description: emptyToNull(text.short_description),
    description: emptyToNull(text.description),
    brand: emptyToNull(text.brand),
    status: product?.status ?? "DRAFT",
    gender: product?.gender ?? null,
    fabric: emptyToNull(text.fabric),
    occasion: emptyToNull(text.occasion),
    sleeve: emptyToNull(text.sleeve),
    neckline: emptyToNull(text.neckline),
    fabric_details: emptyToNull(text.fabric_details),
    washing_instructions: emptyToNull(text.washing_instructions),
    country_of_origin: emptyToNull(text.country_of_origin),
    size_chart: sizeChart,
    hsn_code: emptyToNull(text.hsn_code),
    gst_rate: emptyToNull(text.gst_rate),
    is_featured: featured,
    seo_title: emptyToNull(text.seo_title),
    seo_description: emptyToNull(text.seo_description),
    ...(slug ? { slug } : {}),
  });

  const forgetKeptCopy = () => {
    clearUnsavedProductDraft(user?.tenant_id ?? "", user?.id ?? "");
    setSubmitted(true);
  };
  // Refreshed after every render, so it always sees the latest typing.
  useEffect(() => {
    if (!draftRef) return;
    draftRef.current = {
      complete: () => {
        if (product || Object.keys(validate()).length) return null;
        return { fields: buildFields(chartPayload(chart).chart), files, sizes, sizesReady: Object.keys(sizeProblems(sizes)).length === 0 };
      },
      saved: forgetKeptCopy,
    };
  });

  /** Look at the saved sizes again. False when a number needs another look first. */
  const checkSaved = async () => {
    if (!reloadVariants) return true;
    const fresh = await reloadVariants();
    const matched = matchToSaved(sizes, fresh);
    setSaved(fresh);
    setSizes(matched.state);
    setRecheck(false);
    return matched.changed ? false : { fresh, state: matched.state };
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (saving) return;
    setAttempted(true);
    setError(null);
    setSavedMessage(null);
    const problems = Object.keys(validate());
    if (problems.length || (!skipSizes && Object.keys(sizeProblems(sizes)).length)) {
      if (problems.some((name) => MORE_DETAILS.includes(name))) setMoreOpen(true);
      setTimeout(() => {
        const first = formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"], .chart-error');
        first?.focus({ preventScroll: true });
        first?.scrollIntoView?.({ block: "center", behavior: "smooth" });
      }, 0);
      return;
    }
    setSaving(true);
    try {
      let [list, known] = [sizes, saved];
      // The last save stopped part-way: see what went through before sending anything again.
      if (recheck && !skipSizes) {
        const checked = await checkSaved();
        if (checked === false) return setError("The stock changed while you were editing. Check the marked quantity, then save again.");
        if (checked !== true) [list, known] = [checked.state, checked.fresh];
      }
      const fresh = await onSave(buildFields(chartPayload(chart).chart), files, skipSizes ? null : list, known);
      setAttempted(false);
      if (!product) {
        forgetKeptCopy();
        onDirtyChange(false);
        return;
      }
      const next = sizesFrom(fresh);
      // An order placed meanwhile is already taken off, so the number can differ from the one typed.
      const total = (state: SizesState) => state.groups.flatMap((g) => (state.noSizes ? [g.single] : g.rows)).reduce((sum, row) => sum + (Number(row.qty) || 0), 0);
      const sold = !skipSizes && total(next) !== total(list);
      setSaved(fresh);
      setSizes(next);
      setBaseline(signatureWith(next));
      onDirtyChange(false);
      setSavedMessage(sold ? "Saved. The stock changed while you were editing (for example, a new order), so the quantities above are the latest." : "Saved.");
    } catch (cause) {
      setError(`Not everything was saved. ${cause instanceof Error ? cause.message : "Check your connection and try again."}`);
      if (product && !skipSizes) {
        setRecheck(true);
        await checkSaved().catch(() => undefined); // offline: checked at the next Save instead
      }
    } finally {
      setSaving(false);
    }
  };

  const setRowValue = (i: number, m: string, v: string) =>
    setChart({ ...chart, rows: chart.rows.map((r, idx) => (idx === i ? { ...r, values: { ...r.values, [m]: v } } : r)) });
  const selectImages = (chosen: File[]) => {
    const wrongType = chosen.find((file) => !IMAGE_TYPES.includes(file.type));
    const tooBig = chosen.find((file) => file.size > MAX_IMAGE_BYTES);
    if (wrongType || tooBig) return setImageSelectionError(checkNewImages(chosen));
    setImageSelectionError(null);
    const additions = chosen.map((file) => {
      const preview = typeof URL.createObjectURL === "function" ? URL.createObjectURL(file) : "";
      if (preview) previewUrls.current.push(preview);
      return { id: nextImageId.current++, file, preview };
    });
    setSelectedImages((current) => [...current, ...additions]);
  };
  const removeImage = (id: number) => {
    setSelectedImages((current) => current.filter((image) => image.id !== id));
    setImageSelectionError(null);
  };
  const moveImage = (index: number, delta: number) => {
    setSelectedImages((current) => {
      const next = [...current];
      [next[index], next[index + delta]] = [next[index + delta], next[index]];
      return next;
    });
  };

  const chartGaps = chart.enabled ? missingFromChart(chart, sizeNames(sizes)) : [];
  const working = busy || saving;

  return (
    <div className="product-page-form">
      {photos}
      <form ref={formRef} className="form product-form" onSubmit={submit} noValidate>
        {savedDraft && !product && !submitted && (
          <div className="status" role="status">
            We kept what you typed last time (photos need adding again).{" "}
            {onStartFresh && <button type="button" onClick={onStartFresh}>Start fresh</button>}
          </div>
        )}
        {!product && (
          <div className="panel">
            <Field label="Photos" required error={imageSelectionError ?? fieldErrors.photos} hint="JPEG, PNG or WebP, up to 5 MB each. The first photo is the main one.">
              <ImageUploadPicker inputLabel="Choose product photos" buttonLabel="Add photos" accept={IMAGE_TYPES.join(",")} multiple onFiles={selectImages} />
            </Field>
            {selectedImages.length > 0 && <div className="product-new-previews" aria-label="Selected product images">
              {selectedImages.map((image, index) => <div key={image.id} className="product-new-preview">
                {image.preview ? <ProductImage url={image.preview} alt={`Selected photo ${index + 1}`} /> : <span>{image.file.name}</span>}
                <span>{index === 0 ? "Main photo" : `Photo ${index + 1}`}</span>
                <div className="toolbar">
                  <button type="button" disabled={index === 0} onClick={() => moveImage(index, -1)} aria-label={`Move ${image.file.name} left`}>←</button>
                  <button type="button" disabled={index === selectedImages.length - 1} onClick={() => moveImage(index, 1)} aria-label={`Move ${image.file.name} right`}>→</button>
                  <button type="button" onClick={() => removeImage(image.id)} aria-label={`Remove ${image.file.name}`}>Remove</button>
                </div>
              </div>)}
            </div>}
          </div>
        )}

        <div className="panel product-main">
          <Field label="Name" required error={fieldErrors.name}><input {...t("name")} /></Field>
          <Field label="Category" required error={fieldErrors.category}>
            <select value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
              <option value="">Choose…</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.parent_id ? `↳ ${c.name}` : c.name}</option>)}
            </select>
          </Field>
          {!archived && (
            <div className="product-price">
              <Field label="Price (₹)" required error={sizeErrors.price}>
                <input inputMode="decimal" autoComplete="off" placeholder="499" value={sizes.price} onChange={(e) => setSizes({ ...sizes, price: e.target.value })} />
              </Field>
              {canPriceEach(sizes) && <button type="button" className="link" onClick={() => setSizes({ ...sizes, ownPrices: !sizes.ownPrices })}>{sizes.ownPrices ? "Same price for all sizes" : "Different price for some sizes"}</button>}
              {sizes.ownPrices && canPriceEach(sizes) && <span className="field-hint">Type a price beside a size only where it is different.</span>}
            </div>
          )}
        </div>

        <div className="panel">
          <h3>Sizes &amp; quantity</h3>
          {archived
            ? <p className="muted">This product is archived, so its price and sizes can't be changed.</p>
            : <SizesEditor state={sizes} onChange={setSizes} errors={sizeErrors} variants={saved} live={product?.status === "ACTIVE"} />}
        </div>

        <div className="panel">
          <Field label="Description" error={fieldErrors.description}><textarea className="product-description" {...t("description")} /></Field>
        </div>

        <details className="panel product-more" open={moreOpen} onToggle={(e) => setMoreOpen(e.currentTarget.open)}>
          <summary>More details (optional)</summary>
          <div className="form-grid">
            <Field label="Brand"><input {...t("brand")} maxLength={150} /></Field>
            <Field label="URL slug" error={fieldErrors.slug} hint={product ? `/products/${product.slug}` : "Blank = made from the name"}>
              <input value={slug} onChange={(e) => setSlug(e.target.value.trim())} placeholder="cotton-kurta-navy" />
            </Field>
            <Field label="Short description" wide><input {...t("short_description")} maxLength={500} /></Field>
          </div>
          <label className="check"><input type="checkbox" checked={featured} onChange={(e) => setFeatured(e.target.checked)} /> Featured product</label>

          <section>
            <h3>Fabric &amp; care</h3>
            <div className="form-grid">
              {(["fabric", "occasion", "sleeve", "neckline"] as const).map((name) => (
                <Field key={name} label={name[0].toUpperCase() + name.slice(1)}>
                  <AttributeSelect label={name} value={text[name]} options={optionsFor(name)} existingValues={existingFor(name)} onCreate={(value) => createValue(name, value)} onChange={(value) => setText((current) => ({ ...current, [name]: value }))} />
                </Field>
              ))}
              <Field label="Country of origin"><input {...t("country_of_origin")} /></Field>
              <Field label="Fabric details" wide><textarea {...t("fabric_details")} /></Field>
              <Field label="Washing instructions" wide><textarea {...t("washing_instructions")} /></Field>
            </div>
          </section>

          <section>
            <div className="panel-title">
              <h3>Size chart</h3>
              <label className="check"><input type="checkbox" checked={chart.enabled} onChange={(e) => setChart(e.target.checked ? withSizes({ ...chart, enabled: true }, sizeNames(sizes)) : { ...chart, enabled: false })} /> This product has a size chart</label>
            </div>
            {chart.enabled && (
              <>
                <div className="filters">
                  <Field label="Unit">
                    <select value={chart.unit} onChange={(e) => setChart({ ...chart, unit: e.target.value as "in" | "cm" })}>
                      <option value="in">inches</option>
                      <option value="cm">cm</option>
                    </select>
                  </Field>
                  <Field label="Measurements (comma separated)">
                    <input value={chart.measurements.join(", ")} onChange={(e) => setChart({ ...chart, measurements: e.target.value.split(",").map((m) => m.trimStart()) })} />
                  </Field>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Size</th>
                        {chart.measurements.filter((m) => m.trim()).map((m) => <th key={m}>{m.trim()}</th>)}
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {chart.rows.map((row, i) => (
                        <tr key={i}>
                          <td><input aria-label="Size" value={row.size} onChange={(e) => setChart({ ...chart, rows: chart.rows.map((r, idx) => (idx === i ? { ...r, size: e.target.value } : r)) })} /></td>
                          {chart.measurements.filter((m) => m.trim()).map((m) => (
                            <td key={m}><input aria-label={`${row.size} ${m}`} type="number" step="0.1" min="0" value={row.values[m.trim()] ?? ""} onChange={(e) => setRowValue(i, m.trim(), e.target.value)} /></td>
                          ))}
                          <td><button type="button" className="danger" onClick={() => setChart({ ...chart, rows: chart.rows.filter((_, idx) => idx !== i) })}>Remove</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="toolbar" style={{ marginTop: 8 }}>
                  <button type="button" onClick={() => setChart({ ...chart, rows: [...chart.rows, { size: "", values: {} }] })}>Add row</button>
                  {chartGaps.length > 0 && <button type="button" onClick={() => setChart(withSizes(chart, chartGaps))}>Add {chartGaps.join(", ")}</button>}
                </div>
                <Field label="Note"><input value={chart.note} onChange={(e) => setChart({ ...chart, note: e.target.value })} maxLength={500} /></Field>
                {fieldErrors.chart && <span className="field-error chart-error" role="alert" tabIndex={-1}>{fieldErrors.chart}</span>}
              </>
            )}
          </section>

          <section>
            <h3>{noGst ? "SEO" : <>Tax &amp; SEO</>}</h3>
            <div className="form-grid">
              {!noGst && <Field label="Legacy HSN code" error={fieldErrors.hsn} hint="Checkout uses confirmed mappings in Tax & GST Settings."><input {...t("hsn_code")} /></Field>}
              {!noGst && <Field label="Legacy GST rate (%)" error={fieldErrors.gst} hint="Checkout uses confirmed mappings in Tax & GST Settings." guidance="Set active tax mappings in Tax & GST Settings."><input type="number" min="0" max="100" step="0.01" {...t("gst_rate")} /></Field>}
              <Field label="SEO title"><input {...t("seo_title")} /></Field>
              <Field label="SEO description" wide><textarea {...t("seo_description")} /></Field>
            </div>
          </section>
        </details>

        <div className="product-save">
          {problemCount > 0 && <div className="status status-error" role="alert">{problemCount === 1 ? "One thing needs fixing. It is marked in red." : `${problemCount} things need fixing. They are marked in red.`}</div>}
          {error && problemCount === 0 && <div className="status status-error" role="alert">{error}</div>}
          {savedMessage && !dirty && <div className="status status-success" role="status">{savedMessage}</div>}
          <div className="form-actions">
            <button type="button" onClick={onCancel}>Cancel</button>
            <button className="primary" disabled={working || (!dirty && !!product)}>{working ? "Saving…" : "Save"}</button>
          </div>
        </div>
      </form>
    </div>
  );
}

export default ProductForm;
