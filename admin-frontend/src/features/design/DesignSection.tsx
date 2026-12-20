import { useEffect, useMemo, useState } from "react";
import {
  designPreview,
  discardDesignDraft,
  getDesign,
  getDesignTemplate,
  publishDesign,
  resetDesign,
  saveDesignDraft,
} from "../../api/design";
import type { DesignContent, StoreDesign } from "../../api/design";
import { getStore } from "../../api/platform";
import ConfirmButton from "../../components/common/ConfirmButton";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import MediaPicker from "../cms/MediaPicker";
import type { Store } from "../../types/platform";
import { designGroups, getAt, safeAddress, setAt } from "./fields";
import type { DesignField, DesignGroup } from "./fields";
import "./design.css";

type Loaded = { store: Store; design: StoreDesign; template: DesignContent | null };

/**
 * Store design: the store's own header, home blocks and footer, exactly as shoppers see them,
 * with every word, picture and link editable and each home block shown or hidden. Changes are a
 * draft (seen only in the live preview beside the editor) until Publish.
 */
async function loadAll(): Promise<{ success: true; message: string; data: Loaded; meta: null }> {
  const [store, design] = await Promise.all([getStore(), getDesign()]);
  const template = await getDesignTemplate(store.data.url).catch(() => null);
  return { success: true, message: "Loaded", data: { store: store.data, design: design.data, template }, meta: null };
}

export default function DesignSection() {
  const { data: loaded, error, reload } = useApi(loadAll, []);

  if (error) return <div className="status status-error" role="alert">{error}</div>;
  if (!loaded) return <div className="state">Loading your store…</div>;
  const start = loaded.design.draft ?? loaded.design.published ?? loaded.template;
  if (!start) {
    return (
      <div className="design-page">
        <PageHeader title="Store design" />
        <p className="muted">Your store uses a theme without an editable design. Use Customise store for your logo, colours and banners.</p>
      </div>
    );
  }
  return <Editor key={`${loaded.design.draft_updated_at}-${loaded.design.published_at}`} loaded={loaded} start={start} onChanged={async () => reload()} />;
}

