import { useEffect, useState } from "react";
import { listCategories } from "../../api/categories";
import { createSection, getSite, listSections, updateSection, updateSite } from "../../api/cms";
import { getStore, updateStore } from "../../api/platform";
import { listProducts } from "../../api/products";
import Field from "../../components/common/Field";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import type { BannerItem, HomeSection, SiteSettings } from "../../types/cms";
import type { Store } from "../../types/platform";
import MediaPicker from "../cms/MediaPicker";
import DesignManagedNote from "../../components/common/DesignManagedNote";
import { mediaUrl } from "../../api/client";
import { paletteFromImage, type Suggestion } from "./palette";
import { categoryLink, EMPTY_SLIDE, linkKind, move, productLink, slidesToSave, type LinkKind } from "./slides";
import "./customise.css";

const COLOR = /^#[0-9a-fA-F]{6}$/;
const PHONE = /^\+?[0-9][0-9 ()-]{5,}$/;
const MAX_SLIDES = 8;

/**
 * Customise store: the simple, phone-friendly screen every plan gets.
 * Logo, store name, brand colours (with suggestions from the logo), homepage
 * banners, the announcement bar and the WhatsApp number. Each card saves on
 * its own, through the same APIs as the detailed screens (the server checks).
 */
export default function CustomiseSection() {
  const store = useApi(getStore, []);
  const site = useApi(getSite, []);
  const sections = useApi(listSections, []);
  return (
    <div className="customise-page">
      <PageHeader title="Customise store" subtitle="Your logo, colours, banners and contact button" />
      {[store.error, site.error, sections.error].filter(Boolean).map((e) => (
        <div key={e} className="status status-error" role="alert">{e}</div>
      ))}
      {store.data && (
        <a className="customise-view" href={store.data.url} target="_blank" rel="noreferrer">
          View your store ↗
        </a>
      )}
      {/* A store with a code template: the Ecommee team's design, so no colour or banner controls that change nothing. */}
      {store.data?.design_managed ? (
        <DesignManagedNote what="Logo, colours and banners" />
      ) : (
        <>
          {store.data ? <BrandCard key={store.data.id} initial={store.data} /> : !store.error && <div className="state">Loading…</div>}
          {sections.data && <BannersCard sections={sections.data} />}
        </>
      )}
      {site.data && <AnnouncementCard initial={site.data} />}
    </div>
  );
}

function BrandCard({ initial }: { initial: Store }) {
  const [form, setForm] = useState({
    name: initial.name,
    logo_url: initial.logo_url ?? "",
    primary_color: initial.primary_color ?? "",
    secondary_color: initial.secondary_color ?? "",
  });
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const action = useAction();

  // Suggestions for a logo already saved (a new upload reads the file instead).
  useEffect(() => {
    if (!initial.logo_url) return;
    let live = true;
    void paletteFromImage(mediaUrl(initial.logo_url)).then((s) => live && setSuggestions(s));
    return () => {
      live = false;
    };
  }, [initial.logo_url]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const local: Record<string, string> = {};
    if (!form.name.trim()) local.name = "Enter your store's name.";
    for (const key of ["primary_color", "secondary_color"] as const) {
      if (form[key] && !COLOR.test(form[key])) local[key] = "Pick a colour, or type one like #7A2331.";
    }
    setErrors(local);
    if (Object.keys(local).length) return;
    await action.run(
      () =>
        updateStore({
          name: form.name.trim(),
          logo_url: form.logo_url.trim() || null,
          primary_color: form.primary_color || null,
          secondary_color: form.secondary_color || null,
        }),
      "Saved. Your store shows it within a minute.",
      "Could not save",
    );
  }

  const colour = (key: "primary_color" | "secondary_color", label: string, hint: string) => (
    <Field label={label} hint={hint} error={errors[key]}>
      <span className="customise-colour">
        <input
          type="color"
          aria-label={`${label} picker`}
          value={COLOR.test(form[key]) ? form[key] : "#ffffff"}
          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        />
        <input value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} placeholder="#7A2331" maxLength={7} />
      </span>
    </Field>
  );

  return (
    <section className="panel customise-card" aria-labelledby="brand-title">
      <h3 id="brand-title">Logo, name and colours</h3>
      <form className="form" onSubmit={save} noValidate>
        <MediaPicker
          label="Logo"
          hint="A PNG with a transparent background looks best. Without a logo, your store's name is shown."
          value={form.logo_url}
          onChange={(url) => setForm((f) => ({ ...f, logo_url: url }))}
          onFile={(file) => void paletteFromImage(file).then(setSuggestions)}
        />
        <Field label="Store name" required error={errors.name}>
          <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} maxLength={150} />
        </Field>
        {suggestions.length > 0 && (
          <div className="customise-suggestions">
            <span className="field-label">Colours from your logo</span>
            <div className="customise-swatches">
              {suggestions.map((s) => (
                <button
                  key={s.primary}
                  type="button"
                  className="customise-swatch"
                  aria-label={`Use ${s.primary} with ${s.secondary}`}
                  aria-pressed={form.primary_color.toLowerCase() === s.primary}
                  onClick={() => setForm({ ...form, primary_color: s.primary, secondary_color: s.secondary })}
                >
                  <span style={{ background: s.primary }} />
                  <span style={{ background: s.secondary }} />
                </button>
              ))}
            </div>
          </div>
        )}
        {colour("primary_color", "Main colour", "Buttons, links and sale prices.")}
        {colour("secondary_color", "Background colour", "Soft panels behind sections. Keep it light.")}
        <StatusMessage status={action.status} />
        <button className="primary customise-save" disabled={action.busy}>Save</button>
      </form>
    </section>
  );
}

