import { Fragment, useCallback, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { listCategories } from "../../api/categories";
import { createProduct, getProduct, getRelated, listProducts, setRelated, updateProduct, uploadUnattachedImage } from "../../api/products";
import { getRatingSummary, listProductReviews } from "../../api/reviews";
import { useAuth } from "../../auth/AuthContext";
import type { Category, Product, ProductFields, Variant } from "../../types/catalogue";
import { P } from "../../auth/permissions";
import Badge from "../../components/common/Badge";
import ConfirmButton from "../../components/common/ConfirmButton";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import DataTable from "../../components/common/DataTable";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import Tabs from "../../components/common/Tabs";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { useUnsavedChanges } from "../../hooks/useUnsavedChanges";
import { formatDate } from "../../utils/formatters";
import ProductForm from "./ProductForm";
import type { ProductDraftHandle } from "./ProductForm";
import { clearUnsavedProductDraft, clearUnsavedSizes, readUnsavedSizes, saveUnsavedSizes } from "./productDraft";
import ProductImages from "./ProductImages";
import VariantSection from "./VariantSection";
import { updateVariant } from "../../api/variants";
import { listAllVariants, saveSizes } from "./saveSizes";
import { isUntouched } from "./sizeRows";
import type { SizesState } from "./sizeRows";
import "./products.css";

type Tab = "details" | "variants" | "related" | "reviews";

// /products/new creates a product; /products/:id edits one.
function ProductManager() {
  const { productId = "new" } = useParams();
  const isNew = productId === "new";
  const navigate = useNavigate();
  const { can, user } = useAuth();
  const canManage = can(P.catalogueManage);
  const [tab, setTab] = useState<Tab>("details");
  const [hasUnsaved, setHasUnsaved] = useState(false);
  const [formVersion, setFormVersion] = useState(0);
  const categories = useApi(() => listCategories(), []);
  const product = useApi(() => (isNew ? Promise.resolve({ success: true, message: "", data: null, meta: null }) : getProduct(productId)), [productId]);
  const action = useAction();
  const draftRef = useRef<ProductDraftHandle | null>(null);
  const [incompleteLeave, setIncompleteLeave] = useState<(() => void) | null>(null);
  const [justCreated, setJustCreated] = useState<{ id: string; problem: string | null } | null>(null);
  const uploaded = useRef(new Map<File, string>()); // trying again never uploads a photo twice
  const startFresh = () => {
    if (isNew && user) clearUnsavedProductDraft(user.tenant_id, user.id);
    setHasUnsaved(false);
    setFormVersion((version) => version + 1);
  };

  // The photos picked in the form become the product's images.
  const createWithPhotos = async (fields: ProductFields, files: File[]): Promise<Product> => {
    for (const file of files) if (!uploaded.current.has(file)) uploaded.current.set(file, (await uploadUnattachedImage(file)).data.url);
    return (await createProduct({
      ...fields,
      images: files.map((file, i) => ({ url: uploaded.current.get(file)!, alt_text: fields.name, is_primary: i === 0, sort_order: i })),
    })).data;
  };
  // Once the product exists, sizes that could not be saved with it are kept on this
  // computer and come back in its form: it is never created a second time.
  const saveNewSizes = async (created: Product, sizes: SizesState): Promise<string | null> => {
    try {
      await saveSizes(created, sizes, []);
      return null;
    } catch (cause) {
      saveUnsavedSizes(created.id, sizes);
      return cause instanceof Error ? cause.message : String(cause);
    }
  };
  // In the shop = the product and at least one size are active. Sizes still in draft (e.g. from
  // an Excel upload) go live with it.
  const showInShop = (id: string) => action.run(async () => {
    const sizes = (await listAllVariants(id)).data;
    if (!sizes.some((variant) => variant.status === "ACTIVE")) {
      const drafts = sizes.filter((variant) => variant.status === "DRAFT");
      if (!drafts.length) throw new Error("Add a price and quantity first, then save.");
      for (const variant of drafts) await updateVariant(variant.id, { status: "ACTIVE" });
    }
    await updateProduct(id, { status: "ACTIVE" });
    setJustCreated(null);
    product.reload();
  }, "This product is now in your shop", "Could not show this product in your shop");

  // Leaving a new product never throws it away: with a name, category and photo
  // it is saved as a Draft product; otherwise what was typed stays on this
  // computer for next time.
  const leaveNewProduct = useCallback((leave: () => void) => {
    const ready = draftRef.current?.complete();
    if (!ready) {
      setIncompleteLeave(() => leave);
      return;
    }
    void (async () => {
      const created = await action.run(
        async () => {
          const saved = await createWithPhotos({ ...ready.fields, status: "DRAFT" }, ready.files);
          if (ready.sizesReady) await saveNewSizes(saved, ready.sizes);
          else if (!isUntouched(ready.sizes)) saveUnsavedSizes(saved.id, ready.sizes);
          return saved;
        },
        null,
        "Could not save this product as a draft"
      );
      if (!created) return; // stay, with the error showing
      draftRef.current?.saved();
      setHasUnsaved(false);
      leave();
    })();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [action.run]);

  const { requestLeave, pendingLeave, cancelLeave, discardLeave } = useUnsavedChanges(
    hasUnsaved,
    startFresh,
    isNew ? leaveNewProduct : undefined,
  );

  if (product.error) return <div className="status status-error">{product.error}</div>;
  if (!isNew && !product.data) return <div className="state">Loading…</div>;
  const p = product.data;

  return (
    <div className="product-editor">
      <PageHeader
        title={p ? p.name : "New product"}
        subtitle={p ? `/products/${p.slug}` : "Fill this in and save. You can change everything later."}
        actions={<>
          {p && <Badge value={p.status} />}
          {p && canManage && (p.status === "ACTIVE" || (p.status === "DRAFT" && justCreated?.id !== p.id)) &&
            <ConfirmButton className="btn" disabled={action.busy} message={p.status === "DRAFT" ? "Show this product in your shop now?" : "Move this product back to Draft? Shoppers will no longer see it."} onConfirm={() => {
              requestLeave(() => {
                setFormVersion((version) => version + 1);
                if (p.status === "DRAFT") void showInShop(p.id);
                else void action.run(async () => { await updateProduct(p.id, { status: "DRAFT" }); product.reload(); }, "Product moved to Draft", "Could not update product status");
              });
            }}>{p.status === "DRAFT" ? "Show in my shop" : "Move to Draft"}</ConfirmButton>}
          <Link className="btn" to="/products">Back to products</Link>
        </>}
      />
      <StatusMessage status={action.status} />
      {p && justCreated?.id === p.id && (justCreated.problem === null ? (
        <div className="status status-success product-created" role="status">
          <span><strong>Saved as a draft.</strong> Shoppers can't see it yet.</span>
          <button type="button" className="primary" disabled={action.busy} onClick={() => requestLeave(() => void showInShop(p.id))}>Show in my shop</button>
        </div>
      ) : (
        <div className="status status-error" role="alert">The product was saved as a draft, but not all of its sizes were ({justCreated.problem}). Everything you typed is still here: check it and tap Save again.</div>
      ))}
      {p && (
        <Tabs
          active={tab}
          onChange={(next) => requestLeave(() => setTab(next))}
          tabs={[
            { key: "details", label: "Details" },
            { key: "variants", label: "Sale prices & stock history" },
            { key: "related", label: "Related products" },
            { key: "reviews", label: "Reviews" },
          ]}
        />
      )}
      {tab === "details" && (canManage ? (
        p ? (
          <EditDetails
            key={`${p.id}:${formVersion}`}
            product={p}
            categories={categories.data ?? []}
            busy={action.busy}
            onDirtyChange={setHasUnsaved}
            onCancel={() => requestLeave(() => navigate("/products"))}
            onSaved={() => { setJustCreated((current) => (current?.problem ? { ...current, problem: null } : current)); product.reload(); }}
          />
        ) : (
          <ProductForm
            key={`new:${formVersion}`}
            product={null}
            categories={categories.data ?? []}
            busy={action.busy}
            onDirtyChange={setHasUnsaved}
            draftRef={draftRef}
            onStartFresh={startFresh}
            onCancel={() => requestLeave(() => navigate("/products"))}
            onSave={async (fields, files, sizes) => {
              const created = await createWithPhotos(fields, files);
              const problem = sizes ? await saveNewSizes(created, sizes) : null;
              setHasUnsaved(false);
              setJustCreated({ id: created.id, problem });
              navigate(`/products/${created.id}`, { replace: true });
              window.scrollTo?.({ top: 0 });
              return [];
            }}
          />
        )
      ) : p && <ReadOnlyDetails product={p} />)}
      {p && tab === "variants" && <VariantSection productId={p.id} canManage={canManage} />}
      {p && tab === "related" && <RelatedProducts productId={p.id} canManage={canManage} />}
      {p && tab === "reviews" && <ProductReviews productId={p.id} />}
      {incompleteLeave && <ConfirmDialog
        title="Not saved as a draft yet"
        message="A product needs a name, a category and at least one photo before it can be saved as a draft. What you typed stays on this computer and comes back next time you add a product, but the photos need adding again."
        cancelLabel="Continue editing"
        confirmLabel="Leave for now"
        danger={false}
        onCancel={() => setIncompleteLeave(null)}
        onConfirm={() => {
          const leave = incompleteLeave;
          setIncompleteLeave(null);
          setHasUnsaved(false);
          leave();
        }}
      />}
      {pendingLeave && <ConfirmDialog
        title="Unsaved changes"
        message="You have unsaved changes. Do you want to discard them?"
        cancelLabel="Continue editing"
        confirmLabel="Discard changes"
        onCancel={cancelLeave}
        onConfirm={discardLeave}
      />}
    </div>
  );
}

// The saved sizes are read each time this opens, so the quantities shown are today's.
function EditDetails({ product, categories, busy, onDirtyChange, onCancel, onSaved }: { product: Product; categories: Category[]; busy: boolean; onDirtyChange: (dirty: boolean) => void; onCancel: () => void; onSaved: () => void }) {
  const variants = useApi<Variant[]>(() => listAllVariants(product.id), [product.id]);
  const [keptSizes] = useState(() => readUnsavedSizes(product.id));
  if (variants.error) return <div className="status status-error" role="alert">{variants.error}</div>;
  if (!variants.data) return <div className="state">Loading…</div>;
  const reloadVariants = async () => (await listAllVariants(product.id)).data;
  return (
    <ProductForm
      product={product}
      variants={variants.data}
      keptSizes={keptSizes}
      photos={<ProductImages productId={product.id} canManage />}
      categories={categories}
      busy={busy}
      onDirtyChange={onDirtyChange}
      onCancel={onCancel}
      reloadVariants={reloadVariants}
      onSave={async (fields, _files, sizes, saved) => {
        await updateProduct(product.id, fields);
        if (sizes) {
          await saveSizes(product, sizes, saved);
          clearUnsavedSizes(product.id);
        }
        const fresh = await reloadVariants();
        onSaved();
        return fresh;
      }}
    />
  );
}

function ReadOnlyDetails({ product }: { product: NonNullable<Awaited<ReturnType<typeof getProduct>>["data"]> }) {
  return (
    <div className="panel">
      <dl className="kv">
        {(["short_description", "fabric", "occasion", "sleeve", "neckline", "country_of_origin", "washing_instructions", "hsn_code", "gst_rate"] as const).map((k) => (
          <Fragment key={k}><dt>{k.replaceAll("_", " ")}</dt><dd>{product[k] ?? "-"}</dd></Fragment>
        ))}
      </dl>
    </div>
  );
}

function RelatedProducts({ productId, canManage }: { productId: string; canManage: boolean }) {
  const related = useApi(() => getRelated(productId), [productId]);
  const [search, setSearch] = useState("");
  const [term, setTerm] = useState("");
  const results = useApi(() => (term ? listProducts({ search: term, page_size: 10 }) : Promise.resolve({ success: true, message: "", data: [], meta: null })), [term]);
  const action = useAction();
  const ids = related.data?.map((r) => r.id) ?? [];
  const save = (next: string[]) => action.run(async () => { await setRelated(productId, next); related.reload(); }, "Related products saved", "Could not save related products");

  return (
    <div className="panel">
      <StatusMessage status={action.status} />
      <p className="muted">Shown as “You may also like” on the product page, in this order (max 20).</p>
      <DataTable
        rows={related.data}
        loading={related.loading}
        error={related.error}
        empty="No related products picked."
        rowKey={(r) => r.id}
        columns={[
          { key: "name", header: "Product", render: (r) => <Link to={`/products/${r.id}`}>{r.name}</Link> },
          { key: "status", header: "Status", render: (r) => <Badge value={r.status} /> },
          ...(canManage ? [{ key: "x", header: "", render: (r: { id: string }) => <button className="danger" onClick={() => save(ids.filter((id) => id !== r.id))}>Remove</button> }] : []),
        ]}
      />
      {canManage && (
        <>
          <form className="filters" style={{ marginTop: 12 }} onSubmit={(e) => { e.preventDefault(); setTerm(search.trim()); }}>
            <input type="search" placeholder="Find a product to add" value={search} onChange={(e) => setSearch(e.target.value)} />
            <button>Search</button>
          </form>
          <ul className="list-plain">
            {results.data?.filter((r) => r.id !== productId && !ids.includes(r.id)).map((r) => (
              <li key={r.id} className="toolbar">
                {r.name} <Badge value={r.status} />
                <button disabled={ids.length >= 20 || action.busy} onClick={() => save([...ids, r.id])}>Add</button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function ProductReviews({ productId }: { productId: string }) {
  const summary = useApi(() => getRatingSummary(productId), [productId]);
  const reviews = useApi(() => listProductReviews(productId), [productId]);
  return (
    <div className="panel">
      {summary.data && (
        <p>
          <strong>{summary.data.average_rating.toFixed(1)}★</strong> from {summary.data.total_reviews} approved reviews ·{" "}
          {Object.entries(summary.data.rating_distribution).map(([star, count]) => `${star}★ ${count}`).join(" · ")}
        </p>
      )}
      <DataTable
        rows={reviews.data}
        loading={reviews.loading}
        error={reviews.error}
        empty="No reviews yet."
        rowKey={(r) => r.id}
        columns={[
          { key: "rating", header: "Rating", render: (r) => `${r.rating}★` },
          { key: "title", header: "Review", render: (r) => <><strong>{r.title}</strong> {r.comment}</> },
          { key: "is_approved", header: "Status", render: (r) => <Badge value={r.is_approved ? "PUBLISHED" : "PENDING"} /> },
          { key: "created_at", header: "Date", render: (r) => formatDate(r.created_at) },
        ]}
      />
      <Link to="/reviews">Moderate reviews</Link>
    </div>
  );
}

export default ProductManager;