function Editor({ loaded, start, onChanged }: { loaded: Loaded; start: DesignContent; onChanged: () => Promise<void> }) {
  const { store, design } = loaded;
  const [content, setContent] = useState<DesignContent>(start);
  const [dirty, setDirty] = useState(false);
  const [draftSaved, setDraftSaved] = useState(design.draft !== null);
  const [open, setOpen] = useState<string | null>(null);
  const [device, setDevice] = useState<"desktop" | "phone">("desktop");
  // Phones and tablets: the editor and the preview one at a time, switched at the top.
  const [pane, setPane] = useState<"edit" | "preview">("edit");
  const [token, setToken] = useState<string | null>(null);
  const [frameKey, setFrameKey] = useState(0);
  const action = useAction();
  const groups = useMemo(() => designGroups(content), [content]);
  const badAddress = groups.flatMap((g) => g.fields).find((f) => (f.kind === "link" || f.kind === "picture") && !safeAddress(String(getAt(content, f.path) ?? "")));

  useEffect(() => {
    designPreview().then((r) => setToken(r.data.token)).catch(() => setToken(null));
  }, []);

  const change = (path: DesignField["path"], value: unknown) => {
    setContent((c) => setAt(c, path, value));
    setDirty(true);
  };
  const refreshPreview = () => setFrameKey((k) => k + 1);
  const saveDraft = async () => {
    const saved = await action.run(() => saveDesignDraft(content), "Draft saved: see it in the preview", "Could not save the draft");
    if (saved) { setDirty(false); setDraftSaved(true); refreshPreview(); }
    return saved;
  };
  const publish = async () => {
    if (dirty && !(await saveDraft())) return;
    const done = await action.run(() => publishDesign(), "Published: shoppers see it now", "Could not publish");
    if (done) await onChanged();
  };
  const discard = async () => {
    const done = await action.run(() => discardDesignDraft(), "Changes discarded", "Could not discard the changes");
    if (done) await onChanged();
  };
  const reset = async () => {
    const done = await action.run(() => resetDesign(), "Back to the original design", "Could not reset the design");
    if (done) await onChanged();
  };

  const base = store.url.replace(/\/$/, "");
  const previewUrl = token ? `${base}/?design_preview=${encodeURIComponent(token)}` : null;
  const hasDraft = draftSaved || dirty;
  const state = dirty ? "Unsaved changes" : draftSaved ? "Draft saved, not published" : design.published ? "Published" : "Original design";

  return (
    <div className="design-page">
      <PageHeader
        title="Store design"
        subtitle="Change the words, pictures and links on your store. Shoppers see your changes when you publish."
        actions={
          <>
            <span className="design-state muted" role="status">{state}</span>
            <button type="button" onClick={saveDraft} disabled={action.busy || !dirty || !!badAddress}>Save draft</button>
            <button type="button" className="primary" onClick={publish} disabled={action.busy || !hasDraft || !!badAddress}>Publish</button>
          </>
        }
      />
      <StatusMessage status={action.status} />
      {badAddress && <div className="status status-error" role="alert">{badAddress.label}: use a link starting with / or https://</div>}
      <div className="design-pane-switch" role="group" aria-label="Show">
        <button type="button" aria-pressed={pane === "edit"} onClick={() => setPane("edit")}>Edit</button>
        <button type="button" aria-pressed={pane === "preview"} onClick={() => { setPane("preview"); refreshPreview(); }}>Preview your store</button>
      </div>
      <div className="design-layout" data-pane={pane}>
        <section className="design-editor" aria-label="Design editor">
          {groups.map((group) => (
            <GroupCard key={group.id} group={group} open={open === group.id} onToggle={() => setOpen(open === group.id ? null : group.id)}
              content={content} base={base} onChange={change} />
          ))}
          <div className="design-danger">
            {draftSaved && (
              <ConfirmButton className="" message="Throw away the changes you haven't published?" confirmLabel="Discard changes" onConfirm={discard}>
                Discard unpublished changes
              </ConfirmButton>
            )}
            {(draftSaved || design.published) && (
              <ConfirmButton message="Go back to your store's original design? Your published changes and draft are removed." confirmLabel="Reset" onConfirm={reset}>
                Reset to original design
              </ConfirmButton>
            )}
          </div>
        </section>
        <section className="design-preview" aria-label="Live preview">
          <div className="design-preview-bar">
            <div className="tabs" role="tablist" aria-label="Preview size">
              {(["desktop", "phone"] as const).map((d) => (
                <button key={d} type="button" role="tab" aria-selected={device === d} className={device === d ? "active" : ""} onClick={() => setDevice(d)}>
                  {d === "desktop" ? "Desktop" : "Phone"}
                </button>
              ))}
            </div>
            <button type="button" className="link" onClick={refreshPreview}>Refresh</button>
            <a href={base} target="_blank" rel="noreferrer">Open store ↗</a>
          </div>
          {dirty && <p className="muted design-preview-note">Save the draft to see your latest changes here.</p>}
          {previewUrl ? (
            <div className={`design-frame-wrap ${device}`}>
              <iframe key={frameKey} title="Store preview" src={previewUrl} className="design-frame" />
            </div>
          ) : (
            <div className="state">Opening the preview…</div>
          )}
        </section>
      </div>
    </div>
  );
}

function GroupCard({ group, open, onToggle, content, base, onChange }: {
  group: DesignGroup; open: boolean; onToggle: () => void; content: DesignContent; base: string;
  onChange: (path: DesignField["path"], value: unknown) => void;
}) {
  return (
    <div className={`design-group${group.hidden ? " is-hidden" : ""}`}>
      <div className="design-group-head">
        <button type="button" className="design-group-title" aria-expanded={open} onClick={onToggle}>
          {group.title}{group.hidden ? " (hidden)" : ""}
        </button>
        {group.hidePath && (
          <label className="design-show">
            <input type="checkbox" checked={!group.hidden} onChange={(e) => onChange(group.hidePath!, !e.target.checked)} /> Show on store
          </label>
        )}
      </div>
      {open && (
        <div className="design-fields">
          {group.fields.length === 0 && <p className="muted">Nothing to edit here: this block shows your products or categories by itself.</p>}
          {group.fields.map((field) => (
            <FieldInput key={field.path.join(".")} field={field} value={String(getAt(content, field.path) ?? "")} base={base} onChange={(v) => onChange(field.path, v)} />
          ))}
        </div>
      )}
    </div>
  );
}

function FieldInput({ field, value, base, onChange }: { field: DesignField; value: string; base: string; onChange: (v: string) => void }) {
  if (field.kind === "picture") {
    const shown = value.startsWith("/") ? `${base}${value}` : value;
    return (
      <div className="design-picture">
        {shown && <img src={shown} alt="" className="design-thumb" />}
        <MediaPicker label={field.label} value={value} onChange={onChange} />
      </div>
    );
  }
  return (
    <label className="field">
      <span className="field-label">{field.label}</span>
      {field.kind === "longtext" ? (
        <textarea rows={3} value={value} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={field.kind === "link" ? "/products or https://…" : undefined} />
      )}
    </label>
  );
}
