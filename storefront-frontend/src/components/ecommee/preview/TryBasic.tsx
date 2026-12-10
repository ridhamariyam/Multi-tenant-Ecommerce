'use client';

import { type ChangeEvent, useCallback, useEffect, useRef, useState } from 'react';

import type { PublicPlan } from '@/lib/api/plans';
import type { PlatformHome } from '@/lib/storefront/brand';

import styles from '../Ecommee.module.css';
import { rupees, SALES_PHONE_LABEL, SALES_TEL, SALES_WHATSAPP } from '../contact';
import {
  BASIC_PRODUCT_LIMIT,
  type PreviewBanner,
  type PreviewMessage,
  type PreviewProduct,
  type PreviewStore,
  PREVIEW_BANNERS,
  PREVIEW_PRODUCTS,
  SAMPLE_STORE,
} from './model';

const DESKTOP_WIDTH = 1280;
const PHONE_WIDTH = 390;
const FRAME_HEIGHT = 900;

type Device = 'desktop' | 'phone';

/** A picked file as a URL only this browser can open: nothing is uploaded. */
function pick(event: ChangeEvent<HTMLInputElement>): string | null {
  const file = event.target.files?.[0];
  event.target.value = '';
  return file && file.type.startsWith('image/') ? URL.createObjectURL(file) : null;
}

let nextId = 100;