function BannersCard({ sections }: { sections: HomeSection[] }) {
  const hero = sections.find((s) => s.section_type === "HERO_BANNER") ?? null;
  const [sectionId, setSectionId] = useState(hero?.id ?? null);
  const [slides, setSlides] = useState<BannerItem[]>(hero?.items.length ? hero.items : [EMPTY_SLIDE]);
  const [uploading, setUploading] = useState(0);
  const action = useAction();
  const categories = useApi(() => listCategories({ status: "ACTIVE" }), []);
  const products = useApi(() => listProducts({ page_size: 100, status: "ACTIVE" }), []);

  const setSlide = (i: number, patch: Partial<BannerItem>) => setSlides((all) => all.map((s, n) => (n === i ? { ...s, ...patch } : s)));

  async function save() {
    const items = slidesToSave(slides);
    if (items.length === 0) {
      action.setStatus({ type: "error", text: "Add a picture to at least one banner." });
      return;
    }
    await action.run(
      async () => {
        if (sectionId) {
          await updateSection(sectionId, { items, is_active: true });
        } else {
          const created = await createSection({ section_type: "HERO_BANNER", items, is_active: true });
          setSectionId(created.data.id);
        }
        setSlides(items);
      },
      "Banners saved. They're live on your homepage now.",
      "Could not save the banners",
    );
  }

  return (
    <section className="panel customise-card" aria-labelledby="banners-title">
      <h3 id="banners-title">Homepage banners</h3>
      <p className="muted">The big pictures at the top of your homepage. Shoppers swipe through them in this order.</p>
      <ol className="customise-slides">
        {slides.map((slide, i) => (
          <li key={i} className="customise-slide">
            <div className="customise-slide-head">
              <strong>Banner {i + 1}</strong>
              <span className="customise-slide-tools">
                <button type="button" aria-label={`Move banner ${i + 1} up`} disabled={i === 0} onClick={() => setSlides(move(slides, i, -1))}>↑</button>
                <button type="button" aria-label={`Move banner ${i + 1} down`} disabled={i === slides.length - 1} onClick={() => setSlides(move(slides, i, 1))}>↓</button>
                <button type="button" className="link" onClick={() => setSlides(slides.length > 1 ? slides.filter((_, n) => n !== i) : [EMPTY_SLIDE])}>Remove</button>
              </span>
            </div>
            <MediaPicker
              label="Picture"
              hint="Wide pictures work best (about 1600 × 900)."
              value={slide.image_url ?? ""}
              onChange={(url) => setSlide(i, { image_url: url || null })}
              onUploadingChange={(busy) => setUploading((n) => n + (busy ? 1 : -1))}
            />
            <Field label="Headline (optional)">
              <input value={slide.heading ?? ""} onChange={(e) => setSlide(i, { heading: e.target.value })} maxLength={200} placeholder="Onam collection is here" />
            </Field>
            <LinkPicker
              value={slide.link_url}
              onChange={(link_url) => setSlide(i, { link_url })}
              categories={categories.data?.map((c) => ({ label: c.name, link: categoryLink(c.name) })) ?? []}
              products={products.data?.map((p) => ({ label: p.name, link: productLink(p.slug) })) ?? []}
            />
          </li>
        ))}
      </ol>
      <div className="customise-actions">
        <button type="button" disabled={slides.length >= MAX_SLIDES} onClick={() => setSlides([...slides, EMPTY_SLIDE])}>Add a banner</button>
        <button type="button" className="primary customise-save" disabled={action.busy || uploading > 0} onClick={() => void save()}>
          {uploading > 0 ? "Uploading…" : "Save banners"}
        </button>
      </div>
      <StatusMessage status={action.status} />
    </section>
  );
}

function LinkPicker({
  value,
  onChange,
  categories,
  products,
}: {
  value: string | null;
  onChange: (link: string | null) => void;
  categories: { label: string; link: string }[];
  products: { label: string; link: string }[];
}) {
  const [kind, setKind] = useState<LinkKind>(linkKind(value));
  const options = kind === "category" ? categories : products;
  return (
    <div className="customise-link">
      <Field label="When tapped, open">
        <select
          value={kind}
          onChange={(e) => {
            setKind(e.target.value as LinkKind);
            onChange(null);
          }}
        >
          <option value="none">Nothing</option>
          <option value="category">A category</option>
          <option value="product">A product</option>
          <option value="custom">A web address</option>
        </select>
      </Field>
      {(kind === "category" || kind === "product") && (
        <Field label={kind === "category" ? "Category" : "Product"}>
          <select value={value ?? ""} onChange={(e) => onChange(e.target.value || null)}>
            <option value="">Choose…</option>
            {options.map((o) => (
              <option key={o.link} value={o.link}>{o.label}</option>
            ))}
          </select>
        </Field>
      )}
      {kind === "custom" && (
        <Field label="Web address" hint="Starts with https:// or / for a page of your store.">
          <input value={value ?? ""} onChange={(e) => onChange(e.target.value || null)} placeholder="https://…" maxLength={2048} />
        </Field>
      )}
    </div>
  );
}

function AnnouncementCard({ initial }: { initial: SiteSettings }) {
  const [text, setText] = useState(initial.announcement_text ?? "");
  const [whatsapp, setWhatsapp] = useState(initial.whatsapp_number ?? "");
  const [error, setError] = useState<string | null>(null);
  const action = useAction();

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (whatsapp.trim() && !PHONE.test(whatsapp.trim())) {
      setError("Use digits only, with the country code, e.g. +91 98470 12345.");
      return;
    }
    setError(null);
    await action.run(
      () => updateSite(
        initial.announcement_messages
          ? { whatsapp_number: whatsapp.trim() || null }
          : { announcement_text: text.trim() || null, whatsapp_number: whatsapp.trim() || null },
      ),
      "Saved. It's live on your store now.",
      "Could not save",
    );
  }

  return (
    <section className="panel customise-card" aria-labelledby="announce-title">
      <h3 id="announce-title">Announcement bar and WhatsApp</h3>
      <form className="form" onSubmit={save} noValidate>
        {initial.announcement_messages ? (
          // Several messages, each with its link: edited in full in Website pages, Site settings.
          <p className="muted">Your promo bar has its own messages. Change them in My store → Website pages → Site settings → Promo bar.</p>
        ) : (
          <Field label="Announcement bar" hint="A short line above your header. Leave empty to hide it.">
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={160} placeholder="Free delivery across Kerala on orders above ₹999" />
          </Field>
        )}
        <Field label="WhatsApp number" hint="Shoppers see a WhatsApp button that opens a chat with you." error={error}>
          <input value={whatsapp} onChange={(e) => setWhatsapp(e.target.value)} inputMode="tel" maxLength={30} placeholder="+91 98470 12345" />
        </Field>
        <StatusMessage status={action.status} />
        <button className="primary customise-save" disabled={action.busy}>Save</button>
      </form>
    </section>
  );
}