export default function TryBasic({ home, basic }: Readonly<{ home: PlatformHome; basic: PublicPlan | null }>) {
  const [store, setStore] = useState<PreviewStore>(SAMPLE_STORE);
  const [device, setDevice] = useState<Device>('desktop');
  const frame = useRef<HTMLIFrameElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [stageWidth, setStageWidth] = useState(0);

  const send = useCallback(() => {
    const message: PreviewMessage = { type: 'ecommee-preview', store };
    frame.current?.contentWindow?.postMessage(message, window.location.origin);
  }, [store]);

  // Every change goes straight to the preview; the frame also asks once it has loaded.
  useEffect(send, [send]);
  useEffect(() => {
    const ready = (event: MessageEvent<PreviewMessage>) => {
      if (event.origin === window.location.origin && event.data?.type === 'ecommee-preview-ready') send();
    };
    window.addEventListener('message', ready);
    return () => window.removeEventListener('message', ready);
  }, [send]);

  // The desktop preview is a real 1280px page, scaled to fit the stage.
  useEffect(() => {
    const element = stage.current;
    if (!element) return;
    const fit = () => setStageWidth(element.clientWidth);
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const set = <K extends keyof PreviewStore>(key: K, value: PreviewStore[K]) => setStore(s => ({ ...s, [key]: value }));
  const setBanner = (i: number, patch: Partial<PreviewBanner>) =>
    setStore(s => ({ ...s, banners: s.banners.map((b, j) => (j === i ? { ...b, ...patch } : b)) }));
  const setProduct = (id: string, patch: Partial<PreviewProduct>) =>
    setStore(s => ({ ...s, products: s.products.map(p => (p.id === id ? { ...p, ...patch } : p)) }));

  const width = device === 'desktop' ? DESKTOP_WIDTH : PHONE_WIDTH;
  const scale = stageWidth ? Math.min(1, stageWidth / width) : 0;
  const left = Math.max(0, (stageWidth - width * scale) / 2);
  const buyUrl = `${home.signupUrl}?store=${encodeURIComponent(store.name.trim())}`;
  const price = basic ? rupees(basic.monthly_price) : null;
  const setup = basic && basic.setup_fee > 0 ? rupees(basic.setup_fee) : null;

  return (
    <main className={styles.try}>
      <header className={styles.tryIntro}>
        <p className={styles.kickerDark}>Try the Basic plan</p>
        <h1>See your own store before you buy</h1>
        <p>
          Type your store&apos;s details and watch it appear on the Basic template (Classic), exactly as your shoppers
          would see it. Nothing is saved or uploaded: your pictures stay on this device.
        </p>
      </header>

      <div className={styles.tryGrid}>
        <form className={styles.tryForm} onSubmit={e => e.preventDefault()} aria-label="Your store">
          <fieldset>
            <legend>Your brand</legend>
            <label>
              Store name
              <input value={store.name} maxLength={60} onChange={e => set('name', e.target.value)} />
            </label>
            <label>
              Tagline
              <input value={store.tagline} maxLength={140} onChange={e => set('tagline', e.target.value)} />
            </label>
            <div className={styles.tryRow}>
              <label>
                Main colour
                <input type="color" value={store.primary} onChange={e => set('primary', e.target.value)} />
              </label>
              <label>
                Second colour
                <input type="color" value={store.secondary} onChange={e => set('secondary', e.target.value)} />
              </label>
            </div>
            <label>
              Logo (optional)
              <input type="file" accept="image/*" onChange={e => set('logo', pick(e) ?? store.logo)} />
            </label>
            {store.logo && (
              <button type="button" className={styles.tryLink} onClick={() => set('logo', null)}>
                Use my store name instead of a logo
              </button>
            )}
          </fieldset>

          <fieldset>
            <legend>Announcement bar</legend>
            <label>
              Messages (separate them with |)
              <input value={store.announcement} maxLength={200} onChange={e => set('announcement', e.target.value)} />
            </label>
          </fieldset>

          <fieldset>
            <legend>Homepage banners</legend>
            {store.banners.map((banner, i) => (
              <div key={i} className={styles.tryItem}>
                <div className={styles.tryItemHead}>
                  <strong>Banner {i + 1}</strong>
                  <button
                    type="button"
                    className={styles.tryLink}
                    onClick={() => setStore(s => ({ ...s, banners: s.banners.filter((_, j) => j !== i) }))}>
                    Remove
                  </button>
                </div>
                <label>
                  Picture
                  <input type="file" accept="image/*" onChange={e => setBanner(i, { image: pick(e) ?? banner.image })} />
                </label>
                <label>
                  Heading
                  <input value={banner.heading} maxLength={80} onChange={e => setBanner(i, { heading: e.target.value })} />
                </label>
                <label>
                  Text
                  <input value={banner.text} maxLength={140} onChange={e => setBanner(i, { text: e.target.value })} />
                </label>
                <label>
                  Button
                  <input value={banner.cta} maxLength={30} onChange={e => setBanner(i, { cta: e.target.value })} />
                </label>
              </div>
            ))}
            {store.banners.length < PREVIEW_BANNERS && (
              <label className={styles.tryAdd}>
                + Add a banner picture
                <input
                  type="file"
                  accept="image/*"
                  onChange={e => {
                    const image = pick(e);
                    if (image) set('banners', [...store.banners, { image, heading: '', text: '', cta: 'Shop Now' }]);
                  }}
                />
              </label>
            )}
          </fieldset>

          <fieldset>
            <legend>Products</legend>
            <p className={styles.tryHint}>
              The preview shows up to {PREVIEW_PRODUCTS}. A Basic store holds up to {BASIC_PRODUCT_LIMIT} products, each
              with its own sizes, stock and pictures. Categories become your store&apos;s menu.
            </p>
            {store.products.map(product => (
              <div key={product.id} className={styles.tryItem}>
                <div className={styles.tryProduct}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- the visitor's own picture */}
                  {product.image ? <img src={product.image} alt="" /> : <span aria-hidden="true">+</span>}
                  <label className={styles.tryPhoto}>
                    {product.image ? 'Change photo' : 'Add photo'}
                    <input type="file" accept="image/*" onChange={e => setProduct(product.id, { image: pick(e) ?? product.image })} />
                  </label>
                  <button
                    type="button"
                    className={styles.tryLink}
                    onClick={() => setStore(s => ({ ...s, products: s.products.filter(p => p.id !== product.id) }))}>
                    Remove
                  </button>
                </div>
                <label>
                  Name
                  <input value={product.name} maxLength={80} onChange={e => setProduct(product.id, { name: e.target.value })} />
                </label>
                <div className={styles.tryRow}>
                  <label>
                    Price (₹)
                    <input
                      inputMode="decimal"
                      value={product.price}
                      onChange={e => setProduct(product.id, { price: e.target.value.replace(/[^0-9.]/g, '') })}
                    />
                  </label>
                  <label>
                    Category
                    <input value={product.category} maxLength={40} onChange={e => setProduct(product.id, { category: e.target.value })} />
                  </label>
                </div>
                <label className={styles.tryCheck}>
                  <input type="checkbox" checked={product.featured} onChange={e => setProduct(product.id, { featured: e.target.checked })} />
                  Show in Top Picks
                </label>
              </div>
            ))}
            {store.products.length < PREVIEW_PRODUCTS && (
              <button
                type="button"
                className={styles.tryAddButton}
                onClick={() =>
                  set('products', [
                    ...store.products,
                    { id: `p${nextId++}`, name: 'New product', price: '999', category: 'New In', image: '', featured: false },
                  ])
                }>
                + Add a product
              </button>
            )}
          </fieldset>

          <fieldset>
            <legend>Contact (shown in your footer)</legend>
            <div className={styles.tryRow}>
              <label>
                WhatsApp number
                <input inputMode="tel" value={store.whatsapp} onChange={e => set('whatsapp', e.target.value)} placeholder="9876543210" />
              </label>
              <label>
                Phone
                <input inputMode="tel" value={store.phone} onChange={e => set('phone', e.target.value)} />
              </label>
            </div>
            <label>
              Email
              <input type="email" value={store.email} onChange={e => set('email', e.target.value)} />
            </label>
            <label>
              Address
              <input value={store.address} onChange={e => set('address', e.target.value)} />
            </label>
            <label>
              Instagram link
              <input value={store.instagram} onChange={e => set('instagram', e.target.value)} placeholder="https://instagram.com/yourbrand" />
            </label>
          </fieldset>

          <button type="button" className={styles.tryLink} onClick={() => setStore(SAMPLE_STORE)}>
            Start again with the sample
          </button>
        </form>

        <section className={styles.tryPreview} aria-label="Preview of your store">
          <div className={styles.tryToolbar}>
            <div role="group" aria-label="Preview size" className={styles.tryDevices}>
              <button type="button" aria-pressed={device === 'desktop'} onClick={() => setDevice('desktop')}>
                Desktop
              </button>
              <button type="button" aria-pressed={device === 'phone'} onClick={() => setDevice('phone')}>
                Phone
              </button>
            </div>
            <span className={styles.tryUrl}>
              {(store.name.trim() || 'yourbrand').toLowerCase().replace(/[^a-z0-9]+/g, '')}.ecommee.online
            </span>
          </div>
          <div ref={stage} className={styles.tryStage} style={{ height: FRAME_HEIGHT * scale }}>
            <iframe
              ref={frame}
              title="Your store on the Basic plan"
              src="/store-preview"
              onLoad={send}
              style={{ width, height: FRAME_HEIGHT, left, transform: `scale(${scale})`, visibility: scale ? 'visible' : 'hidden' }}
            />
          </div>

          <div className={styles.tryBuy}>
            <div>
              <strong>Like it? Get this store on Basic.</strong>
              <p>
                {price ? `${price} a month` : 'Basic'}
                {setup ? `, plus ${setup} one-time setup` : ''}. Create your account, then add your products and pay from
                Plan &amp; billing in your console.
              </p>
            </div>
            <a href={buyUrl} className={styles.cta}>
              Buy Basic
            </a>
          </div>
          <p className={styles.tryOther}>
            Want more templates, your own domain or Shiprocket? Growth and Pro are set up with you: call{' '}
            <a href={SALES_TEL}>{SALES_PHONE_LABEL}</a> or{' '}
            <a href={SALES_WHATSAPP} target="_blank" rel="noreferrer">
              message us on WhatsApp
            </a>
            .
          </p>
        </section>
      </div>
    </main>
  );
}
